import io
from pathlib import Path
import struct
import tempfile
import unittest
from unittest.mock import patch

from graphics import design_preview, png


SAMPLE = """<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 720 840" width="720" height="840">
<title>Full time test</title>
<rect width="720" height="840" fill="#130c21"/>
<text x="360" y="420" text-anchor="middle" font-family="Manrope, sans-serif" font-size="180" fill="white">3–1</text>
</svg>""".encode("utf-8")


class DesignPreviewTest(unittest.TestCase):
    def test_master_is_local_and_only_review_sizes_are_accepted(self):
        with tempfile.TemporaryDirectory() as tmp, patch.object(design_preview, "MASTERS", Path(tmp)):
            root = Path(tmp)
            (root / "fulltime-dark.svg").write_bytes(SAMPLE)
            (root / "linked.svg").symlink_to(root / "fulltime-dark.svg")
            with patch.object(design_preview, "_rasterize", return_value=b"preview") as raster:
                for name, width in (("../fulltime-dark.svg", 320), ("linked.svg", 320),
                                    ("fulltime-dark.svg", 321), ("fulltime-dark.svg", True)):
                    with self.subTest(name=name, width=width), self.assertRaises(ValueError):
                        design_preview.render_preview(name, width=width)
                raster.assert_not_called()
                self.assertEqual(design_preview.render_preview("fulltime-dark.svg", width=320), b"preview")
                raster.assert_called_once_with(SAMPLE.decode(), width=320, source_width=720,
                                               source_height=840, executable=None)

    def test_unsupported_documents_are_rejected_before_render(self):
        cases = (
            SAMPLE.replace(b'width="720"', b'width="72"', 1),
            SAMPLE.replace(b'0 0 720 840', b'0 1 720 840'),
            SAMPLE.replace(b"<title>", b"<script/><title>"),
            SAMPLE.replace(b"<title>", b"<style/><title>"),
            SAMPLE.replace(b"<title>", b'<use href="file:///tmp/example"/><title>'),
            SAMPLE.replace(b'fill="white"', b'fill="url(https://example.invalid/a)"'),
            SAMPLE.replace(b'width="720"', b'width="720" onload="unused()"', 1),
            b'<!DOCTYPE svg [<!ENTITY example SYSTEM "file:///tmp/example">]>' + SAMPLE,
            SAMPLE + b" " * design_preview.MAX_SVG,
        )
        for body in cases:
            with self.subTest(case=body[:130]), self.assertRaises(ValueError):
                design_preview.validate_master(body)

    def test_review_cli_leaves_existing_output_unchanged(self):
        with tempfile.TemporaryDirectory() as tmp:
            output = Path(tmp) / "existing.png"
            output.write_bytes(b"keep")
            with patch("sys.argv", ["review", "fulltime-dark.svg", "--output", str(output)]), \
                    patch.object(design_preview, "render_preview") as render, \
                    patch("sys.stderr", new_callable=io.StringIO), self.assertRaises(SystemExit) as error:
                design_preview.main()
            self.assertEqual(error.exception.code, 2)
            self.assertEqual(output.read_bytes(), b"keep")
            render.assert_not_called()

    def test_real_review_width_png_if_inkscape_available(self):
        try:
            png._inkscape(None)
        except png.RasterizerError:
            self.skipTest("optional system Inkscape unavailable")
        with tempfile.TemporaryDirectory() as tmp, patch.object(design_preview, "MASTERS", Path(tmp)):
            (Path(tmp) / "fulltime-dark.svg").write_bytes(SAMPLE)
            for width in (320, 390):
                image = design_preview.render_preview("fulltime-dark.svg", width=width)
                self.assertTrue(image.startswith(png.SIGNATURE))
                actual_width, height = struct.unpack(">II", image[16:24])
                self.assertEqual(actual_width, width)
                self.assertLessEqual(abs(height - 840 * width / 720), 1)
