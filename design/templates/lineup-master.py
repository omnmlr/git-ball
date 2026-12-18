#!/usr/bin/env python3
"""Editable GitBall lineup master. Preview-only; not wired to any transport."""

import argparse
from html import escape
import json
from pathlib import Path
import re
import sys
import unicodedata

PALETTES = {
    "light": ("#FFFFFF", "#F6F3FC", "#191622", "#5B536B", "#5D35BC", "#FFFFFF", "#9286AE"),
    "dark": ("#111017", "#211733", "#F7F5FF", "#C4BACF", "#C5A9FF", "#20122E", "#8473A0"),
}
SUPPORTED_FORMATIONS = {"3-4-3", "3-5-2", "4-2-3-1", "4-3-3", "4-4-2", "4-5-1", "5-3-2"}


def label(value, cap):
    if not isinstance(value, str) or not 1 <= len(value) <= cap:
        raise ValueError("Invalid lineup label")
    if value != value.strip() or any(unicodedata.category(c).startswith("C") for c in value):
        raise ValueError("Invalid lineup label")
    return value


def validate(data):
    if not isinstance(data, dict) or set(data) != {"team", "opponent", "competition", "source", "sample", "formation", "starters"}:
        raise ValueError("Expected lineup context and starting XI")
    for name, cap in (("team", 80), ("opponent", 80), ("competition", 55), ("source", 70)):
        label(data[name], cap)
    if type(data["sample"]) is not bool:
        raise ValueError("Sample status must be explicit")
    formation = data["formation"]
    if formation is not None and (not isinstance(formation, str) or formation not in SUPPORTED_FORMATIONS):
        raise ValueError("Use an approved formation or null")
    starters = data["starters"]
    if not isinstance(starters, list) or len(starters) != 11:
        raise ValueError("Starting XI must have exactly 11 players")
    expected = [1] + [int(n) for n in formation.split("-")] if formation else None
    order = []
    counts = [0] * len(expected) if expected else []
    seen = set()
    for row in starters:
        if not isinstance(row, dict) or set(row) != {"number", "name", "row"}:
            raise ValueError("Invalid starter")
        number = row["number"]
        if type(number) is not int or not 1 <= number <= 99 or number in seen:
            raise ValueError("Invalid or duplicate shirt number")
        seen.add(number)
        label(row["name"], 80)
        lane = row["row"]
        if expected:
            if type(lane) is not int or not 0 <= lane < len(expected):
                raise ValueError("Confirmed formation needs explicit player rows")
            counts[lane] += 1
        elif lane is not None:
            raise ValueError("Unknown formation must use the unpositioned roster")
        order.append(row)
    if expected and counts != expected:
        raise ValueError("Player rows do not fit the stated formation")
    return order


def short(value, cap):
    if len(value) <= cap:
        return value
    index = cap - 1
    while index and index < len(value) and unicodedata.combining(value[index]):
        index -= 1
    return value[:index].rstrip() + "…"


def lines(value, cap, depth=2):
    if len(value) <= cap:
        return [value]
    match = list(re.finditer(r"\s+|-", value[:cap + 1]))
    if match:
        edge = match[-1].end()
        if edge < len(value) and value[:edge].strip() and value[edge:].strip():
            left, right = value[:edge].rstrip(), value[edge:].lstrip()
            return [left, *lines(right, cap, depth - 1)] if depth > 2 else [left, short(right, cap)]
    return [short(value, cap)]


def plain(data):
    order = validate(data)
    formation = "Formation: " + data["formation"] if data["formation"] else "Formation not available"
    return "\n".join([
        ("Demo lineup — " if data["sample"] else "") + data["team"] + " vs " + data["opponent"],
        data["competition"], "Starting XI", formation,
        *[str(player["number"]) + "  " + player["name"] for player in order],
        ("Demo data: " if data["sample"] else "Source: ") + data["source"],
    ])


def render(data, theme):
    players = validate(data)
    canvas, surface, ink, secondary, accent, on_accent, rule = PALETTES[theme]

    def text(x, y, value, size, weight=600, *, fill=ink, align="start", family="Inter, DejaVu Sans, sans-serif", max_width=None):
        # Guard narrow lanes even on an installed font with wider glyphs.
        units = sum(.9 if c in "MWmw" else .75 if c.isupper() else .34 if c in "ilIıǐ .’'-" else .63 for c in value)
        constrain = (f' textLength="{max_width}" lengthAdjust="spacingAndGlyphs"'
                     if max_width and units * size > max_width else "")
        return (f'<text x="{x}" y="{y}" fill="{fill}" text-anchor="{align}" '
                f'font-family="{family}" font-weight="{weight}" font-size="{size}"{constrain}>{escape(value)}</text>')

    def line(x, y, x2, y2, color=rule, width=2):
        return f'<path d="M{x} {y}H{x2}" stroke="{color}" stroke-width="{width}"/>' if y == y2 else f'<path d="M{x} {y}L{x2} {y2}" stroke="{color}" stroke-width="{width}"/>'

    title = data["team"] + " starting XI"
    art = [
        '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1080 1350" width="1080" height="1350" role="img" aria-labelledby="title desc">',
        f'<title id="title">{escape(title)}</title><desc id="desc">{escape(plain(data))}</desc>',
        f'<rect width="1080" height="1350" fill="{canvas}"/>',
        f'<path d="M0 0H1080V12H0Z" fill="{accent}"/>',
        text(58, 79, "GitBall", 44, 750),
        text(1022, 77, short(data["competition"], 30), 33, 600, fill=secondary, align="end", max_width=550),
        text(55, 185, "Starting XI", 113, 750, family="Barlow Condensed, DejaVu Sans, sans-serif"),
        text(59, 244, short(data["team"], 33), 51, 750, max_width=960),
        text(60, 292, "vs " + short(data["opponent"], 37), 35, 550, fill=secondary, max_width=730),
        line(60, 324, 1020, 324),
    ]
    if data["sample"]:
        # Mark fictional content near the masthead so a cropped graphic remains identifiable.
        art.append(f'<rect x="232" y="46" width="103" height="42" rx="3" fill="{surface}" stroke="{rule}"/>')
        art.append(text(284, 76, "Demo", 29, 700, fill=accent, align="middle"))
    if data["formation"]:
        art.extend([
            text(1020, 288, data["formation"], 49, 750, fill=accent, align="end",
                 family="Barlow Condensed, DejaVu Sans, sans-serif"),
            f'<rect x="60" y="350" width="960" height="830" rx="14" fill="{surface}"/>',
            f'<g fill="none" stroke="{rule}" stroke-opacity=".55" stroke-width="3" aria-hidden="true">'
            '<rect x="90" y="376" width="900" height="778" rx="2"/>'
            '<path d="M90 765H990M342 376V480H738V376M435 376V420H645V376'
            'M342 1154V1050H738V1154M435 1154V1110H645V1154"/>'
            '<circle cx="540" cy="765" r="97"/></g>',
        ])
        row_count = len(data["formation"].split("-")) + 1
        for lane in range(row_count):
            row = [player for player in players if player["row"] == lane]
            y = round(1028 - lane * 614 / (row_count - 1))
            step = min(286, 900 / len(row))
            for i, player in enumerate(row):
                x = round(540 + (i - (len(row) - 1) / 2) * step)
                cap = 8 if len(row) == 5 else 11
                name = lines(player["name"], cap, 3 if len(row) <= 4 and row_count < 5 else 2)
                art.append(f'<g><title>{escape(str(player["number"]) + " " + player["name"])}</title>')
                art.append(f'<circle cx="{x}" cy="{y}" r="34" fill="{accent}"/>')
                art.append(text(x, y + 16, str(player["number"]), 48, 700,
                                fill=on_accent, align="middle", family="Barlow Condensed, DejaVu Sans, sans-serif"))
                for j, part in enumerate(name):
                    art.append(text(x, y + 79 + j * 37, part, 38 if len(row) <= 4 else 36,
                                    700, align="middle", max_width=round(step - 24)))
                art.append("</g>")
    else:
        art.append(text(60, 381, "Formation not available", 36, 500, fill=secondary))
        for column in range(2):
            prepared = [(player, lines(player["name"], 19)) for player in players[column * 6:(column + 1) * 6]]
            extra = min(38, 100 // max(1, sum(len(wrap) > 1 for _, wrap in prepared[:-1])))
            x, y = 62 + column * 510, 440
            for player, wrap in prepared:
                art.append(line(x, y, x + 440, y))
                art.append(f'<g><title>{escape(str(player["number"]) + " " + player["name"])}</title>')
                art.append(text(x, y + 64, str(player["number"]), 52, 700, fill=accent,
                                family="Barlow Condensed, DejaVu Sans, sans-serif"))
                for j, part in enumerate(wrap):
                    art.append(text(x + 72, y + 63 + j * 35, part, 36, 650, max_width=360))
                art.append("</g>")
                y += 112 + (extra if len(wrap) > 1 else 0)
    art.extend([
        line(60, 1202, 1020, 1202),
        text(60, 1256, "Sports, for everyone.", 32, 600, fill=secondary),
        text(1020, 1256, "Demo lineup" if data["sample"] else "Starting lineup",
             32, 700, fill=accent, align="end"),
        text(60, 1300, ("Demo data: " if data["sample"] else "Source: ") + short(data["source"], 49),
             27, 500, fill=secondary),
        "</svg>",
    ])
    return "\n".join(art)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("input", type=Path, help="Local operator-supplied lineup JSON")
    parser.add_argument("--theme", choices=sorted(PALETTES), default="dark")
    parser.add_argument("--text", action="store_true", help="Emit full-name accessible lineup")
    args = parser.parse_args()
    try:
        with args.input.open("rb") as f:
            raw = f.read(8193)
        if len(raw) > 8192:
            raise ValueError("Input exceeds 8192 bytes")
        data = json.loads(raw)
        print(plain(data) if args.text else render(data, args.theme))
    except (ValueError, OSError) as exc:
        print(f"Lineup not rendered: {type(exc).__name__}", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
