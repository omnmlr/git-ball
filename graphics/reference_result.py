"""Render the explicitly selected reference-style archive result from trusted art."""
from functools import lru_cache
from pathlib import Path
from xml.etree import ElementTree as ET

from .cards import Match, clipped, iso_date, label, match_date, observed
from .editorial_result import _bounded, _brand, _club_layout

NS = "{http://www.w3.org/2000/svg}"
MASTER = Path(__file__).resolve().parents[1] / "design/templates/fulltime-reference-dark.svg"
STATUS = {
    "historical": "Archive · Not live", "snapshot": "Snapshot · Not live",
    "synthetic": "Fictional demo · Not live",
}


@lru_cache(maxsize=1)
def _master():
    try:
        return _bounded(MASTER)
    except OSError as exc:
        raise ValueError("Reference full-time master is unavailable.") from exc


def _monogram(name):
    parts = ["".join(ch for ch in word if ch.isalnum()) for word in name.split()]
    words = [word for word in parts if word and not word.isdecimal() and word.casefold() not in {"fc", "afc", "sc"}]
    if not words:
        words = [part for part in parts if part]
    if not words:
        return "?"
    return (words[0] if len(words) == 1 else "".join(word[0] for word in words)).upper()[:3]


def reference_result(card):
    """Use the exact reference positions; archive data supplies no event or club colors."""
    mode = card.get("data_mode")
    if card.get("kind") != "match" or mode not in STATUS:
        raise ValueError("Reference layout requires a recorded full-time result.")
    day = iso_date(card.get("date"))
    result = Match.read(card.get("match"), day)
    if result.goals is None:
        raise ValueError("Reference layout requires a recorded full-time score.")
    competition = label(card.get("competition"), limit=100)
    source = label(card.get("source"), limit=100)
    seen = observed(card["observed_at"]) if card.get("observed_at") else None
    if mode == "snapshot" and seen is None:
        raise ValueError("A snapshot needs an observation timestamp.")
    try:
        root = ET.fromstring(_master())
    except ET.ParseError as exc:
        raise ValueError("Reference full-time master could not be parsed.") from exc
    if root.tag != NS + "svg" or root.get("viewBox") != "0 0 826 837":
        raise ValueError("Reference full-time master dimensions changed.")
    art = root.find(NS + "g")
    nodes = {node.get("id"): node for node in root.iter() if node.get("id")}
    required = {"title", "desc", "demo-brand-icon", "demo-brand-shape", "demo-brand-type",
                "competition", "home-disc", "away-disc", "home-mark", "away-mark",
                "home-score", "away-score", "home-name", "away-name", "scorer-rows", "status"}
    if art is None or not required <= nodes.keys():
        raise ValueError("Reference full-time slots changed.")
    home, away = result.goals
    nodes["title"].text = f"Full time: {result.home} {home}–{away} {result.away}"
    nodes["desc"].text = (f"{match_date(day)} · {competition}. Source: {source}. {STATUS[mode]}."
                          + (f" Observed: {seen}." if seen else ""))

    for slot in ("demo-brand-icon", "demo-brand-shape", "demo-brand-type"):
        art.remove(nodes[slot])
    # Keep the official title-case asset inside the old logo's position.
    brand = ET.fromstring(_brand("dark"))
    brand.set("transform", "translate(43 27) scale(.89)")
    art.insert(2, brand)
    nodes["competition"].text = clipped(competition.upper(), 355, 24)
    nodes["competition"].set("letter-spacing", "2.8")

    marks = [_monogram(result.home), _monogram(result.away)]
    if marks[0] == marks[1]:
        marks = ["H", "A"]
    for side, club, goal, mark, fill, stroke in (
        ("home", result.home, home, marks[0], "#322350", "#8666C6"),
        ("away", result.away, away, marks[1], "#49314F", "#A482BF"),
    ):
        nodes[side + "-disc"].set("fill", fill)
        nodes[side + "-disc"].set("stroke", stroke)
        nodes[side + "-mark"].text = mark
        score = nodes[side + "-score"]
        score.text = str(goal)
        if result.goals != (3, 1):
            # The selected master is optically spaced for 3–1. For other scores
            # bound the text from its divider-facing edge, not its center: a
            # centered 0 is much wider than a 1 and can hit the divider.
            # Fixed divider occupies x=371..461, leaving 12 px before each run.
            score.set("x", "359" if side == "home" else "473")
            score.set("text-anchor", "end" if side == "home" else "start")
        if max(result.goals) >= 10:
            score.set("font-size", "100")
            score.set("y", "394")
            if goal >= 10:
                # Avoid a two-digit fallback font touching the adjacent badge.
                score.set("textLength", "116")
                score.set("lengthAdjust", "spacingAndGlyphs")
        name = nodes[side + "-name"]
        size, lines = _club_layout(club.upper(), max_width=218)
        name.set("font-size", str(size))
        name.text = lines[0]
        if len(lines) > 1:
            name.set("y", "455")
            extra = ET.SubElement(name, NS + "tspan", {"x": name.get("x"), "y": "482"})
            extra.text = lines[1]

    scorers = nodes["scorer-rows"]
    for child in list(scorers):
        scorers.remove(child)
    note = ET.SubElement(scorers, NS + "text", {"x": "55", "y": "619", "font-size": "27"})
    note.text = "No goals." if result.goals == (0, 0) else "Scorers not available in this record."
    nodes["status"].text = STATUS[mode]
    evidence = ET.SubElement(art, NS + "text", {"x": "55", "y": "808", "font-size": "19", "fill": "#BFA8DF"})
    evidence.text = clipped(f"{match_date(day)} · Source: {source}", 675, 21)

    # Write the fixed vocabulary without rewriting global ElementTree namespaces.
    for node in root.iter():
        if node.tag.startswith(NS):
            node.tag = node.tag.removeprefix(NS)
    root.set("xmlns", NS[1:-1])
    return ET.tostring(root, encoding="unicode") + "\n"
