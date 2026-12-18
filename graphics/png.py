"""Optional, operator-local PNG export for GitBall's own source-labelled cards."""
import argparse
import os
from pathlib import Path
import shutil
import struct
import subprocess
import tempfile
import xml.etree.ElementTree as ET

from .cards import W, integer, read_document, render_card


MIN_WIDTH = 360
MAX_WIDTH = 1080
MAX_BYTES = 3 * 1024 * 1024
TIMEOUT_SECONDS = 12
SIGNATURE = b"\x89PNG\r\n\x1a\n"
IEND = b"\x00\x00\x00\x00IEND\xaeB\x60\x82"


class RasterizerError(RuntimeError):
    """Locally installed renderer unavailable or did not produce a usable PNG."""


def _inkscape(executable):
    # Default to system paths rather than a project-controlled PATH entry.
    # Operators with a trusted installer elsewhere can provide an absolute path.
    raw = executable if executable is not None else shutil.which("inkscape", path=os.defpath)
    if not raw:
        raise RasterizerError("Inkscape is not installed in a system path; use SVG or configure a trusted absolute path.")
    command = Path(raw)
    if not command.is_absolute() or not command.is_file() or not os.access(command, os.X_OK):
        raise RasterizerError("The configured Inkscape executable must be an executable absolute path.")
    return command


def _read_png(path, width, source_height, source_width=W):
    if not path.is_file() or path.is_symlink():
        raise RasterizerError("Inkscape did not produce a regular PNG file.")
    with path.open("rb") as stream:
        data = stream.read(MAX_BYTES + 1)
    if (not 45 <= len(data) <= MAX_BYTES
            or data[:8] != SIGNATURE or data[8:16] != b"\x00\x00\x00\rIHDR"
            or not data.endswith(IEND)):
        raise RasterizerError("Inkscape produced an invalid or oversized PNG.")
    image_width, image_height = struct.unpack(">II", data[16:24])
    # Rasterizer versions may round the fixed page height up or down by a pixel.
    if image_width != width or image_height < 1 or abs(image_height - source_height * width / source_width) > 1:
        raise RasterizerError("PNG dimensions do not match the requested card.")
    return data


def render_png(document, *, width=750, executable=None):
    """Convert a normalized GitBall card dict to PNG; SVG input is not accepted."""
    width = integer(width, MAX_WIDTH, MIN_WIDTH)
    svg = render_card(document)
    height = int(ET.fromstring(svg).attrib["height"])
    return _rasterize(svg, width=width, source_width=W, source_height=height, executable=executable)


def _rasterize(svg, *, width, source_width, source_height, executable=None):
    """Rasterize SVG already produced or validated by a local GitBall caller."""
    command = _inkscape(executable)
    try:
        with tempfile.TemporaryDirectory(prefix="gitball-card-") as tmp:
            directory = Path(tmp)
            source, destination = directory / "card.svg", directory / "card.png"
            source.write_bytes(svg.encode("utf-8"))
            env = dict(os.environ, INKSCAPE_PROFILE_DIR=str(directory / "profile"),
                       XDG_CONFIG_HOME=str(directory / "config"), XDG_CACHE_HOME=str(directory / "cache"),
                       XDG_DATA_HOME=str(directory / "data"))
            subprocess.run(
                [str(command), "--batch-process", "--export-type=png", "--export-area-page",
                 f"--export-width={width}", f"--export-filename={destination}", str(source)],
                cwd=directory, env=env, stdin=subprocess.DEVNULL,
                stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                timeout=TIMEOUT_SECONDS, check=True,
            )
            return _read_png(destination, width, source_height, source_width)
    except subprocess.TimeoutExpired as exc:
        raise RasterizerError("PNG export timed out; use SVG or retry locally.") from exc
    except (subprocess.SubprocessError, OSError) as exc:
        raise RasterizerError("PNG export failed; verify the installed Inkscape or use SVG.") from exc


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("payload", type=Path)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--width", type=int, default=750, help="output width in pixels (360–1080)")
    parser.add_argument("--inkscape", type=Path, help="trusted local executable (absolute path)")
    args = parser.parse_args()
    try:
        if args.output.suffix.lower() != ".png" or args.output.resolve() == args.payload.resolve():
            raise ValueError("Expected a separate .png output")
        document = read_document(args.payload)
        png = render_png(document, width=args.width, executable=args.inkscape)
        args.output.write_bytes(png)
    except RasterizerError as exc:
        parser.exit(2, str(exc) + "\n")
    except (ValueError, OverflowError, OSError, RecursionError):
        parser.exit(2, "Unable to export PNG. Check the local card input, width, and output path.\n")


if __name__ == "__main__":
    main()
