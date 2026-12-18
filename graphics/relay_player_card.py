"""Optional two-player Relay card from the verified historical rollup report."""

from pathlib import Path
from xml.etree import ElementTree as ET

from .player_card import FAN_METRICS, FAN_NOTICE, comparison_rows, comparison_text
from .standings_card import NS, _tag, _wrap


TEMPLATES = Path(__file__).resolve().parents[1] / "design" / "templates"
THEMES = {
    "dark": ("#f6f4f7", "#c8b0e8", "#c096f4", "#bfa8df", "#a894bc", "#9284a8"),
    "light": ("#201534", "#593775", "#6734a2", "#5d4771", "#795e9a", "#86739a"),
}


def paired_rows(report):
    rows = comparison_rows(report)
    if len(rows) != 2:
        raise ValueError("The paired Relay card requires exactly two players.")
    return rows


def render_relay_player_card(report, *, theme):
    left, right = paired_rows(report)
    ink, context, accent, muted, rule_color, bar = THEMES[theme]
    root = ET.fromstring((TEMPLATES / f"relay-comparison-{theme}.svg").read_bytes())
    common = root.find(_tag("g"))
    if (root.tag != _tag("svg") or root.get("viewBox") != "0 0 826 837" or common is None
            or [node.tag for node in list(common)[:3]] != [_tag("rect"), _tag("path"), _tag("g")]):
        raise ValueError("Unexpected local Relay comparison master.")
    for demo in list(common)[3:]:
        common.remove(demo)
    root.find(_tag("title")).text = f"{left.name} vs {right.name} — GitBall archive"
    root.find(_tag("desc")).text = comparison_text(report, presentation="fan")

    def txt(x, y, value, size, color=ink, *, weight=500, anchor="start", spacing=0):
        ET.SubElement(common, _tag("text"), {"x": str(x), "y": str(y), "fill": color,
                      "font-size": str(size), "font-weight": str(weight), "text-anchor": anchor,
                      "letter-spacing": str(spacing)}).text = str(value)

    def rule(y):
        ET.SubElement(common, _tag("path"), {"d": f"M55 {y}H770", "stroke": rule_color,
                                           "stroke-opacity": ".32", "stroke-width": "2"})

    txt(774, 75, "WORLD CUP · 2018", 21, context, anchor="end", spacing=4)
    txt(55, 157, "HISTORICAL COMPARISON", 23, accent, weight=750, spacing=4)
    txt(55, 225, "Player comparison", 63, weight=850)
    txt(55, 268, FAN_NOTICE, 25, muted)
    rule(310)
    for x, player, anchor in ((55, left, "start"), (770, right, "end")):
        for size in (29, 26):
            try:
                labels = _wrap(player.name, size, 345)
                break
            except ValueError:
                continue
        else:
            raise ValueError("A name cannot fit the paired artwork. Use --format text for the full names.")
        for i, label in enumerate(labels):
            txt(x, 355 + i * 30, label, size, weight=700, anchor=anchor)

    for i, metric in enumerate(FAN_METRICS):
        a, b = left.measures[i], right.measures[i]
        y = (472, 622)[i]
        txt(55, y, a, 77 if a < 1000 else 56, weight=900)
        txt(770, y, b, 77 if b < 1000 else 56, accent, weight=900, anchor="end")
        txt(413, y - 15, metric.upper(), 26, context, weight=800, anchor="middle", spacing=3)
        if maximum := max(a, b):
            # Align each bar with its number at the outer edge, using the same scale within a row.
            for count, end, paint in ((a, "left", bar), (b, "right", accent)):
                width = round(290 * count / maximum, 2)
                if width:
                    x = 55 if end == "left" else 770 - width
                    ET.SubElement(common, _tag("rect"), {"x": str(x), "y": str(y + 24),
                                     "width": str(width), "height": "8", "rx": "4", "fill": paint})
        if i == 0:
            rule(536)
    txt(55, 681, "Bars compare within each row.", 24, muted)
    rule(725)
    txt(55, 777, "Pappalardo & Massucco · CC BY 4.0", 24, muted)
    txt(770, 777, "ARCHIVE", 21, muted, weight=600, anchor="end", spacing=2)
    ET.register_namespace("", NS)
    return ET.tostring(root, encoding="unicode") + "\n"
