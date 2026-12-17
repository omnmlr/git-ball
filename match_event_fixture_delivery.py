"""Offline synthetic event-to-alert rehearsal. Never connects to a chat."""
import argparse
import json
import os
import sqlite3
from contextlib import closing
from datetime import datetime
from pathlib import Path

from alerts import Alerts, Destination
from match_events import MAX_BATCH, EventLedger, ReplayError, read_batch, utc

PROVIDER = "synthetic-demo"
MATCH = "demo-match-a"
PLATFORM = "event-replay-fixture"
CHAT = "demo-consented-group"
MARKER = "gitball.match-event-fixture.v1"
ALERT_KINDS = {"goal", "goal_overturned", "fulltime"}
LEASE = 10
MAX_AGE = 7200


def timestamp(value):
    result = int(datetime.fromisoformat(utc(value).replace("Z", "+00:00")).timestamp())
    if result < 0:
        raise ReplayError("Fixture dates must follow the Unix epoch.")
    return result


def _fixture_database(path):
    # Refuse to write into an already-used, unmarked SQLite store.
    with closing(sqlite3.connect(path)) as db, db:
        db.execute("BEGIN IMMEDIATE")
        objects = {row[0] for row in db.execute("SELECT name FROM sqlite_master")}
        if not objects:
            db.execute("CREATE TABLE event_fixture_marker (id TEXT PRIMARY KEY)")
            db.execute("INSERT INTO event_fixture_marker VALUES(?)", (MARKER,))
            db.execute("CREATE TABLE event_fixture_receipt (notice INTEGER PRIMARY KEY, body TEXT NOT NULL)")
        elif ("event_fixture_marker" not in objects or
              db.execute("SELECT id FROM event_fixture_marker").fetchall() != [(MARKER,)]):
            raise ReplayError("Use an empty database or an existing GitBall event fixture database.")


class _OfflineLedger(EventLedger):
    def _after_insert(self, db, evidence):
        kind = evidence["kind"]
        if kind not in ALERT_KINDS:
            return
        db.execute(
            "INSERT INTO notice(sub,seq,home,away,kind,observed_at) "
            "SELECT id,?,?,?,?,? FROM subscriptions WHERE provider=? AND match_id=? "
            "AND platform=? AND chat_id=? AND topic_id=''",
            (evidence["sequence"], *evidence["score"], kind, timestamp(evidence["observed_at"]),
             PROVIDER, MATCH, PLATFORM, CHAT),
        )


class DemoDelivery:
    """Dedicated fake group and an idempotent local receipt sink for rehearsals."""

    def __init__(self, path, *, consent):
        if consent is not True:
            raise ReplayError("Explicit synthetic group consent is required.")
        _fixture_database(path)
        self.path = path
        self.ledger = _OfflineLedger(path)
        self.queue = Alerts(path)
        self.queue.set_subscription(PROVIDER, MATCH, Destination(PLATFORM, CHAT, group=True, admin=True))

    def replay(self, rows, *, now):
        if not isinstance(rows, list) or not 1 <= len(rows) <= MAX_BATCH:
            raise ReplayError("Expected a batch of synthetic fixture events.")
        for item in rows:
            if (not isinstance(item, dict) or item.get("provider") != PROVIDER or item.get("match_id") != MATCH
                    or not isinstance(item.get("source_ref"), str) or
                    not item["source_ref"].startswith("synthetic-fixture/")):
                raise ReplayError("Only this synthetic fixture stream may enqueue notices.")
            if timestamp(item.get("observed_at")) > now:
                raise ReplayError("The fixture clock cannot precede an observation.")
        return self.ledger.apply(rows)

    def _claim(self, now):
        return self.queue.claim(now, LEASE, platform=PLATFORM, allowed_chats=(CHAT,), max_age=MAX_AGE)

    def _record_locally(self, notice):
        with closing(sqlite3.connect(self.path)) as db, db:
            db.execute("BEGIN IMMEDIATE")
            row = db.execute(
                "SELECT evidence FROM match_event WHERE provider=? AND match_id=? AND seq=?",
                (notice["provider"], notice["match_id"], notice["seq"]),
            ).fetchone()
            if (not row or notice["provider"] != PROVIDER or notice["match_id"] != MATCH
                    or notice["platform"] != PLATFORM or notice["chat_id"] != CHAT or notice["topic_id"]):
                raise ReplayError("Notice does not match the fixture destination.")
            evidence = json.loads(row[0])
            if evidence["kind"] != notice["kind"] or evidence["score"] != [notice["home"], notice["away"]]:
                raise ReplayError("Notice does not match the recorded evidence.")
            record = {"notice_id": notice["id"], "group": CHAT, "kind": notice["kind"],
                      "score": evidence["score"], "sequence": notice["seq"], "fixture": True}
            if notice["kind"] == "goal_overturned":
                record["corrects_sequence"] = evidence["corrects_sequence"]
            body = json.dumps(record, sort_keys=True)
            prior = db.execute("SELECT body FROM event_fixture_receipt WHERE notice=?", (notice["id"],)).fetchone()
            if prior:
                if prior[0] != body:
                    raise ReplayError("Conflicting receipt for the fixture notice.")
                return None
            db.execute("INSERT INTO event_fixture_receipt VALUES(?,?)", (notice["id"], body))
            return record

    def drain(self, now, limit=8):
        if type(limit) is not int or not 1 <= limit <= 100:
            raise ReplayError("Choose a drain limit from 1 to 100.")
        fresh, recovered = [], 0
        for _ in range(limit):
            notice = self._claim(now)
            if notice is None:
                break
            record = self._record_locally(notice)
            if record is None:
                recovered += 1
            else:
                fresh.append(record)
            if not self.queue.ack(notice["id"], notice["receipt"]):
                raise ReplayError("Fixture lease changed before acknowledgment.")
        return {"local_receipts": fresh, "already_recorded": recovered}


def main():
    os.umask(0o077)
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--db", type=Path, required=True)
    p.add_argument("--at", required=True)
    p.add_argument("--consent-demo-group", action="store_true", required=True)
    p.add_argument("--replay", type=Path)
    p.add_argument("--queue-only", action="store_true")
    p.add_argument("--limit", type=int, default=8)
    args = p.parse_args()
    try:
        now = timestamp(args.at)
        demo = DemoDelivery(args.db, consent=args.consent_demo_group)
        receipts = {}
        if args.replay:
            receipts["replay"] = demo.replay(read_batch(args.replay), now=now)
        if not args.queue_only:
            receipts["delivery"] = demo.drain(now, args.limit)
        print(json.dumps(receipts, indent=2))
    except ReplayError as exc:
        p.exit(2, f"{exc}\n")
    except (OSError, ValueError, sqlite3.Error, RecursionError) as exc:
        p.exit(2, f"Fixture failed locally ({type(exc).__name__}).\n")


if __name__ == "__main__":
    main()
