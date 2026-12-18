"""Editorial opt-in exercises the unchanged archive selector in real child processes."""
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
import xml.etree.ElementTree as ET

from graphics.design_preview import validate_master


ROOT = Path(__file__).resolve().parents[1]
SVG = "{http://www.w3.org/2000/svg}"
HOME = "Riverside Athletic & Football Club"
AWAY = "Westborough United Sporting Club"


class EditorialResultTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.path = Path(self.tmp.name) / "archive.json"

    def execute(self, *, style=None, form="svg", score=(10, 2), synthetic=False, order=None, observation=None):
        match = {"date": "2026-01-05", "team1": HOME, "team2": AWAY,
                 "score": {"ft": list(score)}}
        self.path.write_text(json.dumps({"name": "City Cup", "matches": [match]}))
        command = [sys.executable, "-m", "graphics.archive_result", "--data", str(self.path),
                   "--source", "Official report & archive", "--competition", "City Cup", "--as-of", "2026-01-06T12:00:00Z",
                   "--date", "2026-01-05", "--home", (order or (HOME, AWAY))[0],
                   "--away", (order or (HOME, AWAY))[1], "--format", form]
        if style:
            command += ["--style", style]
        if synthetic:
            command += ["--synthetic"]
        if observation:
            command += ["--observed-at", observation]
        return subprocess.run(command, cwd=ROOT, capture_output=True, check=False, timeout=12)

    def parse(self, result):
        self.assertEqual(result.returncode, 0, result.stderr.decode())
        svg, width, height = validate_master(result.stdout)
        self.assertEqual((width, height), (720, 756))
        parsed = ET.fromstring(svg)
        visible = [node.text for node in parsed.iter(SVG + "text")]
        return parsed, visible

    def test_real_cli_opt_in_dark_light_and_unknown_scorers(self):
        for style in ("editorial-light", "editorial-dark"):
            with self.subTest(style=style):
                root, visible = self.parse(self.execute(style=style))
                self.assertEqual(root.find(SVG + "title").text, f"Full time: {HOME} 10–2 {AWAY}")
                self.assertIn("10", visible)
                self.assertIn("2", visible)
                self.assertIn("Source: Official report & archive", visible)
                self.assertIn("Not live", visible)
                self.assertNotIn("…", "".join(visible))
                self.assertIn("Scorers unavailable.", visible)
                self.assertTrue(any(node.get("transform") == "translate(42 20) scale(.67)"
                                    for node in root.iter(SVG + "g")))
                self.assertFalse(any(node.tag.endswith("image") or node.get("href") for node in root.iter()))

    def test_zero_and_synthetic_snapshot_have_distinct_qualification(self):
        _, visible = self.parse(self.execute(style="editorial-light", score=(0, 0), synthetic=True))
        self.assertIn("DEMO · SYNTHETIC", visible)
        self.assertIn("Goalless at full time.", visible)
        _, seen = self.parse(self.execute(style="editorial-dark", observation="2026-01-05T22:30:00Z"))
        self.assertIn("SNAPSHOT · NOT LIVE", seen)
        self.assertIn("Observed 2026-01-05 22:30 UTC", seen)

    def test_svg_default_and_text_json_fallback_are_unchanged(self):
        default, explicit = self.execute(), self.execute(style="legacy")
        self.assertEqual(default.returncode, 0, default.stderr)
        self.assertEqual(default.stdout, explicit.stdout)
        self.assertIn(b'width="750"', default.stdout)
        for form in ("text", "json"):
            legacy, editorial = self.execute(form=form), self.execute(style="editorial-light", form=form)
            self.assertEqual(legacy.returncode, 0, legacy.stderr)
            self.assertEqual(editorial.returncode, 0, editorial.stderr)
            self.assertEqual(legacy.stdout, editorial.stdout)
        mismatch = self.execute(style="editorial-dark", order=(AWAY, HOME))
        self.assertEqual(mismatch.returncode, 2)
        self.assertEqual(mismatch.stdout, b"")
