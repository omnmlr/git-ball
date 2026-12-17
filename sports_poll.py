"""Central one-due-request scheduler for an explicitly selected Bundesliga round."""
import argparse
from contextlib import closing
from dataclasses import asdict, dataclass
from datetime import datetime, timedelta
from email.utils import parsedate_to_datetime
import fcntl
import json
import os
from pathlib import Path
import re
from secrets import randbelow
import sqlite3
from tempfile import NamedTemporaryFile
from urllib.error import HTTPError
from urllib.request import Request, build_opener

from alerts import Alerts, Observation
from live_feed import Match, NoRedirect, Snapshot, as_utc, classify, normalize, utc_now

BASE = "https://api.openligadb.de"
GAP = 60
IDLE = 8 * 60 * 60
ACTIVE_BEFORE = timedelta(minutes=15)
ACTIVE_AFTER = timedelta(hours=3)
FINAL_BASELINE_MAX_AGE = timedelta(hours=4)


@dataclass(frozen=True)
class Round:
    season: int
    matchday: int

    def __post_init__(self):
        if (type(self.season) is not int or not 2000 <= self.season <= 2100 or
                type(self.matchday) is not int or not 1 <= self.matchday <= 34):
            raise ValueError("Choose an explicit Bundesliga season and matchday (1–34).")

    @property
    def key(self):
        return f"bl1/{self.season}/{self.matchday}"


def validate_contact(contact):
    if not isinstance(contact, str) or not re.fullmatch(
            r"[A-Za-z0-9.!#$%&'*+/=?^_`{|}~-]{1,64}@[A-Za-z0-9.-]{1,190}\.[A-Za-z]{2,20}", contact):
        raise ValueError("Use a monitored operator email in the GitBall User-Agent.")


def provider_read(kind, round_, contact):
    validate_contact(contact)
    if kind not in {"probe", "snapshot"}:
        raise ValueError("Unknown OpenLigaDB operation.")
    endpoint = "getlastchangedate" if kind == "probe" else "getmatchdata"
    url = f"{BASE}/{endpoint}/{round_.key}"
    req = Request(url, headers={"User-Agent": f"GitBall/1.0 ({contact})",
                                "Accept": "application/json"})
    with build_opener(NoRedirect()).open(req, timeout=12) as response:
        if response.geturl() != url:
            raise ValueError("Unexpected OpenLigaDB URL")
        limit = 256 if kind == "probe" else 512_000
        payload = response.read(limit + 1)
    if len(payload) > limit:
        raise ValueError("OpenLigaDB reply exceeded its size limit")
    return json.loads(payload)


def encode(value):
    return json.dumps(value, default=lambda dt: dt.isoformat(), separators=(",", ":"))


def write_cache(path, payload):
    path = Path(path)
    with NamedTemporaryFile(dir=path.parent, prefix=".gitball-cache-", mode="w",
                            encoding="utf-8", delete=False) as tmp:
        pending = Path(tmp.name)
        try:
            tmp.write(encode(payload))
            tmp.flush()
            os.fsync(tmp.fileno())
            os.replace(pending, path)
        finally:
            pending.unlink(missing_ok=True)


def token_of(value):
    """Validate a change marker, but treat it as opaque, including unzoned values."""
    if (not isinstance(value, str) or not re.fullmatch(
            r"\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d(?:\.\d{1,9})?(?:Z|[+-]\d\d:\d\d)?",
            value)):
        raise ValueError("Missing or malformed OpenLigaDB change marker")
    datetime.fromisoformat(value.removesuffix("Z"))
    return value


def normalize_round(rows, round_):
    if not isinstance(rows, list) or not 1 <= len(rows) <= 20:
        raise ValueError("Missing or oversized matchday")
    if any(row["leagueSeason"] != round_.season or
           row["group"]["groupOrderID"] != round_.matchday for row in rows):
        raise ValueError("OpenLigaDB returned a different matchday")
    matches = tuple(normalize(row) for row in rows)
    if len({match.match_id for match in matches}) != len(matches):
        raise ValueError("Duplicate match IDs")
    return matches


def restore(raw, at, stale, now):
    if raw is None:
        return None
    matches = []
    for item in json.loads(raw):
        item["kickoff"] = as_utc(item["kickoff"])
        updated = item["source_updated_at"]
        item["source_updated_at"] = as_utc(updated) if updated else None
        item["score"] = tuple(item["score"]) if item["score"] is not None else None
        matches.append(Match(**item))
    return classify(Snapshot(as_utc(at), tuple(matches), bool(stale)), now)


def interval(snapshot, now):
    """Kickoff is only a polling hint. It is never proof of in-play status."""
    distance = IDLE
    for match in snapshot.matches if snapshot else ():
        if match.status == "finished":
            continue
        start = match.kickoff - ACTIVE_BEFORE
        if start <= now <= match.kickoff + ACTIVE_AFTER:
            return GAP
        if start > now:
            # Don't miss the next scheduled kickoff by parking for eight hours.
            distance = min(distance, (start - now).total_seconds())
    return max(GAP, int(distance))


def retry_floor(error, now):
    if not isinstance(error, HTTPError):
        return 0
    if error.code in {401, 403, 404, 410}:
        return 24 * 60 * 60
    value = error.headers.get("Retry-After") if error.headers else None
    if not value or error.code not in {429, 503}:
        return 0
    if re.fullmatch(r"[0-9]{1,12}", value):
        return int(value)
    try:
        at = parsedate_to_datetime(value)
        return max(0, int((at - now).total_seconds()))
    except (TypeError, ValueError, OverflowError):
        return 0


class RoundPoll:
    """One operator-owned state database per deployment; one league-wide lock."""

    def __init__(self, state, round_, read, clock=utc_now, jitter=lambda: 3 + randbelow(9)):
        self.state = Path(state)
        self.round = round_
        self.read = read
        self.clock = clock
        self.jitter = jitter

    def step(self, cache, alerts=None):
        # Advisory lock covers fetch and publish. The state reservation is
        # committed before contact, so even SIGKILL doesn't reset the pacing.
        with self.state.with_name(self.state.name + ".lock").open("a") as lock:
            try:
                fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
            except BlockingIOError:
                return "busy", 0
            with closing(sqlite3.connect(self.state)) as db:
                db.row_factory = sqlite3.Row
                db.executescript("""
                    CREATE TABLE IF NOT EXISTS openligadb_poll(
                      pk INTEGER PRIMARY KEY CHECK(pk=1), selector TEXT NOT NULL,
                      next_at REAL NOT NULL DEFAULT 0, failures INTEGER NOT NULL DEFAULT 0,
                      pending TEXT, applied TEXT, matches TEXT, observed_at TEXT,
                      checked_at TEXT, stale INTEGER NOT NULL DEFAULT 0);
                """)
                with db:
                    db.execute("BEGIN IMMEDIATE")
                    fields = {r[1] for r in db.execute("PRAGMA table_info(openligadb_poll)")}
                    if "pending_final" not in fields:
                        db.execute("ALTER TABLE openligadb_poll ADD COLUMN "
                                   "pending_final INTEGER NOT NULL DEFAULT 0")
                    db.execute("INSERT OR IGNORE INTO openligadb_poll(pk,selector) VALUES(1,?)",
                               (self.round.key,))
                row = self._row(db)
                if row["selector"] != self.round.key:
                    raise ValueError("State belongs to another round; use the documented handover.")
                now = self.clock()
                count = 0
                if now.timestamp() >= row["next_at"]:
                    result, count = self._contact(db, row, now, alerts)
                else:
                    result = "deferred"
                row = self._row(db)
                snapshot = restore(row["matches"], row["observed_at"], row["stale"], self.clock())
                if snapshot is None:
                    return result, 0
                payload = asdict(snapshot) | {
                    "checked_at": row["checked_at"], "season": self.round.season,
                    "matchday": self.round.matchday, "provider": "openligadb",
                }
                write_cache(cache, payload)
                return result, count + (apply(snapshot, alerts) if alerts and not snapshot.stale else 0)

    @staticmethod
    def _row(db):
        return db.execute("SELECT * FROM openligadb_poll WHERE pk=1").fetchone()

    def _contact(self, db, row, now, alerts):
        pause = self.jitter()
        if not 3 <= pause <= 30:
            raise ValueError("Polling jitter must be between 3 and 30 seconds.")
        # If an attempt is interrupted, do not call again in the short window.
        # Mark the old evidence stale until a successful response clears it.
        reserve = min(IDLE, max(GAP * 2, GAP * 2**min(row["failures"] + 1, 12)))
        old = restore(row["matches"], row["observed_at"], row["stale"], now)
        if row["pending"] is None:
            reserve = max(reserve, interval(old, now))
        with db:
            db.execute("UPDATE openligadb_poll SET next_at=?, stale=1, pending_final=0 WHERE pk=1",
                       (now.timestamp() + reserve + pause,))
        kind = "snapshot" if row["pending"] is not None else "probe"
        cutoff = (alerts.openligadb_subscriber_cutoff() if alerts and kind == "snapshot"
                  and row["pending_final"] else None)
        try:
            result = self.read(kind, self.round)
            if kind == "snapshot":
                matches = normalize_round(result, self.round)
            else:
                token = token_of(result)
        except (OSError, KeyError, TypeError, ValueError) as exc:
            ended = self.clock()
            wait = max(reserve, retry_floor(exc, ended))
            if isinstance(exc, HTTPError):
                exc.close()
            with db:
                db.execute("UPDATE openligadb_poll SET next_at=?, failures=? WHERE pk=1",
                           (ended.timestamp() + wait + pause, min(12, row["failures"] + 1)))
            return "provider-unavailable", 0
        ended = self.clock()
        if kind == "probe":
            changed = token != row["applied"] or old is None
            wait = GAP if changed else interval(old, ended)
            with db:
                db.execute(
                    "UPDATE openligadb_poll SET next_at=?, failures=0, pending=?, "
                    "checked_at=?, stale=?, pending_final=? WHERE pk=1",
                    (ended.timestamp() + wait + pause, token if changed else None,
                     row["checked_at"] if changed else ended.isoformat(),
                     int(changed), int(changed and old is not None and not old.stale)),
                )
            return ("change-detected" if changed else "unchanged"), 0
        snapshot = Snapshot(ended, matches)
        count = 0
        if cutoff is not None:
            # The outbox receipt and its fanout commit together, before the snapshot.
            # If interrupted, retry cannot backfill this result to newer subscribers.
            checked = as_utc(row["checked_at"])
            if timedelta(0) <= ended - checked <= FINAL_BASELINE_MAX_AGE:
                for match in new_finals(old.matches, matches, checked, ended):
                    count += alerts.enqueue_openligadb_final(
                        str(match.match_id), version(match), match.score, cutoff,
                        int(ended.timestamp()),
                    )
        with db:
            db.execute("UPDATE openligadb_poll SET next_at=?, failures=0, pending=NULL, "
                       "applied=?, matches=?, observed_at=?, checked_at=?, stale=0 WHERE pk=1",
                       (ended.timestamp() + interval(snapshot, ended) + pause, row["pending"],
                        encode([asdict(match) for match in matches]), ended.isoformat(),
                        ended.isoformat()))
        return "snapshot", count


def new_finals(baseline, matches, checked, observed):
    old = {match.match_id: match for match in baseline}
    for match in matches:
        prior = old.get(match.match_id)
        if (prior and prior.status != "finished"
                and (prior.home, prior.away, prior.kickoff) == (match.home, match.away, match.kickoff)
                and match.status == "finished" and match.score is not None
                and match.source_updated_at is not None
                and observed - match.kickoff <= FINAL_BASELINE_MAX_AGE
                and max(checked, match.kickoff) < match.source_updated_at <= observed):
            yield match


def version(match):
    return int(match.source_updated_at.timestamp() * 1_000_000)


def apply(snapshot, alerts):
    if snapshot.stale:
        return 0
    ids = {match for provider, match in alerts.watched() if provider == "openligadb"}
    count = 0
    for match in snapshot.matches:
        # Final results only. No guessed in-play scores, events or chronology.
        if (str(match.match_id) in ids and match.score and match.source_updated_at
                and match.kickoff < match.source_updated_at <= snapshot.observed_at):
            count += alerts.apply_observation(Observation(
                "openligadb", str(match.match_id),
                version(match),
                *match.score,
            ), observed_at=int(snapshot.observed_at.timestamp()))
    return count


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--cache", type=Path, required=True)
    parser.add_argument("--state", type=Path, required=True)
    parser.add_argument("--season", type=int, required=True)
    parser.add_argument("--matchday", type=int, required=True)
    parser.add_argument("--contact", required=True, help="monitored operator email for OpenLigaDB")
    parser.add_argument("--alerts-db", type=Path)
    args = parser.parse_args()
    os.umask(0o077)
    lock_path = args.state.with_name(args.state.name + ".lock")
    paths = [path.resolve() for path in (args.cache, args.state, lock_path, args.alerts_db) if path]
    if len(paths) != len(set(paths)):
        parser.error("Choose separate cache, state, and alerts files.")
    try:
        validate_contact(args.contact)
        poll = RoundPoll(args.state, Round(args.season, args.matchday),
                         lambda kind, selected: provider_read(kind, selected, args.contact))
        result, count = poll.step(args.cache, Alerts(args.alerts_db) if args.alerts_db else None)
    except (OSError, RuntimeError, ValueError, sqlite3.Error):
        parser.exit(2, "Polling state or settings unavailable; no retry attempted.\n")
    print(f"OpenLigaDB poll: {result}; queued {count} notices.")
    return 1 if result == "provider-unavailable" else 0


if __name__ == "__main__":
    raise SystemExit(main())
