import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest


ROOT = Path(__file__).resolve().parents[1]


class QuotedFixtureNamesTest(unittest.TestCase):
    def setUp(self):
        work = tempfile.TemporaryDirectory()
        self.addCleanup(work.cleanup)
        base = Path(work.name)
        data = base / "snapshot.json"
        data.write_text(json.dumps({"matches": [
            {"date": "2025-05-01", "team1": "FC Schalke 04", "team2": "1. FSV Mainz 05", "score": [2, 1]},
            {"date": "2025-05-01", "team1": "1. FSV Mainz 05", "team2": "FC Schalke 04", "score": [0, 3]},
            {"date": "2099-05-01", "team1": "FC Schalke 04", "team2": "1. FSV Mainz 05", "score": [2, 1]},
        ]}), encoding="utf-8")
        self.cfg = base / "config.json"
        self.cfg.write_text(json.dumps({
            "synthetic_demo": True, "data": str(data), "quota_db": str(base / "quota.db"),
            "source": "Fictional fixture snapshot", "source_zone": "Europe/Berlin",
            "repo_url": "https://example.invalid/gitball",
        }), encoding="utf-8")
        self.env = os.environ.copy()
        self.env.pop("GITBALL_QUOTA_KEY", None)

    def check(self, quote, *, addressed=True):
        payload = {"scope": "group", "addressed": addressed, "text": "/factcheck",
                   "quoted": quote, "actor_id": "fixture-person", "conversation_id": "fixture-group"}
        return subprocess.run([sys.executable, "gitball_gateway.py", "--config", str(self.cfg)],
                              cwd=ROOT, input=json.dumps(payload), env=self.env,
                              text=True, capture_output=True, check=True, timeout=10).stdout

    def test_numbered_clubs_and_order(self):
        quote = "2025-05-01 FC Schalke 04 2–1 1. FSV Mainz 05"
        self.assertEqual(self.check(quote, addressed=False), "")
        answer = self.check(quote)
        self.assertIn("Matches the source.", answer)
        self.assertIn("FC Schalke 04 2–1 1. FSV Mainz 05 (FT)", answer)
        self.assertIn("Fictional fixture snapshot (configured snapshot, not live).", answer)
        reversed_claim = self.check("2025-05-01 1. FSV Mainz 05 1–2 FC Schalke 04")
        self.assertIn("different score", reversed_claim)
        self.assertIn("1. FSV Mainz 05 0–3 FC Schalke 04", reversed_claim)
        self.assertNotIn("2–1", reversed_claim)

    def test_ambiguous_multiple_scores_and_future_record(self):
        answer = self.check("2025-05-01 FC Schalke 04 2–1 1-0 1. FSV Mainz 05")
        self.assertIn("Only dated full-time scores are supported.", answer)
        self.assertNotIn("Matches the source.", answer)
        future = self.check("2099-05-01 FC Schalke 04 2–1 1. FSV Mainz 05")
        self.assertIn("future date", future)
        self.assertNotIn("2–1", future)
        self.assertIn("configured snapshot, not live", future)
