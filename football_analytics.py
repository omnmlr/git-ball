"""Reproducible analytics over one configured football snapshot, not live data."""
from __future__ import annotations

import argparse
import json
import unicodedata
from collections import defaultdict
from datetime import date
from pathlib import Path
from zoneinfo import ZoneInfo

from gitball import load_matches


def _club(value):
    if (not isinstance(value, str) or not 0 < len(value) <= 120
            or not value.isprintable() or not value.strip()):
        raise ValueError("Use a nonempty club name")
    return unicodedata.normalize("NFC", value.strip()).casefold()


def _facts(matches, through, *, source, competition):
    if type(through) is not date:
        raise ValueError("Pass a source-calendar date")
    for value in (source, competition):
        if (not isinstance(value, str) or not 0 < len(value) <= 300
                or not value.isprintable() or not value.strip()):
            raise ValueError("Supply a competition and source label")
    groups, names = defaultdict(set), defaultdict(set)
    rows_in_scope = 0
    for day, kickoff, home, away, score in matches:
        if type(day) is not date:
            raise ValueError("Invalid source-calendar date")
        if day > through:
            continue
        rows_in_scope += 1
        if rows_in_scope > 10000:
            raise ValueError("Snapshot exceeds 10,000 in-scope rows")
        h, a = _club(home), _club(away)
        if h == a:
            raise ValueError("Fixture cannot contain the same club twice")
        for key, label in ((h, home), (a, away)):
            names[key].add(label.strip())
        # Date + ordered clubs is the strongest identity load_matches provides.
        # Retain conflicting kickoff/score observations instead of choosing a winner.
        pair = tuple(score) if score is not None else None
        if pair is not None and (len(pair) != 2 or any(type(n) is not int or n < 0 for n in pair)):
            raise ValueError("Invalid completed score")
        groups[(day, h, a)].add((kickoff, pair))

    names = {key: min(labels) for key, labels in names.items()}
    scores = []
    conflicted = unscored = 0
    for (day, h, a), observations in sorted(groups.items()):
        kickoff_times = {when for when, _ in observations if when is not None}
        pairs = {score for _, score in observations if score is not None}
        if len(kickoff_times) > 1 or len(pairs) > 1:
            conflicted += 1
        elif not pairs:
            unscored += 1
        else:
            scores.append((day, h, a, next(iter(pairs))))
    evidence = {"competition": competition, "source": source, "through_source_date": through.isoformat(),
                "snapshot_not_live": True, "input_rows": rows_in_scope, "counted_results": len(scores),
                "unscored_fixtures_excluded": unscored, "conflicting_fixtures_excluded": conflicted,
                "merged_or_duplicate_rows": rows_in_scope - len(groups)}
    return names, scores, evidence


def _totals(pairs):
    played = won = drawn = gf = ga = 0
    for scored, conceded in pairs:
        played += 1
        won += scored > conceded
        drawn += scored == conceded
        gf += scored
        ga += conceded
    return {"played": played, "won": won, "drawn": drawn, "lost": played - won - drawn,
            "gf": gf, "ga": ga, "gd": gf - ga, "points": won * 3 + drawn}


def season_table(matches, through, *, source, competition):
    """Derive a 3/1/0 table; ignore unscored/conflicting data and do not invent tie-breaks."""
    names, rows, evidence = _facts(matches, through, source=source, competition=competition)
    clubs = defaultdict(list)
    for _, h, a, (hg, ag) in rows:
        clubs[h].append((hg, ag))
        clubs[a].append((ag, hg))
    calculated = [{"team": name, **_totals(clubs[key])} for key, name in names.items()]
    calculated.sort(key=lambda row: (-row["points"], -row["gd"], -row["gf"], row["team"].casefold()))
    rank = previous = None
    for place, row in enumerate(calculated, 1):
        key = (row["points"], row["gd"], row["gf"])
        if key != previous:
            rank, previous = place, key
        row["snapshot_rank"] = rank
    return {**evidence, "kind": "derived_snapshot_table", "table": calculated,
            "limits": "Snapshot only. 3/1/0 points, GD then GF; remaining ties share rank. No points deductions, "
                      "official tie-breaks, abandoned or administrative results beyond the supplied scores."}


def team_report(matches, through, *, source, competition, team, opponent=None, limit=5, since=None):
    """Most recent completed matches and sampled totals, optionally restricted to head-to-head."""
    if type(limit) is not int or not 1 <= limit <= 20:
        raise ValueError("Choose 1 to 20 recent matches")
    team_key = _club(team)
    opponent_key = _club(opponent) if opponent is not None else None
    if team_key == opponent_key:
        raise ValueError("Choose two distinct clubs")
    # Keep club identity lookup spanning the available snapshot through the cutoff, even
    # when a known club had no games during the requested historical period.
    names, rows, evidence = _facts(matches, through, source=source, competition=competition)
    if since is not None:
        if type(since) is not date or since > through:
            raise ValueError("Since must be a source-calendar date on or before through")
        rows = [row for row in rows if row[0] >= since]
    if team_key not in names or (opponent_key is not None and opponent_key not in names):
        raise ValueError("Use full team names present in the selected snapshot")
    selected = [row for row in rows if team_key in row[1:3]
                and (opponent_key is None or opponent_key in row[1:3])]
    # Distinct games for the same club/date cannot be temporally ordered from a date alone.
    # Alphabetical tie order is deterministic, not a claim about exact kickoff order.
    chosen = list(reversed(selected[-limit:]))
    results, buckets = [], {"home": [], "away": []}
    period = {"home": [], "away": []}
    for _, h, _, score in selected:
        venue = "home" if team_key == h else "away"
        period[venue].append(score if venue == "home" else score[::-1])
    for day, h, a, score in chosen:
        venue = "home" if team_key == h else "away"
        buckets[venue].append(score if venue == "home" else score[::-1])
        results.append({"date": day.isoformat(), "home": names[h], "away": names[a],
                        "score": list(score), "venue_for_team": venue})
    return {**evidence, "kind": "head_to_head" if opponent_key is not None else "recent_form",
            "team": names[team_key], "opponent": names.get(opponent_key), "matches": results,
            "since_source_date": since.isoformat() if since else None,
            "matching_results": len(selected), "sample_limit": limit,
            "period_totals": _totals(period["home"] + period["away"]),
            "period_home": _totals(period["home"]), "period_away": _totals(period["away"]),
            "sample_totals": _totals(buckets["home"] + buckets["away"]),
            "sample_home": _totals(buckets["home"]), "sample_away": _totals(buckets["away"]),
            "limits": "Source-calendar date only; same-date matches may not be in kickoff order. "
                      "Exclusion counts cover the snapshot through the end date. Period totals include all "
                      "matching results; sample totals describe returned matches only. No causal inference."}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data", required=True, type=Path)
    parser.add_argument("--competition", required=True)
    parser.add_argument("--source", required=True, help="Source label, ideally including an immutable source URL")
    parser.add_argument("--through", required=True, type=date.fromisoformat)
    parser.add_argument("--source-zone", default="Europe/London")
    parser.add_argument("--team")
    parser.add_argument("--since", type=date.fromisoformat, help="Inclusive first source-calendar date for team form")
    parser.add_argument("--opponent")
    parser.add_argument("--limit", type=int, default=5)
    args = parser.parse_args()
    if args.opponent is not None and args.team is None:
        parser.error("--opponent requires --team")
    if args.since is not None and args.team is None:
        parser.error("--since requires --team")
    try:
        with args.data.open("rb") as handle:
            data = handle.read(5_000_001)
        if len(data) > 5_000_000:
            raise ValueError("Snapshot exceeds 5 MB")
        matches = load_matches(json.loads(data), ZoneInfo(args.source_zone))
        metadata = {"source": args.source, "competition": args.competition}
        if args.team is not None:
            output = team_report(matches, args.through, team=args.team, opponent=args.opponent,
                                 limit=args.limit, since=args.since, **metadata)
        else:
            output = season_table(matches, args.through, **metadata)
    except (ValueError, OSError, TypeError, KeyError, AttributeError) as exc:
        parser.error(f"Invalid snapshot or query: {exc}")
    print(json.dumps(output, ensure_ascii=False))


if __name__ == "__main__":
    main()
