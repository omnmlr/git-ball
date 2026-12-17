import sqlite3
import tempfile
import unittest
from datetime import datetime, timezone
from pathlib import Path
from gitball_gateway import response


class GatewayTests(unittest.TestCase):
    def test_scoped_limits_and_support(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "quota.sqlite3"
            cfg = {"synthetic_demo": True, "quota_db": path, "repo_url": "https://github.com/omnmlr/git-ball",
                   "limits": {"global": 2, "user": 1, "chat": 2}}
            now = datetime(2026, 12, 17, tzinfo=timezone.utc)
            event = {"scope": "group", "addressed": True, "text": "/support", "actor_id": "alice", "conversation_id": "chat"}
            self.assertEqual("", response(dict(event, addressed=False), cfg, now))
            self.assertIn(cfg["repo_url"], response(event, cfg, now))
            self.assertEqual("", response(event, cfg, now))
            self.assertIn("GitHub star", response(dict(event, actor_id="bob"), cfg, now))
            self.assertEqual("", response(dict(event, actor_id="eve"), cfg, now))
            with sqlite3.connect(path) as db:
                self.assertNotIn("alice", "\n".join(db.iterdump()))

    def test_welcome_and_fixture_reply_keep_promotion_optional(self):
        with tempfile.TemporaryDirectory() as directory:
            cfg = {"synthetic_demo": True, "quota_db": Path(directory) / "quota.sqlite3",
                   "data": Path(__file__).resolve().parents[1] / "examples/synthetic.json",
                   "source": "synthetic test", "repo_url": "https://github.com/omnmlr/git-ball"}
            event = {"scope": "group", "addressed": True, "actor_id": "alice",
                     "conversation_id": "chat", "text": "How far?"}
            now = datetime(2025, 8, 16, tzinfo=timezone.utc)
            self.assertEqual("", response(dict(event, addressed=False), cfg, now))
            self.assertIn("Who dey play today?", response(event, cfg, now))
            sports = response(dict(event, text="Who dey play on 2025-08-16?"), cfg, now)
            self.assertIn("Source: synthetic test", sports)
            self.assertIn("Powered by GitBall", sports)
            self.assertNotIn("star", sports.lower())
            self.assertNotIn(cfg["repo_url"], sports)
            self.assertIn(cfg["repo_url"], response(dict(event, text="/support"), cfg, now))

    def test_quoted_score_check(self):
        with tempfile.TemporaryDirectory() as directory:
            cfg = {"synthetic_demo": True, "quota_db": Path(directory) / "quota.sqlite3",
                   "data": Path(__file__).resolve().parents[1] / "examples/synthetic.json",
                   "source": "synthetic test"}
            event = {"scope": "direct", "text": "/factcheck", "actor_id": "alice", "conversation_id": "chat",
                     "quoted": "2025-08-16 Aston Villa 1–0 Newcastle United"}
            self.assertIn("different score", response(event, cfg))
            self.assertIn("Matches the source", response(dict(event, quoted=event["quoted"].replace("1–0", "0–0")), cfg))


if __name__ == "__main__":
    unittest.main()
