"""Render bounded, standalone sports cards without network access or external assets."""
import argparse
from dataclasses import dataclass
from datetime import date, datetime, timezone
from html import escape
import json
from pathlib import Path
import unicodedata


W = 750
MAX_JSON = 24_576
MODES = {
    "historical": "HISTORICAL RECORD",
    "snapshot": "SNAPSHOT · NOT LIVE",
    "synthetic": "DEMO · SYNTHETIC",
}
FONT = "DejaVu Sans, Arial, sans-serif"
WHITE = "#f6f2fb"
MUTED = "#bfb5cd"
VIOLET = "#c3aaff"
BLACK = "#110e18"
PANEL = "#20192e"
LINE = "#3b2d50"


def label(value, *, limit=100):
    if (not isinstance(value, str) or not 1 <= len(value) <= limit
            or any(unicodedata.category(c)[0] == "C" or c in "\u2028\u2029" for c in value)
            or not value.strip()):
        raise ValueError("Invalid card label")
    return " ".join(value.split())


def integer(value, maximum, minimum=0):
    if type(value) is not int or not minimum <= value <= maximum:
        raise ValueError("Card number out of range")
    return value


def iso_date(value):
    value = label(value, limit=10)
    parsed = date.fromisoformat(value)
    if parsed.isoformat() != value:
        raise ValueError("Use YYYY-MM-DD")
    return parsed


def observed(value):
    value = label(value, limit=35)
    stamp = datetime.fromisoformat(value.removesuffix("Z") + "+00:00" if value.endswith("Z") else value)
    if stamp.utcoffset() is None or "T" not in value:
        raise ValueError("Observation must include a time and offset")
    return stamp.astimezone(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")


def match_date(day):
    return f"{day.day:02d} {('Jan','Feb','Mar','Apr','May','Jun','Jul','Aug','Sep','Oct','Nov','Dec')[day.month-1]} {day.year:04d}"


def measure(s):
    return sum(0 if unicodedata.combining(c) else 1.05 if unicodedata.east_asian_width(c) in "FW" or c in "MW@%" else .72 for c in s)


def clipped(s, width, size):
    if measure(s) * size <= width:
        return s
    n = 0
    while (n < len(s) and measure(s[:n+1] + "…") * size <= width):
        n += 1
    return s[:n].rstrip() + "…"


def words(s, width, size):
    for index in range(len(s.split()), 0, -1):
        parts = s.split()
        first, last = " ".join(parts[:index]), " ".join(parts[index:])
        if max(measure(first), measure(last)) * size <= width:
            return [first, last] if last else [first]
    return [clipped(s, width, size)]


def txt(x, y, value, size, color=WHITE, *, weight=400, anchor="start", spacing=None):
    tracking = "" if spacing is None else f' letter-spacing="{spacing}"'
    return (f'<text x="{x}" y="{y}" fill="{color}" font-size="{size}" font-weight="{weight}" '
            f'text-anchor="{anchor}"{tracking}>{escape(str(value))}</text>')


def rect(x, y, w, h, fill, radius=0):
    return f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="{radius}" fill="{fill}"/>'


def tagline(height, mode, source, seen):
    y = height - 82
    items = [
        f'<path d="M30 {y}H720" stroke="{LINE}"/>',
        txt(30, y + 29, clipped(source, 530, 19), 19, MUTED, weight=600),
        txt(720, y + 29, "GitBall", 24, WHITE, weight=700, anchor="end"),
        txt(30, y + 56, "Observed " + seen if seen else ("Source date on card" if mode != "synthetic" else "Illustrative data only"), 17, MUTED),
        txt(720, y + 56, "Sports, for everyone.", 16, VIOLET, anchor="end"),
    ]
    return items


def frame(height, title, desc, mode, source, seen, league, art):
    content = [
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{W}" height="{height}" viewBox="0 0 {W} {height}" role="img" aria-labelledby="title desc">',
        f"<title id=\"title\">{escape(title)}</title>",
        f"<desc id=\"desc\">{escape(desc)} Source: {escape(source)}. {escape(MODES[mode])}.</desc>",
        rect(0, 0, W, height, BLACK),
        '<defs><linearGradient id="flare" x1="0" x2="1" y1="0" y2="1">'
        '<stop stop-color="#2e1b4e"/><stop offset="1" stop-color="#110e18"/></linearGradient></defs>',
        rect(0, 0, W, 116, "url(#flare)"),
        f'<path d="M0 0H{W}V6H0Z" fill="#a57bff"/>',
        '<path d="M655 8L702 116M678 8L725 116M701 8L748 116" stroke="#503373" fill="none" opacity=".6"/>',
        f'<g font-family="{FONT}">',
        txt(30, 48, clipped(league, 684, 33), 33, WHITE, weight=700),
        txt(31, 85, MODES[mode], 21, VIOLET, weight=700, spacing=1.5),
        *art, *tagline(height, mode, source, seen), "</g></svg>",
    ]
    return "\n".join(content) + "\n"


@dataclass(frozen=True)
class Match:
    home: str
    away: str
    day: date
    kickoff: str
    goals: tuple[int, int] | None

    @classmethod
    def read(cls, raw, day):
        if not isinstance(raw, dict):
            raise ValueError("Expected match object")
        home, away = label(raw.get("home"), limit=70), label(raw.get("away"), limit=70)
        if home.casefold() == away.casefold():
            raise ValueError("A fixture requires distinct teams")
        raw_goals = raw.get("score")
        goals = None
        if raw_goals is not None:
            if not isinstance(raw_goals, (list, tuple)) or len(raw_goals) != 2:
                raise ValueError("A result requires two scores")
            goals = tuple(integer(n, 99) for n in raw_goals)
            if raw.get("kickoff") is not None:
                raise ValueError("A full-time card does not accept kickoff text")
        kickoff = label(raw.get("kickoff", "Time unconfirmed"), limit=36)
        return cls(home, away, day, kickoff, goals)

    @property
    def result_text(self):
        return f"{self.goals[0]} – {self.goals[1]}" if self.goals is not None else "vs"

    @property
    def description(self):
        return f"{self.home} {self.result_text} {self.away}. " + ("Full time." if self.goals is not None else self.kickoff + ".")


def pair_card(m):
    height = 520
    result = m.goals is not None
    art = [
        txt(30, 151, "FULL TIME" if result else "FIXTURE", 21, VIOLET, weight=700, spacing=1),
        txt(720, 151, match_date(m.day), 21, MUTED, anchor="end"),
        rect(30, 173, 690, 217, PANEL, 22),
        '<path d="M374 196V365" stroke="#3b2d50" stroke-width="2"/>',
        rect(52, 196, 34, 4, "#c3aaff", 2), rect(664, 196, 34, 4, "#c3aaff", 2),
    ]
    for x, team, index in ((202, m.home, 0), (548, m.away, 1)):
        if result:
            art.append(txt(x, 294, m.goals[index], 92, weight=700, anchor="middle"))
        else:
            mark = "".join(p[0] for p in team.split()[:3])
            art.extend([rect(x-40, 215, 80, 71, "#35234b", 20), txt(x, 262, mark, 31, VIOLET, weight=700, anchor="middle")])
        for number, line in enumerate(words(team, 275, 28)):
            art.append(txt(x, 338 + number * 30, line, 28, weight=700, anchor="middle"))
    if not result:
        art.append(txt(375, 423, m.kickoff, 20, MUTED, anchor="middle"))
    return height, m.description, m.description, art


def schedule_card(matches, day):
    height = 263 + 86 * len(matches)
    art = [txt(30, 155, "MATCHDAY", 22, VIOLET, weight=700, spacing=1),
           txt(720, 155, match_date(day), 21, MUTED, anchor="end")]
    for i, m in enumerate(matches):
        y = 174 + i * 86
        art.extend([
            rect(30, y, 690, 76, PANEL if i % 2 == 0 else "#261b36", 16),
            txt(52, y + 32, clipped(m.home, 269, 26), 26, weight=700),
            txt(698, y + 32, clipped(m.away, 269, 26), 26, weight=700, anchor="end"),
            rect(326, y + 9, 98, 33, "#3b2758", 12),
            txt(375, y + 34, m.result_text, 22, VIOLET, weight=700, anchor="middle"),
            txt(375, y + 63, "FULL TIME" if m.goals is not None else m.kickoff, 16, MUTED, anchor="middle"),
        ])
    return height, "GitBall schedule for " + match_date(day), " ".join(m.description for m in matches), art


def table_card(entries, day, start):
    height = 310 + 58 * len(entries)
    art = [
        txt(30, 155, "STANDINGS", 22, VIOLET, weight=700, spacing=1),
        txt(720, 155, match_date(day), 21, MUTED, anchor="end"),
        rect(30, 172, 690, 42, "#37274d", 13),
        txt(49, 200, "#", 21, VIOLET, weight=700),
        txt(109, 200, "CLUB", 21, VIOLET, weight=700),
        txt(522, 200, "P", 21, VIOLET, weight=700, anchor="middle"),
        txt(593, 200, "GD", 21, VIOLET, weight=700, anchor="middle"),
        txt(677, 200, "PTS", 21, VIOLET, weight=700, anchor="middle"),
    ]
    details = []
    for i, row in enumerate(entries):
        if not isinstance(row, dict):
            raise ValueError("Expected standing row")
        team = label(row.get("team"), limit=70)
        played = integer(row.get("played"), 999)
        gd = integer(row.get("goal_difference"), 999, -999)
        points = integer(row.get("points"), 9_999, -999)
        y, rank = 220 + i * 58, start + i
        art.extend([
            rect(30, y, 690, 50, PANEL if i % 2 == 0 else "#251d32", 12),
            txt(49, y + 33, rank, 22, MUTED),
            txt(109, y + 33, clipped(team, 380, 25), 25, weight=700),
            txt(522, y + 33, played, 22, MUTED, anchor="middle"),
            txt(593, y + 33, f"{gd:+}" if gd else 0, 22, MUTED, anchor="middle"),
            txt(677, y + 34, points, 24, VIOLET, weight=700, anchor="middle"),
        ])
        details.append(f"{rank}. {team}: {played} played, {gd} goal difference, {points} points.")
    details.append("Only ranks shown are included.")
    return height, "GitBall standings as of " + match_date(day), " ".join(details), art


def render_card(doc):
    """Return safe standalone SVG. The caller is responsible for provenance and ranking."""
    if not isinstance(doc, dict):
        raise ValueError("Expected card object")
    league, source = label(doc.get("competition")), label(doc.get("source"))
    mode = doc.get("data_mode")
    if not isinstance(mode, str) or mode not in MODES:
        raise ValueError("Specify historical, snapshot or synthetic data")
    day = iso_date(doc.get("date"))
    seen = None if doc.get("observed_at") is None else observed(doc["observed_at"])
    if mode == "snapshot" and seen is None:
        raise ValueError("Snapshots require an observation timestamp")
    kind = doc.get("kind")
    if kind == "match":
        m = Match.read(doc.get("match"), day)
        height, title, desc, art = pair_card(m)
    elif kind == "matchday":
        rows = doc.get("matches")
        if not isinstance(rows, list) or not 1 <= len(rows) <= 6:
            raise ValueError("Matchday page requires 1–6 matches")
        height, title, desc, art = schedule_card([Match.read(row, day) for row in rows], day)
    elif kind == "standings":
        rows = doc.get("standings")
        rank = integer(doc.get("first_rank", 1), 992, 1)
        if not isinstance(rows, list) or not 1 <= len(rows) <= 8:
            raise ValueError("Standings page requires 1–8 rows")
        height, title, desc, art = table_card(rows, day, rank)
    else:
        raise ValueError("Unknown card kind")
    desc = f"{league}. {match_date(day)}. {desc}" + (f" Observed {seen}." if seen else "")
    return frame(height, title, desc, mode, source, seen, league, art)


def read_document(path):
    with path.open("rb") as stream:
        payload = stream.read(MAX_JSON + 1)
    if len(payload) > MAX_JSON:
        raise ValueError("Payload exceeds 24 KiB")
    return json.loads(payload.decode("utf-8"))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("payload", type=Path)
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    try:
        svg = render_card(read_document(args.payload))
        if args.output is None:
            import sys
            sys.stdout.buffer.write(svg.encode("utf-8"))
        else:
            args.output.write_bytes(svg.encode("utf-8"))
    except (ValueError, OSError, RecursionError):
        parser.exit(2, "Unable to render card. Check the local input, schema, and file permissions.\n")


if __name__ == "__main__":
    main()
