import copy
import json
import sqlite3
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from match_events import EventLedger, MAX_INPUT, ReplayError, event

ROOT = Path(__file__).resolve().parents[1]
FIXTURE = ROOT / "examples/match-events-demo.json"


class MatchReplayTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.path = Path(self.temp.name) / "state.sqlite3"
        self.fixture = json.loads(FIXTURE.read_text())

    def test_goal_and_var_replay_is_ordered_and_restart_safe(self):
        first = EventLedger(self.path).apply(self.fixture[:2])
        self.assertEqual(["kickoff", "goal"], [row["kind"] for row in first["accepted"]])
        self.assertEqual([1, 0], first["accepted"][1]["score"])
        second = EventLedger(self.path).apply(self.fixture)
        self.assertEqual(2, second["duplicates"])
        self.assertEqual(["goal_overturned", "halftime", "second_half_kickoff", "fulltime"],
                         [row["kind"] for row in second["accepted"]])
        self.assertEqual([0, 0], second["accepted"][0]["score"])
        self.assertEqual("fulltime", second["accepted"][-1]["phase"])
        self.assertEqual({"duplicates": 6, "accepted": []}, EventLedger(self.path).apply(self.fixture))

    def test_recorded_observation_is_not_overwritten_by_a_repeated_poll(self):
        receipt = EventLedger(self.path).apply(self.fixture[:1])
        rec = receipt["accepted"][0]["observed_at"]
        duplicate = dict(self.fixture[0], observed_at="2026-01-08T20:00:00Z")
        self.assertEqual({"accepted": [], "duplicates": 1}, EventLedger(self.path).apply([duplicate]))
        with sqlite3.connect(self.path) as db:
            raw = db.execute("SELECT evidence FROM match_event WHERE seq=1").fetchone()[0]
        self.assertEqual(rec, json.loads(raw)["observed_at"])

    def test_conflict_or_gap_rolls_back_the_batch(self):
        ledger = EventLedger(self.path)
        with self.assertRaisesRegex(ReplayError, "Sequence gap"):
            ledger.apply([self.fixture[0], self.fixture[2]])
        self.assertEqual(1, len(EventLedger(self.path).apply(self.fixture[:1])["accepted"]))
        goal = self.fixture[1]
        with self.assertRaisesRegex(ReplayError, "Conflicting evidence"):
            ledger.apply([goal, dict(goal, source_ref="other")])
        self.assertEqual(1, len(ledger.apply([goal])["accepted"]))

    def test_correction_requires_a_known_active_goal_and_exact_score(self):
        ledger = EventLedger(self.path)
        ledger.apply(self.fixture[:2])
        correction = self.fixture[2]
        for bad in [dict(correction, corrects_sequence=1), dict(correction, score=[1, 0]),
                    dict(correction, event_time="2026-01-08T18:00:00Z")]:
            with self.assertRaises(ReplayError):
                ledger.apply([bad])
        ledger.apply([correction])
        with self.assertRaisesRegex(ReplayError, "not an active goal"):
            ledger.apply([dict(correction, sequence=4)])

    def test_status_events_cannot_create_goals(self):
        ledger = EventLedger(self.path)
        ledger.apply(self.fixture[:3])
        with self.assertRaisesRegex(ReplayError, "missing evidence"):
            ledger.apply([dict(self.fixture[3], score=[2, 0])])
        with self.assertRaisesRegex(ReplayError, "previous match phase"):
            ledger.apply([dict(self.fixture[5], sequence=4)])

    def test_normalizes_offsets_and_rejects_ambiguous_times_or_ints(self):
        kickoff = self.fixture[0]
        self.assertTrue(event(dict(kickoff, event_time="2026-01-08T20:00:00+01:00"))["event_time"]
                        .startswith("2026-01-08T19:00:00"))
        for bad in [
            dict(kickoff, event_time="2026-01-08T19:00:00"),
            dict(kickoff, event_time="2026-01-08T19:00:00-00:00"),
            dict(kickoff, event_time="2026-01-08T19:00:00+14:01"),
            dict(kickoff, observed_at="2026-01-08T00:00:00Z"),
            dict(kickoff, sequence=True), dict(kickoff, score=[True, 0]),
            dict(kickoff, assistant="not supplied"),
        ]:
            with self.assertRaises(ReplayError):
                event(bad)

    def test_providers_have_independent_sequences(self):
        ledger = EventLedger(self.path)
        output = ledger.apply([self.fixture[0], dict(self.fixture[0], provider="demoB")])
        self.assertEqual(2, len(output["accepted"]))

    def test_cli_accepts_fixture_and_rejects_oversize_or_duplicate_keys(self):
        args = [sys.executable, str(ROOT / "match_events.py"), "--db", str(self.path), "--replay"]
        run = subprocess.run(args + [str(FIXTURE)], capture_output=True, timeout=5, check=True)
        self.assertEqual(6, len(json.loads(run.stdout)["accepted"]))
        path = self.path.with_name("invalid.json")
        for data in (b" " * (MAX_INPUT + 1), b'[{"sequence":1,"sequence":2}]'):
            path.write_bytes(data)
            run = subprocess.run(args + [str(path)], capture_output=True, timeout=5)
            self.assertEqual(2, run.returncode)
            self.assertFalse(run.stdout)
