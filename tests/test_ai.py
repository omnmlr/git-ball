from concurrent.futures import ThreadPoolExecutor
from datetime import date
from pathlib import Path
import tempfile
import unittest
from unittest.mock import Mock

from gitball_ai import ChatCompletion, DailyQuota, Evidence, grounded_answer


class GroundingTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.quota = DailyQuota(Path(temporary.name) / "quota.db", 1)
        self.evidence = Evidence("e1", "Home side won by two goals.", "https://example.org/matches/1")
        self.provider = Mock(return_value="e1")
        self.consent = dict(operator_enabled=True, user_opt_in=True, public_evidence=True)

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
