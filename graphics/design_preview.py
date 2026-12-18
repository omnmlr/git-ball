"""Local, operator-run PNG previews of tracked design masters, not a delivery API."""
import argparse
from pathlib import Path
import re
import xml.etree.ElementTree as ET

from .png import RasterizerError, _rasterize

MASTERS = Path(__file__).resolve().parents[1] / "design" / "templates"
WIDTHS = (320, 390, 720)
MAX_SVG = 256 * 1024
MAX_NODES = 1200
SVG = "{http://www.w3.org/2000/svg}"
NAME = re.compile(r"[a-z0-9][a-z0-9-]{0,63}\.svg", re.ASCII)
DIMENSION = re.compile(r"[1-9][0-9]{1,3}", re.ASCII)
LOCAL_REF = re.compile(r"url\(#[a-zA-Z_][a-zA-Z0-9_.-]*\)", re.ASCII)
ELEMENTS = frozenset("""
svg g title desc defs path rect circle ellipse line polygon polyline text tspan
clipPath pattern linearGradient radialGradient stop
""".split())
ATTRIBUTES = frozenset("""
id role aria-label aria-labelledby aria-describedby aria-hidden width height viewBox
preserveAspectRatio x y x1 y1 x2 y2 cx cy r rx ry d points dx dy
fill fill-opacity fill-rule stroke stroke-width stroke-opacity stroke-linejoin
stroke-linecap stroke-dasharray stroke-dashoffset opacity vector-effect transform
font-family font-size font-weight font-style font-variant-numeric letter-spacing
text-anchor dominant-baseline alignment-baseline textLength lengthAdjust
clip-path clip-rule clipPathUnits patternUnits patternContentUnits patternTransform
gradientUnits gradientTransform spreadMethod fx fy fr offset stop-color stop-opacity
""".split())


def validate_master(raw):
    """Validate GitBall's static review subset before starting a renderer.

    This is a composition contract, not a general purpose SVG sanitizer.
    Only use inspected design masters from a trusted checkout.
    """
    if not 0 < len(raw) <= MAX_SVG:
        raise ValueError("Expected a small SVG design master.")
    svg = raw.decode("utf-8")
    # Do not let a document introduce an external entity or processing instruction.
    svg = re.sub(r'^\s*<\?xml version=["\']1\.0["\'](?: encoding=["\']UTF-8["\'])?\s*\?>', "", svg,
                 count=1, flags=re.IGNORECASE)
    if re.search(r"<!\s*(?:DOCTYPE|ENTITY)|<\?", svg, re.IGNORECASE):
        raise ValueError("Unexpected SVG document directives.")
    try:
        root = ET.fromstring(svg)
    except ET.ParseError as exc:
        raise ValueError("Invalid SVG master.") from exc
    if root.tag != SVG + "svg":
        raise ValueError("Expected an SVG document.")
    dimensions = tuple(root.get(k, "") for k in ("width", "height"))
    if any(not DIMENSION.fullmatch(x) or not 100 <= int(x) <= 2400 for x in dimensions):
        raise ValueError("Use explicit numeric page dimensions from 100 to 2400.")
    width, height = map(int, dimensions)
    if not 0.4 <= height / width <= 3:
        raise ValueError("Master page aspect ratio is out of bounds.")
    try:
        view = tuple(float(n) for n in root.get("viewBox", "").replace(",", " ").split())
    except ValueError as exc:
        raise ValueError("Invalid SVG viewBox.") from exc
    if view != (0, 0, width, height):
        raise ValueError("Use a zero-origin viewBox matching the page dimensions.")
    for i, node in enumerate(root.iter(), 1):
        if (i > MAX_NODES or not node.tag.startswith(SVG) or node.tag[len(SVG):] not in ELEMENTS
                or (i > 1 and node.tag == SVG + "svg")):
            raise ValueError("Master uses an unsupported SVG element.")
        for key, value in node.attrib.items():
            if key not in ATTRIBUTES:
                raise ValueError("Master uses an unsupported SVG attribute.")
            if ("url" in value.casefold() or "\\" in value) and not (
                    key in {"clip-path", "fill", "stroke"} and LOCAL_REF.fullmatch(value)):
                raise ValueError("Only local SVG paint and clip references are allowed.")
    return svg, width, height


def render_preview(name, *, width, executable=None):
    if not NAME.fullmatch(name) or type(width) is not int or width not in WIDTHS:
        raise ValueError("Choose a design master filename and a supported preview width.")
    source = MASTERS / name
    if source.is_symlink() or not source.is_file():
        raise ValueError("Choose an existing design master, not a link.")
    with source.open("rb") as stream:
        svg, source_width, source_height = validate_master(stream.read(MAX_SVG + 1))
    return _rasterize(svg, width=width, source_width=source_width, source_height=source_height,
                      executable=executable)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("master", help="filename under design/templates, e.g. fulltime-dark.svg")
    parser.add_argument("--width", choices=WIDTHS, default=390, type=int)
    parser.add_argument("--output", required=True, type=Path, help="new PNG file; existing files are never overwritten")
    parser.add_argument("--inkscape", type=Path, help="trusted local executable (absolute path)")
    args = parser.parse_args()
    try:
        if args.output.suffix.lower() != ".png" or args.output.exists() or args.output.is_symlink():
            raise ValueError("Choose a new PNG output file.")
        image = render_preview(args.master, width=args.width, executable=args.inkscape)
        with args.output.open("xb") as out:
            out.write(image)
    except (RasterizerError, ValueError) as exc:
        parser.exit(2, str(exc) + "\n")
    except (OSError, RecursionError):
        parser.exit(2, "Could not read the local master or create the preview.\n")


if __name__ == "__main__":
    main()
