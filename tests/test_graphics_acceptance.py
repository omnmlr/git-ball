"""Exercise actual local renderer entry points from a clean acceptance run."""

import json
from pathlib import Path
import subprocess
import sys
import tempfile
from unittest import TestCase


class RelayGraphicsAcceptanceTest(TestCase):
    def run_check(self, *args):
        return subprocess.run([sys.executable, "-m", "graphics.acceptance", *args],
                              capture_output=True, check=False, encoding="utf-8", timeout=45)

    def test_four_synthetic_roles_and_explicit_archive_skip(self):
        result = self.run_check()
        self.assertEqual(result.returncode, 0, result.stderr)
        report = json.loads(result.stdout)
        graphics = report["graphics"]
        self.assertEqual(set(graphics), {"full_time", "goal", "lineup", "standings", "comparison"})
        self.assertEqual(report["legacy_default_control"], "passed")
        for role in ("full_time", "goal", "lineup", "standings"):
            self.assertEqual(graphics[role], {"status": "passed", "source": "synthetic", "png_widths": []})
        self.assertEqual(graphics["comparison"]["status"], "skipped")
        self.assertIn("not visual or live-client", report["scope"])

    def test_supplied_bad_rollup_never_qualifies_or_silently_skips(self):
        with tempfile.TemporaryDirectory() as directory:
            bad = Path(directory) / "not-an-authoritative-rollup.json"
            bad.write_text("{}", encoding="utf-8")
            result = self.run_check("--player-rollup", str(bad))
        self.assertEqual(result.returncode, 2)
        self.assertEqual(result.stdout, "")
        self.assertIn("comparison:", result.stderr)
