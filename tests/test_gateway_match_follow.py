import json
from datetime import datetime, timedelta, timezone
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest

from alerts import Alerts, Destination

ROOT = Path(__file__).resolve().parents[1]


class MatchFollowGatewayTests(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        path = Path(temp.name)
        self.cache, self.config, self.db = (path / name for name in ("cache.json", "config.json", "alerts.db"))
        self.config.write_text(json.dumps({
            "synthetic_demo": True, "bundesliga_cache": str(self.cache), "alerts_db": str(self.db),
            "quota_db": str(path / "quota.db"), "alert_admins": {"wa:pilot@g.us": ["wa:admin"]},
            "limits": {"user": 100, "chat": 100},
        }), encoding="utf-8")
        self.write_snapshot()

    def write_snapshot(self, age=3, stale=False, duplicate=False, provider="openligadb"):
        now = datetime.now(timezone.utc)
        at = (now + timedelta(days=1)).isoformat()
        rows = [{"match_id": "42", "kickoff": at, "home": "Bayern München",
                 "away": "Dortmund", "status": "scheduled"},
                {"match_id": "73", "kickoff": (now + timedelta(days=2)).isoformat(),
                 "home": "Bayern München", "away": "Stuttgart", "status": "scheduled"},
                {"match_id": "95", "kickoff": (now - timedelta(days=1)).isoformat(),
                 "home": "Bayern München", "away": "Leipzig", "status": "finished"}]
        if duplicate:
            rows.append(rows[0] | {"away": "Leipzig"})
        stamp = (now - timedelta(seconds=age)).isoformat()
        self.cache.write_text(json.dumps({
            "provider": provider, "observed_at": stamp, "checked_at": stamp,
            "stale": stale, "matches": rows,
        }), encoding="utf-8")

    def chat(self, raw, scope="direct", chat="wa:1@lid", actor=None, addressed=True, platform="whatsapp"):
        event = {"text": raw, "scope": scope, "actor_id": actor or chat, "conversation_id": chat,
                 "addressed": addressed, "platform": platform}
        proc = subprocess.run([sys.executable, "gitball_gateway.py", "--config", str(self.config)],
                              cwd=ROOT, input=json.dumps(event), capture_output=True,
                              text=True, timeout=8)
        self.assertEqual(proc.returncode, 0, proc.stderr)
        return proc.stdout

    def test_name_candidates_require_exact_code_and_do_not_guess(self):
        candidates = self.chat("Follow Bayern München?")
        self.assertIn("#42", candidates)
        self.assertIn("#73", candidates)
        self.assertNotIn("#95", candidates)
        self.assertIn("No subscription changed", candidates)
        self.assertFalse(self.db.exists())
        self.assertIn("#42", self.chat("follow Bayern München vs Dortmund"))
        self.assertNotIn("#73", self.chat("follow Bayern München vs Dortmund"))
        self.assertIn("No exact", self.chat("follow Dortmund vs Bayern München"))
        self.assertIn("not an upcoming match", self.chat("follow #95"))
        self.assertIn("not an upcoming match", self.chat("/subscribe 99"))
        self.assertFalse(self.db.exists())
        self.assertIn("delivery is not enabled", self.chat("follow #42"))
        self.assertIn("No subscription change", self.chat("/subscribe 42"))
        self.assertIn("#42", self.chat("my followed matches"))
        self.assertNotIn("#42", self.chat("/follows", chat="wa:2@lid"))
        self.assertIn("not configured", self.chat("/follows", actor="wa:2@lid"))
        self.assertIn("not configured", self.chat("/follows", platform="telegram"))
        Alerts(self.db).set_subscription("openligadb", "44", Destination("telegram", "wa:1@lid"))
        self.assertNotIn("#44", self.chat("/follows"))
        self.assertIn("Subscription removed", self.chat("unfollow #42"))
        self.assertNotIn("#42", self.chat("/follows"))

    def test_group_admin_addressing_and_underlying_group_scope(self):
        group = {"scope": "group", "chat": "wa:pilot@g.us"}
        self.assertEqual("", self.chat("follow #42", **group, actor="wa:admin", addressed=False))
        self.assertIn("administrator", self.chat("follow #42", **group, actor="wa:regular"))
        self.assertIn("administrator", self.chat("/follows", **group, actor="wa:regular"))
        self.assertFalse(self.db.exists())
        self.assertIn("saved", self.chat("/follow 42", **group, actor="wa:admin"))
        self.assertIn("#42", self.chat("/follows", **group, actor="wa:admin"))
        self.assertNotIn("#42", self.chat("/follows"))
        self.assertIn("administrator", self.chat("unfollow #42", **group, actor="wa:regular"))
        self.assertIn("#42", self.chat("/follows", **group, actor="wa:admin"))

    def test_rejects_stale_future_wrong_provider_and_conflicting_snapshots(self):
        for fields in ({"age": 901}, {"age": -600}, {"stale": True},
                       {"duplicate": True}, {"provider": "another"}):
            with self.subTest(fields=fields):
                self.write_snapshot(**fields)
                self.assertIn("don’t have a fresh", self.chat("follow #42"))
        self.assertFalse(self.db.exists())
        self.write_snapshot()
        self.assertIn("saved", self.chat("follow #42"))
        self.cache.unlink()
        self.assertIn("#42", self.chat("/follows"))
        self.assertIn("Subscription removed", self.chat("unfollow 42"))
