import contextlib
import io
import json
from pathlib import Path
import sqlite3
import subprocess
import sys
import tempfile
import unittest

from alerts import Alerts, Destination, Observation
from alert_outbox_health import main


class OutboxHealthTest(unittest.TestCase):
    def test_real_outbox_read_only_and_scope(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "outbox #private?.db"
            queue = Alerts(path)
            for match_id, platform in (("fixture-private-1", "whatsapp"),
                                       ("fixture-private-2", "telegram")):
                queue.set_subscription("provider-private", match_id,
                                       Destination(platform, "chat-private"))
                for seq, when in [(1, 10), (2, 100), (3, 140)]:
                    queue.apply_observation(Observation("provider-private", match_id, seq, seq, 0),
                                            observed_at=when)
            lease = queue.claim(150, lease_seconds=20, platform="whatsapp")
            before = path.read_bytes()
            def run(now, scope=None, max_age=90):
                result = subprocess.run(
                    [sys.executable, "-m", "alert_outbox_health", str(path), "--now", str(now),
                     "--max-age", str(max_age)] + (["--platform", scope] if scope else []),
                    capture_output=True, text=True, check=True)
                for secret in ("chat-private", "fixture-private", "provider-private", lease["receipt"]):
                    self.assertNotIn(secret, result.stdout + result.stderr)
                self.assertEqual(path.read_bytes(), before)
                return json.loads(result.stdout)
            active = run(169, "whatsapp")
            self.assertEqual((active["pending"], active["active_leases"],
                              active["behind_earlier_notice"], active["oldest_known_age_seconds"]),
                             (2, 1, 1, 69))
            retry = run(170, "whatsapp")
            self.assertEqual(retry["expired_leases_at_head"], 1)
            self.assertEqual(run(190, "telegram")["ready_at_head"], 1)
            self.assertEqual(run(191)["expired"], 2)
            self.assertEqual(run(99)["future_dated"], 3)

    def test_unknown_age_and_no_database_creation(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "unavailable-private.db"
            err = io.StringIO()
            with contextlib.redirect_stderr(err):
                self.assertEqual(main([str(path)]), 2)
            self.assertFalse(path.exists())
            self.assertNotIn("unavailable-private", err.getvalue())
            queue = Alerts(path)
            queue.set_subscription("synthetic", "1", Destination("whatsapp", "test"))
            queue.apply_observation(Observation("synthetic", "1", 1, 0, 0), observed_at=1)
            queue.apply_observation(Observation("synthetic", "1", 2, 1, 0), observed_at=2)
            with sqlite3.connect(path) as db:
                db.execute("UPDATE notice SET observed_at=NULL")
            out = io.StringIO()
            with contextlib.redirect_stdout(out):
                self.assertEqual(main([str(path), "--now", "10"]), 0)
            self.assertEqual(json.loads(out.getvalue())["unknown_age"], 1)
            self.assertIsNone(json.loads(out.getvalue())["oldest_known_age_seconds"])
