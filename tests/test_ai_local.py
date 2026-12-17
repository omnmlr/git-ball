from contextlib import redirect_stderr, redirect_stdout
from datetime import datetime, timezone
import io
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import Mock
from urllib.error import HTTPError

from gitball_ai import DailyQuota, Evidence
from gitball_ai_local import LocalAISettings, answer_local


FAKE_KEY = "local-test-placeholder-not-a-key"


class LocalAI(unittest.TestCase):
    def setUp(self):
        t = tempfile.TemporaryDirectory()
        self.addCleanup(t.cleanup)
        self.root = Path(t.name)
        self.quota = DailyQuota(self.root / "meter.db", 3)
        self.ref = {"kind": "env", "name": "GITBALL_AI_KEY_TEST"}
        self.mapping = {"mode": "minimal-ai", "provider": "openrouter-free",
                        "model": "openrouter/free", "credential": self.ref}
        self.evidence = Evidence("answer", "Finished 1–0.", "https://example.org/result")
        self.provider = Mock(return_value="answer")
        self.factory = Mock(return_value=self.provider)
        self.env = {self.ref["name"]: FAKE_KEY}

    def respond(self, settings=None, **overrides):
        options = dict(question="Which result?", candidates=[self.evidence],
                       settings=LocalAISettings.parse(self.mapping) if settings is None else settings,
                       quota=self.quota, deterministic_answer=lambda: None,
                       operator_enabled=True, user_opt_in=True, public_evidence=True,
                       remote_opt_in=True, provider_factory=self.factory,
                       credential_root=self.root, environ=self.env)
        return answer_local(**(options | overrides))

    def test_literal_keys_and_unapproved_providers_models_are_rejected(self):
        for bad in (
            {"api_key": FAKE_KEY}, self.mapping | {"credential": FAKE_KEY},
            self.mapping | {"provider": "other"}, self.mapping | {"model": "openrouter/auto"},
            self.mapping | {"mode": "full-ai"}, self.mapping | {"mode": "sports-only"},
            self.mapping | {"credential": {"kind": "env", "name": "AWS_SECRET_ACCESS_KEY"}},
            self.mapping | {"credential": {"kind": "file", "name": "../../other-token"}},
        ):
            with self.assertRaises(ValueError) as caught:
                LocalAISettings.parse(bad)
            self.assertNotIn(FAKE_KEY, str(caught.exception))
        self.factory.assert_not_called()
        self.assertFalse(self.quota.path.exists())

    def test_deterministic_first_and_explicit_consent(self):
        known = self.respond(deterministic_answer=lambda: "Today: 18:00")
        self.assertEqual(known, "Today: 18:00")
        for gate in ("operator_enabled", "user_opt_in", "public_evidence", "remote_opt_in"):
            self.assertIsNone(self.respond(**{gate: False}))
            self.assertIsNone(self.respond(**{gate: "yes"}))
        self.assertIsNone(self.respond(LocalAISettings.parse()))
        self.factory.assert_not_called()
        self.assertFalse(self.quota.path.exists())

    def test_env_is_resolved_each_call_rotation_and_removal(self):
        self.assertIs(self.respond(), self.evidence)
        self.factory.assert_called_with("openrouter-free", "openrouter/free", FAKE_KEY)
        self.env[self.ref["name"]] = FAKE_KEY + "-next"
        self.assertIs(self.respond(), self.evidence)
        self.factory.assert_called_with("openrouter-free", "openrouter/free", FAKE_KEY + "-next")
        del self.env[self.ref["name"]]
        self.assertIsNone(self.respond())
        self.assertEqual(self.factory.call_count, 2)
        self.assertNotIn(FAKE_KEY, repr(LocalAISettings.parse(self.mapping)))
        self.assertTrue(self.quota.take(datetime.now(timezone.utc).date()))
        self.assertFalse(self.quota.take(datetime.now(timezone.utc).date()))

    @unittest.skipUnless(os.name == "posix", "Private file guard uses POSIX descriptors")
    def test_file_revoke_and_reject_symlink_hardlink_fifo_and_insecure_permissions(self):
        local_map = self.mapping | {"credential": {"kind": "file", "name": "router.test"}}
        settings = LocalAISettings.parse(local_map)
        good = self.root / "router.test"
        good.write_text(FAKE_KEY + "\n", encoding="ascii")
        good.chmod(0o640)
        self.assertIsNone(self.respond(settings))
        good.chmod(0o600)
        alias_root = self.root / "link-to-parent"
        alias_root.symlink_to(self.root, target_is_directory=True)
        self.assertIsNone(self.respond(settings, credential_root=alias_root))
        self.root.chmod(0o755)
        self.assertIsNone(self.respond(settings))
        self.root.chmod(0o700)
        self.assertIs(self.respond(settings), self.evidence)
        hard = self.root / "hard"
        os.link(good, hard)
        self.assertIsNone(self.respond(settings))
        hard.unlink()
        good.rename(self.root / "revoked")
        self.assertIsNone(self.respond(settings))
        good.symlink_to(self.root / "revoked")
        self.assertIsNone(self.respond(settings))
        good.unlink()
        os.mkfifo(good, mode=0o600)
        self.assertIsNone(self.respond(settings))
        self.factory.assert_called_once()

    def test_rejected_or_exhausted_key_does_not_break_sports(self):
        for code in (401, 402, 429):
            self.provider.side_effect = HTTPError("https://example.org", code, FAKE_KEY, None, None)
            with redirect_stdout(io.StringIO()) as out, redirect_stderr(io.StringIO()) as err:
                self.assertIsNone(self.respond())
            self.assertEqual(out.getvalue() + err.getvalue(), "")
        self.provider.side_effect = None
        self.assertIsNone(self.respond())
        self.assertEqual(self.provider.call_count, 3)
        self.assertEqual(self.respond(deterministic_answer=lambda: "Full time: 2–1"), "Full time: 2–1")
        self.assertEqual(self.provider.call_count, 3)

    def test_local_model_uses_operator_allowlist_and_no_key(self):
        model = LocalAISettings.parse({"mode": "full-ai", "provider": "local", "model": "sports-test:v1"})
        self.assertIsNone(self.respond(model, approved_local_models=("sports-test:v1",)))
        self.assertIsNone(self.respond(model, approved_local_models=("sports-test:v1",),
                                       offline_ollama_attested="yes"))
        self.assertEqual(self.respond(model, deterministic_answer=lambda: "Full time"), "Full time")
        self.assertIsNone(self.respond(model, approved_local_models=("another",),
                                       offline_ollama_attested=True))
        self.assertIsNone(self.respond(model, approved_local_models="sports-test:v1-and-other",
                                       offline_ollama_attested=True))
        self.assertIs(self.respond(model, approved_local_models=("sports-test:v1",),
                                   offline_ollama_attested=True, remote_opt_in=False), self.evidence)
        self.factory.assert_called_once_with("local", "sports-test:v1", None)


    def test_recognizable_cloud_only_refs_rejected(self):
        for model in ("gpt-oss:120b-cloud", "family:cloud", "CLOUD/model",
                      "registry.example.cloud/model", "https://example.test/model"):
            with self.assertRaises(ValueError):
                LocalAISettings.parse({"mode": "minimal-ai", "provider": "local", "model": model})
