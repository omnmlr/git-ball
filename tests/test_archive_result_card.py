import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest
from xml.etree import ElementTree


class ResultCardTests(unittest.TestCase):
    def test_archive_cli_svg_text_and_abstention(self):
        root = Path(__file__).resolve().parent.parent
        match = {"date": "2024-08-16", "team1": "Home FC", "team2": "Away FC", "score": {"ft": [1, 0]}}
        with TemporaryDirectory() as temp:
            path = Path(temp) / "archive.json"

            def run(*args, records=None):
                path.write_text(json.dumps({"matches": records if records is not None else [match, match]}))
                return subprocess.run(
                    [sys.executable, "-m", "graphics.archive_result", "--data", str(path),
                     "--source", "Operator archive", "--competition", "Example league", "--synthetic",
                     "--as-of", "2024-08-17T12:00:00+00:00", "--date", "2024-08-16",
                     "--source-zone", "UTC", "--timezone", "Africa/Lagos",
                     "--home", "home fc", "--away", "Away FC", *args],
                    cwd=root, text=True, capture_output=True, check=False,
                )

            result = run()
            self.assertEqual(result.returncode, 0, result.stderr)
            node = ElementTree.fromstring(result.stdout)
            self.assertEqual(node.attrib["viewBox"], "0 0 750 520")
            self.assertIn("Home FC 1 – 0 Away FC", result.stdout)
            self.assertIn("DEMO · SYNTHETIC", result.stdout)
            fallback = run("--format", "text")
            self.assertEqual(fallback.returncode, 0, fallback.stderr)
            self.assertIn("Home FC 1–0 Away FC (recorded FT)", fallback.stdout)
            self.assertIn("Source: Operator archive · Synthetic demo data · Not live", fallback.stdout)
            previous = {**match, "date": "2024-08-15", "time": "23:45"}
            self.assertEqual(run(records=[previous]).returncode, 0)
            for rejected in (
                run("--home", "Away FC", "--away", "Home FC"),
                run("--date", "2024-08-17"),
                run(records=[{**match, "score": None}]),
                run(records=[match, {**match, "score": {"ft": [0, 0]}}]),
                run(records=[match, previous, {**previous, "score": {"ft": [0, 0]}}]),
            ):
                self.assertEqual(rejected.returncode, 2, rejected.stderr)
                self.assertFalse(rejected.stdout)
