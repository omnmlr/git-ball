from pathlib import Path
import unittest
from xml.etree import ElementTree as ET

from graphics.reference_result import reference_result

ROOT = Path(__file__).resolve().parents[1]
MASTER = ROOT / "design/templates/fulltime-reference-dark.svg"


class ReferenceResultSpacingTests(unittest.TestCase):
    def test_reference_score_spacing_preserves_master_pair_and_bounds_other_runs(self):
        master = {node.get("id"): node for node in ET.parse(MASTER).getroot().iter() if node.get("id")}
        card = {"kind": "match", "date": "2024-08-16", "data_mode": "historical",
                "competition": "Example league", "source": "Recorded archive"}
        for home, away in ((0, 0), (1, 0), (3, 1), (10, 2), (2, 10), (99, 99)):
            with self.subTest(score=(home, away)):
                root = ET.fromstring(reference_result({
                    **card, "match": {"home": "Harbour City", "away": "Northbridge", "score": [home, away]},
                }))
                nodes = {element.get("id"): element for element in root.iter() if element.get("id")}
                for side, value, x, anchor in (("home", home, "359", "end"), ("away", away, "473", "start")):
                    node = nodes[side + "-score"]
                    self.assertEqual(node.text, str(value))
                    if (home, away) == (3, 1):
                        self.assertEqual(node.attrib, master[side + "-score"].attrib)
                    else:
                        self.assertEqual(node.get("x"), x)
                        self.assertEqual(node.get("text-anchor"), anchor)
                        self.assertEqual(node.get("font-size"), "100" if max(home, away) >= 10 else None)
                        self.assertEqual(node.get("textLength"), "116" if value >= 10 else None)
