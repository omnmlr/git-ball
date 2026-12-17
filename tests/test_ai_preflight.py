"""Exercise AI preflight through the operator's real command with fake config."""
import json
import os
from pathlib import Path
import subprocess
import sys
import unittest


ROOT = Path(__file__).resolve().parents[1]
REF = "GITBALL_AI_KEY_PREFLIGHT_CANARY"
VALUE = "fixture-not-a-real-key"
MODEL = "a-custom-local-model"


class Preflight(unittest.TestCase):
    def run_cli(self, raw, args=(), env=None):
        return subprocess.run(
            [sys.executable, "-m", "gitball_ai_preflight", *args], cwd=ROOT,
            input=raw, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
            env=dict(os.environ if env is None else env),
            timeout=5, check=False,
        )

    def test_configs_are_static_and_never_echo_model_or_credential_reference(self):
        records = [
            ({}, "sports-only", None, None, []),
            ({"mode": "full-ai", "provider": "local", "model": MODEL}, "full-ai", "local", None,
             ["operator-verified-offline-ollama", "operator-approved-model"]),
            ({"mode": "minimal-ai", "provider": "openrouter-free", "model": "openrouter/free",
              "credential": {"kind": "env", "name": REF}}, "minimal-ai", "openrouter-free", "env",
             ["per-request-remote-consent", "available-valid-credential"]),
            ({"mode": "minimal-ai", "provider": "openrouter-free", "model": "openrouter/free",
              "credential": {"kind": "file", "name": VALUE}}, "minimal-ai", "openrouter-free", "file",
             ["available-valid-credential"]),
        ]
        for config, mode, provider, kind, prerequisites in records:
            with self.subTest(mode=mode, kind=kind):
                payload = json.dumps(config).encode()
                absent = self.run_cli(payload, env={})
                present = self.run_cli(payload, env={REF: VALUE})
                self.assertEqual(absent.returncode, 0, absent.stderr)
                self.assertEqual(present.returncode, 0, present.stderr)
                self.assertEqual(absent.stdout, present.stdout)
                self.assertEqual(present.stderr, b"")
                for item in (REF, VALUE, MODEL):
                    self.assertNotIn(item.encode(), present.stdout)
                report = json.loads(present.stdout)
                self.assertIs(report["configuration_valid"], True)
                self.assertEqual((report["mode"], report["provider"], report["credential_reference_kind"]),
                                 (mode, provider, kind))
                self.assertIs(report["credentials_checked"], False)
                self.assertIs(report["network_checked"], False)
                self.assertEqual(bool(report["runtime_prerequisites_not_checked"]), bool(prerequisites))
                for prerequisite in prerequisites:
                    self.assertIn(prerequisite, report["runtime_prerequisites_not_checked"])

    def test_rejects_invalid_input_without_leaking_it(self):
        for body in (
            b"null", b"[]", b"\xff", b"{}" + b" " * 4096,
            b'{"mode":"sports-only","mode":"sports-only"}',
            b'{"credential":{"kind":"env","name":"one","name":"two"}}',
            json.dumps({"credential": VALUE}).encode(),
            b'{"mode":"minimal-ai","provider":"local","model":"unsafe:cloud"}',
        ):
            with self.subTest(body=body[:45]):
                run = self.run_cli(body)
                self.assertEqual(run.returncode, 2)
                self.assertEqual(run.stdout, b"")
                self.assertNotIn(VALUE.encode(), run.stderr)
                self.assertNotIn(b"Traceback", run.stderr)
        invalid_arg = self.run_cli(b"{}", args=(VALUE,))
        self.assertEqual(invalid_arg.returncode, 2)
        self.assertNotIn(VALUE.encode(), invalid_arg.stderr)
