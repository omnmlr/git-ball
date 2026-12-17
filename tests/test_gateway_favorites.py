import json
import os
import secrets
import sqlite3
import subprocess
import sys
import tempfile
import unittest
from datetime import datetime, timezone
from pathlib import Path
from unittest.mock import patch

from gitball_gateway import response
from gitball_preferences import Actor, PreferenceConflict, PreferenceStore, read_key_file

ROOT = Path(__file__).resolve().parents[1]
OWNER = "wa:900010@lid"
OTHER = "wa:900020@lid"
OPERATOR_KEY = "offline-gateway-placeholder-key-only"


@unittest.skipUnless(os.name == "posix", "Private settings use POSIX permission checks")
class PrivateFavorites(unittest.TestCase):
    def setUp(self):
        t = tempfile.TemporaryDirectory()
        self.addCleanup(t.cleanup)
        self.root = Path(t.name).resolve()
        self.private = self.root / "private.json"
        self.store = self.root / "prefs.sqlite3"
        self.key = self.root / "pseudo.key"
        # Random local fixture bytes; no external integration or credentials.
        self.key.write_bytes(secrets.token_bytes(32))
        self.key.chmod(0o600)
        self.private.write_text(json.dumps({"database": self.store.name, "key_file": self.key.name}))
        self.private.chmod(0o600)
        self.config = self.root / "gateway.json"
        self.cfg = {"data": str(ROOT / "examples" / "synthetic.json"), "source": "synthetic test",
                    "repo_url": "https://github.com/omnmlr/git-ball", "quota_db": str(self.root / "quota.db"),
                    "favorites_config": str(self.private)}
        self.config.write_text(json.dumps(self.cfg))
        self.config.chmod(0o600)
        self.env = dict(os.environ, GITBALL_QUOTA_KEY=OPERATOR_KEY)

    def invoke(self, text, actor=OWNER, **changes):
        event = dict(platform="whatsapp", scope="direct", addressed=True,
                     actor_id=actor, conversation_id=actor, text=text) | changes
        result = subprocess.run([sys.executable, str(ROOT / "gitball_gateway.py"), "--config", str(self.config)],
                                cwd=ROOT, input=json.dumps(event), capture_output=True, text=True,
                                timeout=8, env=self.env)
        self.assertEqual(0, result.returncode, result.stderr)
        self.assertEqual("", result.stderr)
        self.assertNotIn(actor, result.stdout)
        self.assertNotIn(OPERATOR_KEY, result.stdout)
        return result.stdout

    def test_default_off_and_group_or_forged_dm_never_touch_store(self):
        self.assertEqual("", self.invoke("/favorites Arsenal", scope="group", addressed=False))
        self.assertIn("private message", self.invoke("/favorites export", scope="group"))
        for extra in ({"platform": "discord"}, {"addressed": False},
                      {"actor_id": OTHER}, {"conversation_id": "wa:1-2@g.us"}):
            # actor_id in changes is intentionally different from conversation_id.
            self.assertIn("verified private", self.invoke("/favorites delete", **extra))
        self.config.write_text(json.dumps(self.cfg | {"favorites_config": None}))
        self.assertIn("not enabled", self.invoke("/favorites Arsenal"))
        self.assertFalse(self.store.exists())

    def test_strict_snapshot_teams_restart_owner_isolation_export_and_erase(self):
        self.assertIn("couldn’t identify", self.invoke("/favorites not-a-team-fixture-value"))
        self.assertFalse(self.store.exists())
        self.assertIn("Saved Arsenal", self.invoke("/favorites arsenal"))
        self.assertIn("already", self.invoke("/Favorites Arsenal"))
        self.assertIn("Saved Everton", self.invoke("/favorites Everton"))
        self.assertIn("• Arsenal", self.invoke("/favorites"))
        self.assertEqual({"favorite_teams": ["Arsenal", "Everton"]}, json.loads(self.invoke("/favorites export")))
        self.assertEqual({"favorite_teams": []}, json.loads(self.invoke("/favorites export", actor=OTHER)))
        # Each invocation is a fresh process. Inspect only test-owned state.
        with sqlite3.connect(self.store) as db:
            dump = "\n".join(db.iterdump())
            self.assertNotIn(OWNER, dump)
            self.assertNotIn(OTHER, dump)
            self.assertEqual(1, db.execute("SELECT COUNT(*) FROM preferences").fetchone()[0])
        self.assertIn("Cleared", self.invoke("/favorites delete"))
        self.assertEqual({"favorite_teams": []}, json.loads(self.invoke("/favorites export")))
        with sqlite3.connect(self.store) as db:
            self.assertEqual(0, db.execute("SELECT COUNT(*) FROM preferences").fetchone()[0])

    def test_unsafe_config_fails_closed_without_affecting_sports(self):
        self.private.chmod(0o644)
        self.assertIn("unavailable", self.invoke("/favorites Arsenal"))
        self.assertFalse(self.store.exists())
        self.assertIn("Source: synthetic test", self.invoke("Who dey play on 2025-08-16?"))

    def test_clear_never_changes_ai_mode_and_quota_exhaustion_is_silent(self):
        prefs = PreferenceStore(self.store, read_key_file(self.key))
        identity = Actor("whatsapp", OWNER)
        prefs.update(identity, "user", expected_revision=None,
                     favorite_teams=["Arsenal"], ai_mode="full-ai")
        bounded = self.cfg | {"limits": {"user": 1}}
        event = dict(platform="whatsapp", scope="direct", addressed=True,
                     actor_id=OWNER, conversation_id=OWNER, text="/favorites clear")
        stamp = datetime(2026, 1, 1, 12, tzinfo=timezone.utc)
        with patch.dict(os.environ, {"GITBALL_QUOTA_KEY": OPERATOR_KEY}):
            self.assertIn("Cleared", response(event, bounded, stamp))
            self.assertEqual("", response(event | {"text": "/favorites Everton"}, bounded, stamp))
        current = prefs.read(identity)
        self.assertEqual("full-ai", current.ai_mode)
        self.assertEqual((), current.favorite_teams)

    def test_concurrent_update_returns_retry_hint_without_overwrite(self):
        stamp = datetime(2026, 1, 1, 12, tzinfo=timezone.utc)
        event = dict(platform="whatsapp", scope="direct", addressed=True,
                     actor_id=OWNER, conversation_id=OWNER, text="/favorites Arsenal")
        prefs = PreferenceStore(self.store, read_key_file(self.key))
        with patch.dict(os.environ, {"GITBALL_QUOTA_KEY": OPERATOR_KEY}), \
             patch("gitball_gateway._favorites_store", return_value=prefs), \
             patch.object(prefs, "update", side_effect=PreferenceConflict()) as update:
            text = response(event, self.cfg, stamp)
        self.assertIn("Send /favorites to review", text)
        update.assert_called_once()
        self.assertEqual((), prefs.read(Actor("whatsapp", OWNER)).favorite_teams)
