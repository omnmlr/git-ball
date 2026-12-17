import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from match_events import EventLedger, ReplayError

ROOT = Path(__file__).resolve().parents[1]
FIXTURE = ROOT / "examples/match-events-status-demo.json"


class MatchStatusReplayTests(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.sqlite = Path(directory.name) / "events.sqlite3"
        self.fixture = json.loads(FIXTURE.read_text())

    def test_cli_reports_explicit_changes_across_restart(self):
        args = [sys.executable, str(ROOT / "match_events.py"), "--db", str(self.sqlite), "--replay", str(FIXTURE)]
        report = json.loads(subprocess.check_output(args, timeout=5))
        states = report["accepted"]
        self.assertEqual(["postponed", "scheduled", "first_half", "first_half", "first_half", "abandoned"],
                         [row["phase"] for row in states])
        self.assertEqual("2026-01-09T19:00:00.000000Z", states[1]["scheduled_kickoff"])
        self.assertNotEqual(states[1]["event_time"], states[1]["scheduled_kickoff"])
        self.assertEqual("away", states[4]["side"])
        self.assertEqual([1, 0], states[-1]["score"])
        self.assertEqual({"accepted": [], "duplicates": 6}, json.loads(subprocess.check_output(args, timeout=5)))

    def test_rescheduled_time_requires_source_and_does_not_become_kickoff(self):
        ledger = EventLedger(self.sqlite)
        ledger.apply(self.fixture[:1])
        next_date = self.fixture[1]
        for timing in ("2026-01-09T20:00:00", "2026-01-08T12:00:00Z"):
            with self.assertRaises(ReplayError):
                ledger.apply([dict(next_date, scheduled_kickoff=timing)])
        report = ledger.apply([next_date])
        self.assertEqual("scheduled", report["accepted"][0]["phase"])
        # A kickoff is still required even if a later event has a timestamp after the scheduled time.
        with self.assertRaisesRegex(ReplayError, "previous match phase"):
            ledger.apply([dict(self.fixture[3], sequence=3)])
        with self.assertRaisesRegex(ReplayError, "Conflicting evidence"):
            ledger.apply([dict(next_date, scheduled_kickoff="2026-01-09T21:00:00+01:00")])
        self.assertEqual(1, ledger.apply([dict(next_date, scheduled_kickoff="2026-01-09T19:00:00Z")])["duplicates"])

    def test_cards_and_abandonment_neither_change_score_nor_guess_players(self):
        ledger = EventLedger(self.sqlite)
        ledger.apply(self.fixture[:4])
        card, abandoned = self.fixture[4:]
        for invalid_card in [dict(card, score=[1, 1]), dict(card, side="unknown"), dict(card, player="Unknown")]:
            with self.assertRaises(ReplayError):
                ledger.apply([invalid_card])
        with self.assertRaisesRegex(ReplayError, "missing evidence"):
            ledger.apply([card, dict(abandoned, score=[0, 0])])
        # Both rows roll back when the second one conflicts.
        self.assertEqual(2, len(ledger.apply([card, abandoned])["accepted"]))
        after_end = {**abandoned, "sequence": 7, "source_ref": "synthetic-status/7",
                     "event_time": "2026-01-09T19:50:00Z", "observed_at": "2026-01-09T19:50:01Z", "kind": "fulltime"}
        with self.assertRaisesRegex(ReplayError, "previous match phase"):
            ledger.apply([after_end])
        with self.assertRaisesRegex(ReplayError, "previous match phase"):
            ledger.apply([dict(after_end, kind="goal", side="away", score=[1, 1])])
        # If a later explicit correction overturns the goal, it does not complete an abandoned match.
        corrected = ledger.apply([dict(after_end, kind="goal_overturned", corrects_sequence=4, score=[0, 0])])
        self.assertEqual("abandoned", corrected["accepted"][0]["phase"])
        self.assertEqual([0, 0], corrected["accepted"][0]["score"])
