import json
from pathlib import Path
import struct
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

from graphics import png


ROOT = Path(__file__).resolve().parents[1]
SAMPLE = ROOT / "graphics/samples/historical-result.json"


def doc():
    return json.loads(SAMPLE.read_text(encoding="utf-8"))


def trusted_inkscape_available():
    try:
        png._inkscape(None)
        return True
    except png.RasterizerError:
        return False


class PngExport(unittest.TestCase):
    def test_rejects_non_card_input_and_out_of_range_width_before_spawning(self):
        with patch.object(png.subprocess, "run") as run:
            for value in (True, 359, 1081, 360.5, "750"):
                with self.subTest(width=value), self.assertRaises(ValueError):
                    png.render_png(doc(), width=value)
            with self.assertRaises(ValueError):
                png.render_png("<svg/>")
            run.assert_not_called()

    def test_unavailable_and_bad_executable_fail_closed(self):
        with patch.object(png.shutil, "which", return_value=None):
            with self.assertRaisesRegex(png.RasterizerError, "not installed"):
                png.render_png(doc())
        with self.assertRaisesRegex(png.RasterizerError, "absolute path"):
            png.render_png(doc(), executable="inkscape")

    def test_timeout_private_files_and_fixed_argv(self):
        payload = doc()
        payload["match"]["home"] = "Club & <Team>"
        captured = []

        def fake_run(argv, **kwargs):
            captured.append(Path(argv[-1]).parent)
            self.assertEqual(argv[0], "/trusted/inkscape")
            self.assertIn("--export-width=360", argv)
            self.assertNotIn("Club", " ".join(argv))
            self.assertIn("Club &amp; &lt;Team&gt;", Path(argv[-1]).read_text())
            self.assertEqual(kwargs["cwd"], captured[0])
            self.assertEqual(kwargs["timeout"], png.TIMEOUT_SECONDS)
            self.assertFalse(kwargs.get("shell", False))
            raise subprocess.TimeoutExpired(argv, png.TIMEOUT_SECONDS)

        with patch.object(png, "_inkscape", return_value=Path("/trusted/inkscape")), patch.object(png.subprocess, "run", side_effect=fake_run):
            with self.assertRaisesRegex(png.RasterizerError, "timed out"):
                png.render_png(payload, width=360)
        self.assertFalse(captured[0].exists())

    def test_output_limits(self):
        with tempfile.TemporaryDirectory() as tmp:
            image = Path(tmp) / "image.png"
            for body in (b"x" * (png.MAX_BYTES + 1), b"not png",
                         png.SIGNATURE + b"\x00\x00\x00\rIHDR" + struct.pack(">II", 400, 250) + b"x" * 12 + png.IEND):
                image.write_bytes(body)
                with self.assertRaises(png.RasterizerError):
                    png._read_png(image, 360, 520)

    @unittest.skipUnless(trusted_inkscape_available(), "Optional system Inkscape not installed")
    def test_real_mobile_png_cli(self):
        with tempfile.TemporaryDirectory() as tmp:
            output = Path(tmp) / "result.png"
            receipt = subprocess.run([sys.executable, "-m", "graphics.png", str(SAMPLE),
                                      "--width", "360", "--output", str(output)],
                                     cwd=ROOT, capture_output=True, timeout=20)
            self.assertEqual(receipt.returncode, 0, receipt.stderr)
            image = png._read_png(output, 360, 520)
            self.assertGreater(len(image), 3000)

    def test_cli_bad_input_does_not_create_output(self):
        with tempfile.TemporaryDirectory() as tmp:
            payload, output = Path(tmp) / "bad.svg", Path(tmp) / "result.png"
            payload.write_text("<svg/>")
            receipt = subprocess.run([sys.executable, "-m", "graphics.png", str(payload), "--output", str(output)],
                                     cwd=ROOT, capture_output=True, timeout=4)
            self.assertEqual(receipt.returncode, 2)
            self.assertFalse(output.exists())


if __name__ == "__main__":
    unittest.main()
