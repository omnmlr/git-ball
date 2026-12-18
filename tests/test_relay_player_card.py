from copy import deepcopy
from unittest import TestCase
from xml.etree import ElementTree as ET

from analytics.player_compare import COLLECTION_URL, historical_report
from graphics.relay_player_card import paired_rows, render_relay_player_card


NS = {"s": "http://www.w3.org/2000/svg"}


def record(n=2, *, zero=False):
    return historical_report([
        {"player_id": i + 1, "player": ("Amina Chidinma-Nwankwo", "Sofia & de la Fuente", "Third")[i],
         "shot_actions": 0 if zero else 18 + i * 3,
         "goal_tags_excluding_own_goals": 0 if zero else 1 + i * 3, "assist_tags": 11}
        for i in range(n)
    ]) | {"live": False}


class RelayPlayerCardTest(TestCase):
    def test_both_palettes_preserve_source_scope_raw_counts_and_full_names(self):
        for theme in ("dark", "light"):
            with self.subTest(theme=theme):
                root = ET.fromstring(render_relay_player_card(record(), theme=theme))
                desc = root.find("s:desc", NS).text
                self.assertIn("Amina Chidinma-Nwankwo: Shots: 18 · Goals: 1", desc)
                self.assertIn("Sofia & de la Fuente: Shots: 21 · Goals: 4", desc)
                self.assertIn("Recorded by Wyscout · not official totals", desc)
                self.assertIn("CC BY 4.0", desc)
                self.assertIn(COLLECTION_URL, desc)
                self.assertNotIn("Assist tags", desc)
                weights = [float(node.get("width")) for node in root.findall(".//s:rect", NS)
                           if node.get("height") == "8"]
                self.assertEqual(weights, [248.57, 290, 72.5, 290])

    def test_zero_zero_has_labels_without_false_bars_or_division(self):
        svg = ET.fromstring(render_relay_player_card(record(zero=True), theme="dark"))
        self.assertIn("Shots: 0 · Goals: 0", svg.find("s:desc", NS).text)
        self.assertFalse(any(x.get("height") == "8" for x in svg.findall(".//s:rect", NS)))

    def test_strict_pair_coverage_and_long_label_fallback(self):
        for bad in (record(3), record() | {"live": True}, record() | {"year": 2024}):
            with self.assertRaises(ValueError):
                paired_rows(bad)
        long = deepcopy(record())
        long["players"][0]["player"] = "W" * 100
        with self.assertRaisesRegex(ValueError, "Use --format text for the full names"):
            render_relay_player_card(long, theme="dark")
