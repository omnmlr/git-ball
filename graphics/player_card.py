"""Render an attributed GitBall card from a trusted historical compare_players result."""
import argparse
from dataclasses import dataclass
from pathlib import Path
import sys

from analytics.player_compare import COLLECTION_URL, LICENSE_URL, historical_report
from analytics.player_rollup import load_rollup

from .cards import MUTED, PANEL, VIOLET, WHITE, frame, integer, label, rect, txt, words


METRICS = (
    ("shot_actions", "Shot actions"),
    ("goal_tags_excluding_own_goals", "Goal tags"),
    ("assist_tags", "Assist tags"),
)
CREDIT = "Pappalardo & Massucco (2019) · CC BY 4.0"
SHORT_CREDIT = "Pappalardo & Massucco · CC BY 4.0"
TOURNAMENT = "2018 Men’s FIFA World Cup"
NOTICE = "Wyscout archive · tagged actions, not official totals"


@dataclass(frozen=True)
class PlayerCardRow:
    name: str
    measures: tuple[int, int, int]


def comparison_rows(report):
    """Accept a provider-qualified MCP report; this validates shape, not caller authenticity."""
    if not isinstance(report, dict) or report.get("live") is not False:
        raise ValueError("Use a verified historical compare_players result")
    expected = historical_report([])
    del expected["players"]
    if any(report.get(key) != value for key, value in expected.items()):
        raise ValueError("Use the pinned 2018 World Cup archive and retain its attribution")
    players = report.get("players")
    if not isinstance(players, list) or not 2 <= len(players) <= 4:
        raise ValueError("Compare two to four archived players")
    rows, seen = [], set()
    for row in players:
        if not isinstance(row, dict):
            raise ValueError("Expected player data")
        pid = integer(row.get("player_id"), 2**53 - 1, 1)
        if pid in seen:
            raise ValueError("Compare different archived players")
        seen.add(pid)
        name = label(row.get("player"), limit=160)
        # Missing is not zero. Wrong types and oversized data fail closed.
        amount = tuple(integer(row.get(key), expected["archive_coverage"]["event_rows"])
                       for key, _ in METRICS)
        rows.append(PlayerCardRow(name, amount))
    return tuple(rows)


def _players_text(rows):
    return "\n".join(
        f"{row.name}: " + " · ".join(f"{name}: {value}" for (_, name), value in zip(METRICS, row.measures))
        for row in rows
    )


def comparison_text(report):
    """Compact fallback; keep tournament year, source scope and attribution with the counts."""
    rows = comparison_rows(report)
    return (
        f"{TOURNAMENT} · Historical, not live\n{_players_text(rows)}\n"
        f"{NOTICE}. Goal tags exclude own goals; shootouts excluded.\n"
        f"{CREDIT} · {COLLECTION_URL} · {LICENSE_URL}"
    )


def render_player_card(report):
    """Return standalone branded SVG from trusted compare_players structuredContent."""
    rows = comparison_rows(report)
    metrics_x = (402, 533, 657)
    height = 402 + 98 * len(rows)
    art = [
        txt(30, 151, "PLAYER COMPARISON", 27, VIOLET, weight=700, spacing=1.1),
        txt(30, 182, "Recorded actions · not live or official totals", 25, MUTED),
        rect(30, 200, 690, 64, "#37274d", 14),
        txt(53, 242, "Player", 26, WHITE, weight=700),
    ]
    for x, (_, name) in zip(metrics_x, METRICS):
        line1, line2 = name.split(" ", 1)
        art.extend([txt(x, 223, line1, 25, WHITE, weight=700, anchor="middle"),
                    txt(x, 255, line2, 24, WHITE, weight=650, anchor="middle")])
    for i, row in enumerate(rows):
        y = 278 + i * 98
        art.append(rect(30, y, 690, 84, PANEL if not i % 2 else "#261b36", 16))
        lines = words(row.name, 284, 29)
        for line, baseline in zip(lines, (52,) if len(lines) == 1 else (32, 67)):
            art.append(txt(53, y + baseline, line, 29, WHITE, weight=700))
        for x, value in zip(metrics_x, row.measures):
            art.append(txt(x, y + 54, value, 35 if value < 10_000 else 26, VIOLET, weight=700, anchor="middle"))
    # Keep the named archive and reuse license visible, not just in SVG metadata.
    art.append(txt(30, height - 107, "Wyscout archive · Goal tags exclude own goals", 21, MUTED))
    descrip = (f"{TOURNAMENT}; historical, not live. {_players_text(rows)}. {NOTICE}. "
              f"Goal tags exclude own goals. Shootouts excluded. {CREDIT}: {COLLECTION_URL}; {LICENSE_URL}.")
    return frame(height, "GitBall historical player comparison — " + TOURNAMENT, descrip,
                 "historical", SHORT_CREDIT, None, TOURNAMENT, art)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--player-rollup", type=Path, required=True,
                        help="Absolute path to the operator-verified 2018 index.")
    parser.add_argument("--format", choices=("svg", "text"), default="svg")
    parser.add_argument("players", nargs="+")
    args = parser.parse_args()
    try:
        if not args.player_rollup.is_absolute() or not args.player_rollup.is_file():
            raise ValueError("Use an absolute local rollup path")
        report = {**load_rollup(args.player_rollup).compare(args.players), "live": False}
        output = render_player_card(report) if args.format == "svg" else comparison_text(report) + "\n"
    except (OSError, KeyError, ValueError, TypeError, OverflowError, RecursionError):
        parser.exit(2, "Unable to render historical player comparison. Check the verified index and selectors.\n")
    sys.stdout.buffer.write(output.encode("utf-8"))


if __name__ == "__main__":
    main()
