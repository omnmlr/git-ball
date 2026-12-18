import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
import xml.etree.ElementTree as ET

from graphics.design_preview import validate_master

ROOT = Path(__file__).resolve().parents[1]
DEMO = ROOT / "graphics" / "samples"
SVG = "{http://www.w3.org/2000/svg}"


class EditorialGoalTest(unittest.TestCase):
    def call(self, filename, *, theme="dark", out="svg"):
        return subprocess.run([sys.executable, "-m", "graphics.editorial_goal", str(filename),
                               "--theme", theme, "--format", out],
                              cwd=ROOT, capture_output=True, timeout=12, check=False)

    def svg(self, result):
        self.assertEqual(result.returncode, 0, result.stderr.decode())
        svg, width, height = validate_master(result.stdout)
        self.assertEqual((width, height), (720, 840))
        return ET.fromstring(svg)

    def test_dark_exact_scorer_minute_and_score_after_goal(self):
        file = DEMO / "editorial-goal-timed.json"
        root = self.svg(self.call(file))
        visible = [node.text for node in root.iter(SVG + "text")]
        for label in ("90+8′", "SCORE AFTER GOAL", "0 – 1", "Not live", "DEMO · SYNTHETIC"):
            self.assertIn(label, visible)
        self.assertIn("Chukwudumebi-Okafor", " ".join(visible))
        text = self.call(file, out="text")
        self.assertEqual(text.returncode, 0, text.stderr)
        self.assertIn("Adaeze M. Chukwudumebi-Okafor".encode(), text.stdout)
        self.assertIn("Score after goal: Harbour City 0–1 Northbridge".encode(), text.stdout)
        self.assertIn(b"Scorer/minute source:", text.stdout)
        self.assertIn(b"Not live", text.stdout)

    def test_light_preserves_teams_without_inventing_minute_or_scorer(self):
        root = self.svg(self.call(DEMO / "editorial-goal-unknown.json", theme="light"))
        visible = [node.text for node in root.iter(SVG + "text")]
        self.assertIn("Scorer unavailable", visible)
        self.assertTrue(all("′" not in text for text in visible))
        self.assertIn("Westborough United Sporting Club", root.find(SVG + "title").text)
        self.assertIn("1 – 0", visible)

    def test_rejects_same_fixture_correction_incoherent_and_unbound_details(self):
        template = json.loads((DEMO / "editorial-goal-unknown.json").read_text())
        full = json.loads((ROOT / "examples" / "match-events-demo.json").read_text())
        template_details = json.loads((DEMO / "editorial-goal-timed.json").read_text())
        cases = (
            {**template, "target_sequence": 1},
            {**template, "events": full[:3]},
            {**template, "events": full[1:2]},
            {**template, "events": [full[0], {**full[1], "score": [0, 1]}]},
            {**template, "events": [full[0], {**full[1], "match_id": "unrelated"}]},
            {**template_details, "details": {**template_details["details"], "source_ref": "unrelated"}},
            {**template_details, "details": {**template_details["details"], "minute": "67+8"}},
            {**template, "events": [*template["events"], template["events"][-1]]},
        )
        with tempfile.TemporaryDirectory() as directory:
            for i, case in enumerate(cases):
                with self.subTest(i=i):
                    temporary = Path(directory) / "fixture.json"
                    temporary.write_text(json.dumps(case))
                    result = self.call(temporary)
                    self.assertEqual(result.returncode, 2, result.stderr)
                    self.assertEqual(result.stdout, b"")
