from concurrent.futures import ThreadPoolExecutor
import json
import os
from pathlib import Path
import secrets
import sqlite3
import subprocess
import sys
from tempfile import TemporaryDirectory
from threading import Barrier
import unittest

from gitball_preferences import Actor, PreferenceConflict, PreferenceStore, read_key_file


ROOT = Path(__file__).resolve().parents[1]


@unittest.skipUnless(os.name == "posix" and hasattr(os, "O_NOFOLLOW"), "Private POSIX store")
class PreferenceTests(unittest.TestCase):
    def setUp(self):
        self.tmp = TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.directory = Path(self.tmp.name)
        self.database = self.directory / "preferences.sqlite3"
        self.key = secrets.token_bytes(32)
        self.store = PreferenceStore(self.database, self.key)
        self.alice = Actor("whatsapp", "test-alice-unique@example.org", "fixture-group", "member")
        self.bob = Actor("whatsapp", "test-bob-unique@example.org", "fixture-group", "admin")

    def test_defaults_write_nothing_for_new_actor_or_noop(self):
        self.assertEqual(self.store.read(self.alice).ai_mode, "sports-only")
        self.assertIsNone(self.store.read(self.alice).revision)
        row = self.store.update(self.alice, "user", expected_revision=None, ai_mode="sports-only")
        self.assertIsNone(row.revision)
        with sqlite3.connect(self.database) as db:
            self.assertEqual(db.execute("SELECT count(*) FROM preferences").fetchone()[0], 0)

    def test_scopes_platforms_and_group_roles_are_isolated(self):
        self.store.update(self.alice, "user", expected_revision=None,
                          favorite_teams=["Arsenal", "arsenal", "Brighton"])
        self.store.update(self.bob, "group", expected_revision=None,
                          favorite_teams=["Enyimba"], ai_mode="minimal-ai")
        self.assertEqual(self.store.read(self.alice).favorite_teams, ("Arsenal", "Brighton"))
        self.assertEqual(self.store.read(self.alice, "group").favorite_teams, ("Enyimba",))
        for actor in (self.bob, Actor("telegram", self.alice.subject), Actor("whatsapp", "guest")):
            self.assertEqual(self.store.read(actor).favorite_teams, ())
        with self.assertRaises(PermissionError):
            self.store.read(Actor("whatsapp", "guest", "fixture-group"), "group")
        with self.assertRaises(PermissionError):
            self.store.read({"platform": "whatsapp", "subject": self.alice.subject})
        with self.assertRaises(PermissionError):
            self.store.update(self.alice, "group", expected_revision=None, ai_mode="full-ai")
        with self.assertRaises(PermissionError):
            self.store.delete(self.alice, "group", expected_revision=None)
        with self.assertRaises(PermissionError):
            self.store.export(self.alice, "group")

    def test_export_delete_and_recreate_have_no_stored_raw_ids(self):
        first = self.store.update(self.alice, "user", expected_revision=None,
                                  favorite_teams=["Rivers United"])
        export = self.store.export(self.alice)
        self.assertEqual(export["favorite_teams"], ["Rivers United"])
        self.assertEqual(set(export), {"scope", "favorite_teams", "ai_mode", "revision"})
        self.assertNotIn(self.alice.subject.encode(), self.database.read_bytes())
        self.assertNotIn(self.key, self.database.read_bytes())
        self.assertIsNone(self.store.delete(self.alice, "user", expected_revision=first.revision).revision)
        restored = self.store.update(self.alice, "user", expected_revision=None, favorite_teams=["Rivers United"])
        self.assertNotEqual(first.revision, restored.revision)
        with self.assertRaises(PreferenceConflict):
            self.store.delete(self.alice, "user", expected_revision=first.revision)
        with sqlite3.connect(self.database) as db:
            self.assertEqual(db.execute("SELECT count(*) FROM preferences").fetchone()[0], 1)
        self.assertEqual(PreferenceStore(self.database, self.key).read(self.alice), restored)
        with self.assertRaisesRegex(PermissionError, "does not match"):
            PreferenceStore(self.database, secrets.token_bytes(32))
        self.store.delete(self.alice, "user", expected_revision=restored.revision)
        self.assertEqual(self.store.export(self.alice)["favorite_teams"], [])

    def test_compare_and_swap_serializes_two_concurrent_edits(self):
        initial = self.store.update(self.alice, "user", expected_revision=None, favorite_teams=["Enyimba"])
        simultaneous = Barrier(2)

        def mutate(team):
            simultaneous.wait(5)
            try:
                return self.store.update(self.alice, "user", expected_revision=initial.revision,
                                         favorite_teams=[team]).favorite_teams
            except PreferenceConflict:
                return None

        with ThreadPoolExecutor(max_workers=2) as workers:
            outcomes = list(workers.map(mutate, ("Brighton", "Chelsea")))
        self.assertEqual(outcomes.count(None), 1)
        self.assertIn(self.store.read(self.alice).favorite_teams, outcomes)

    def test_bounds_and_validation(self):
        for kwargs in (
            {"favorite_teams": ["x"] * 11}, {"favorite_teams": ["x" * 81]},
            {"favorite_teams": ["abc\u202e"]}, {"favorite_teams": [" \t"]},
            {"ai_mode": True}, {"ai_mode": "unlimited"}, {},
        ):
            with self.subTest(kwargs=kwargs), self.assertRaises(ValueError):
                self.store.update(self.alice, "user", expected_revision=None, **kwargs)
        with self.assertRaises(ValueError):
            self.store.update(self.alice, "user", expected_revision="stale", ai_mode="full-ai")
        with self.assertRaises(ValueError):
            self.store.read(Actor("whatsapp", "a" * 129))
        with self.assertRaises(ValueError):
            PreferenceStore(self.database, b"short")

    def test_private_database_and_key_placement(self):
        path = self.directory / "key"
        path.write_bytes(self.key)
        path.chmod(0o600)
        self.assertEqual(read_key_file(path), self.key)
        self.assertEqual(self.database.stat().st_mode & 0o777, 0o600)
        link = self.directory / "link"
        link.symlink_to(path)
        with self.assertRaises(OSError):
            read_key_file(link)
        path.chmod(0o644)
        with self.assertRaises(OSError):
            read_key_file(path)
        broad = self.directory / "shared"
        broad.mkdir(mode=0o755)
        with self.assertRaises(OSError):
            PreferenceStore(broad / "records", self.key)

    def test_foreign_private_database_is_not_opened_or_modified(self):
        foreign = self.directory / "other.sqlite3"
        foreign.touch(mode=0o600)
        with sqlite3.connect(foreign) as db:
            db.execute("PRAGMA journal_mode=WAL")
            db.execute("CREATE TABLE unrelated(value TEXT)")
            db.execute("INSERT INTO unrelated VALUES ('keep me')")
        before = foreign.read_bytes()
        with self.assertRaisesRegex(PermissionError, "Not a dedicated"):
            PreferenceStore(foreign, self.key)
        self.assertEqual(foreign.read_bytes(), before)
        with sqlite3.connect(foreign) as db:
            self.assertEqual(db.execute("PRAGMA journal_mode").fetchone()[0], "wal")
            self.assertEqual(db.execute("SELECT name FROM sqlite_schema WHERE type='table'").fetchall(), [("unrelated",)])
            self.assertEqual(db.execute("SELECT value FROM unrelated").fetchone()[0], "keep me")

    def test_fresh_creation_after_deletion_requires_new_intent(self):
        old = self.store.update(self.alice, "user", expected_revision=None, favorite_teams=["Enyimba"])
        self.store.delete(self.alice, "user", expected_revision=old.revision)
        with self.assertRaises(PreferenceConflict):
            self.store.update(self.alice, "user", expected_revision=old.revision, favorite_teams=["Stale write"])
        fresh = self.store.update(self.alice, "user", expected_revision=None, favorite_teams=["New intent"])
        self.assertNotEqual(old.revision, fresh.revision)

    def test_cli_set_correct_export_and_delete(self):
        path = self.directory / "key"
        path.write_bytes(self.key)
        path.chmod(0o600)
        cli = [sys.executable, "gitball_preferences.py", "--database", str(self.database),
               "--key-file", str(path), "--actor", "local-demo"]

        def call(*args, code=0):
            p = subprocess.run(cli + list(args), cwd=ROOT, capture_output=True, timeout=8)
            self.assertEqual(p.returncode, code, p.stderr)
            return json.loads(p.stdout) if p.stdout else None

        row = call("set", "--revision", "new", "--favorite-team", "Enyimba", "--ai-mode", "minimal-ai")
        self.assertEqual(row["favorite_teams"], ["Enyimba"])
        self.assertEqual(row["ai_mode"], "minimal-ai")
        cleared = call("set", "--revision", row["revision"], "--clear-favorites")
        self.assertEqual(cleared["favorite_teams"], [])
        self.assertEqual(call("export"), cleared)
        call("delete", "--revision", row["revision"], code=3)
        self.assertEqual(call("delete", "--revision", cleared["revision"])["ai_mode"], "sports-only")
        self.assertIsNone(call("get")["revision"])


if __name__ == "__main__":
    unittest.main()
