"""Opt-in offline starting-XI cards from operator-supplied roster evidence."""

import argparse
from html import escape
import json
from pathlib import Path
import re
import sys
import unicodedata

from match_events import _unique_object
from .editorial_result import _brand, _theme

THEMES = ("dark", "light")
SUPPORTED_FORMATIONS = {"3-4-3", "3-5-2", "4-2-3-1", "4-3-3", "4-4-2", "4-5-1", "5-3-2"}


def label(value, cap):
    if not isinstance(value, str) or not 1 <= len(value) <= cap:
        raise ValueError("Invalid lineup label")
    if value != value.strip() or any(unicodedata.category(c).startswith("C") for c in value):
        raise ValueError("Invalid lineup label")
    return value


def verified_context(data):
    required = {"team", "opponent", "competition", "source", "sample", "starters"}
    optional = {"formation", "formation_confirmed", "formation_source", "source_ref", "reuse_basis"}
    if not isinstance(data, dict) or not required <= data.keys() <= required | optional:
        raise ValueError("Expected lineup context and starting XI.")
    for name, cap in (("team", 80), ("opponent", 80), ("competition", 55), ("source", 70)):
        label(data[name], cap)
    if " ".join(data["team"].casefold().split()) == " ".join(data["opponent"].casefold().split()):
        raise ValueError("The opponent must be distinct from the supplied team.")
    if type(data["sample"]) is not bool or type(data.get("formation_confirmed", False)) is not bool:
        raise ValueError("Sample and formation status must be explicit booleans.")
    if not data["sample"] and any(not data.get(key) for key in ("source_ref", "reuse_basis")):
        raise ValueError("A non-demo lineup needs a traceable source reference and reuse basis.")
    for key in ("source_ref", "reuse_basis", "formation_source"):
        if key in data:
            label(data[key], 220)
    proposed = data.get("formation")
    if proposed is not None:
        label(proposed, 32)
    formation = proposed if data.get("formation_confirmed") else None
    if data.get("formation_confirmed") and (formation not in SUPPORTED_FORMATIONS or not data.get("formation_source")):
        raise ValueError("A confirmed formation needs a supported shape and formation source.")
    starters = data["starters"]
    if not isinstance(starters, list) or len(starters) != 11:
        raise ValueError("Starting XI must have exactly 11 known players.")
    expected = [1] + [int(n) for n in formation.split("-")] if formation else None
    order = []
    counts = [0] * len(expected) if expected else []
    seen, names = set(), set()
    for row in starters:
        if not isinstance(row, dict) or not {"number", "name"} <= row.keys() <= {"number", "name", "row"}:
            raise ValueError("Each starter needs a full name and supplied shirt number.")
        number = row["number"]
        if type(number) is not int or not 1 <= number <= 99 or number in seen:
            raise ValueError("Invalid or duplicate shirt number.")
        seen.add(number)
        name = label(row["name"], 80)
        key = unicodedata.normalize("NFKC", " ".join(name.split())).casefold()
        if key in names:
            raise ValueError("Starter names must be distinguishable in the supplied evidence.")
        names.add(key)
        lane = row.get("row")
        if expected:
            if type(lane) is not int or not 0 <= lane < len(expected):
                raise ValueError("Confirmed formation needs explicit player rows.")
            counts[lane] += 1
        order.append({"number": number, "name": name, "row": lane if expected else None})
    if expected and counts != expected:
        raise ValueError("Player rows do not fit the stated formation.")
    return {"team": data["team"], "opponent": data["opponent"], "competition": data["competition"],
            "source": data["source"], "sample": data["sample"], "formation": formation, "starters": order,
            **({"formation_source": data["formation_source"]} if formation else {}),
            **{key: data[key] for key in ("source_ref", "reuse_basis") if key in data}}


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


def _plain(data):
    if data["formation"]:
        setup = f'Formation: {data["formation"]} · Schematic, not tracked positions'
    else:
        setup = "Formation not verified · Unpositioned roster"
    parts = [
        ("Demo lineup — " if data["sample"] else "") + data["team"] + " vs " + data["opponent"],
        data["competition"], "Starting XI · Not live", setup,
        *[str(player["number"]) + "  " + player["name"] for player in data["starters"]],
        ("Demo data: " if data["sample"] else "Source: ") + data["source"],
    ]
    for key, prefix in (("formation_source", "Formation source"), ("source_ref", "Source reference"),
                        ("reuse_basis", "Operator-supplied reuse basis")):
        if key in data:
            parts.append(prefix + ": " + data[key])
    return "\n".join(parts)


def plain(data):
    return _plain(verified_context(data))


def render(data, theme):
    data = verified_context(data)
    players = data["starters"]
    colors = _theme(theme)
    canvas, surface, ink, secondary, accent, rule = (colors[key] for key in
        ("canvas", "surface", "text", "secondary", "accent", "rule"))
    on_accent = "#20122E" if theme == "dark" else "#FFFFFF"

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
    field = bool(data["formation"])
    defs = []
    if theme == "dark":
        # Same three-stop near-black violet ground as the accepted scorecard.
        defs.append('<linearGradient id="lineup-night" x1="0%" y1="8%" x2="100%" y2="98%">'
                    '<stop offset="0" stop-color="#100D19"/><stop offset=".53" stop-color="#161022"/>'
                    '<stop offset="1" stop-color="#221337"/></linearGradient>')
        canvas = "url(#lineup-night)"
    if field:
        defs.append('<clipPath id="formation-boundary"><rect x="90" y="376" width="900" height="778"/></clipPath>')
    art = [
        '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1080 1350" width="1080" height="1350" role="img" aria-labelledby="title desc">',
        f'<title id="title">{escape(title)}</title><desc id="desc">{escape(_plain(data))}</desc>',
        *(["<defs>" + "".join(defs) + "</defs>"] if defs else []),
        f'<rect width="1080" height="1350" fill="{canvas}"/>',
        '<g transform="translate(12 24) scale(1.12)">' + _brand(theme) + "</g>",
        text(1020, 80, short(data["competition"].upper(), 30), 30, 600, fill=secondary, align="end", max_width=560),
        line(60, 112, 1020, 112, width=2),
        text(55, 221, "Starting XI", 105, 750, family="Barlow Condensed, DejaVu Sans, sans-serif"),
        text(59, 276, short(data["team"], 33), 49, 750, max_width=960),
        text(60, 324, "vs " + short(data["opponent"], 37), 35, 550, fill=secondary, max_width=730),
    ]
    if data["sample"]:
        # Plain qualifier stays visible when the fixture is cropped above its footer.
        art.append(text(270, 80, "DEMO", 25, 700, fill=secondary))
    if data["formation"]:
        art.extend([
            text(1020, 320, data["formation"], 49, 750, fill=accent, align="end",
                 family="Barlow Condensed, DejaVu Sans, sans-serif"),
            f'<rect x="90" y="376" width="900" height="778" fill="{surface}" fill-opacity="{".20" if theme == "dark" else ".65"}"/>',
            # Echo the reference's direction at low contrast, in one schematic only.
            f'<path d="{" ".join(f"M{x} 376l-270 778" for x in range(400, 1270, 86))}" '
            f'clip-path="url(#formation-boundary)" fill="none" stroke="{accent}" stroke-opacity=".075" stroke-width="2" aria-hidden="true"/>',
            f'<g fill="none" stroke="{rule}" stroke-opacity=".83" stroke-width="3" aria-hidden="true">'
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
        art.append(text(60, 381, "Formation not verified", 36, 500, fill=secondary))
        for column in range(2):
            prepared = [(player, lines(player["name"], 19)) for player in players[column * 6:(column + 1) * 6]]
            extra = min(38, 100 // max(1, sum(len(wrap) > 1 for _, wrap in prepared[:-1])))
            x, y = 62 + column * 510, 440
            for player, wrap in prepared:
                art.append(f'<g><title>{escape(str(player["number"]) + " " + player["name"])}</title>')
                art.append(text(x, y + 64, str(player["number"]), 52, 700, fill=accent,
                                family="Barlow Condensed, DejaVu Sans, sans-serif"))
                for j, part in enumerate(wrap):
                    art.append(text(x + 72, y + 63 + j * 35, part, 36, 650, max_width=360))
                art.append("</g>")
                y += 112 + (extra if len(wrap) > 1 else 0)
    art.extend([
        line(60, 1202, 1020, 1202),
        text(60, 1256, "Not live", 32, 700, fill=secondary),
        text(1020, 1256, "Formation schematic" if data["formation"] else "No positions shown",
             32, 700, fill=accent, align="end"),
        text(60, 1300, ("Demo data: " if data["sample"] else "Source: ") + short(data["source"], 49),
             27, 500, fill=secondary),
        "</svg>",
    ])
    return "\n".join(art)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("input", type=Path, help="Local operator-supplied lineup JSON")
    parser.add_argument("--theme", choices=THEMES, default="dark")
    parser.add_argument("--text", action="store_true", help="Emit full-name accessible lineup")
    args = parser.parse_args()
    try:
        with args.input.open("rb") as f:
            raw = f.read(8193)
        if len(raw) > 8192:
            raise ValueError("Input exceeds 8192 bytes")
        data = json.loads(raw, object_pairs_hook=_unique_object)
        print(plain(data) if args.text else render(data, args.theme))
    except (ValueError, OSError, OverflowError, RecursionError) as exc:
        print(f"Lineup not rendered: {type(exc).__name__}", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
