from copy import deepcopy
from unittest import TestCase
from xml.etree import ElementTree as ET

from analytics.player_compare import COLLECTION_URL, LICENSE_URL, historical_report
from graphics.player_card import TOURNAMENT, comparison_text, render_player_card

NS = {"s": "http://www.w3.org/2000/svg"}


def fixture(count=2):
    """Synthetic rows for exercising the exact compare_players report shape."""
    rows = [{"player_id": i + 1, "player": f"Demo <P{i + 1}> & name", "shot_actions": i + 4,
             "goal_tags_excluding_own_goals": i + 1, "assist_tags": i}
            for i in range(count)]
    return historical_report(rows) | {"live": False, "rollup_generated_at": "2026-12-17T12:00:00Z"}


class PlayerCardTest(TestCase):
    def test_accessible_historical_svg_retains_names_and_reuse_terms(self):
        report = fixture(4)
        svg = ET.fromstring(render_player_card(report))
        self.assertEqual(svg.get("role"), "img")
        self.assertEqual(svg.get("aria-labelledby"), "title desc")
        description = svg.find("s:desc", NS).text
        for name in [TOURNAMENT, "Demo <P4> & name", "Shot actions: 4", "Goal tags: 1",
                     "Assist tags: 0", "not live", "not official totals", "CC BY 4.0", COLLECTION_URL, LICENSE_URL]:
            self.assertIn(name, description)
        self.assertFalse(any(node.tag.endswith(("script", "image", "a")) for node in svg.iter()))
        self.assertIn("Goal tags exclude own goals", "".join(svg.itertext()))
        self.assertGreater(int(svg.get("height")), int(ET.fromstring(render_player_card(fixture())).get("height")))

    def test_mobile_text_is_a_source_labelled_alternative(self):
        text = comparison_text(fixture())
        self.assertIn("Demo <P1> & name: Shot actions: 4 · Goal tags: 1 · Assist tags: 0", text)
        self.assertIn(TOURNAMENT, text)
        self.assertIn("Historical, not live", text)
        self.assertIn(COLLECTION_URL, text)
        self.assertIn(LICENSE_URL, text)

    def test_wrong_scope_missing_stat_and_bad_counts_rejected(self):
        actual = fixture()
        invalid = []
        for key, value in (("year", 2024), ("live", True), ("sources", {}), ("players", [actual["players"][0]]),
                           ("players", actual["players"] * 3)):
            invalid.append(actual | {key: value})
        for key, value in (("shot_actions", None), ("assist_tags", True), ("player_id", 0),
                           ("player_id", 2), ("player", "Name\x00"), ("goal_tags_excluding_own_goals", 200_000)):
            data = deepcopy(actual)
            data["players"][0][key] = value
            invalid.append(data)
        for report in invalid:
            with self.subTest(report=report):
                with self.assertRaises(ValueError):
                    render_player_card(report)

    def test_opt_in_fan_presentation_uses_only_sourced_shots_and_goals(self):
        report = fixture(4)
        svg = ET.fromstring(render_player_card(report, presentation="fan"))
        description = svg.find("s:desc", NS).text
        self.assertTrue(description.startswith(comparison_text(report, presentation="fan")))
        labels = [node.text for node in svg.findall(".//s:text", NS)]
        for label in ("Shots", "Goals", "Recorded by Wyscout · not official totals",
                      "Own goals and shootouts excluded"):
            self.assertIn(label, labels)
        for term in ("Shots: 4 · Goals: 1", "penalty attempts", "own goals",
                     "not live", "not official totals", "CC BY 4.0", COLLECTION_URL, LICENSE_URL):
            self.assertIn(term, description)
        for term in ("Assist tags:", "Assist tags", "Goal tags", "Shot actions"):
            self.assertNotIn(term, description)
        self.assertIn("Assist counts are omitted", description)
        self.assertIn("Assist tags: 0", comparison_text(report))
        self.assertEqual(render_player_card(report), render_player_card(report, presentation="archive"))

    def test_fan_does_not_bypass_archive_scope_or_missing_data(self):
        report = fixture()
        for invalid in (report | {"live": True}, report | {"year": 2024}):
            with self.assertRaises(ValueError):
                comparison_text(invalid, presentation="fan")
        del report["players"][0]["shot_actions"]
        with self.assertRaises(ValueError):
            render_player_card(report, presentation="fan")
        with self.assertRaises(ValueError):
            comparison_text(fixture(), presentation="random")
