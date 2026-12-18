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
    # Detect ambiguity before Snapshot drops conflicting source-day groups.
    # An excluded group may still refer to the requested viewer date.
    groups = {}
    for source_day, kickoff, h, a, score in snapshot.analytics_rows:
        if h.casefold() == home.casefold() and a.casefold() == away.casefold():
            groups.setdefault((source_day, h, a), []).append((kickoff, score))
    candidates = [
        (h, a, observations)
        for (source_day, h, a), observations in groups.items()
        if any((kickoff.astimezone(snapshot.zone).date() if kickoff else source_day) == selected
               for kickoff, _ in observations)
    ]
    if len(candidates) != 1:
        raise ValueError("No unambiguous recorded result: check date, home/away order and exact club names.")
    home, away, observations = candidates[0]
    kickoffs = {kickoff for kickoff, _ in observations if kickoff is not None}
    scores = {tuple(score) for _, score in observations if score is not None}
    if len(kickoffs) > 1 or len(scores) != 1:
        raise ValueError("No unambiguous recorded result in the matching archive records.")
    kickoff = next(iter(kickoffs), None)
    if kickoff is not None and (kickoff > as_of or kickoff.astimezone(snapshot.zone).date() != selected):
        raise ValueError("No unambiguous recorded result for the selected viewer date.")
    score = next(iter(scores))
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


def result_caption(card):
    """Give text-only clients the same score and evidence labels as the card."""
    match = card["match"]
    mode = {"synthetic": "Synthetic demo data", "historical": "Recorded archive result",
            "snapshot": "Recorded snapshot result"}[card["data_mode"]]
    lines = [
        f'{match["home"]} {match["score"][0]}–{match["score"][1]} {match["away"]} (recorded FT)',
        f'{card["date"]} · {card["competition"]}',
        f'Source: {card["source"]} · {mode} · Not live',
    ]
    if card.get("observed_at"):
        lines.append(f'Observed: {card["observed_at"]}')
    return "\n".join(lines)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    snapshot_arguments(parser)
    parser.add_argument("--date", required=True, help="Date used by find_results for the same viewer timezone.")
    parser.add_argument("--home", required=True, help="Exact home team name, case insensitive.")
    parser.add_argument("--away", required=True, help="Exact away team name, case insensitive.")
    parser.add_argument("--format", choices=("svg", "text", "json"), default="svg")
    parser.add_argument("--style", choices=("legacy", "editorial-dark", "editorial-light", "reference-dark"), default="legacy",
                        help="Opt into a design variant for SVG output; default is unchanged.")
    args = parser.parse_args()
    snapshot = snapshot_from_args(parser, args)
    try:
        card = recorded_card(snapshot, day=args.date, home=args.home, away=args.away)
        # Validate through the same renderer even for nonvisual exports.
        svg = render_card(card)
        if args.format == "svg" and args.style == "reference-dark":
            from graphics.reference_result import reference_result
            svg = reference_result(card)
        elif args.format == "svg" and args.style != "legacy":
            from graphics.editorial_result import editorial_result
            svg = editorial_result(card, theme=args.style.removeprefix("editorial-"))
    except (TypeError, ValueError, OverflowError) as exc:
        parser.exit(2, f"No result card: {exc}\n")
    if args.format == "svg":
        print(svg, end="")
    elif args.format == "json":
        print(json.dumps(card, ensure_ascii=False))
    else:
        print(result_caption(card))


if __name__ == "__main__":
    main()
