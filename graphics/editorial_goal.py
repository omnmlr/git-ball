"""Make an opt-in, not-live editorial graphic from a supplied explicit goal replay."""
import argparse
from datetime import date
from html import escape
import json
from pathlib import Path
import re
import sqlite3
import tempfile

from match_events import EventLedger, ReplayError, _unique_object
from .cards import MAX_JSON, clipped, label, match_date, rect, txt
from .editorial_result import _brand, _club_layout, _name_width, _theme

MINUTE = re.compile(r"(?:[1-9]|[1-9][0-9]|1[01][0-9]|120|(?:45|90|105|120)\+[1-9][0-9]?)\Z", re.ASCII)
IDENTITY = ("provider", "match_id", "sequence", "source_ref")
MODE_LABEL = {"historical": "RECORDED GOAL", "synthetic": "DEMO · SYNTHETIC"}


def _exact_keys(value, required, optional=()):
    return isinstance(value, dict) and set(required) <= value.keys() <= set(required) | set(optional)


def selected_goal(doc):
    """Validate an entire supplied one-fixture stream; reject goals corrected within it."""
    if not _exact_keys(doc, ("fixture", "source", "data_mode", "target_sequence", "events"), ("details",)):
        raise ValueError("Expected a goal preview document.")
    fixture = doc["fixture"]
    if not _exact_keys(fixture, ("provider", "match_id", "competition", "home", "away")):
        raise ValueError("Expected fixture identity and team labels.")
    home = label(fixture["home"], limit=70)
    away = label(fixture["away"], limit=70)
    competition, source = label(fixture["competition"]), label(doc["source"])
    mode, target = doc["data_mode"], doc["target_sequence"]
    if home.casefold() == away.casefold() or not isinstance(mode, str) or mode not in MODE_LABEL or type(target) is not int:
        raise ValueError("Expected distinct teams, an explicit target sequence and recorded/demo mode.")
    stream = doc["events"]
    if not isinstance(stream, list) or not stream or any(
            not isinstance(row, dict) or (row.get("provider"), row.get("match_id")) != (fixture["provider"], fixture["match_id"])
            for row in stream):
        raise ValueError("All event evidence must match the same identified fixture.")
    with tempfile.TemporaryDirectory(prefix="gitball-goal-preview-") as directory:
        receipt = EventLedger(Path(directory) / "replay.sqlite").apply(stream)
    accepted = receipt["accepted"]
    if receipt["duplicates"]:
        raise ValueError("Submit each event once in sequence order.")
    goal = next((row for row in accepted if row["sequence"] == target), None)
    if goal is None or goal["kind"] != "goal":
        raise ValueError("The target must be an explicit goal; a score is not goal evidence.")
    if any(row.get("corrects_sequence") == target for row in accepted):
        raise ValueError("That goal was overturned in the supplied replay.")
    minute, scorer = None, None
    if "details" in doc:
        details = doc["details"]
        if not _exact_keys(details, (*IDENTITY, "source"), ("minute", "scorer")) or any(
                type(details[key]) is not type(goal[key]) or details[key] != goal[key] for key in IDENTITY):
            raise ValueError("Optional details must identify the exact goal and their source.")
        detail_source = label(details["source"])
        if "minute" in details:
            minute = details["minute"]
            if not isinstance(minute, str) or not MINUTE.fullmatch(minute):
                raise ValueError("Expected an explicit football minute, for example 67 or 90+8.")
        if "scorer" in details:
            scorer = label(details["scorer"], limit=70)
        if not scorer and not minute:
            raise ValueError("Optional details need a scorer or a minute.")
    else:
        detail_source = None
    return {
        "home": home, "away": away, "competition": competition, "source": source, "mode": mode,
        "score": goal["score"], "team": home if goal["side"] == "home" else away,
        "source_ref": goal["source_ref"], "event_time": goal["event_time"], "observed_at": goal["observed_at"],
        "minute": minute, "scorer": scorer, "detail_source": detail_source,
    }


def caption(item):
    minute = (" · " + item["minute"] + "′") if item["minute"] else ""
    scorer = item["scorer"] or "Scorer unavailable"
    home, away = item["score"]
    lines = [
        f'Goal credited to {item["team"]}{minute} · {scorer}',
        f'Score after goal: {item["home"]} {home}–{away} {item["away"]}',
        f'{item["competition"]} · {match_date(date.fromisoformat(item["event_time"][:10]))} UTC',
        f'Source: {item["source"]} · {MODE_LABEL[item["mode"]]} · Not live',
    ]
    if item["detail_source"]:
        lines.append(f'Scorer/minute source: {item["detail_source"]}')
    lines.append(f'Event: {item["event_time"]} · Observed: {item["observed_at"]} · {item["source_ref"]}')
    return "\n".join(lines)


def _headline(name, width=520):
    parts = name.split()
    options = [(name, "")] + [(" ".join(parts[:i]), " ".join(parts[i:])) for i in range(1, len(parts))]
    for size in (44, 40, 36, 32):
        fits = [pair for pair in options if max(map(_name_width, pair)) * size <= width]
        if fits:
            first, second = min(fits, key=lambda pair: (bool(pair[1]), abs(_name_width(pair[0]) - _name_width(pair[1]))))
            return size, [first, second] if second else [first]
    return 32, [clipped(name, width, 32)]


def editorial_goal(item, *, theme):
    canvas, surface, ink, secondary, accent, rule = (
        _theme(theme)[key] for key in ("canvas", "surface", "text", "secondary", "accent", "rule"))
    home, away = item["score"]
    title = f'Goal credited to {item["team"]}: {item["home"]} {home}–{away} {item["away"]}'
    size, headline = _headline(item["scorer"] or item["team"])
    support = f'Credited to {item["team"]}' if item["scorer"] else "Scorer unavailable"
    result = [
        '<svg xmlns="http://www.w3.org/2000/svg" width="720" height="840" viewBox="0 0 720 840" role="img" aria-labelledby="title desc">',
        f'<title id="title">{escape(title)}</title><desc id="desc">{escape(caption(item))}</desc>',
        '<g font-family="Manrope, Inter, system-ui, sans-serif">',
        rect(0, 0, 720, 840, canvas), _brand(theme),
        txt(676, 63, MODE_LABEL[item["mode"]], 22, secondary, weight=700, anchor="end", spacing=1.5),
        f'<path d="M44 89H676" stroke="{rule}"/>',
        f'<path d="M44 122H676V467L607 536H44Z" fill="{surface}"/>',
        f'<path d="M600 122v414m-178 0a178 178 0 0 1 178-178m0-129h76m-76 94h76" fill="none" stroke="{rule}" stroke-width="1.4"/>',
        f'<path d="M44 122h88" stroke="{accent}" stroke-width="5"/>',
        txt(70, 171, clipped(item["competition"], 425, 24), 24, secondary, weight=700, spacing=1),
    ]
    if item["minute"]:
        result.append(txt(649, 171, item["minute"] + "′", 35, accent, weight=700, anchor="end"))
    result.extend((
        '<g font-family="Barlow Condensed, Arial Narrow, Arial, sans-serif">',
        txt(67, 355, "GOAL", 176, ink, weight=700),
        *(txt(70, y, line, size, ink, weight=700) for y, line in zip((416, 464), headline)),
        '</g>',
        txt(70, 503 if len(headline) > 1 else 466, clipped(support, 540, 24), 24, secondary),
        f'<path d="M44 561H676" stroke="{rule}"/>',
        txt(360, 603, "SCORE AFTER GOAL", 25, secondary, weight=700, anchor="middle", spacing=1.4),
        '<g font-family="Barlow Condensed, Arial Narrow, Arial, sans-serif" font-variant-numeric="tabular-nums">',
        txt(360, 671, f"{home} – {away}", 87, ink, weight=700, anchor="middle"),
        '</g>',
    ))
    for x, team in ((202, item["home"]), (518, item["away"])):
        club_size, lines = _club_layout(team, 252)
        for y, line in zip((704, 732) if len(lines) > 1 else (719,), lines):
            result.append(txt(x, y, line, club_size, ink, weight=700, anchor="middle"))
    result.extend((
        f'<path d="M44 752H676" stroke="{rule}"/>',
        txt(44, 785, clipped("Source: " + item["source"], 625, 24), 24, secondary, weight=700),
        txt(44, 819, match_date(date.fromisoformat(item["event_time"][:10])) + " · UTC", 23, secondary),
        txt(676, 819, "Not live", 23, accent, weight=700, anchor="end"),
        "</g></svg>",
    ))
    return "\n".join(result) + "\n"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("payload", type=Path, help="local fixture, events and optional exact goal details JSON")
    parser.add_argument("--theme", choices=("dark", "light"), default="dark")
    parser.add_argument("--format", choices=("svg", "text"), default="svg")
    args = parser.parse_args()
    try:
        with args.payload.open("rb") as input_stream:
            raw = input_stream.read(MAX_JSON + 1)
        if not raw or len(raw) > MAX_JSON:
            raise ValueError("Expected a goal fixture document up to 24 KiB.")
        item = selected_goal(json.loads(raw.decode("utf-8"), object_pairs_hook=_unique_object))
        print(editorial_goal(item, theme=args.theme) if args.format == "svg" else caption(item), end="\n")
    except (OSError, sqlite3.Error, UnicodeError, RecursionError, ValueError) as exc:
        parser.exit(2, f"No goal graphic: {exc if isinstance(exc, ReplayError) else 'check the local fixture, exact event evidence and design assets.'}\n")


if __name__ == "__main__":
    main()
