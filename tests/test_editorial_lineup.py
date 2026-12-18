import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
import xml.etree.ElementTree as ET

from graphics.design_preview import validate_master

ROOT = Path(__file__).resolve().parents[1]
PITCH = ROOT / "design" / "templates" / "lineup-pitch-demo.json"
ROSTER = ROOT / "design" / "templates" / "lineup-roster-demo.json"
SVG = "{http://www.w3.org/2000/svg}"


class EditorialLineupTest(unittest.TestCase):
    def cli(self, path, *flags, script=False):
        launcher = ["design/templates/lineup-master.py"] if script else ["-m", "graphics.editorial_lineup"]
        return subprocess.run([sys.executable, *launcher, str(path), *flags],
                              cwd=ROOT, capture_output=True, timeout=10, check=False)

    def inspect_svg(self, result):
        self.assertEqual(result.returncode, 0, result.stderr)
        svg, w, h = validate_master(result.stdout)
        self.assertEqual((w, h), (1080, 1350))
        return ET.fromstring(svg)

    def test_actual_two_theme_cli_and_existing_reference_command(self):
        dark = self.cli(PITCH, "--theme", "dark")
        svg = self.inspect_svg(dark)
        self.assertEqual(self.cli(PITCH, "--theme", "dark", script=True).stdout, dark.stdout)
        visible = [el.text for el in svg.iter(SVG + "text")]
        self.assertIn("4-3-3", visible)
        self.assertIn("Formation schematic", visible)
        self.assertIn("DEMO", visible)
        text = self.cli(PITCH, "--text")
        self.assertIn(b"Halima Ogbuehi-Nwankwo", text.stdout)
        self.assertIn(b"Schematic, not tracked positions", text.stdout)
        light = self.inspect_svg(self.cli(ROSTER, "--theme", "light"))
        self.assertIn("No positions shown", [el.text for el in light.iter(SVG + "text")])
        self.assertIsNotNone(svg.find(f".//{SVG}linearGradient[@id='lineup-night']"))
        self.assertIsNotNone(svg.find(f".//{SVG}clipPath[@id='formation-boundary']"))
        self.assertIsNone(light.find(f".//{SVG}clipPath[@id='formation-boundary']"))
        self.assertIsNone(light.find(f".//{SVG}linearGradient[@id='lineup-night']"))
        self.assertIn("Formation not verified", light.find(SVG + "desc").text)

    def test_unverified_source_does_not_render_claimed_rows_and_full_names_are_retained(self):
        data = json.loads(PITCH.read_text())
        data.update(formation_confirmed=False)
        with tempfile.TemporaryDirectory() as d:
            path = Path(d) / "unverified.json"
            path.write_text(json.dumps(data))
            root = self.inspect_svg(self.cli(path))
            desc = root.find(SVG + "desc").text
            self.assertNotIn("4-3-3", desc)
            self.assertNotIn("Formation source:", desc)
            self.assertIn("Halima Ogbuehi-Nwankwo", desc)
            self.assertNotIn("4-3-3", [el.text for el in root.iter(SVG + "text")])

    def test_non_demo_requires_provenance_and_rejects_bad_positions(self):
        original = json.loads(PITCH.read_text())
        valid = {**original, "sample": False, "source_ref": "Authorized match record A1",
                 "reuse_basis": "Operator supplied this roster for a private review"}
        bad_number = [{"number": True, "name": "Another name", "row": 0}, *valid["starters"][1:]]
        bad_lane = [{**valid["starters"][0], "row": 2}, *valid["starters"][1:]]
        duplicate = [valid["starters"][0], {**valid["starters"][1], "number": 1}, *valid["starters"][2:]]
        cases = (
            {**original, "sample": False}, {**valid, "formation_source": ""},
            {**valid, "starters": bad_number}, {**valid, "starters": bad_lane},
            {**valid, "starters": duplicate}, {**valid, "starters": valid["starters"][:10]},
        )
        with tempfile.TemporaryDirectory() as d:
            path = Path(d) / "lineup.json"
            path.write_text(json.dumps(valid))
            text = self.cli(path, "--text")
            self.assertEqual(text.returncode, 0, text.stderr)
            self.assertIn(b"Source reference: Authorized match record A1", text.stdout)
            self.assertIn(b"Operator-supplied reuse basis:", text.stdout)
            for i, data in enumerate(cases):
                with self.subTest(i=i):
                    path.write_text(json.dumps(data))
                    result = self.cli(path)
                    self.assertEqual(result.returncode, 2, result.stderr)
                    self.assertEqual(result.stdout, b"")
