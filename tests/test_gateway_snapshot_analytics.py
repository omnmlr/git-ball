from datetime import datetime, timezone
from pathlib import Path
import json
import os
import subprocess
import sys
import tempfile
import unittest

from gitball_gateway import ANALYTICS_RESPONSE_LIMIT, response


ROOT = Path(__file__).resolve().parents[1]
NOW = datetime(2025, 8, 19, 10, tzinfo=timezone.utc)


class GatewaySnapshotAnalyticsTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.directory = Path(tmp.name)
        self.channel = {"scope": "group", "addressed": True, "actor_id": "fixture-user",
                        "conversation_id": "fixture-group", "platform": "whatsapp"}
        self.snapshot = self.directory / "fixture.json"
        self.write([
            {"date": "2025-08-15", "team1": "Arsenal FC", "team2": "Liverpool FC", "score": [2, 0]},
            {"date": "2025-08-15", "team1": "Arsenal FC", "team2": "Liverpool FC", "score": [2, 0]},
            {"date": "2025-08-16", "team1": "Liverpool FC", "team2": "Chelsea FC", "score": [0, 0]},
            {"date": "2025-08-17", "team1": "Arsenal FC", "team2": "Chelsea FC", "score": [1, 2]},
            {"date": "2025-08-17", "team1": "Arsenal FC", "team2": "Chelsea FC", "score": [1, 0]},
            {"date": "2025-08-19", "time": "18:00", "team1": "Arsenal FC", "team2": "New Club",
             "score": [9, 0]},
            {"date": "2025-08-20", "team1": "Arsenal FC", "team2": "Future Club", "score": [10, 0]},
        ])
        self.cfg = {"quota_db": str(self.directory / "quota.sqlite3"), "synthetic_demo": True,
                    "source": "Synthetic example", "data": str(self.snapshot)}

    def write(self, matches):
        self.snapshot.write_text(json.dumps({"name": "Demo league 2025/26", "matches": matches}),
                                 encoding="utf-8")

    def send(self, text, **overrides):
        return response({**self.channel, "text": text, **overrides}, self.cfg, NOW)

    def test_addressed_table_is_not_live_and_uses_actual_snapshot(self):
        self.assertEqual(self.send("/table", addressed=False), "")
        result = self.send("Abeg, show table?")
        for expected in ("Table · Demo league 2025/26", "Not official or live",
                         "1. Arsenal FC · 3 pts · GD +2 · P1",
                         "Excluded 1 unscored, 1 conflicting fixtures in scope.",
                         "Source: Synthetic example"):
            self.assertIn(expected, result)
        self.assertNotIn("Future Club", result)
        self.assertNotIn(" · 6 pts", result)

    def test_cutoffs_and_form_never_use_future_or_conflicts(self):
        early = self.send("Show me the league table 2025-08-15")
        self.assertIn("Source-date cutoff: 2025-08-15", early)
        self.assertNotIn("Chelsea", early)
        self.assertIn("valid table cutoff", self.send("/table 2025-02-31"))
        self.assertIn("future dates", self.send("/table 2025-08-20"))
        form = self.send("Show form for Arsenal?", platform="telegram", scope="direct")
        self.assertIn("Arsenal FC 2–0 Liverpool FC", form)
        self.assertIn("Last 1 recorded · 1W 0D 0L", form)
        self.assertNotIn("9–0", form)
        self.assertNotIn("10–0", form)
        self.assertIn("No recorded results", self.send("/form New Club"))
        self.assertIn("identify one club", self.send("/form Napoli"))
        self.assertNotIn("Arsenal FC ·", self.send("What is the live table?"))

    def test_bounded_format_preserves_source_when_table_exceeds_eight(self):
        self.write([
            {"date": "2025-08-15", "team1": f"Home {i} " + "X" * 90,
             "team2": f"Away {i} " + "Y" * 90, "score": [2, 1]}
            for i in range(10)
        ])
        output = self.send("/table")
        self.assertLessEqual(len(output), ANALYTICS_RESPONSE_LIMIT)
        self.assertIn("12 more rows not shown.", output)
        self.assertTrue(output.endswith("Source: Synthetic example"))

    def test_real_gateway_entrypoint_uses_no_inference(self):
        config = self.directory / "config.json"
        config.write_text(json.dumps(self.cfg), encoding="utf-8")
        request = dict(self.channel, scope="direct", platform="telegram", text="/table 2025-08-17")
        # Authorized adapter subprocess smoke using synthetic chat identifiers.
        worked = subprocess.run([sys.executable, "gitball_gateway.py", "--config", str(config)],
                                cwd=ROOT, input=json.dumps(request), capture_output=True, text=True,
                                env={"PATH": os.environ.get("PATH", os.defpath)}, timeout=5, check=True)
        self.assertFalse(worked.stderr)
        self.assertIn("Arsenal FC · 3 pts", worked.stdout)
        self.assertIn("Not official or live", worked.stdout)
