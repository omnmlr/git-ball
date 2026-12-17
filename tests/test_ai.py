from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from datetime import date
from pathlib import Path
import sqlite3
import tempfile
import unittest
from unittest.mock import Mock, patch

from gitball_ai import (ChatCompletion, DailyQuota, Evidence,
                        answer_with_optional_ranking, grounded_answer)


class AiTestCase(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.quota = DailyQuota(Path(temporary.name) / "quota.db", 1)
        self.evidence = Evidence("e1", "Home side won by two goals.", "https://example.org/matches/1")
        self.provider = Mock(return_value="e1")
        self.consent = dict(operator_enabled=True, user_opt_in=True, public_evidence=True)


class GroundingTests(AiTestCase):
    def answer(self, evidence=None, **overrides):
        return grounded_answer("Which side won?", [self.evidence] if evidence is None else evidence,
                               self.provider, self.quota, **(self.consent | overrides))

    def test_all_three_gates_and_no_evidence(self):
        for flag in self.consent:
            self.assertIsNone(self.answer(**{flag: False}))
        self.assertIsNone(self.answer([]))
        self.provider.assert_not_called()

    def test_exact_evidence_and_durable_attempt_cap(self):
        self.assertIs(self.answer(), self.evidence)
        self.quota = DailyQuota(self.quota.path, 1)
        self.assertIsNone(self.answer())
        self.provider.assert_called_once()

    def test_invented_fact_refused(self):
        self.provider.return_value = "e1\nThe away side actually won"
        self.assertIsNone(self.answer())

    def test_network_failure_still_uses_attempt(self):
        self.provider.side_effect = TimeoutError
        self.assertIsNone(self.answer())
        self.assertIsNone(self.answer())
        self.provider.assert_called_once()

    def test_atomic_cap_and_daily_reset(self):
        with ThreadPoolExecutor(8) as pool:
            results = list(pool.map(lambda _: self.quota.take(date(2026, 12, 17)), range(32)))
        self.assertEqual(sum(results), 1)
        self.assertTrue(self.quota.take(date(2026, 12, 18)))

    def test_paid_routing_denied(self):
        with self.assertRaises(ValueError):
            ChatCompletion("openrouter-free", "openrouter/auto", "fake")
        self.assertEqual(ChatCompletion("local", "test").url,
                         "http://127.0.0.1:11434/v1/chat/completions")


class ScopedQuotaTests(AiTestCase):
    def setUp(self):
        super().setUp()
        self.day = date(2026, 12, 17)
        self.key = b"test-only-metering-secret-32-bytes+"

    def test_actor_failures_do_not_steal_shared_capacity(self):
        shared = DailyQuota(self.quota.path, 3)
        alice = shared.for_actor("telegram:alice", secret=self.key, maximum=1)
        bob = shared.for_actor("telegram:bob", secret=self.key, maximum=2)
        self.assertTrue(alice.take(self.day))
        self.assertFalse(alice.take(self.day))
        self.assertTrue(bob.take(self.day))
        self.assertTrue(shared.take(self.day))
        self.assertFalse(bob.take(self.day))
        self.assertTrue(bob.take(date(2026, 12, 18)))
        self.assertNotIn(b"telegram:alice", self.quota.path.read_bytes())
        self.assertNotIn(self.key, self.quota.path.read_bytes())

    def test_scoped_admission_is_atomic_across_instances(self):
        def take(index):
            quota = DailyQuota(self.quota.path, 5).for_actor(
                f"whatsapp:test:{index % 2}", secret=self.key, maximum=2)
            return quota.take(self.day)
        with ThreadPoolExecutor(8) as pool:
            self.assertEqual(sum(pool.map(take, range(32))), 4)
        self.assertTrue(DailyQuota(self.quota.path, 5).take(self.day))
        self.assertFalse(DailyQuota(self.quota.path, 5).take(self.day))

    def test_persistent_writer_lock_denies_without_consuming_either_budget(self):
        shared = DailyQuota(self.quota.path, 2)
        actor = shared.for_actor("local:example", secret=self.key, maximum=1)
        with closing(sqlite3.connect(self.quota.path)) as competing:
            competing.execute("BEGIN IMMEDIATE")
            with patch("gitball_ai.SQLITE_BUSY_TIMEOUT", 0.02):
                self.assertFalse(actor.take(self.day))
            competing.rollback()
        self.assertTrue(actor.take(self.day))
        self.assertFalse(actor.take(self.day))
        self.assertTrue(shared.take(self.day))
        self.assertFalse(shared.take(self.day))

    def test_rejected_config_fails_before_creating_database(self):
        for identity, key, limit in (("", self.key, 1), ("platform:id", b"bad", 1),
                                     ("platform:id", self.key, True),
                                     ("platform:id", self.key, 2)):
            with self.assertRaises(ValueError):
                self.quota.for_actor(identity, secret=key, maximum=limit)
        self.assertFalse(self.quota.path.exists())

    def test_deterministic_answer_still_works_after_ai_quota_exhaustion(self):
        quota = self.quota.for_actor("local:test", secret=self.key, maximum=1)
        kwargs = dict(question="Which side won?", candidates=[self.evidence],
                      provider=self.provider, quota=quota, **self.consent)
        self.assertIs(answer_with_optional_ranking(
            deterministic_answer=lambda: None, **kwargs), self.evidence)
        self.assertEqual(answer_with_optional_ranking(
            deterministic_answer=lambda: "Fixture details", **kwargs), "Fixture details")
        self.assertIsNone(answer_with_optional_ranking(
            deterministic_answer=lambda: None, **kwargs))
        self.provider.assert_called_once()
