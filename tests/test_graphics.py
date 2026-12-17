import json
import subprocess
import sys
import tempfile
import unittest
import xml.etree.ElementTree as ET
from pathlib import Path

from graphics.cards import MAX_JSON, render_card

ROOT = Path(__file__).resolve().parents[1]
SAMPLES = ROOT / "graphics" / "samples"
NS = {"svg": "http://www.w3.org/2000/svg"}


def fixture(name="historical-result"):
    return json.loads((SAMPLES / (name + ".json")).read_text(encoding="utf-8"))


class Cards(unittest.TestCase):
    def test_checked_in_samples_reproduce(self):
        for payload in sorted(SAMPLES.glob("*.json")):
            with self.subTest(sample=payload.stem):
                self.assertEqual(render_card(json.loads(payload.read_text())).encode(),
                                 payload.with_suffix(".svg").read_bytes())

    def test_historical_and_synthetic_are_distinct(self):
        h, f = render_card(fixture()), render_card(fixture("demo-fixture"))
        self.assertIn("HISTORICAL RECORD", h)
        self.assertIn("Full time.", h)
        self.assertIn("Tottenham Hotspur 1 – 4 Brighton &amp; Hove Albion", h)
        self.assertIn("DEMO · SYNTHETIC", f)
        self.assertIn("20:00 WAT", f)
        self.assertNotIn("Full time.", f)

    def test_snapshot_requires_offset_and_is_not_live(self):
        doc = fixture()
        doc["data_mode"] = "snapshot"
        with self.assertRaises(ValueError):
            render_card(doc)
        doc["observed_at"] = "2025-05-25T20:00:00+01:00"
        rendered = render_card(doc)
        self.assertIn("SNAPSHOT · NOT LIVE", rendered)
        self.assertIn("Observed 2025-05-25 19:00 UTC", rendered)
        for invalid in ("2025-05-25T20:00:00", "2025-05-25", "2025-13-25T00:00:00Z"):
            doc["observed_at"] = invalid
            with self.assertRaises(ValueError):
                render_card(doc)

    def test_untrusted_text_remains_data_and_full_names_reach_desc(self):
        doc = fixture("demo-fixture")
        special = '<script>alert("A&B")</script>'
        doc["competition"] = special
        doc["match"]["home"] = "Monumental Kingdom of Westshire United Football Club 1920"
        raw = render_card(doc)
        tree = ET.fromstring(raw)
        self.assertEqual(tree.get("role"), "img")
        self.assertEqual(tree.get("aria-labelledby"), "title desc")
        self.assertIsNone(tree.find(".//svg:script", NS))
        self.assertIn(special, tree.find("svg:desc", NS).text)
        self.assertIn(doc["match"]["home"], tree.find("svg:desc", NS).text)
        self.assertLessEqual(len(raw.encode()), 10_000)

    def test_input_and_page_limits(self):
        for kind, field, invalid in (
            ("historical-result", "date", "20250525"),
            ("historical-result", "data_mode", "LIVE"),
            ("historical-result", "competition", "\u202eabc"),
            ("demo-fixture", "match", {"home":"H","away":"A","score":[True, 0]}),
            ("demo-fixture", "match", {"home":"H","away":"A","score":[0, 1], "kickoff":"today"}),
            ("demo-matchday", "matches", fixture("demo-matchday")["matches"] * 3),
            ("demo-standings", "standings", fixture("demo-standings")["standings"] * 2),
        ):
            with self.subTest(sample=kind, field=field):
                doc = fixture(kind)
                doc[field] = invalid
                with self.assertRaises(ValueError):
                    render_card(doc)

    def test_standings_page_uses_supplied_order_and_deductions(self):
        doc = fixture("demo-standings")
        doc["first_rank"] = 12
        doc["standings"][0]["points"] = -2
        svg = render_card(doc)
        self.assertIn("12. Harbour City: 8 played, 8 goal difference, -2 points.", svg)
        self.assertIn("17. Union Park", svg)

    def test_cli_output_and_bounded_input(self):
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / "card.svg"
            overflow = Path(tmp) / "overflow.json"
            overflow.write_bytes(b"x" * (MAX_JSON + 1))
            cli = [sys.executable, "-m", "graphics.cards"]
            p = subprocess.run(cli + [str(SAMPLES / "demo-fixture.json"), "--output", str(out)],
                               cwd=ROOT, capture_output=True)
            self.assertEqual(p.returncode, 0, p.stderr)
            self.assertEqual(out.read_bytes(), (SAMPLES / "demo-fixture.svg").read_bytes())
            p = subprocess.run(cli + [str(overflow)], cwd=ROOT, capture_output=True)
            self.assertEqual(p.returncode, 2)
            self.assertEqual(p.stdout, b"")


if __name__ == "__main__":
    unittest.main()
