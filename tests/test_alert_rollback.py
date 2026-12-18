"""Offline outbox rollback with the real replay CLI and SQLite backup API."""
from contextlib import closing
import json
import os
from pathlib import Path
import sqlite3
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest

from alerts import Alerts, Destination, Observation


ROOT = Path(__file__).resolve().parents[1]
CHAT = "wa:fixture-rollback"


def backup(source, target):
    # This test creates both paths under a fresh private directory. Never open
    # a nonexistent source as writable or overwrite an existing destination.
    with closing(sqlite3.connect(source.as_uri() + "?mode=ro", uri=True)) as original:
        with target.open("xb"):
            pass
        with closing(sqlite3.connect(target)) as copy:
            original.backup(copy)
            if copy.execute("PRAGMA integrity_check").fetchall() != [("ok",)]:
                raise RuntimeError("Fixture backup failed integrity check.")


class AlertRollbackTest(unittest.TestCase):
    def test_restore_quiesced_outbox_and_sink_without_resending(self):
        with TemporaryDirectory(prefix="gitball-rollback-") as raw:
            work = Path(raw).resolve()
            original = work / "original.sqlite"
            original_sink = work / "original-sink.sqlite"
            recovered = work / "recovered.sqlite"
            recovered_sink = work / "recovered-sink.sqlite"
            outbox = Alerts(original)

            def replay(db, sink, now, *flags, code=0):
                env = {k: os.environ[k] for k in ("PATH", "SYSTEMROOT") if k in os.environ}
                result = subprocess.run([
                    sys.executable, "-B", str(ROOT / "adapters/whatsapp/replay_alerts.py"),
                    "--offline-replay", "--outbox", str(db), "--sink", str(sink),
                    "--allow-fixture", CHAT, "--now", str(now), *flags,
                ], cwd=work, env=env, capture_output=True, text=True, timeout=10)
                self.assertEqual(result.returncode, code, result.stderr)
                return json.loads(result.stdout) if code == 0 else None

            def queue(db):
                with closing(sqlite3.connect(db)) as con:
                    return con.execute(
                        "SELECT n.id, n.seq, n.lease_until, s.platform, s.chat_id "
                        "FROM notice n JOIN subscriptions s ON s.id=n.sub ORDER BY n.id"
                    ).fetchall()

            def receipts(sink):
                with closing(sqlite3.connect(sink)) as con:
                    return con.execute("SELECT notice, recipient, body FROM deliveries "
                                       "ORDER BY notice").fetchall()

            # All data files are synthetic. Keep a pre-write reader snapshot
            # while writers commit, then exercise the SQLite-aware backup.
            with closing(sqlite3.connect(original)) as holder:
                self.assertEqual(holder.execute("PRAGMA journal_mode=WAL").fetchone(), ("wal",))
                holder.execute("PRAGMA wal_autocheckpoint=0")
                holder.execute("PRAGMA wal_checkpoint(TRUNCATE)")
                # An idle connection does not pin a WAL snapshot. Hold an
                # actual reader that has materialized the pre-write state.
                holder.execute("BEGIN")
                self.assertEqual(holder.execute("SELECT count(*) FROM notice").fetchone(), (0,))
                outbox.set_subscription("offline-demo", "match-1", Destination("whatsapp", CHAT))
                outbox.set_subscription("offline-demo", "match-1", Destination("telegram", "demo-chat"))
                for version, (home, away) in enumerate(((0, 0), (1, 0), (1, 1)), 1):
                    outbox.apply_observation(
                        Observation("offline-demo", "match-1", version, home, away),
                        observed_at=100 + version,
                    )
                # The CLI exits before ack, after writing to the fake transport.
                replay(original, original_sink, 110, "--interrupt-after-send", code=75)
                original_notices = queue(original)
                original_receipts = receipts(original_sink)
                self.assertEqual(len(original_notices), 4)
                self.assertEqual(len(original_receipts), 1)
                # Logical snapshots, not physical header/page bytes, are the
                # portable contract: SQLite can safely checkpoint some pages.
                self.assertEqual(holder.execute("SELECT count(*) FROM notice").fetchone(), (0,))
                self.assertGreater(original.with_name(original.name + "-wal").stat().st_size, 32)
                # No worker is touching either state file at checkpoint time.
                backup(original, recovered)
                backup(original_sink, recovered_sink)
                self.assertEqual(queue(recovered), original_notices)
                self.assertEqual(receipts(recovered_sink), original_receipts)

            self.assertEqual(replay(recovered, recovered_sink, 169),
                             {"delivered": 0, "already_delivered": 0})
            self.assertEqual(replay(recovered, recovered_sink, 170),
                             {"delivered": 1, "already_delivered": 1})
            self.assertEqual(replay(recovered, recovered_sink, 171),
                             {"delivered": 0, "already_delivered": 0})
            self.assertEqual([row[2] for row in receipts(recovered_sink)],
                             ["Score update: 1–0", "Score update: 1–1"])
            self.assertEqual([row[3] for row in queue(recovered)], ["telegram", "telegram"])
            self.assertEqual(queue(original), original_notices)
            self.assertEqual(receipts(original_sink), original_receipts)

            restored = Alerts(recovered)
            self.assertEqual(restored.watched(), [("offline-demo", "match-1")])
            self.assertEqual(restored.apply_observation(
                Observation("offline-demo", "match-1", 4, 2, 1), observed_at=172), 2)
            self.assertEqual(replay(recovered, recovered_sink, 172),
                             {"delivered": 1, "already_delivered": 0})
            notice_ids = [row[0] for row in receipts(recovered_sink)]
            self.assertEqual(len(notice_ids), len(set(notice_ids)))
