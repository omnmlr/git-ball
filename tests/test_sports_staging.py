"""Check the actual isolated sports staging operator entry point."""
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest


ROOT = Path(__file__).resolve().parents[1]
SCRIPT = "deploy/stage-sports.py"


class SportsStagingTest(unittest.TestCase):
    def run_gate(self, root=ROOT):
        return subprocess.run(
            [sys.executable, str(root / SCRIPT)], cwd=root,
            env={**os.environ, "PYTHONPATH": str(ROOT), "GITBALL_QUOTA_KEY": "unused staging canary"},
            check=False, timeout=12, capture_output=True, text=True,
        )

    def test_real_recipe_stages_default_cli_and_gateway_without_services(self):
        result = self.run_gate()
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(json.loads(result.stdout)["passed"],
                         ["default snapshot fixture", "addressed snapshot table", "group silence",
                          "private favorites off", "unconfigured viewing", "empty local follow list"])
        self.assertIn("Docker build or base image", json.loads(result.stdout)["not_verified"])

    def test_missing_only_in_copy_is_detected_despite_full_checkout_pythonpath(self):
        for module in ("football_analytics.py", "gitball_preferences.py"):
            with self.subTest(module=module):
                self.check_missing_module(module)

    def check_missing_module(self, module):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "deploy").mkdir()
            for f in ROOT.glob("*.py"):
                shutil.copyfile(f, root / f.name)
            shutil.copytree(ROOT / "examples", root / "examples")
            shutil.copyfile(ROOT / SCRIPT, root / SCRIPT)
            recipe = (ROOT / "deploy/Dockerfile.sports").read_text()
            (root / "deploy/Dockerfile.sports").write_text(recipe.replace(module + " ", ""))
            result = self.run_gate(root)
            self.assertEqual(result.returncode, 2)
            self.assertFalse(result.stdout)
            self.assertIn("Staged entry point failed: gitball_gateway.py", result.stderr)

    def test_unexpected_recipe_instruction_fails_closed(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "deploy").mkdir()
            shutil.copyfile(ROOT / SCRIPT, root / SCRIPT)
            recipe = (ROOT / "deploy/Dockerfile.sports").read_text()
            (root / "deploy/Dockerfile.sports").write_text(recipe + "\nEXPOSE 8991\n")
            result = self.run_gate(root)
            self.assertEqual(result.returncode, 2)
            self.assertFalse(result.stdout)
            self.assertIn("review its offline staging contract", result.stderr)
