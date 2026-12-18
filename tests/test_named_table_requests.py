import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest


ROOT = Path(__file__).resolve().parents[1]


class NamedTableRequestTest(unittest.TestCase):
    def test_natural_table_queries_require_one_supported_competition(self):
        with tempfile.TemporaryDirectory() as work:
            root = Path(work)
            archive, config = root / "archive.json", root / "config.json"
            def configure(name=None, override=None):
                doc = {"matches": [
                    {"date": "2024-08-16", "team1": "Example FC", "team2": "Visiting FC", "score": [3, 0]},
                    {"date": "2024-08-17", "team1": "Example FC", "team2": "Visiting FC", "score": [2, 0]},
                ]}
                if name is not None:
                    doc["name"] = name
                archive.write_text(json.dumps(doc), encoding="utf-8")
                cfg = {"synthetic_demo": True, "quota_db": str(root / "quota.db"),
                       "data": str(archive), "source": "Fictional table test", "source_zone": "UTC",
                       "repo_url": "https://example.invalid/gitball"}
                if override is not None:
                    cfg["competition"] = override
                config.write_text(json.dumps(cfg), encoding="utf-8")

            def ask(text, *, addressed=True):
                event = {"scope": "group", "addressed": addressed, "text": text,
                         "actor_id": "fixture-actor", "conversation_id": "fixture-group"}
                response = subprocess.run([sys.executable, "gitball_gateway.py", "--config", str(config)],
                                          cwd=ROOT, input=json.dumps(event), text=True, capture_output=True,
                                          check=True, timeout=10)
                return response.stdout

            configure("English Premier League 2024/25", "Premier League")
            english = ask("Give us the Premier League table")
            self.assertIn("Table · Premier League", english)
            self.assertIn("Example FC · 6 pts", english)
            self.assertIn("Not official or live.", english)
            self.assertIn("Source: Fictional table test", english)
            date = ask("Abeg, make I see EPL 2024-25 standings as of 2024-08-16?")
            self.assertIn("Example FC · 3 pts", date)
            self.assertIn("Source-date cutoff: 2024-08-16", date)
            self.assertIn("Use a valid table cutoff date", ask("/table 2024-02-30"))
            self.assertEqual(ask("Give us the Premier League table", addressed=False), "")
            for unsupported in ("Give us the Bundesliga table", "EPL 2025/26 table",
                                "Nigerian Premier League table"):
                value = ask(unsupported)
                self.assertIn("can’t verify that competition", value)
                self.assertNotIn("Example FC", value)
            configure("Bundesliga 2024/25", "Premier League")
            self.assertIn("can’t verify that competition", ask("Premier League table"))
            configure()
            self.assertIn("can’t verify that competition", ask("Premier League table"))
            self.assertIn("Configured football snapshot", ask("show league table"))
