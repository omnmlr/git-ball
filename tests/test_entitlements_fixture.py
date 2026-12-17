from concurrent.futures import ThreadPoolExecutor
import hashlib
import hmac
import json
import os
from pathlib import Path
import secrets
import sqlite3
from tempfile import TemporaryDirectory
import unittest

from gitball_entitlements_fixture import (
    Access, DemoPlan, FixtureError, MAX_PERIOD, SandboxEntitlements, SIGNING_DOMAIN, VERSION,
)


SUB = "subscription_demo_primary"
ACCOUNT = "account_demo_private"
OTHER = "account_demo_other"
PLAN = "plan_demo_monthly"
T0 = 1_800_000_000


@unittest.skipUnless(os.name == "posix", "The dedicated fixture files use POSIX ownership")
class SandboxEntitlementTests(unittest.TestCase):
    def setUp(self):
        directory = TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.root = Path(directory.name).resolve()
        self.path = self.root / "sandbox-ledger.sqlite3"
        self.key = secrets.token_bytes(32)
        self.plans = {SUB: DemoPlan(ACCOUNT, PLAN, "NGN", 150_000)}

    def instance(self, **kw):
        return SandboxEntitlements(self.path, self.plans, self.key, **({"sandbox_confirmed": True} | kw))

    def payload(self, sequence=1, state="active", starts=T0, expires=T0 + 100, **changes):
        value = {"version": VERSION, "environment": "test", "event_id": f"event_demo_{sequence}",
                 "subscription": SUB, "plan": PLAN, "currency": "NGN", "amount_minor": 150_000,
                 "sequence": sequence, "state": state, "occurred_at": starts, "valid_until": expires}
        return json.dumps(value | changes).encode("utf-8")

    def sign(self, raw):
        return hmac.digest(self.key, SIGNING_DOMAIN + raw, "sha256").hex()

    def apply(self, ledger, body, now=T0 + 200):
        return ledger.apply(body, self.sign(body), now=now)

    def test_default_deny_and_foreign_db_refusal(self):
        with self.assertRaises(FixtureError):
            self.instance(sandbox_confirmed=False)
        self.assertFalse(self.path.exists())
        with sqlite3.connect(self.path) as db:
            db.execute("CREATE TABLE unrelated(data TEXT)")
        self.path.chmod(0o600)
        before = hashlib.sha256(self.path.read_bytes()).hexdigest()
        with self.assertRaises(FixtureError):
            self.instance()
        self.assertEqual(before, hashlib.sha256(self.path.read_bytes()).hexdigest())

    def test_exact_signature_and_environment_mapping_and_input_limits(self):
        ledger = self.instance()
        raw = self.payload()
        signature = self.sign(raw)
        with self.assertRaisesRegex(FixtureError, "signature"):
            ledger.apply(raw + b" ", signature, now=T0 + 200)
        for changes in ({"environment": "live"}, {"account": OTHER}, {"plan": "plan_demo_unapproved"},
                        {"subscription": "subscription_demo_unbound"}, {"currency": "USD"},
                        {"amount_minor": True}, {"amount_minor": 150_001}, {"sequence": True},
                        {"valid_until": T0 + MAX_PERIOD + 1}, {"occurred_at": T0 + 300}):
            with self.assertRaises(FixtureError):
                self.apply(ledger, json.dumps(json.loads(self.payload()) | changes).encode("utf-8"))
        with self.assertRaises(FixtureError):
            self.apply(ledger, self.payload()[:-1] + b', "amount_minor": 150000}')
        with self.assertRaises(FixtureError):
            self.apply(ledger, b" " * 4097)
        self.assertEqual(Access("unsubscribed", False), ledger.access(ACCOUNT, now=T0))
        self.assertEqual("accepted", ledger.apply(raw, signature, now=T0))

    def test_active_expired_suspended_and_renewed_across_restart(self):
        ledger = self.instance()
        self.assertEqual("accepted", self.apply(ledger, self.payload()))
        restarted = self.instance()
        self.assertEqual(Access("active", True), restarted.access(ACCOUNT, now=T0 + 99))
        self.assertEqual(Access("expired", False), restarted.access(ACCOUNT, now=T0 + 100))
        self.assertEqual(Access("unsubscribed", False), restarted.access(OTHER, now=T0))
        self.assertEqual("accepted", self.apply(restarted, self.payload(2, "suspended", T0 + 120, T0 + 100)))
        self.assertEqual(Access("suspended", False), self.instance().access(ACCOUNT, now=T0 + 121))
        self.assertEqual("accepted", self.apply(restarted, self.payload(3, "expired", T0 + 140, T0 + 100)))
        self.assertEqual(Access("expired", False), self.instance().access(ACCOUNT, now=T0 + 141))
        self.assertEqual("accepted", self.apply(restarted, self.payload(4, "active", T0 + 155, T0 + 175)))
        self.assertEqual(Access("active", True), self.instance().access(ACCOUNT, now=T0 + 156))
        self.assertTrue(self.instance().access(OTHER, now=T0).sports_only)

    def test_order_idempotency_and_conflict_after_restart(self):
        first = self.payload()
        second = self.payload(2, "suspended", T0 + 10, T0 + 100)
        ledger = self.instance()
        with self.assertRaisesRegex(FixtureError, "Out-of-order"):
            self.apply(ledger, second)
        self.assertEqual("accepted", self.apply(ledger, first))
        with ThreadPoolExecutor(max_workers=4) as pool:
            decisions = list(pool.map(lambda _: self.apply(self.instance(), second), range(4)))
        self.assertCountEqual(["accepted", "duplicate", "duplicate", "duplicate"], decisions)
        self.assertEqual("duplicate", self.apply(self.instance(), first))
        with self.assertRaisesRegex(FixtureError, "Conflicting"):
            self.apply(self.instance(), first + b" ")
        with self.assertRaisesRegex(FixtureError, "Out-of-order"):
            self.apply(self.instance(), self.payload(3, starts=T0 + 5))
        self.assertEqual(Access("suspended", False), self.instance().access(ACCOUNT, now=T0 + 11))

    def test_receipt_insert_failure_rolls_back_entitlement(self):
        ledger = self.instance()
        with sqlite3.connect(self.path) as db:
            db.execute("CREATE TRIGGER fail_receipt BEFORE INSERT ON fixture_receipt "
                       "BEGIN SELECT RAISE(ABORT,'injected fixture failure'); END")
        with self.assertRaises(sqlite3.IntegrityError):
            self.apply(ledger, self.payload())
        self.assertEqual(Access("unsubscribed", False), self.instance().access(ACCOUNT, now=T0))
        with sqlite3.connect(self.path) as db:
            self.assertEqual((0,), db.execute("SELECT COUNT(*) FROM fixture_receipt").fetchone())
            self.assertEqual((0,), db.execute("SELECT COUNT(*) FROM fixture_subscription").fetchone())
            db.execute("DROP TRIGGER fail_receipt")
        self.assertEqual("accepted", self.apply(self.instance(), self.payload()))

    def test_store_binds_operator_mapping_and_refuses_shared_storage(self):
        self.instance()
        self.plans = {SUB: DemoPlan(OTHER, PLAN, "NGN", 150_000)}
        with self.assertRaisesRegex(FixtureError, "different operator mapping"):
            self.instance()
        self.root.chmod(0o755)
        with self.assertRaisesRegex(FixtureError, "private fixture directory"):
            self.instance()
