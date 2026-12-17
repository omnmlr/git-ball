"""Exercise addressed score checks through the actual local messaging entry point."""
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest


ROOT = Path(__file__).resolve().parents[1]
FIXTURE = {"date": "2024-08-16", "team1": "Manchester United FC", "team2": "Fulham FC"}


class GatewayFactCheck(unittest.TestCase):
    def receive(self, rows, *, addressed=True, claim="2024-08-16 Manchester United FC 1–0 Fulham FC"):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            (root / "matches.json").write_text(json.dumps({"matches": rows}))
            (root / "config.json").write_text(json.dumps({
                "data": str(root / "matches.json"), "quota_db": str(root / "quota.db"),
                "source": "synthetic conflict fixture", "synthetic_demo": True,
            }))
            request = {"platform": "whatsapp", "scope": "group", "addressed": addressed,
                       "actor_id": "synthetic-user", "conversation_id": "synthetic-chat",
                       "text": "/factcheck", "quoted": claim}
            return subprocess.run([sys.executable, str(ROOT / "gitball_gateway.py"), "--config",
                                   str(root / "config.json")], input=json.dumps(request), text=True,
                                  capture_output=True, check=True, timeout=5).stdout

    def test_conflicting_scores_abstain_regardless_of_input_order(self):
        rows = [dict(FIXTURE, score={"ft": [1, 0]}), dict(FIXTURE, score=[0, 0])]
        reply = self.receive(rows)
        self.assertEqual(reply, self.receive(rows[::-1]))
        self.assertIn("conflicting full-time scores", reply)
        self.assertIn("synthetic conflict fixture (configured snapshot, not live)", reply)
        self.assertNotIn("Matches the source", reply)
        self.assertNotIn("different score", reply)

    def test_agreeing_duplicates_ignore_unscored_other_dates_and_reverse_fixture(self):
        rows = [dict(FIXTURE, score=[1, 0]), dict(FIXTURE, score={"ft": [1, 0]}),
                FIXTURE, dict(FIXTURE, date="2024-08-17", score=[3, 0]),
                dict(FIXTURE, team1="Fulham FC", team2="Manchester United FC", score=[4, 0])]
        reply = self.receive(rows)
        self.assertIn("Matches the source", reply)
        self.assertIn("Manchester United FC 1–0 Fulham FC (FT)", reply)
        self.assertIn("different score", self.receive(rows, claim="2024-08-16 Manchester United FC 2-0 Fulham FC"))

    def test_unaddressed_group_is_silent_and_missing_evidence_is_not_a_refutation(self):
        self.assertEqual(self.receive([dict(FIXTURE, score=[2, 0])], addressed=False), "")
        self.assertIn("couldn’t verify", self.receive([FIXTURE]))
        self.assertIn("Only dated full-time scores", self.receive([FIXTURE], claim="United signed a player."))
