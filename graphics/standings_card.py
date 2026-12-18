"""Render the top page of the existing local snapshot standings as Relay artwork."""

import argparse
from pathlib import Path
import sys
import unicodedata
from xml.etree import ElementTree as ET

from gitball_mcp import snapshot_arguments, snapshot_from_args

NS = "http://www.w3.org/2000/svg"
THEMES = {
    "dark": ("#f6f4f7", "#c8b0e8", "#c096f4", "#bfa8df", "#a894bc"),
    "light": ("#201534", "#593775", "#6734a2", "#5d4771", "#795e9a"),
}
TOP = 5
TEMPLATES = Path(__file__).resolve().parents[1] / "design" / "templates"
LIMITS = "Reconstructed with 3/1/0, GD then GF; remaining ties share rank. No official adjustments."

def _tag(name):
    return f"{{{NS}}}{name}"


def _row_number(value, cap, *, lower=0):
    if type(value) is not int or not lower <= value <= cap:
        raise ValueError("A table figure exceeds the artwork limits. Use --format text.")
    return value


def _units(value):
    return sum(
        0 if unicodedata.combining(c) else .36 if c.isspace() or c in ".,:;'!ijlI"
        else 1.12 if unicodedata.east_asian_width(c) in {"W", "F"} or c in "MW@"
        else .9 if c.isupper() else .76
        for c in value
    )


def _wrap(value, size, width):
    """Keep every name/source character in view, or decline the visual instead of truncating."""
    out, current = [], ""
    for part in value.split(" "):
        trial = f"{current} {part}" if current else part
        if current and _units(trial) * size > width:
            out.append(current)
            current = part
        else:
            current = trial
        if _units(current) * size > width:
            raise ValueError("A label exceeds the artwork limits. Use --format text for the full labels in this top-five table.")
    out.append(current)
    if len(out) > 2:
        raise ValueError("A label exceeds the artwork limits. Use --format text for the full labels in this top-five table.")
    return out


def caption(data):
    rows = [
        f'{x["snapshot_rank"]}. {x["team"]} — {x["points"]} points, {x["played"]} played, GD {x["gd"]:+d}'
        for x in data["table"]
    ]
    replay = f'Requested {data["requested_through"]}; clipped by replay clock.' if (
        data["requested_through"] != data["through_source_date"]) else None
    return "\n".join(filter(None, [
        f'{data["competition"]} · Top {len(rows)} of {data["total"]}',
        f'Through {data["through_source_date"]} ({data["source_timezone"]})',
        replay,
        "Synthetic demo · Not live or official" if data["synthetic"] else "Snapshot · Not live or official",
        *rows,
        f'Source: {data["source"]}',
        f'Counted results: {data["counted_results"]}; conflicts excluded: {data["conflicting_fixtures_excluded"]}',
        LIMITS,
    ]))


def standings_data(snapshot, through):
    data = snapshot.query("compute_standings", {"through": through, "offset": 0, "limit": TOP})
    if not data["counted_results"]:
        raise ValueError("No completed results in the requested source-calendar period.")
    return data


def render_standings(data, theme):
    ink, context, accent, muted, rule_color = THEMES[theme]
    raw = (TEMPLATES / f"relay-standings-{theme}.svg").read_bytes()
    root = ET.fromstring(raw)
    common = root.find(_tag("g"))
    if (root.tag != _tag("svg") or root.get("viewBox") != "0 0 826 837" or common is None
            or [node.tag for node in list(common)[:3]] != [_tag("rect"), _tag("path"), _tag("g")]):
        raise ValueError("Unexpected local Relay standings master.")
    # Keep the actual approved Relay masthead artwork, rounded edge and pitch diagonal,
    # and replace the demonstration text/figures rather than modifying the design master.
    for demo in list(common)[3:]:
        common.remove(demo)
    root.find(_tag("title")).text = f'{data["competition"]} — GitBall snapshot standings'
    root.find(_tag("desc")).text = caption(data)

    def txt(x, y, value, size, color=ink, *, weight=500, anchor="start", spacing=0):
        ET.SubElement(common, _tag("text"), {"x": str(x), "y": str(y), "fill": color,
                     "font-size": str(size), "font-weight": str(weight), "text-anchor": anchor,
                     "letter-spacing": str(spacing)}).text = str(value)

    def rule(y):
        ET.SubElement(common, _tag("path"), {"d": f"M55 {y}H770", "stroke": rule_color,
                                          "stroke-opacity": ".32", "stroke-width": "2"})

    demo = data["synthetic"]
    n = len(data["table"])
    txt(774, 75, "DEMO SNAPSHOT" if demo else "ARCHIVE SNAPSHOT", 21, color=context,
        anchor="end", spacing=3)
    txt(55, 142, f"TABLE · TOP {n} OF {data['total']}", 23, color=accent, weight=750, spacing=3)
    title_lines = _wrap(data["competition"], 42, 715)
    for i, line in enumerate(title_lines):
        txt(55, 190 + i * 48, line, 42, weight=850)
    txt(55, 271, f"Through {data['through_source_date']} · Not official or live", 24, color=muted)
    if data["conflicting_fixtures_excluded"]:
        txt(770, 302, f"{data['conflicting_fixtures_excluded']} conflicting fixtures excluded",
            21, color=muted, anchor="end")
    rule(316)
    for x, value in ((57, "#"), (113, "TEAM"), (545, "P"), (645, "GD"), (770, "PTS")):
        txt(x, 351, value, 21, color=context, weight=750, anchor="start" if x < 200 else "end")

    for i, row in enumerate(data["table"]):
        y = 411 + i * 65
        rank = _row_number(row["snapshot_rank"], 20000, lower=1)
        played = _row_number(row["played"], 10000)
        difference = _row_number(row["gd"], 99999, lower=-99999)
        points = _row_number(row["points"], 30000)
        labels = _wrap(row["team"], 27, 360)
        if _units(str(rank)) * 24 > 52:
            raise ValueError("A rank exceeds the artwork limits. Use --format text.")
        rule(y - 40)
        txt(57, y, rank, 24, color=muted)
        for j, label in enumerate(labels):
            txt(113, y - (12 if len(labels) == 2 else 0) + j * 29, label, 27, weight=650)
        txt(545, y, played, 20 if played >= 1000 else 24, anchor="end")
        txt(645, y, f"{difference:+d}", 20 if abs(difference) >= 1000 else 24, anchor="end")
        txt(770, y, points, 27 if points >= 1000 else 41, color=accent, weight=850, anchor="end")
    rule(705)
    for i, line in enumerate(_wrap("Source: " + data["source"], 22, 715)):
        txt(55, 742 + i * 27, line, 22, color=muted)
    txt(55, 803, "Snapshot ranking · 3/1/0 · Shared ties", 21, color=muted)
    ET.register_namespace("", NS)
    return ET.tostring(root, encoding="unicode") + "\n"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    snapshot_arguments(parser)
    parser.add_argument("--through", required=True, help="Inclusive ending date in the source calendar (YYYY-MM-DD).")
    parser.add_argument("--theme", choices=THEMES, default="dark")
    parser.add_argument("--format", choices=("svg", "text"), default="svg")
    args = parser.parse_args()
    snapshot = snapshot_from_args(parser, args)
    try:
        # Keep CLI error output independent of arbitrary input details.
        data = standings_data(snapshot, args.through)
        output = caption(data) + "\n" if args.format == "text" else render_standings(data, args.theme)
    except ValueError as exc:
        parser.exit(2, f"No standings card: {exc}\n")
    except (OSError, ET.ParseError, TypeError, OverflowError, RecursionError):
        parser.exit(2, "Could not render the local standings snapshot.\n")
    sys.stdout.buffer.write(output.encode("utf-8"))


if __name__ == "__main__":
    main()
