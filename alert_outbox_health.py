"""Aggregate offline diagnostics for a GitBall SQLite notification outbox."""

import argparse
from contextlib import closing
import json
from pathlib import Path
import sqlite3
import sys
from time import time

PLATFORMS = ("whatsapp", "telegram", "discord")
BOUND = 2**63 - 1


def summarize(path, *, now, max_age, platform=None):
    """Read one consistent aggregate snapshot without leasing or mutating notices."""
    if type(now) is not int or not 0 <= now <= BOUND:
        raise ValueError("Nonnegative integer clock required")
    if type(max_age) is not int or not 1 <= max_age <= BOUND:
        raise ValueError("Positive maximum age required")
    if platform is not None and platform not in PLATFORMS:
        raise ValueError("Unknown platform")
    target = Path(path).resolve(strict=True)
    if not target.is_file():
        raise ValueError("Existing local SQLite file required")
    # Let SQLite consume its WAL normally; immutable or ignore-WAL views can
    # misleadingly report an empty queue while dispatch/poll workers run.
    with closing(sqlite3.connect(target.as_uri() + "?mode=ro", uri=True, timeout=1)) as db:
        cols = {row[1] for row in db.execute("PRAGMA table_info(notice)")}
        if not {"id", "sub", "lease_until", "observed_at"} <= cols:
            raise ValueError("Outbox schema not supported")
        db.row_factory = sqlite3.Row
        clauses, args = ("", ()) if platform is None else ("WHERE s.platform=?", (platform,))
        row = db.execute(f"""
            WITH ordered AS (
                SELECT n.observed_at, n.lease_until,
                       ROW_NUMBER() OVER (PARTITION BY n.sub ORDER BY n.id) AS position
                FROM notice n JOIN subscriptions s ON s.id=n.sub
                {clauses}
            ), states AS (
                SELECT observed_at,
                       CASE WHEN lease_until > ? THEN 'leased'
                            WHEN observed_at IS NULL THEN 'unknown'
                            WHEN observed_at > ? THEN 'future'
                            WHEN observed_at < ? THEN 'expired'
                            WHEN position > 1 THEN 'behind'
                            WHEN lease_until IS NOT NULL THEN 'retry'
                            ELSE 'ready' END AS state
                FROM ordered
            )
            SELECT COUNT(*) AS pending,
                   COUNT(CASE WHEN state='leased' THEN 1 END) AS active_leases,
                   COUNT(CASE WHEN state='unknown' THEN 1 END) AS unknown_age,
                   COUNT(CASE WHEN state='expired' THEN 1 END) AS expired,
                   COUNT(CASE WHEN state='future' THEN 1 END) AS future_dated,
                   COUNT(CASE WHEN state='behind' THEN 1 END) AS behind_earlier_notice,
                   COUNT(CASE WHEN state='retry' THEN 1 END) AS expired_leases_at_head,
                   COUNT(CASE WHEN state='ready' THEN 1 END) AS ready_at_head,
                   MIN(CASE WHEN observed_at <= ? THEN observed_at END) AS oldest
            FROM states
        """, (*args, now, now, now - max_age, now)).fetchone()
    result = dict(row)
    oldest = result.pop("oldest")
    return {"scope": platform or "all", "max_age_seconds": max_age,
            "oldest_known_age_seconds": None if oldest is None else now - oldest, **result}


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("db", help="Existing GitBall alerts database; never created")
    parser.add_argument("--platform", choices=PLATFORMS)
    parser.add_argument("--now", type=int, default=None, help="Unix seconds; default local clock")
    parser.add_argument("--max-age", type=int, default=900, help="Expiry threshold in seconds")
    args = parser.parse_args(argv)
    try:
        result = summarize(args.db, now=int(time()) if args.now is None else args.now,
                           max_age=args.max_age, platform=args.platform)
    except (OSError, RuntimeError, ValueError, sqlite3.Error):
        print("Could not inspect the local GitBall outbox. Check path, permissions, schema and lock.", file=sys.stderr)
        return 2
    print(json.dumps(result, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
