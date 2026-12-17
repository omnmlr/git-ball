import json
import os
import secrets
import sqlite3
import subprocess
import sys
import tempfile
import time
import unittest
from datetime import datetime, timezone
from pathlib import Path
from unittest.mock import patch

from gitball_gateway import response
from gitball_preferences import Actor, PreferenceConflict, PreferenceReplay, PreferenceStore, read_key_file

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
        self.event_at = int(time.time()) - 30
        self.next_event = 0

    def invoke(self, text, actor=OWNER, **changes):
        self.next_event += 1
        event = dict(platform="whatsapp", scope="direct", addressed=True,
                     actor_id=actor, conversation_id=actor, text=text,
                     whatsapp_event_id=f"raw-test-message-{self.next_event}",
                     whatsapp_event_at=self.event_at + self.next_event) | changes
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
        self.assertIn("Send a new", self.invoke("/favorites Arsenal", whatsapp_event_id=None))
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
            self.assertNotIn("raw-test-message", dump)
            self.assertEqual(1, db.execute("SELECT COUNT(*) FROM preferences").fetchone()[0])
        self.assertIn("Cleared", self.invoke("/favorites delete"))
        self.assertEqual({"favorite_teams": []}, json.loads(self.invoke("/favorites export")))
        with sqlite3.connect(self.store) as db:
            self.assertEqual(0, db.execute("SELECT COUNT(*) FROM preferences").fetchone()[0])

    def test_restore_is_explicit_private_validated_and_never_overwrites(self):
        self.config.write_text(json.dumps(self.cfg | {"limits": {"user": 24}}))
        self.assertIn("Saved Arsenal", self.invoke("/favorites Arsenal"))
        self.assertIn("Saved Everton", self.invoke("/favorites Everton"))
        raw = self.invoke("/favorites export").strip()
        command = "/favorites restore " + raw
        self.assertIn("favorites are empty", self.invoke(command))
        self.assertIn("private message", self.invoke(command, scope="group"))
        self.assertIn("verified private", self.invoke(command, actor_id=OTHER))
        self.assertIn("Cleared", self.invoke("/favorites delete"))
        for payload in ('{"favorite_teams":["Arsenal","not-a-football-team"]}',
                        '{"favorite_teams":["Arsenal"],"favorite_teams":["Everton"]}',
                        '{"favorite_teams":["Arsenal","arsenal"]}',
                        '{"favorite_teams":["Arsenal"],"key":"not-a-real-secret"}',
                        '{"favorite_teams":{}}'):
            result = self.invoke("/favorites restore " + payload)
            self.assertIn("No teams restored", result)
            self.assertNotIn("not-a-real-secret", result)
        self.assertEqual({"favorite_teams": []}, json.loads(self.invoke("/favorites export")))
        self.assertIn("Restored 2", self.invoke(command))
        self.assertEqual({"favorite_teams": ["Arsenal", "Everton"]},
                         json.loads(self.invoke("/favorites export")))
        self.assertEqual({"favorite_teams": []}, json.loads(self.invoke("/favorites export", actor=OTHER)))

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
        stamp = datetime(2026, 1, 1, 12, tzinfo=timezone.utc)
        event = dict(platform="whatsapp", scope="direct", addressed=True,
                     actor_id=OWNER, conversation_id=OWNER, text="/favorites clear",
                     whatsapp_event_id="quota-event", whatsapp_event_at=int(stamp.timestamp()))
        with patch.dict(os.environ, {"GITBALL_QUOTA_KEY": OPERATOR_KEY}):
            self.assertIn("Cleared", response(event, bounded, stamp))
            self.assertEqual("", response(event | {"text": "/favorites Everton"}, bounded, stamp))
        current = prefs.read(identity)
        self.assertEqual("full-ai", current.ai_mode)
        self.assertEqual((), current.favorite_teams)

    def test_concurrent_update_returns_retry_hint_without_overwrite(self):
        stamp = datetime(2026, 1, 1, 12, tzinfo=timezone.utc)
        event = dict(platform="whatsapp", scope="direct", addressed=True,
                     actor_id=OWNER, conversation_id=OWNER, text="/favorites Arsenal",
                     whatsapp_event_id="conflict-event", whatsapp_event_at=int(stamp.timestamp()))
        prefs = PreferenceStore(self.store, read_key_file(self.key))
        with patch.dict(os.environ, {"GITBALL_QUOTA_KEY": OPERATOR_KEY}), \
             patch("gitball_gateway._favorites_store", return_value=prefs), \
             patch.object(prefs, "update_whatsapp_favorites", side_effect=PreferenceConflict()) as update:
            text = response(event, self.cfg, stamp)
        self.assertIn("Send /favorites to review", text)
        update.assert_called_once()
        self.assertEqual((), prefs.read(Actor("whatsapp", OWNER)).favorite_teams)

    def test_after_delete_replay_order_and_aging_are_durable(self):
        e = self.event_at
        self.assertIn("Saved Arsenal", self.invoke("/favorites Arsenal",
                      whatsapp_event_id="original-secret-looking-id", whatsapp_event_at=e))
        self.assertIn("Cleared", self.invoke("/favorites delete",
                      whatsapp_event_id="delete-id", whatsapp_event_at=e + 1))
        for token, occurred in (("original-secret-looking-id", e), ("new-at-equal-second", e + 1),
                                ("new-with-older-time", e), ("original-secret-looking-id", e + 2)):
            self.assertIn("No change", self.invoke("/favorites Arsenal",
                          whatsapp_event_id=token, whatsapp_event_at=occurred))
        self.assertEqual({"favorite_teams": []}, json.loads(self.invoke("/favorites export")))
        self.assertIn("Saved Everton", self.invoke("/favorites Everton",
                      whatsapp_event_id="distinct-fresh-command", whatsapp_event_at=e + 3))
        prefs = PreferenceStore(self.store, read_key_file(self.key))
        owner = Actor("whatsapp", OWNER)
        prior = prefs.read(owner)
        aged = prefs.update_whatsapp_favorites(owner, expected_revision=prior.revision, favorite_teams=(),
                   event_id="fresh-after-expiry", occurred_at=e + 130, received_at=e + 130, delete_empty=True)
        self.assertEqual((), aged.favorite_teams)
        with sqlite3.connect(self.store) as db:
            self.assertEqual(1, db.execute("SELECT COUNT(*) FROM favorite_dm_receipt").fetchone()[0])
        with self.assertRaises(PreferenceReplay):
            # Even an operator clock rollback cannot reopen the erased replay window.
            prefs.update_whatsapp_favorites(owner, expected_revision=None, favorite_teams=["Arsenal"],
                   event_id="original-secret-looking-id", occurred_at=e, received_at=e + 5)
        self.assertEqual((), prefs.read(owner).favorite_teams)

    def test_replay_receipt_and_favorite_write_share_rollback(self):
        prefs = PreferenceStore(self.store, read_key_file(self.key))
        owner = Actor("whatsapp", OWNER)
        common = dict(expected_revision=None, received_at=1000, occurred_at=997, event_id="failed-attempt")
        # Create the replay tables from an earlier accepted delete.
        prefs.update_whatsapp_favorites(owner, favorite_teams=(), delete_empty=True,
                                        **(common | {"occurred_at": 996, "event_id": "baseline"}))
        with sqlite3.connect(self.store) as db:
            db.execute("CREATE TRIGGER fail_add BEFORE INSERT ON preferences "
                       "BEGIN SELECT RAISE(ABORT,'fixture write refused'); END")
        with self.assertRaises(sqlite3.IntegrityError):
            prefs.update_whatsapp_favorites(owner, favorite_teams=["Arsenal"], **common)
        with sqlite3.connect(self.store) as db:
            self.assertEqual((1,), db.execute("SELECT COUNT(*) FROM favorite_dm_receipt").fetchone())
            self.assertEqual((996,), db.execute("SELECT occurred FROM favorite_dm_order").fetchone())
            db.execute("DROP TRIGGER fail_add")
        self.assertEqual(("Arsenal",), prefs.update_whatsapp_favorites(
            owner, favorite_teams=["Arsenal"], **common).favorite_teams)

    def test_private_digest_merges_multiple_favorites_and_marks_stale_timezone(self):
        source = self.root / "yesterday-source.json"
        moved = {"date": "2025-08-16", "time": "23:30", "team1": "Arsenal", "team2": "Everton",
                 "score": {"ft": [2, 1]}}
        source.write_text(json.dumps({"observed_at": "2025-08-17T12:00:00Z",
                                      "checked_at": "2025-08-17T12:01:00Z",
                                      "matches": [moved, moved, dict(moved, time="23:30", score=None),
                        {"date": "2025-08-17", "time": "14:00", "team1": "Everton", "team2": "Chelsea"},
                        {"date": "2025-08-17", "time": "15:00", "team1": "Newcastle", "team2": "Liverpool",
                         "score": [8, 9]}]}))
        self.config.write_text(json.dumps(self.cfg | {"data": str(source), "source_zone": "UTC"}))
        self.assertIn("No favorite teams saved", self.invoke("/myfixtures 2025-08-17"))
        self.assertIn("Saved Arsenal", self.invoke("/favorites Arsenal"))
        self.assertIn("Saved Everton", self.invoke("/favorites Everton"))
        response = self.invoke("/myfixtures 2025-08-17")
        self.assertIn("2025-08-17 (Africa/Lagos)", response)
        self.assertIn("2025-08-17 13:01 WAT", response)
        self.assertIn("Stale snapshot", response)
        self.assertIn("Source: synthetic test (snapshot, not live).", response)
        self.assertEqual(1, response.count("Arsenal 2–1 Everton"))
        self.assertIn("15:00 WAT · Everton vs Chelsea (kickoff passed; result unconfirmed)", response)
        self.assertNotIn("Liverpool", response)
        self.assertIn("No matching fixtures", self.invoke("/myfixtures 2025-08-16"))
        self.assertIn("No favorite teams saved", self.invoke("/myfixtures 2025-08-17", actor=OTHER))
        group = self.invoke("/myfixtures 2025-08-17", scope="group", group_role="admin")
        self.assertIn("private message", group)
        self.assertNotIn("Arsenal", group)
        self.assertNotIn("Everton", group)
        self.assertEqual("", self.invoke("/myfixtures", scope="group", addressed=False))
        self.assertIn("valid date", self.invoke("/myfixtures 2025-02-30"))

    def test_private_digest_refuses_conflicts_and_hides_future_scores(self):
        future = f"{datetime.now(timezone.utc).year + 5}-01-01"
        source = self.root / "future-source.json"
        game = {"date": "2025-08-16", "time": "20:00", "team1": "Arsenal", "team2": "Everton", "score": [1, 0]}
        source.write_text(json.dumps({"matches": [game, dict(game, score=[2, 0]),
                          dict(game, date=future, score=[88, 99])]}))
        self.config.write_text(json.dumps(self.cfg | {"data": str(source), "source_zone": "UTC"}))
        self.assertIn("Saved Arsenal", self.invoke("/favorites Arsenal"))
        conflicted = self.invoke("/myfixtures 2025-08-16")
        self.assertIn("snapshot rows disagree", conflicted)
        self.assertNotIn("Arsenal 1–0 Everton", conflicted)
        self.assertNotIn("Arsenal 2–0 Everton", conflicted)
        scheduled = self.invoke("/myfixtures " + future)
        self.assertIn("Snapshot check time unknown", scheduled)
        self.assertIn("Arsenal vs Everton (scheduled snapshot)", scheduled)
        self.assertNotIn("88", scheduled)
        self.config.write_text(json.dumps(self.cfg | {"favorites_config": None}))
        self.assertIn("not enabled", self.invoke("/myfixtures"))
