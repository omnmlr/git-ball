"""Opt-in editorial full-time art from a validated archive result; no event inference."""

from functools import lru_cache
from html import escape
import json
from pathlib import Path
import re
import unicodedata
import xml.etree.ElementTree as ET

from .cards import Match, clipped, iso_date, label, match_date, observed, rect, txt

DESIGN = Path(__file__).resolve().parents[1] / "design"
W, H = 720, 756
SVG = "{http://www.w3.org/2000/svg}"
MODE_LABEL = {"historical": "ARCHIVE RESULT", "snapshot": "SNAPSHOT · NOT LIVE", "synthetic": "DEMO · SYNTHETIC"}
COLORS = ("canvas", "surface", "text", "secondary", "accent", "rule")
HEX = re.compile(r"#[0-9A-Fa-f]{6}\Z")
BRAND_ELEMENTS = {"g", "path", "circle"}
BRAND_ATTRS = {"d", "cx", "cy", "r", "fill", "stroke", "stroke-width", "stroke-linecap", "stroke-linejoin"}


def _bounded(path):
    with path.open("rb") as source:
        data = source.read(32769)
    if not data or len(data) > 32768:
        raise ValueError("Editorial design asset is missing or out of bounds.")
    return data


@lru_cache(maxsize=2)
def _theme(theme):
    if theme not in {"light", "dark"}:
        raise ValueError("Unknown editorial theme.")
    try:
        values = json.loads(_bounded(DESIGN / "tokens.json"))["colors"][theme]
        if any(not isinstance(values[k], str) or not HEX.fullmatch(values[k]) for k in COLORS):
            raise ValueError("Invalid editorial design colors.")
        return {k: values[k] for k in COLORS}
    except (OSError, KeyError, TypeError) as exc:
        raise ValueError("Editorial design tokens are unavailable.") from exc


@lru_cache(maxsize=2)
def _brand(theme):
    # Fixed, reviewed outlines from the package. No user-provided paths/markup.
    try:
        parsed = ET.fromstring(_bounded(DESIGN / "brand" / f"gitball-wordmark-{theme}.svg"))
    except (OSError, ET.ParseError) as exc:
        raise ValueError("Editorial GitBall wordmark asset is unavailable.") from exc
    if parsed.tag != SVG + "svg" or parsed.get("viewBox") != "0 0 232 86":
        raise ValueError("Editorial GitBall wordmark dimensions changed.")
    color = parsed.get("color", "")
    if not HEX.fullmatch(color):
        raise ValueError("Editorial GitBall wordmark color changed.")

    def element(node):
        if node.tag in (SVG + "title", SVG + "desc"):
            return ""
        tag = node.tag.removeprefix(SVG)
        if not node.tag.startswith(SVG) or tag not in BRAND_ELEMENTS or not set(node.attrib) <= BRAND_ATTRS:
            raise ValueError("Editorial wordmark must contain only approved vector outlines.")
        for key in ("fill", "stroke"):
            value = node.get(key)
            if value not in (None, "currentColor", "none") and not HEX.fullmatch(value):
                raise ValueError("Unexpected editorial wordmark paint.")
        attrs = "".join(f' {k}="{escape(v.replace("currentColor", color), quote=True)}"'
                        for k, v in node.attrib.items())
        return f"<{tag}{attrs}>" + "".join(element(child) for child in node) + f"</{tag}>"

    return '<g transform="translate(42 20) scale(.67)">' + "".join(element(child) for child in parsed) + "</g>"


def _name_width(text):
    """Portable approximate Manrope/Arial advances; not font shaping."""
    total = 0.0
    for ch in text:
        if unicodedata.combining(ch):
            continue
        if ch in "ilI.,'’:- ":
            total += .31
        elif ch in "ftjr()":
            total += .40
        elif ch in "MWmw@%":
            total += .90
        elif ch.isascii() or "LATIN" in unicodedata.name(ch, ""):
            total += .72 if ch.isupper() else .61
        else:
            total += 1
    return total


def _club_layout(name, max_width=252):
    """Preserve both lines down to 23px; full name remains in the title."""
    pieces = name.split()
    candidates = [(name, "")] + [(" ".join(pieces[:i]), " ".join(pieces[i:]))
                                    for i in range(1, len(pieces))]
    for size in (26, 25, 24, 23):
        fitting = [pair for pair in candidates if max(map(_name_width, pair)) * size <= max_width]
        if fitting:
            first, second = min(fitting, key=lambda pair: (bool(pair[1]), abs(_name_width(pair[0]) - _name_width(pair[1]))))
            return size, [first, second] if second else [first]
    size = 23

    def truncate(text):
        if _name_width(text) * size <= max_width:
            return text
        return next((text[:i].rstrip() + "…" for i in range(len(text) - 1, 0, -1)
                     if _name_width(text[:i].rstrip() + "…") * size <= max_width), "…")
    first, second = max(candidates, key=lambda pair: (
        sum(len(truncate(row).rstrip("…")) for row in pair),
        _name_width(pair[0]) * size <= max_width,
    ))
    return size, [truncate(row) for row in (first, second) if row]


def editorial_result(card, *, theme):
    """Build an accessible standalone compact master for an exact archived final."""
    colors = _theme(theme)
    if card.get("kind") != "match" or card.get("data_mode") not in MODE_LABEL:
        raise ValueError("Editorial layout requires a recorded full-time result.")
    mode = card["data_mode"]
    date = iso_date(card.get("date"))
    match = Match.read(card.get("match"), date)
    if match.goals is None:
        raise ValueError("Editorial layout requires a recorded full-time score.")
    competition = label(card.get("competition"), limit=100)
    source = label(card.get("source"), limit=100)
    seen = observed(card["observed_at"]) if card.get("observed_at") else None
    if mode == "snapshot" and not seen:
        raise ValueError("A snapshot needs an observation timestamp.")
    home, away = match.goals
    title = f"Full time: {match.home} {home}–{away} {match.away}"
    description = f"{match_date(date)} · {competition}. {MODE_LABEL[mode]}. Source: {source}. Not live."
    if seen:
        description += f" Observed: {seen}."
    context = match_date(date).upper() + " · " + competition
    score_size = 183 if max(home, away) >= 10 else 201
    footer2 = "Observed " + seen if seen else "Sports, for everyone."
    details = "Goalless at full time." if (home, away) == (0, 0) else "Scorers unavailable."
    canvas, surface, fg, secondary, accent, rule = (colors[k] for k in COLORS)
    result = [
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{W}" height="{H}" viewBox="0 0 {W} {H}" role="img" aria-labelledby="title desc">',
        f'<title id="title">{escape(title)}</title><desc id="desc">{escape(description)}</desc>',
        '<g font-family="Manrope, Inter, system-ui, sans-serif">',
        rect(0, 0, W, H, canvas), _brand(theme),
        txt(676, 63, MODE_LABEL[mode], 22, secondary, weight=700, anchor="end", spacing=1.5),
        f'<path d="M44 89H676" stroke="{rule}"/>',
        rect(0, 192, 720, 359, surface),
        f'<path d="M0 192H720V551H0ZM360 192v359M0 288h88v166H0m720-166h-88v166h88" fill="none" stroke="{rule}"/>',
        f'<circle cx="360" cy="371" r="156" fill="none" stroke="{rule}" stroke-width="1.3"/>',
        txt(360, 140, "FULL TIME", 29, accent, weight=700, anchor="middle", spacing=3),
        txt(360, 176, clipped(context, 620, 24), 24, secondary, weight=700, anchor="middle", spacing=.5),
        txt(219, 263, "HOME", 23, secondary, weight=700, anchor="middle", spacing=2),
        txt(501, 263, "AWAY", 23, secondary, weight=700, anchor="middle", spacing=2),
        '<g font-family="Barlow Condensed, Arial Narrow, Arial, sans-serif" font-variant-numeric="tabular-nums">',
        txt(219, 430, home, score_size, fg, weight=700, anchor="middle"),
        txt(501, 430, away, score_size, fg, weight=700, anchor="middle"),
        '</g>',
        f'<path d="M340 362h40" stroke="{accent}" stroke-width="9"/>',
    ]
    for x, club in ((219, match.home), (501, match.away)):
        size, lines = _club_layout(club)
        for y, line in zip((489, 517) if len(lines) > 1 else (503,), lines):
            result.append(txt(x, y, line, size, fg, weight=700, anchor="middle"))
    result.extend((
        txt(360, 610, details, 25, secondary, anchor="middle"),
        f'<path d="M44 653H676" stroke="{rule}"/>',
        txt(44, 689, clipped(f"Source: {source}", 625, 23), 23, secondary, weight=700),
        txt(44, 726, footer2, 22, secondary),
        txt(676, 726, "Not live", 22, accent, weight=700, anchor="end"),
        "</g></svg>",
    ))
    return "\n".join(result) + "\n"
