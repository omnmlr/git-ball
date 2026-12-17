from datetime import datetime, timedelta, timezone
import json
from pathlib import Path
import sqlite3
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest

from alerts import Alerts, Destination, Observation
from sports_poll import Round, RoundPoll

ROOT = Path(__file__).resolve().parents[1]


class WhatsAppAlertReplay(unittest.TestCase):
    def run_cmd(self, *args, data=None):
        return subprocess.run([sys.executable, *args], cwd=ROOT, input=data,
                              capture_output=True, text=True, timeout=8)

    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.outbox = Path(tmp.name) / "alerts.db"
        self.sink = Path(tmp.name) / "sink.db"
        self.config = Path(tmp.name) / "config.json"
        self.config.write_text(json.dumps({
            "synthetic_demo": True, "quota_db": str(Path(tmp.name) / "quota.db"),
            "alerts_db": str(self.outbox), "alert_admins": {
                "wa:fixture-group": ["wa:fixture-admin"]
            }}))
        self.alerts = Alerts(self.outbox)

    def watch(self, chat, actor, addressed=True, text="/subscribe 42"):
        event = {"text": text, "scope": "group", "platform": "whatsapp",
                 "addressed": addressed, "actor_id": actor, "conversation_id": chat}
        return self.run_cmd("gitball_gateway.py", "--config", str(self.config),
                            data=json.dumps(event))

    def replay(self, now, *options, chat="wa:fixture-group"):
        return self.run_cmd("adapters/whatsapp/replay_alerts.py", "--offline-replay",
                            "--outbox", str(self.outbox), "--sink", str(self.sink),
                            "--allow-fixture", chat, "--now", str(now), *options)

    def observe(self, seq, home, when, correction=False):
        return self.alerts.apply_observation(
            Observation("openligadb", "42", seq, home, 0, correction), observed_at=when)

    def test_whole_replay_after_crash(self):
        chat = "wa:fixture-group"
        self.assertEqual(self.watch(chat, "wa:fixture-admin", addressed=False).stdout, "")
        self.assertIn("Only a configured group administrator", self.watch(chat, "wa:fixture-user").stdout)
        self.assertEqual(self.alerts.watched(), [])
        self.assertIn("Subscription saved", self.watch(chat, "wa:fixture-admin").stdout)
        self.alerts.set_subscription("openligadb", "42", Destination("telegram", "example"))
        self.alerts.set_subscription("openligadb", "42", Destination("whatsapp", "wa:fixture-different"))
        self.assertEqual(self.alerts.watched(), [("openligadb", "42")])
        self.assertEqual(self.observe(1, 0, 10), 0)
        self.assertEqual(self.observe(2, 1, 11), 3)
        self.assertEqual(self.observe(2, 1, 11), 0)
        self.assertEqual(self.observe(3, 0, 13, True), 3)
        result = self.replay(14, "--interrupt-after-send")
        self.assertEqual(result.returncode, 75, result.stderr)
        self.assertEqual(json.loads(self.replay(73).stdout), {"already_delivered": 0, "delivered": 0})
        resumed = self.replay(74)
        self.assertEqual(resumed.returncode, 0, resumed.stderr)
        self.assertEqual(json.loads(resumed.stdout), {"already_delivered": 1, "delivered": 1})
        with sqlite3.connect(self.sink) as sink:
            self.assertEqual(sink.execute("SELECT recipient,body FROM deliveries ORDER BY notice").fetchall(),
                             [(chat, "Score update: 1–0"), (chat, "Score correction: 0–0")])
        self.assertEqual(self.alerts.claim(74, platform="telegram")["chat_id"], "example")
        self.assertEqual(self.alerts.claim(74, platform="whatsapp")["chat_id"], "wa:fixture-different")

    def test_reject_real_looking_target_and_prune_only_allowed_stale(self):
        self.watch("wa:fixture-group", "wa:fixture-admin")
        self.alerts.set_subscription("openligadb", "42", Destination("whatsapp", "wa:fixture-different"))
        self.observe(1, 0, 10)
        self.observe(2, 1, 11)
        self.assertEqual(self.replay(10021, chat="wa:1234@g.us").returncode, 2)
        self.assertFalse(self.sink.exists())
        self.assertEqual(json.loads(self.replay(10021).stdout), {"already_delivered": 0, "delivered": 0})
        self.assertEqual(self.alerts.claim(10021, platform="whatsapp")["chat_id"], "wa:fixture-different")

    def test_existing_queue_migration_and_expiry(self):
        with sqlite3.connect(self.outbox) as db:
            db.execute("ALTER TABLE notice DROP COLUMN observed_at")
        Alerts(self.outbox)
        with sqlite3.connect(self.outbox) as db:
            self.assertIn("observed_at", {r[1] for r in db.execute("PRAGMA table_info(notice)")})

    def test_named_follow_from_poller_cache_to_recovered_fulltime_receipt(self):
        chat, admin = "wa:fixture-group", "wa:fixture-admin"
        cache = self.config.with_name("bundesliga.json")
        state = self.config.with_name("poll.db")
        settings = json.loads(self.config.read_text())
        self.config.write_text(json.dumps(settings | {"bundesliga_cache": str(cache)}))
        now = datetime.now(timezone.utc) - timedelta(minutes=2)
        kickoff = now + timedelta(minutes=10)
        updated = kickoff + timedelta(hours=2)
        round_ = Round(2026, 16)
        scheduled = {
            "matchID": 42, "leagueShortcut": "bl1", "leagueSeason": 2026,
            "group": {"groupOrderID": 16}, "matchDateTimeUTC": kickoff.isoformat(),
            "team1": {"teamName": "Fixture Town"}, "team2": {"teamName": "Fixture City"},
            "lastUpdateDateTime": now.isoformat(), "matchIsFinished": False, "matchResults": [],
        }
        finished = scheduled | {
            "lastUpdateDateTime": updated.isoformat(), "matchIsFinished": True,
            "matchResults": [{"resultTypeID": 2, "pointsTeam1": 2, "pointsTeam2": 1}],
        }
        replies = iter((now.isoformat(), [scheduled], updated.isoformat(), [finished]))
        provider_calls = []

        def read(kind, selector):
            self.assertEqual(selector, round_)
            provider_calls.append(kind)
            return next(replies)

        def poll():
            return RoundPoll(state, round_, read, lambda: now, lambda: 7).step(
                cache, Alerts(self.outbox))

        self.assertEqual(poll(), ("change-detected", 0))
        now += timedelta(seconds=67)
        self.assertEqual(poll(), ("snapshot", 0))
        preview = self.watch(chat, admin, text="Follow Fixture Town vs Fixture City?")
        self.assertEqual(preview.returncode, 0, preview.stderr)
        self.assertIn("#42", preview.stdout)
        self.assertIn("No subscription changed", preview.stdout)
        self.assertEqual(self.alerts.watched(), [])
        self.assertEqual(self.watch(chat, admin, addressed=False, text="follow #42").stdout, "")
        self.assertIn("administrator", self.watch(chat, "wa:fixture-user", text="follow #42").stdout)
        self.assertEqual(self.alerts.watched(), [])
        confirmation = self.watch(chat, admin, text="follow #42")
        self.assertEqual(confirmation.returncode, 0, confirmation.stderr)
        self.assertIn("Subscription saved", confirmation.stdout)
        self.assertIn("delivery is not enabled", confirmation.stdout)
        self.assertIn("#42", self.watch(chat, admin, text="/follows").stdout)
        other = Destination("whatsapp", "wa:fixture-different", group=True, admin=True)
        self.alerts.set_subscription("openligadb", "42", other)

        now = updated + timedelta(minutes=1)
        self.assertEqual(poll(), ("change-detected", 0))
        now += timedelta(seconds=67)
        self.assertEqual(poll(), ("snapshot", 2))
        self.assertEqual(poll(), ("deferred", 0))
        self.assertEqual(provider_calls, ["probe", "snapshot", "probe", "snapshot"])
        stamp = int(now.timestamp())
        interrupted = self.replay(stamp, "--interrupt-after-send")
        self.assertEqual(interrupted.returncode, 75, interrupted.stderr)
        self.assertEqual(json.loads(self.replay(stamp + 59).stdout),
                         {"already_delivered": 0, "delivered": 0})
        resumed = self.replay(stamp + 60)
        self.assertEqual(resumed.returncode, 0, resumed.stderr)
        self.assertEqual(json.loads(resumed.stdout), {"already_delivered": 1, "delivered": 0})
        self.assertEqual(json.loads(self.replay(stamp + 61).stdout),
                         {"already_delivered": 0, "delivered": 0})
        with sqlite3.connect(self.sink) as sink:
            self.assertEqual(sink.execute("SELECT class,recipient,body FROM deliveries").fetchall(),
                             [("fulltime", chat, "Full time: 2–1")])
        remaining = self.alerts.claim(stamp + 61, platform="whatsapp")
        self.assertEqual((remaining["chat_id"], remaining["kind"]), (other.chat_id, "fulltime"))
