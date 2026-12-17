import datetime
import json
from pathlib import Path
import tempfile
import unittest
from xml.etree import ElementTree

from gitball_presentation import Brand, ViewingRegistry, render_score_svg


class PresentationTest(unittest.TestCase):
    def test_xml_text_safe_and_accessible(self):
        svg = render_score_svg("City <script>", 'Rovers & Sons', [0, 7], competition="Local Cup")
        parsed = ElementTree.fromstring(svg)
        self.assertEqual(parsed[0].text, "Local Cup: City <script> 0 – 7 Rovers & Sons")
        self.assertNotIn("<script>", svg)
        with self.assertRaises(ValueError):
            render_score_svg("City", "Rovers", [True, 2], competition="Local Cup")

    def test_brand_link(self):
        self.assertIn("Powered by GitBall", Brand().footer())
        self.assertIn("https://gitball.example", Brand("https://gitball.example").footer())
        with self.assertRaises(ValueError):
            Brand("https://trusted.example@evil.example").footer()

    def test_exact_territory_fixture_and_review_window(self):
        row = dict(fixture_id="synthetic-42", country="NG", service="Fixture test",
                   watch_url="https://watch.example/42", source_url="https://watch.example/schedule",
                   verified_at="2026-12-01T18:00Z", expires_at="2026-12-02T18:00Z")
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "test.json"
            def save():
                path.write_text(json.dumps(dict(approved_hosts=["watch.example"], entries=[row])))
            save()
            registry = ViewingRegistry.load(path)
            now = datetime.datetime.fromisoformat("2026-12-02T17:59+00:00")
            self.assertEqual(registry.lookup("synthetic-42", "NG", now=now)[0].watch_url, row["watch_url"])
            self.assertEqual(registry.lookup("wrong", "NG", now=now), ())
            self.assertEqual(registry.lookup("synthetic-42", "GB", now=now), ())
            self.assertEqual(registry.lookup("synthetic-42", "NG", now=now.replace(hour=18, minute=0)), ())
            row["watch_url"] = "https://watch.example.bad.example/42"
            save()
            with self.assertRaises(ValueError):
                ViewingRegistry.load(path)
