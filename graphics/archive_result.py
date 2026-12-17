"""Build one result card directly from an operator's local football archive."""

import argparse
import json

from gitball_mcp import as_date, clean, snapshot_arguments, snapshot_from_args
from graphics.cards import render_card


def recorded_card(snapshot, *, day, home, away):
    selected = as_date(day)
    if not clean(home, 120) or not clean(away, 120) or home.casefold() == away.casefold():
        raise ValueError("Supply distinct full team names from the archive.")
    as_of = snapshot.as_of if snapshot.as_of is not None else snapshot.now()
    if selected >= as_of.astimezone(snapshot.zone).date():
        raise ValueError("Choose a completed archive date before the viewer's current/replay day.")
    identities = {(h, a) for _, _, h, a, _ in snapshot.analytics_rows
                  if h.casefold() == home.casefold() and a.casefold() == away.casefold()}
    if len(identities) > 1:
        raise ValueError("The team labels are ambiguous in this archive.")
    rows = [
        (matched_home, matched_away, score)
        for date, kickoff, matched_home, matched_away, score in snapshot.matches
        if date == selected and (kickoff is None or kickoff <= as_of)
        and matched_home.casefold() == home.casefold() and matched_away.casefold() == away.casefold()
    ]
    if len(rows) != 1 or rows[0][2] is None:
        raise ValueError("No unambiguous recorded result: check date, home/away order and exact club names.")
    home, away, score = rows[0]
    source = snapshot.meta["source"]
    observation = snapshot.meta["observed_at"]
    kind = "synthetic" if snapshot.meta["synthetic"] else "snapshot" if observation else "historical"
    document = {
        "kind": "match", "competition": snapshot.meta["competition"], "source": source,
        "data_mode": kind, "date": selected.isoformat(),
        "match": {"home": home, "away": away, "score": list(score)},
        **({"observed_at": observation} if observation else {}),
    }
    return document


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    snapshot_arguments(parser)
    parser.add_argument("--date", required=True, help="Date used by find_results for the same viewer timezone.")
    parser.add_argument("--home", required=True, help="Exact home team name, case insensitive.")
    parser.add_argument("--away", required=True, help="Exact away team name, case insensitive.")
    parser.add_argument("--format", choices=("svg", "text", "json"), default="svg")
    args = parser.parse_args()
    snapshot = snapshot_from_args(parser, args)
    try:
        card = recorded_card(snapshot, day=args.date, home=args.home, away=args.away)
        # Validate through the same renderer even for nonvisual exports.
        svg = render_card(card)
    except (TypeError, ValueError, OverflowError) as exc:
        parser.exit(2, f"No result card: {exc}\n")
    if args.format == "svg":
        print(svg, end="")
    elif args.format == "json":
        print(json.dumps(card, ensure_ascii=False))
    else:
        m = card["match"]
        label = "Synthetic demo data" if card["data_mode"] == "synthetic" else "Recorded archive result"
        print(f'{m["home"]} {m["score"][0]}–{m["score"][1]} {m["away"]} (recorded FT)\n'
              f'{card["date"]} · {card["competition"]}\n'
              f'Source: {card["source"]} · {label} · Not live')
        if card.get("observed_at"):
            print(f'Observed: {card["observed_at"]}')


if __name__ == "__main__":
    main()
