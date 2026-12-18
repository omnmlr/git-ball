import json
import os
import subprocess
import sys
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path
from zoneinfo import ZoneInfo


ROOT = Path(__file__).resolve().parents[1]


class PidginFixtureTests(unittest.TestCase):
    def setUp(self):
        work = tempfile.TemporaryDirectory()
        self.addCleanup(work.cleanup)
        work = Path(work.name)
        viewer = ZoneInfo("Africa/Lagos")
        now = datetime.now(timezone.utc)
        self.tomorrow = (now.astimezone(viewer) + timedelta(days=1)).date().isoformat()
        self.now = now.isoformat()
        self.today = now.astimezone(viewer).date().isoformat()
        self.data = work / "fixture.json"
        self.data.write_text(json.dumps({"matches": [
            {"date": (now.astimezone(viewer) - timedelta(days=1)).date().isoformat(),
             "time": "10:00", "team1": "Chelsea FC", "team2": "Arsenal FC", "score": [1, 0]},
            {"date": self.today, "team1": "Chelsea FC", "team2": "Leeds United FC", "score": [2, 1]},
            {"date": self.tomorrow, "team1": "Chelsea FC", "team2": "Aston Villa FC"},
            {"date": self.tomorrow, "time": "14:45", "team1": "Everton FC", "team2": "Chelsea FC"},
            {"date": self.tomorrow, "time": "18:00", "team1": "Chelsea FC", "team2": "Wolves FC"},
            {"date": self.tomorrow, "time": "08:00", "team1": "Tottenham Hotspur FC", "team2": "Arsenal FC"},
        ]}), encoding="utf-8")
        self.config = work / "config.json"
        self.config.write_text(json.dumps({
            "data": str(self.data), "source": "synthetic fixture",
            "source_zone": viewer.key, "timezone": viewer.key,
            "synthetic_demo": True, "repo_url": "https://example.invalid/gitball",
            "quota_db": str(work / "quota.sqlite"),
        }), encoding="utf-8")
        self.env = os.environ.copy()
        self.env.pop("GITBALL_QUOTA_KEY", None)

    def gateway(self, conversation, *, addressed=True):
        payload = {"text": conversation, "platform": "whatsapp", "scope": "group",
                   "addressed": addressed, "actor_id": "wa:fixture-user", "conversation_id": "wa:fixture-group"}
        return subprocess.run([sys.executable, "gitball_gateway.py", "--config", str(self.config)],
                              text=True, input=json.dumps(payload), capture_output=True,
                              cwd=ROOT, env=self.env, check=True, timeout=10).stdout

    def test_english_pidgin_next_fixture_and_silence(self):
        self.assertEqual(self.gateway("Abeg, when Chelsea dey play?", addressed=False), "")
        english = self.gateway("When is Chelsea playing?")
        self.assertEqual(english, self.gateway("Abeg, when Chelsea dey play?"))
        self.assertIn(f"{self.tomorrow} 14:45 WAT", english)
        self.assertIn("Everton FC vs Chelsea FC", english)
        self.assertIn("First known kickoff; another fixture may come first:", english)
        self.assertIn(f"{self.tomorrow} · Chelsea FC vs Aston Villa FC (time unknown; source date)", english)
        self.assertNotIn("Wolves", english)       # later kickoff
        self.assertNotIn("Tottenham", english)   # earlier, different team
        self.assertNotIn("1–0", english)
        self.assertIn("synthetic fixture (snapshot, not live)", english)
        self.assertIn("not recognized", self.gateway("When Imaginary FC dey play?"))

    def test_live_intent_does_not_pull_archived_scores(self):
        self.assertEqual(self.gateway("Abeg, who dey win?").strip(),
                         "Live scores are unavailable: no live feed is configured.")
        self.assertEqual(self.gateway("Who is winning?"), self.gateway("Abeg, who dey win?"))
        self.assertIn("Chelsea FC 2–1 Leeds United FC (FT)", self.gateway("Show Chelsea results today"))
        for live_prompt in ("Abeg, who dey win Chelsea match?",
                            "Who is winning the Chelsea match?",
                            "Who is ahead in Chelsea vs Leeds?",
                            f"Who is winning the Chelsea match on {self.today}?",
                            "Abeg, who dey win Chelsea match in the final five minutes?"):
            with self.subTest(live_prompt=live_prompt):
                self.assertEqual(self.gateway(live_prompt).strip(),
                                 "Live scores are unavailable: no live feed is configured.")
        result = self.gateway("Show completed Chelsea results on " + self.today)
        self.assertIn("Chelsea FC 2–1 Leeds United FC (FT)", result)
        self.assertIn("Chelsea FC 2–1 Leeds United FC (FT)",
                      self.gateway("Who won the Chelsea match on " + self.today + "?"))
        scheduled = self.gateway("Who dey play tomorrow?")
        self.assertIn("Aston Villa", scheduled)  # day schedule may show unknown kickoff
        self.assertIn("Tottenham", scheduled)
        self.assertIn("snapshot, not live", scheduled)

    def test_shared_cli_distinguishes_completed_result(self):
        result = subprocess.run([
            sys.executable, "gitball.py", "--data", str(self.data), "--now", self.now,
            "--source-zone", "Africa/Lagos", "--source", "synthetic fixture",
            "--ask", "What was the Chelsea result yesterday?",
        ], text=True, capture_output=True, cwd=ROOT, check=True, timeout=10).stdout
        self.assertIn("Chelsea FC 1–0 Arsenal FC (FT)", result)
        self.assertNotIn("Everton", result)
        self.assertIn("snapshot, not live", result)
