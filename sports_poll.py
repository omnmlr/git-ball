"""Fetch one shared Bundesliga snapshot, atomically update cache and score outbox."""
import argparse
from dataclasses import asdict
import json
import os
from pathlib import Path
from tempfile import NamedTemporaryFile

from alerts import Alerts, Observation
from live_feed import OpenLigaDB


def write_cache(path, snapshot):
    path = Path(path)
    with NamedTemporaryFile(dir=path.parent, prefix=".gitball-cache-", mode="w", encoding="utf-8", delete=False) as tmp:
        pending = Path(tmp.name)
        try:
            json.dump(asdict(snapshot), tmp, default=lambda dt: dt.isoformat())
            tmp.flush()
            os.fsync(tmp.fileno())
            os.replace(pending, path)
        finally:
            pending.unlink(missing_ok=True)


def apply(snapshot, alerts):
    if snapshot.stale:
        return 0
    ids = {match for provider, match in alerts.watched() if provider == "openligadb"}
    count = 0
    for match in snapshot.matches:
        # OpenLigaDB's current endpoints do not prove live/VAR events, so enqueue
        # only confirmed score versions; skip unzoned provider modification times.
        if str(match.match_id) in ids and match.score and match.source_updated_at:
            count += alerts.apply_observation(Observation(
                "openligadb", str(match.match_id),
                int(match.source_updated_at.timestamp() * 1_000_000),
                *match.score,
            ))
    return count


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--cache", required=True)
    parser.add_argument("--alerts-db")
    args = parser.parse_args()
    os.umask(0o077)
    try:
        snapshot = OpenLigaDB().current()
        write_cache(args.cache, snapshot)
        count = apply(snapshot, Alerts(args.alerts_db)) if args.alerts_db else 0
    except (OSError, RuntimeError):
        parser.exit(2, "Sports provider unavailable; existing cache was not relabeled as fresh.\n")
    print(f"Fetched {len(snapshot.matches)} Bundesliga records; queued {count} notices.")


if __name__ == "__main__":
    main()
