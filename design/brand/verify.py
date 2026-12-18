"""Verify self-contained selected GitBall SVG assets and raster export dimensions."""
from pathlib import Path
import struct
import xml.etree.ElementTree as ET

ROOT = Path(__file__).resolve().parent
NS = "{http://www.w3.org/2000/svg}"
KINDS = ("wordmark", "mark", "micro", "avatar")
SURFACES = {"light": ("#5820C0", "#FFFFFF"), "dark": ("#EEE6FF", "#140D20")}
SOURCES = {
    "wordmark": "relay-soft-lockup.svg",
    "mark": "relay-soft-mark.svg",
    "micro": "relay-micro-mark.svg",
    "avatar": "relay-soft-mark.svg",
}


def paths(root):
    return [(node.tag, sorted(node.attrib.items())) for node in root.iter()
            if node.tag in (NS + "path", NS + "circle")]


def luminance(color):
    srgb = [int(color[i:i+2], 16) / 255 for i in (1, 3, 5)]
    linear = [x / 12.92 if x <= .04045 else ((x + .055) / 1.055) ** 2.4 for x in srgb]
    return sum(x * w for x, w in zip(linear, (.2126, .7152, .0722)))


def check():
    ids = set()
    for mode, (ink, bg) in SURFACES.items():
        hi, lo = sorted((luminance(ink), luminance(bg)), reverse=True)
        assert (hi + .05) / (lo + .05) >= 7
        for kind in KINDS:
            root = ET.parse(ROOT / f"gitball-{kind}-{mode}.svg").getroot()
            assert root.tag == NS + "svg"
            assert root.attrib["color"] == ink
            assert root.attrib["viewBox"] == ("0 0 232 86" if kind == "wordmark" else "0 0 96 96")
            assert root.attrib["role"] == "img"
            title, desc = root.find(NS + "title"), root.find(NS + "desc")
            labels = [title.attrib["id"], desc.attrib["id"]]
            assert root.attrib["aria-labelledby"].split() == labels
            assert not (ids & set(labels))
            ids.update(labels)
            assert title.text and "GitBall" in title.text and desc.text
            for node in root.iter():
                assert node.tag in {NS + tag for tag in ("svg", "title", "desc", "g", "path", "circle", "rect")}
                for attr, val in node.attrib.items():
                    assert not attr.casefold().startswith("on") and attr not in {"href", "style"}
                    assert "url(" not in val.casefold()
            original = ET.parse(ROOT / "concepts" / SOURCES[kind]).getroot()
            assert paths(root) == paths(original)
            rect = root.find(NS + "rect")
            assert (rect is not None) == (kind == "avatar")
            if rect is not None:
                assert rect.attrib == {"width": "96", "height": "96", "fill": bg}
        for filename, pixels in ((f"gitball-avatar-{mode}.png", 256), (f"gitball-favicon-{mode}-16.png", 16)):
            with (ROOT / filename).open("rb") as img:
                header = img.read(24)
            assert header[:8] == b"\x89PNG\r\n\x1a\n" and header[12:16] == b"IHDR"
            assert struct.unpack(">II", header[16:24]) == (pixels, pixels)
    print("8 SVGs and 4 PNG exports verified.")


if __name__ == "__main__":
    check()
