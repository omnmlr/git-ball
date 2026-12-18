from hashlib import sha256
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from xml.etree import ElementTree as ET

from graphics.reference_result import reference_result


ROOT = Path(__file__).resolve().parents[1]
MASTER = ROOT / "design/templates/fulltime-reference-dark.svg"
NS = "{http://www.w3.org/2000/svg}"


class ReferenceResultTests(unittest.TestCase):
    def test_fictional_master_preserves_reference_elements(self):
        root = ET.parse(MASTER).getroot()
        self.assertEqual(root.get("viewBox"), "0 0 826 837")
        self.assertIn("Design demonstration, not a real score.", root.find(NS + "desc").text)
        elements = {node.get("id"): node for node in root.iter()}
        wordmark = elements["demo-brand-icon"]
        self.assertEqual(wordmark.get("aria-label"), "GitBall")
        self.assertEqual(wordmark.get("transform"), "translate(43 32) scale(.79)")
        self.assertFalse(list(elements["demo-brand-shape"]))
        self.assertFalse(list(elements["demo-brand-type"]))
        self.assertIsNone(elements["demo-brand-type"].text)
        canonical = ET.parse(ROOT / "design/brand/gitball-wordmark-dark.svg").getroot()
        expected_paths = [node.get("d") for node in canonical.iter(NS + "path")]
        self.assertEqual([node.get("d") for node in wordmark.iter(NS + "path")], expected_paths)
        art = root.find(NS + "g")
        for slot in ("demo-brand-icon", "demo-brand-shape", "demo-brand-type"):
            art.remove(elements[slot])
        # Guard the exact accepted composition outside its three wordmark slots.
        def shape(node):
            return [node.tag, sorted(node.attrib.items()), node.text, node.tail, [shape(child) for child in node]]
        structure = json.dumps(shape(root), ensure_ascii=True, separators=(",", ":")).encode("ascii")
        self.assertEqual(sha256(structure).hexdigest(), "8bf3f0a9215e3cae365ec7a145ff29f81ddfc09de2b12124c773f26ef02bcd11")
        self.assertEqual(elements["home-score"].text, "3")
        self.assertEqual(elements["away-score"].text, "1")
        self.assertEqual(elements["status"].text, "DEMO GRAPHIC")

    def test_missing_provenance_and_score_rejected(self):
        card = {"kind": "match", "date": "2024-08-16", "data_mode": "historical",
                "match": {"home": "A", "away": "B", "score": [1, 0]}, "competition": "Test"}
        with self.assertRaises(ValueError):
            reference_result(card)
        with self.assertRaises(ValueError):
            reference_result({**card, "source": "Archive", "match": {"home": "A", "away": "B"}})

    def test_archive_cli_opt_in_stays_truthful(self):
        home = "Football Club of Northwestern Riverside Athletic"
        away = "Westborough United Metropolitan Sporting Association"
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "fixture.json"

            def call(score, *args):
                path.write_text(json.dumps({"matches": [
                    {"date": "2024-08-16", "team1": home, "team2": away, "score": {"ft": score}},
                ]}), encoding="utf-8")
                argv = [sys.executable, "-m", "graphics.archive_result", "--data", str(path),
                        "--source", "Local records & reports", "--competition", "Example league",
                        "--synthetic", "--as-of", "2024-08-17T12:00:00+00:00", "--date", "2024-08-16",
                        "--source-zone", "UTC", "--timezone", "Africa/Lagos",
                        "--home", home, "--away", away, *args]
                out = subprocess.run(argv, cwd=ROOT, capture_output=True, text=True, check=True, timeout=10)
                return ET.fromstring(out.stdout)

            result = call([10, 2], "--style", "reference-dark")
            self.assertEqual(result.get("viewBox"), "0 0 826 837")
            nodes = {item.get("id"): item for item in result.iter()}
            self.assertEqual(nodes["home-score"].text, "10")
            self.assertEqual(nodes["away-score"].text, "2")
            self.assertEqual(nodes["home-score"].get("text-anchor"), "end")
            self.assertEqual(nodes["home-disc"].get("fill"), "#322350")
            self.assertIn("Scorers not available", "".join(result.itertext()))
            self.assertNotIn("Palmer", "".join(result.itertext()))
            self.assertNotIn("gitball.", "".join(result.itertext()))
            self.assertIn("Source: Local records & reports", nodes["desc"].text)
            self.assertIn(home, nodes["title"].text)
            self.assertTrue(nodes["home-name"].findall(NS + "tspan"))
            tied = call([0, 0], "--style", "reference-dark")
            self.assertIn("No goals.", "".join(tied.itertext()))
            self.assertNotIn("Scorers not available", "".join(tied.itertext()))
            self.assertEqual(call([10, 2]).get("viewBox"), "0 0 750 520")
