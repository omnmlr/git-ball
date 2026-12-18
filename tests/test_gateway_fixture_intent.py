"""Fixture questions through the real shared addressed-message gateway."""
import json
import tempfile
import unittest
from datetime import datetime, timezone
from pathlib import Path

from gitball_gateway import response


def match(day, other, *, at=None, score=None):
    return {"date": day, "time": at, "team1": "Chelsea FC", "team2": other, "score": score}


class NextFixtureUncertaintyTest(unittest.TestCase):
    def setUp(self):
        self.folder = tempfile.TemporaryDirectory()
        self.addCleanup(self.folder.cleanup)
        root = Path(self.folder.name)
        self.data = root / "snapshot.json"
        self.cfg = {
            "synthetic_demo": True, "quota_db": str(root / "quota.sqlite3"),
            "data": str(self.data), "source": "Synthetic dates",
            "source_zone": "Europe/London", "timezone": "Africa/Lagos",
            "repo_url": "https://github.com/omnmlr/git-ball",
        }
        self.now = datetime(2026, 12, 19, 9, tzinfo=timezone.utc)
        self.event = {"platform": "whatsapp", "scope": "group", "addressed": True,
                      "conversation_id": "fixture-chat", "actor_id": "fixture-member"}

    def ask(self, question, rows, *, addressed=True):
        self.data.write_text(json.dumps({"matches": rows}), encoding="utf-8")
        return response({**self.event, "addressed": addressed, "text": question}, self.cfg, now=self.now)

    def test_earlier_unknown_and_first_known_in_wat(self):
        eligible = match("2026-12-20", "Everton FC")
        rows = [
            match("2026-12-22", "Arsenal FC", at="19:30"),
            eligible, eligible,
            match("2026-12-28", "Leeds United FC"),
            match("2026-12-15", "Tottenham FC"),
        ]
        for question in ("When is Chelsea playing?", "Abeg, when Chelsea dey play?"):
            with self.subTest(question=question):
                result = self.ask(question, rows)
                self.assertIn("First known kickoff; another fixture may come first:", result)
                self.assertIn("2026-12-22 20:30 WAT · Chelsea FC vs Arsenal FC", result)
                self.assertEqual(result.count("2026-12-20 · Chelsea FC vs Everton FC (time unknown; source date)"), 1)
                self.assertNotIn("Leeds United", result)
                self.assertNotIn("Tottenham", result)
                self.assertIn("Source: Synthetic dates (snapshot, not live).", result)
        self.assertEqual(self.ask("When Chelsea dey play?", rows, addressed=False), "")

    def test_only_date_and_no_fabricated_wat(self):
        result = self.ask("When does Chelsea play next?", [
            match("2026-12-20", "Everton FC"),
            match("2026-12-19", "Arsenal FC", score=[2, 1]),
            match("2026-12-19", "Arsenal FC"),
        ])
        self.assertIn("No confirmed kickoff time. Fixture dates in this snapshot:", result)
        self.assertIn("2026-12-20 · Chelsea FC vs Everton FC (time unknown; source date)", result)
        self.assertNotIn("Arsenal", result)
        self.assertNotIn("WAT", result)

    def test_timed_version_replaces_undated_duplicate(self):
        result = self.ask("When is Chelsea playing?", [
            match("2026-12-20", "Everton FC"),
            match("2026-12-20", "Everton FC", at="23:30"),
        ])
        self.assertIn("2026-12-21 00:30 WAT · Chelsea FC vs Everton FC", result)
        self.assertNotIn("time unknown", result)
        self.assertNotIn("may come first", result)

    def test_elapsed_source_dates_and_western_offset(self):
        self.now = datetime(2026, 12, 19, 3, tzinfo=timezone.utc)
        rows = [
            match("2026-12-18", "Everton FC"),
            match("2026-12-19", "Arsenal FC", at="18:00"),
        ]
        local = self.ask("When is Chelsea playing?", rows)
        self.assertNotIn("Everton", local)
        self.assertIn("19:00 WAT", local)
        self.cfg["source_zone"] = "America/Los_Angeles"
        western = self.ask("When is Chelsea playing?", rows)
        self.assertIn("2026-12-18 · Chelsea FC vs Everton FC (time unknown; source date)", western)
        self.assertIn("2026-12-20 03:00 WAT", western)
        self.assertIn("First known kickoff", western)

    def test_fixture_status_distinguishes_elapsed_and_future_kickoffs(self):
        rows = [
            match("2026-12-19", "Everton FC", at="08:59"),
            match("2026-12-19", "Arsenal FC", at="09:00"),
            match("2026-12-19", "Leeds United FC", at="09:01"),
            match("2026-12-19", "Tottenham FC", at="08:00", score=[2, 1]),
            match("2026-12-18", "Liverpool FC", at="20:00"),
        ]
        query = "Who dey play today?"
        result = self.ask(query, rows)
        self.assertIn("09:59 WAT · Chelsea FC vs Everton FC (kickoff passed; result unconfirmed)", result)
        self.assertIn("10:00 WAT · Chelsea FC vs Arsenal FC (kickoff passed; result unconfirmed)", result)
        self.assertIn("10:01 WAT · Chelsea FC vs Leeds United FC (scheduled snapshot)", result)
        self.assertIn("Chelsea FC 2–1 Tottenham FC (FT)", result)
        self.assertIn("Source: Synthetic dates (snapshot, not live).", result)
        self.assertEqual(self.ask(query, rows, addressed=False), "")
        yesterday = self.ask("Show fixtures yesterday", rows)
        self.assertIn("Liverpool FC (kickoff passed; result unconfirmed)", yesterday)
        self.event.update(scope="direct", conversation_id="fixture-dm", actor_id="fixture-dm")
        self.assertIn("Everton FC (kickoff passed; result unconfirmed)", self.ask(query, rows, addressed=False))
