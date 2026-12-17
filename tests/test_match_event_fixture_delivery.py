import json
import sqlite3
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from alerts import Alerts
from match_event_fixture_delivery import DemoDelivery, LEASE, MAX_AGE, timestamp
from match_events import ReplayError

ROOT = Path(__file__).resolve().parents[1]
FIXTURE = ROOT / "examples/match-events-demo.json"
AT = "2026-01-08T20:54:00Z"
NOW = timestamp(AT)


class FixtureDeliveryTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.path = Path(self.temp.name) / "fixture.sqlite3"
        self.rows = json.loads(FIXTURE.read_text())

    def test_ordered_exactly_once_local_receipts_across_cli_restarts(self):
        cli = [sys.executable, str(ROOT / "match_event_fixture_delivery.py"),
               "--db", str(self.path), "--consent-demo-group", "--at", AT]
        first = subprocess.run(cli + ["--replay", str(FIXTURE), "--limit", "1"], check=True,
                               capture_output=True, timeout=5)
        first = json.loads(first.stdout)
        self.assertEqual(["goal"], [r["kind"] for r in first["delivery"]["local_receipts"]])
        second = subprocess.run(cli + ["--replay", str(FIXTURE)], check=True, capture_output=True, timeout=5)
        second = json.loads(second.stdout)
        self.assertEqual(6, second["replay"]["duplicates"])
        emitted = second["delivery"]["local_receipts"]
        self.assertEqual(["goal_overturned", "fulltime"], [r["kind"] for r in emitted])
        self.assertEqual(2, emitted[0]["corrects_sequence"])
        self.assertEqual([0, 0], emitted[0]["score"])
        self.assertEqual({"local_receipts": [], "already_recorded": 0}, DemoDelivery(self.path, consent=True).drain(NOW))

    def test_reclaims_after_sink_commit_before_ack_without_another_receipt(self):
        fixture = DemoDelivery(self.path, consent=True)
        fixture.replay(self.rows, now=NOW)
        leased = fixture._claim(NOW)
        recorded = fixture._record_locally(leased)  # No ack: simulate process loss here.
        self.assertEqual("goal", recorded["kind"])
        self.assertIsNone(DemoDelivery(self.path, consent=True)._claim(NOW + LEASE - 1))
        again = DemoDelivery(self.path, consent=True).drain(NOW + LEASE)
        self.assertEqual(1, again["already_recorded"])
        self.assertEqual(["goal_overturned", "fulltime"], [r["kind"] for r in again["local_receipts"]])
        with sqlite3.connect(self.path) as db:
            self.assertEqual(3, db.execute("SELECT COUNT(*) FROM event_fixture_receipt").fetchone()[0])
            self.assertEqual(0, db.execute("SELECT COUNT(*) FROM notice").fetchone()[0])

    def test_conflicting_batch_rolls_back_events_and_alerts_together(self):
        fixture = DemoDelivery(self.path, consent=True)
        with self.assertRaisesRegex(ReplayError, "Sequence gap"):
            fixture.replay([*self.rows[:2], self.rows[3]], now=NOW)
        with sqlite3.connect(self.path) as db:
            self.assertEqual(0, db.execute("SELECT COUNT(*) FROM match_event").fetchone()[0])
            self.assertEqual(0, db.execute("SELECT COUNT(*) FROM notice").fetchone()[0])
        self.assertEqual(6, len(fixture.replay(self.rows, now=NOW)["accepted"]))

    def test_no_unconsented_group_or_existing_alerts_database(self):
        with self.assertRaisesRegex(ReplayError, "consent"):
            DemoDelivery(self.path, consent=False)
        self.assertFalse(self.path.exists())
        Alerts(self.path)
        with self.assertRaisesRegex(ReplayError, "empty database"):
            DemoDelivery(self.path, consent=True)
        with sqlite3.connect(self.path) as db:
            self.assertFalse(db.execute("SELECT 1 FROM sqlite_master WHERE name='event_fixture_marker'").fetchone())

    def test_no_nonsynthetic_future_or_stale_dispatch(self):
        fixture = DemoDelivery(self.path, consent=True)
        with self.assertRaisesRegex(ReplayError, "synthetic"):
            fixture.replay([dict(self.rows[0], provider="real-provider")], now=NOW)
        with self.assertRaisesRegex(ReplayError, "precede"):
            fixture.replay(self.rows, now=NOW - 3600)
        fixture.replay(self.rows, now=NOW)
        self.assertEqual([], fixture.drain(NOW + MAX_AGE)["local_receipts"])
