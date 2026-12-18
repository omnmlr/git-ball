from datetime import datetime
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest

from gitball_gateway import response
from gitball_presentation import ViewingRegistry


ROOT = Path(__file__).resolve().parents[1]
TEST_AT = "2026-12-01T19:00:00Z"
FIXTURE = "synthetic-42"
SERVICE = "Example · paid package"


@unittest.skipUnless(os.name == "posix" and hasattr(os, "O_NOFOLLOW"), "POSIX operator writer")
class ViewingCLI(unittest.TestCase):
    def setUp(self):
        private = tempfile.TemporaryDirectory()
        self.addCleanup(private.cleanup)
        self.path = Path(private.name) / "viewing.json"
        shutil.copyfile(ROOT / "examples/viewing-registry.json", self.path)
        self.path.chmod(0o600)
        self.runner = [sys.executable, "-m", "gitball_viewing_registry",
                       "--registry", str(self.path), "--at", TEST_AT]

    def call(self, *args, status=0):
        proc = subprocess.run(self.runner + list(args), cwd=ROOT, capture_output=True, timeout=8)
        self.assertEqual(proc.returncode, status, proc.stderr.decode())
        return json.loads(proc.stdout) if proc.stdout else proc.stderr.decode()

    def apply(self, *args):
        preview = self.call(*args)
        self.assertFalse(preview["applied"])
        self.assertTrue(self.call(*args, "--apply", "--expect", preview["revision"])["applied"])
        return preview

    @staticmethod
    def add_arguments(watch_url="https://watch.example/42"):
        return ("add", FIXTURE, "ng", SERVICE, "--watch-url", watch_url,
                "--source-url", "https://watch.example/schedule", "--verified-at", "2026-12-01T17:00:00Z",
                "--expires-at", "2026-12-01T22:00:00Z")

    def gateway(self, country="NG"):
        event = {"scope": "direct", "text": f"/watch {FIXTURE} {country}", "conversation_id": "fixture-dm",
                 "actor_id": "fixture-user"}
        config = {"synthetic_demo": True, "quota_db": str(self.path.parent / "quota.sqlite3"),
                  "viewing_registry": str(self.path)}
        return response(event, config, datetime.fromisoformat(TEST_AT.replace("Z", "+00:00")))

    def test_reviewed_cli_workflow_changes_real_watch_gateway(self):
        self.apply("approve-host", "watch.example")
        self.apply(*self.add_arguments())
        self.assertIn("https://watch.example/42", self.gateway())
        self.assertIn("No verified viewing link", self.gateway("GB"))
        listing = self.call("validate")["entries"][0]
        self.assertEqual(listing["status"], "active")
        self.assertEqual(listing["source_url"], "https://watch.example/schedule")
        self.apply("update", FIXTURE, "NG", SERVICE, "--watch-url", "https://watch.example/42-v2",
                   "--verified-at", "2026-12-01T18:00:00Z")
        self.assertIn("/42-v2", self.gateway())
        self.apply("disable", FIXTURE, "NG", SERVICE)
        self.assertEqual(self.call("validate")["entries"][0]["status"], "disabled")
        self.assertIn("No verified viewing link", self.gateway())
        self.apply("update", FIXTURE, "NG", SERVICE, "--enable", "--verified-at", "2026-12-01T18:30:00Z")
        self.assertIn("/42-v2", self.gateway())
        self.assertEqual(self.path.stat().st_mode & 0o777, 0o600)

    def test_exact_host_approval_fresh_evidence_and_stale_revision(self):
        self.assertIn("not approved", self.call(*self.add_arguments(), status=2))
        first = self.call("approve-host", "watch.example")
        self.assertEqual(list(self.path.parent.iterdir()), [self.path])
        self.assertEqual(self.call("validate")["approved_hosts"], [])
        self.apply("approve-host", "schedule.example")
        self.assertIn("since preview", self.call("approve-host", "watch.example",
                      "--apply", "--expect", first["revision"], status=3))
        self.apply("approve-host", "watch.example")
        self.assertIn("not approved", self.call(*self.add_arguments("https://watch.example.bad.example/42"), status=2))
        self.apply(*self.add_arguments())
        self.assertIn("newer review timestamp", self.call("update", FIXTURE, "NG", SERVICE,
                      "--expires-at", "2026-12-02T22:00:00Z", status=2))
        self.assertIn("already exists", self.call(*self.add_arguments(), status=2))

    def test_existing_entry_without_enabled_and_expiry_boundary(self):
        data = {"approved_hosts": ["watch.example"], "entries": [{
            "fixture_id": FIXTURE, "country": "NG", "service": SERVICE,
            "watch_url": "https://watch.example/42", "source_url": "https://watch.example/schedule",
            "verified_at": "2026-12-01T16:00:00Z", "expires_at": TEST_AT,
        }]}
        self.path.write_text(json.dumps(data))
        self.assertEqual(self.call("validate")["entries"][0]["status"], "expired")
        self.assertIn("No verified viewing link", self.gateway())
        data["entries"][0]["enabled"] = "false"
        self.path.write_text(json.dumps(data))
        with self.assertRaisesRegex(ValueError, "must be a boolean"):
            ViewingRegistry.load(self.path)

    def test_review_audit_is_territory_filtered_url_free_and_read_only(self):
        def row(code, expires_at, *, country="NG", enabled=True,
                verified_at="2026-12-01T16:00:00Z"):
            return {"fixture_id": code, "country": country, "service": "Example service",
                    "watch_url": "https://watch.example/opaque-path",
                    "source_url": "https://watch.example/source-evidence",
                    "verified_at": verified_at, "expires_at": expires_at, "enabled": enabled}

        self.path.write_text(json.dumps({"approved_hosts": ["watch.example"], "entries": [
            row("expired", TEST_AT),
            row("renew", "2026-12-02T19:00:00Z"),
            row("out-of-range", "2026-12-02T19:00:01Z"),
            row("pending", "2026-12-03T19:00:00Z", verified_at="2026-12-02T19:00:00Z"),
            row("disabled", "2026-12-01T17:00:00Z", enabled=False),
            row("legacy id", "2026-12-02T19:00:00Z"),
            row("other-territory", TEST_AT, country="GB"),
        ]}))
        before = self.path.read_bytes()
        result = self.call("audit", "--country", "ng", "--horizon-hours", "24")
        self.assertEqual(result["country"], "NG")
        self.assertFalse(result["network_checked"])
        self.assertEqual(result["counts"], {"active": 1, "expires-soon": 2, "expired": 1,
                                           "not-yet-in-window": 1, "disabled": 1})
        self.assertEqual([(r["fixture_id"], r["reasons"]) for r in result["review"]], [
            ("expired", ["expired"]),
            ("legacy id", ["expires-soon", "unreachable-watch-code"]),
            ("renew", ["expires-soon"]),
        ])
        self.assertEqual(result["revision"], self.call("validate")["revision"])
        self.assertNotIn("watch.example", json.dumps(result))
        self.assertNotIn("opaque-path", json.dumps(result))
        self.assertEqual(self.call("audit")["counts"]["expired"], 2)
        self.assertIn("Review horizon", self.call("audit", "--horizon-hours", "169", status=2))
        self.assertEqual(self.path.read_bytes(), before)
        self.assertEqual(list(self.path.parent.iterdir()), [self.path])

    def test_refuses_write_to_a_symlink(self):
        link = self.path.with_name("symlink")
        link.symlink_to(self.path)
        self.runner[4] = str(link)
        before = self.path.read_bytes()
        preview = self.call("approve-host", "watch.example")
        self.assertIn("not a link", self.call("approve-host", "watch.example", "--apply",
                      "--expect", preview["revision"], status=2))
        self.assertEqual(self.path.read_bytes(), before)


if __name__ == "__main__":
    unittest.main()
