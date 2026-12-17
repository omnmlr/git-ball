import json
import subprocess
import sys
import tempfile
import unittest
from copy import deepcopy
from datetime import datetime
from pathlib import Path

from adapters.discord.fixture import bounded_content, event_from_interaction, fixture_callback

ROOT = Path(__file__).resolve().parents[1]
SAMPLE = ROOT / "adapters/discord/fixture.guild.json"
NOW = "2025-08-16T18:30:00+01:00"


class DiscordFixtureTests(unittest.TestCase):
    def setUp(self):
        self.payload = json.loads(SAMPLE.read_text(encoding="utf-8"))

    def test_guild_is_opt_in_and_has_distinct_actor_and_channel_scope(self):
        self.assertIsNone(event_from_interaction(self.payload))
        self.assertIsNone(event_from_interaction(self.payload, channels=["1006"]))
        approved = event_from_interaction(self.payload, channels=["1001"])
        self.assertEqual("group", approved["scope"])
        self.assertTrue(approved["addressed"])
        self.assertEqual("discord:channel:1001", approved["conversation_id"])
        self.assertEqual("discord:user:1002", approved["actor_id"])

    def test_dm_is_opt_in_and_uses_top_level_user(self):
        payload = dict(self.payload, user={"id": "1003"})
        del payload["guild_id"]
        self.assertIsNone(event_from_interaction(payload))
        self.assertEqual("discord:user:1003", event_from_interaction(payload, direct=True)["actor_id"])
        self.assertIsNone(event_from_interaction(dict(payload, user=None), direct=True))
        self.assertIsNone(event_from_interaction(dict(payload, guild_id=None), direct=True))

    def test_ignores_unaddressed_commands_and_bad_identity(self):
        variants = [
            {"type": 1}, dict(self.payload, type=3), dict(self.payload, channel_id=1001),
            dict(self.payload, channel_id=str(2**64)),
            dict(self.payload, member={"user": {"id": "1002", "bot": True}}),
            dict(self.payload, member={}, user={"id": "1002"}),
        ]
        other = deepcopy(self.payload)
        other["data"]["name"] = "another"
        variants.append(other)
        huge = deepcopy(self.payload)
        huge["data"]["options"][0]["value"] = "a" * 1001
        variants.append(huge)
        malformed = deepcopy(self.payload)
        malformed["data"]["options"][0]["value"] = "not valid\ud800"
        variants.append(malformed)
        for variant in variants:
            self.assertIsNone(event_from_interaction(variant, channels=["1001"], direct=True))

    def test_callback_uses_shared_quota_and_disables_mentions(self):
        with tempfile.TemporaryDirectory() as directory:
            cfg = {
                "synthetic_demo": True, "data": ROOT / "examples/synthetic.json",
                "source": "synthetic example", "repo_url": "https://github.com/omnmlr/git-ball",
                "quota_db": Path(directory) / "quota.sqlite3",
                "limits": {"user": 1, "chat": 8, "global": 10},
            }
            now = datetime.fromisoformat(NOW)
            callback = fixture_callback(self.payload, cfg, now=now, channels=["1001"])
            self.assertEqual(4, callback["type"])
            self.assertEqual(64, callback["data"]["flags"])
            self.assertEqual({"parse": [], "replied_user": False}, callback["data"]["allowed_mentions"])
            self.assertIn("Arsenal", callback["data"]["content"])
            self.assertIsNone(fixture_callback(self.payload, cfg, now=now, channels=["1001"]))
            with self.assertRaises(ValueError):
                fixture_callback(self.payload, dict(cfg, synthetic_demo=False), now=now)

    def test_content_bound_counts_astral_characters(self):
        result = bounded_content("⚽🚀" * 1200)
        self.assertTrue(result.endswith("…"))
        self.assertLessEqual(len(result.encode("utf-16-le")) // 2, 1900)

    def test_cli_fixture_and_refusal(self):
        args = [sys.executable, "-m", "adapters.discord.fixture", "--config",
                "examples/gateway.json", "--now", NOW]
        for subset, expected in [([], False), (["--allow-channel", "1001"], True)]:
            run = subprocess.run(args + subset, input=SAMPLE.read_bytes(), capture_output=True,
                                 cwd=ROOT, timeout=5, check=True)
            result = json.loads(run.stdout)
            if expected:
                self.assertIn("Arsenal", result["data"]["content"])
                self.assertIn("synthetic example", result["data"]["content"])
            else:
                self.assertIsNone(result)
        unsafe = subprocess.run(args, input=b' ' * 17_000, capture_output=True,
                                cwd=ROOT, timeout=5)
        self.assertEqual(2, unsafe.returncode)
        self.assertEqual(b"", unsafe.stdout)
