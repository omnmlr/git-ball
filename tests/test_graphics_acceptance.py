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

    def test_full_time_score_must_be_in_the_visible_score_slots(self):
        from graphics.acceptance import Case, _svg

        case = Case("full_time", "synthetic", (), (), (826, 837), "Full time", ("Not live",), ())
        # Date, accessible title, and a different text element contain both digits.
        # None of them can stand in for the visible score labels.
        svg = ('<svg xmlns="http://www.w3.org/2000/svg" width="826" height="837" '
               'viewBox="0 0 826 837" role="img" aria-labelledby="title desc">'
               '<title id="title">Full time 2–1</title><desc id="desc">Not live</desc>'
               '<text>2025-05-21</text><text id="other">2–1</text>'
               '<text id="home-score">7</text><text id="away-score">1</text></svg>')
        with self.assertRaisesRegex(ValueError, "expected visible home-score=2"):
            _svg(case, svg, "Not live")
        _svg(case, svg.replace('home-score">7', 'home-score">2'), "Not live")
