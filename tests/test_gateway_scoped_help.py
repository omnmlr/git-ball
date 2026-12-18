import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest


ROOT = Path(__file__).resolve().parents[1]


class GatewayScopedHelpTests(unittest.TestCase):
    def test_same_command_respects_group_dm_and_feature_gates(self):
        with tempfile.TemporaryDirectory() as td:
            directory = Path(td)
            cfg = {
                "synthetic_demo": True,
                "quota_db": str(directory / "quota.db"),
                "alerts_db": str(directory / "outbox.db"),
                "bundesliga_cache": str(directory / "not-yet-generated.json"),
                "alert_admins": {"demo-group": ["demo-admin"]},
                "limits": {"user": 100, "chat": 100},
            }
            config = directory / "config.json"
            event = {"platform": "whatsapp", "scope": "group", "addressed": True,
                     "actor_id": "demo-admin", "conversation_id": "demo-group",
                     "text": "/help"}

            def ask(**changes):
                config.write_text(json.dumps(cfg), encoding="utf-8")
                result = subprocess.run(
                    [sys.executable, str(ROOT / "gitball_gateway.py"), "--config", str(config)],
                    input=json.dumps(dict(event, **changes)), capture_output=True,
                    text=True, encoding="utf-8", timeout=5, check=True,
                    cwd=ROOT,
                )
                self.assertEqual(result.stderr, "")
                return result.stdout

            self.assertEqual(ask(addressed=False), "")
            visitor = ask(actor_id="demo-visitor")
            self.assertIn("Mention GitBall", visitor)
            self.assertIn("configured group administrator", visitor)
            self.assertNotIn("/follows", visitor)
            self.assertNotIn("demo-admin", visitor)
            self.assertIn("Only a configured group administrator",
                          ask(actor_id="demo-visitor", text="/follows"))
            allowed = ask()
            self.assertIn("confirm its code", allowed)
            self.assertIn("fresh configured snapshot", allowed)
            self.assertIn("/follows", allowed)
            self.assertIn("does not enable WhatsApp alert delivery", allowed)

            owned_dm = {"scope": "direct", "actor_id": "demo-dm",
                        "conversation_id": "demo-dm"}
            self.assertIn("/follows", ask(**owned_dm))
            self.assertNotIn("configured group administrator", ask(**owned_dm))
            self.assertNotIn("/follows", ask(**dict(owned_dm, actor_id="different-dm")))
            self.assertNotIn("/follows", ask(**dict(owned_dm, platform="telegram")))
            del cfg["bundesliga_cache"]
            self.assertNotIn("confirm its code", ask(**owned_dm))
            self.assertIn("unfollow", ask(**owned_dm))
            del cfg["alerts_db"]
            self.assertNotIn("/follows", ask(**owned_dm))
            self.assertNotIn("follow Bayern", ask())
            self.assertFalse((directory / "outbox.db").exists())
            self.assertFalse((directory / "not-yet-generated.json").exists())


if __name__ == "__main__":
    unittest.main()
