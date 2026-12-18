"""Render an attributed GitBall card from a trusted historical compare_players result."""
import argparse
from dataclasses import dataclass
from pathlib import Path
import sys
from xml.etree import ElementTree as ET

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
FAN_METRICS = ("Shots", "Goals")
FAN_NOTICE = "Recorded by Wyscout · not official totals"
FAN_METHOD = ("Shots include free-kick and penalty attempts. Goals exclude own goals. "
              "Shootouts excluded. Assist counts are omitted because source definitions may differ from official totals.")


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


def _player_lines(rows, names):
    return "\n".join(
        f"{row.name}: " + " · ".join(f"{name}: {value}" for name, value in zip(names, row.measures))
        for row in rows
    )


def _players_text(rows):
    return _player_lines(rows, [name for _, name in METRICS])


def _validate_presentation(presentation):
    if presentation not in ("archive", "fan"):
        raise ValueError("Unknown player comparison presentation")


def comparison_text(report, *, presentation="archive"):
    """Compact fallback; keep tournament year, source scope and attribution with the counts."""
    _validate_presentation(presentation)
    rows = comparison_rows(report)
    if presentation == "fan":
        return (
            f"{TOURNAMENT} · Historical, not live\n{FAN_NOTICE}\n"
            f"{_player_lines(rows, FAN_METRICS)}\n{FAN_METHOD}\n"
            f"{CREDIT} · {COLLECTION_URL} · {LICENSE_URL}"
        )
    return (
        f"{TOURNAMENT} · Historical, not live\n{_players_text(rows)}\n"
        f"{NOTICE}. Goal tags exclude own goals; shootouts excluded.\n"
        f"{CREDIT} · {COLLECTION_URL} · {LICENSE_URL}"
    )


def render_player_card(report, *, presentation="archive"):
    """Return standalone branded SVG from trusted compare_players structuredContent."""
    _validate_presentation(presentation)
    rows = comparison_rows(report)
    fan = presentation == "fan"
    metrics_x = (472, 635) if fan else (402, 533, 657)
    metrics_labels = FAN_METRICS if fan else [name for _, name in METRICS]
    height = 402 + 98 * len(rows)
    art = [
        txt(30, 151, "PLAYER COMPARISON", 27, VIOLET, weight=700, spacing=1.1),
        txt(30, 182, FAN_NOTICE if fan else "Recorded actions · not live or official totals", 25, MUTED),
        rect(30, 264, 690, 2, "#4c4158", 0) if fan else rect(30, 200, 690, 64, "#37274d", 14),
        txt(53, 242, "Player", 26, WHITE, weight=700),
    ]
    for x, name in zip(metrics_x, metrics_labels):
        if fan:
            art.append(txt(x, 242, name, 26, WHITE, weight=700, anchor="middle"))
        else:
            line1, line2 = name.split(" ", 1)
            art.extend([txt(x, 223, line1, 25, WHITE, weight=700, anchor="middle"),
                        txt(x, 255, line2, 24, WHITE, weight=650, anchor="middle")])
    for i, row in enumerate(rows):
        y = 278 + i * 98
        if fan:
            art.append(rect(30, y + 84, 690, 1, "#4c4158", 0))
        else:
            art.append(rect(30, y, 690, 84, PANEL if not i % 2 else "#261b36", 16))
        lines = words(row.name, 284, 29)
        for line, baseline in zip(lines, (52,) if len(lines) == 1 else (32, 67)):
            art.append(txt(53, y + baseline, line, 29, WHITE, weight=700))
        for x, value in zip(metrics_x, row.measures):
            art.append(txt(x, y + 54, value, 35 if value < 10_000 else 26, VIOLET, weight=700, anchor="middle"))
    # Keep the named archive and reuse license visible, not just in SVG metadata.
    if fan:
        art.append(txt(30, height - 107, "Own goals and shootouts excluded", 21, MUTED))
        descrip = comparison_text(report, presentation="fan")
    else:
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
    parser.add_argument("--presentation", choices=("archive", "fan", "relay-dark", "relay-light"), default="archive",
                        help="Choose measured archive headings, fan headings, or the paired Relay artwork.")
    parser.add_argument("players", nargs="+")
    args = parser.parse_args()
    try:
        if not args.player_rollup.is_absolute() or not args.player_rollup.is_file():
            raise ValueError("Use an absolute local rollup path")
        report = {**load_rollup(args.player_rollup).compare(args.players), "live": False}
        if args.presentation.startswith("relay-"):
            from .relay_player_card import paired_rows, render_relay_player_card

            paired_rows(report)
            output = (render_relay_player_card(report, theme=args.presentation.removeprefix("relay-"))
                      if args.format == "svg" else comparison_text(report, presentation="fan") + "\n")
        else:
            formatter = render_player_card if args.format == "svg" else comparison_text
            output = formatter(report, presentation=args.presentation) + ("\n" if args.format == "text" else "")
    except (OSError, KeyError, ValueError, TypeError, OverflowError, RecursionError, ET.ParseError):
        if args.presentation.startswith("relay-"):
            parser.exit(2, "Unable to render the paired Relay card. Select exactly two archived players; "
                        "use --format text for the full names. Check the verified index and selectors.\n")
        parser.exit(2, "Unable to render historical player comparison. Check the verified index and selectors.\n")
    sys.stdout.buffer.write(output.encode("utf-8"))


if __name__ == "__main__":
    main()
