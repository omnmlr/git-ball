"""Offline operator-path tests for Relay snapshot standings artwork."""

from pathlib import Path
import json
import subprocess
import sys
from tempfile import TemporaryDirectory
from unittest import TestCase
from xml.etree import ElementTree as ET

NS = {"s": "http://www.w3.org/2000/svg"}


class StandingsCardTest(TestCase):
    def run_card(self, data, *more):
        with TemporaryDirectory() as temp:
            archive = Path(temp) / "archive.json"
            archive.write_text(json.dumps({"matches": data}), encoding="utf-8")
            return subprocess.run(
                [sys.executable, "-m", "graphics.standings_card", "--data", str(archive),
                 "--source", "Licensed & tested archive", "--competition", "Test League",
                 "--as-of", "2025-05-26T00:00:00Z", "--through", "2025-05-25", *more],
                capture_output=True, check=False, text=True, timeout=15,
            )

    def test_cli_keeps_order_exact_names_and_scope_in_both_palettes(self):
        data = [
            {"date": "2025-05-01", "team1": "Long Name Athletic Football Club",
             "team2": "Away & United", "score": {"ft": [2, 1]}},
            {"date": "2025-05-17", "team1": "Another Rovers", "team2": "Gone Afield",
             "score": {"ft": [1, 1]}},
            {"date": "2025-06-01", "team1": "Away & United", "team2": "Gone Afield", "score": {"ft": [4, 0]}},
        ]
        for theme in ("light", "dark"):
            with self.subTest(theme=theme):
                r = self.run_card(data, "--theme", theme, "--synthetic")
                self.assertEqual(r.returncode, 0, r.stderr)
                svg = ET.fromstring(r.stdout)
                self.assertEqual(svg.attrib["aria-labelledby"], "title desc")
                labels = [x.text for x in svg.findall(".//s:text", NS)]
                self.assertIn("DEMO SNAPSHOT", labels)
                self.assertIn("Through 2025-05-25 · Not official or live", labels)
                self.assertIn("Source: Licensed & tested archive", labels)
                desc = svg.find("s:desc", NS).text
                self.assertIn("1. Long Name Athletic Football Club — 3 points", desc)
                self.assertIn("2. Another Rovers — 1 points", desc)
                self.assertIn("2. Gone Afield — 1 points", desc)
                self.assertIn("4. Away & United — 0 points", desc)
                self.assertEqual(desc.count("points,"), 4)

    def test_excluded_score_conflict_and_visible_safe_failure(self):
        data = [
            {"date": "2025-05-20", "team1": "A", "team2": "B", "score": {"ft": [1, 1]}},
            {"date": "2025-05-20", "team1": "A", "team2": "B", "score": {"ft": [2, 1]}},
        ]
        empty = self.run_card(data)
        self.assertEqual(empty.returncode, 2)
        self.assertEqual(empty.stdout, "")
        self.assertIn("No completed results", empty.stderr)
        name = "W" * 110
        data.append({"date": "2025-05-24", "team1": name, "team2": "C", "score": {"ft": [4, 0]}})
        svg = self.run_card(data)
        self.assertEqual(svg.returncode, 2)
        self.assertIn("--format text for the full labels in this top-five table.", svg.stderr)
        safe = self.run_card(data, "--format", "text")
        self.assertEqual(safe.returncode, 0, safe.stderr)
        self.assertIn(name, safe.stdout)
        self.assertIn("conflicts excluded: 1", safe.stdout)
        self.assertIn("No official adjustments", safe.stdout)
