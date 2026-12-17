"""Convert the pinned Football Charts open archive to one historical GitBall snapshot."""
import argparse
import csv
from datetime import date, datetime, timezone
import hashlib
import io
import json
import os
from pathlib import Path
import re
import stat
import sys

SOURCE = "Data: Football Charts (football-charts.com), CC BY 4.0 · https://doi.org/10.5281/zenodo.23348754"
SOURCE_SHA256 = "08d1a0863d703550fe6e7fb1ef9faed4ea3cea95c664012373b1a1e1f159be10"
PUBLISHER_MIRROR = "https://www.football-charts.com/zh-cn/files/football_charts_matches_v2026.10.zip"
SOURCE_BYTES = 9_800_279
MAX_SOURCE_BYTES = 12_000_000
MAX_SOURCE_ROWS = 100_000
MAX_SELECTED_ROWS = 2_500
HEADER = ("league", "league_name", "country", "season", "match_date", "time", "kickoff_utc",
          "home_team", "away_team", "ht_result", "ft_result", "home_goals", "away_goals",
          "total_goals", "result", "first_goal_time", "all_goal_times")


def read_archive(path):
    # Only local regular files; a named pipe must not hold up conversion.
    fd = os.open(path, os.O_RDONLY | getattr(os, "O_NONBLOCK", 0))
    with os.fdopen(fd, "rb") as f:
        st = os.fstat(f.fileno())
        if not stat.S_ISREG(st.st_mode) or st.st_size > MAX_SOURCE_BYTES:
            raise ValueError("Use the local, bounded regular CSV archive file.")
        blob = f.read(MAX_SOURCE_BYTES + 1)
    if len(blob) != SOURCE_BYTES or hashlib.sha256(blob).hexdigest() != SOURCE_SHA256:
        raise ValueError("CSV does not match the pinned Football Charts v2026.10 archive.")
    return blob


def _label(raw):
    if not 0 < len(raw) <= 120 or raw != raw.strip() or not raw.isprintable():
        raise ValueError("Invalid match or competition text.")
    return raw


def _score(row):
    cols = [row["home_goals"], row["away_goals"], row["total_goals"]]
    if any(not re.fullmatch(r"(?:0|[1-9][0-9]?)", col) for col in cols):
        raise ValueError("Invalid or missing final score.")
    home, away, total = map(int, cols)
    result = "H" if home > away else "A" if away > home else "D"
    if (row["ft_result"] != f"{home}:{away}" or total != home + away
            or result != row["result"]):
        raise ValueError("Conflicting source score fields.")
    return home, away


def _kickoff(row):
    day = row["match_date"]
    if date.fromisoformat(day).isoformat() != day:
        raise ValueError("Use an ISO source date.")
    time, kickoff = row["time"], row["kickoff_utc"]
    if not time and not kickoff:
        return day, "", ""
    if (not re.fullmatch(r"[0-9]{2}:[0-9]{2}", time) or kickoff != f"{day}T{time}:00Z"
            or datetime.fromisoformat(kickoff[:-1] + "+00:00").utcoffset() != timezone.utc.utcoffset(None)):
        raise ValueError("Source UTC date, time and kickoff must agree.")
    return day, time, kickoff


def convert(stream, league, season):
    """Parse canonical CSV rows (the operator CLI verifies exact archive bytes first)."""
    if (not re.fullmatch(r"[a-z0-9_-]{1,24}", league)
            or not re.fullmatch(r"20[0-9]{2}(?:-20[0-9]{2})?", season)):
        raise ValueError("Choose a league code and an exact archive season.")
    reader = csv.DictReader(stream, strict=True)
    if tuple(reader.fieldnames or ()) != HEADER:
        raise ValueError("CSV schema differs from Football Charts v2026.10.")
    records, conflicted, selection = {}, set(), set()
    selected = input_rows = 0
    for input_rows, row in enumerate(reader, 1):
        if input_rows > MAX_SOURCE_ROWS or None in row or None in row.values():
            raise ValueError("Too many or malformed CSV records.")
        if row["league"] != league or row["season"] != season:
            continue
        selected += 1
        if selected > MAX_SELECTED_ROWS:
            raise ValueError("Too many rows for one competition and season.")
        selection.add((_label(row["league_name"]), _label(row["country"])))
        day, time, kickoff = _kickoff(row)
        home, away = _label(row["home_team"]), _label(row["away_team"])
        if home.casefold() == away.casefold():
            raise ValueError("A fixture cannot contain the same club twice.")
        goals = _score(row)
        key = day, home, away
        current = time, kickoff, goals
        if key in records and records[key] != current:
            conflicted.add(key)
        else:
            records[key] = current

    if not selected:
        raise ValueError("This league and season are not present in the pinned archive.")
    if len(selection) != 1:
        raise ValueError("The selected code and season have incompatible competition labels.")
    if len(conflicted) == len(records):
        raise ValueError("No non-conflicting completed matches remain for this selection.")
    league_name, country = next(iter(selection))
    name = f"{league_name} {season}"
    matches = []
    for (day, home, away), (time, kickoff, goals) in sorted(records.items()):
        if (day, home, away) in conflicted:
            continue
        match = {"date": day, "team1": home, "team2": away, "score": {"ft": list(goals)}}
        if time:
            match["time"] = time
            match["kickoff_utc"] = kickoff
        matches.append(match)
    return {
        "name": name, "competition": name, "source": SOURCE,
        "source_zone": "UTC",
        "source_archive": {"publisher": "Football Charts", "version": "2026.10",
                           "doi": "10.5281/zenodo.23348754",
                           "license": "https://creativecommons.org/licenses/by/4.0/",
                           "changes": "GitBall selected one league and season, retained final scores and source UTC fields, "
                                      "and excluded duplicates/conflicts."},
        "coverage": {"league": league, "country": country, "season": season,
                     "input_rows": input_rows, "selected_rows": selected,
                     "recorded_results": len(matches),
                     "extra_rows_sharing_fixture_key": selected - len(records),
                     "conflicting_fixture_keys_excluded": len(conflicted),
                     "without_kickoff_time": sum("time" not in m for m in matches),
                     "first_recorded_utc_date": matches[0]["date"], "last_recorded_utc_date": matches[-1]["date"],
                     "scope": "Historical final results only; not live or official standings."},
        "matches": matches,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--csv", required=True, type=Path)
    parser.add_argument("--league", required=True)
    parser.add_argument("--season", required=True)
    args = parser.parse_args()
    try:
        blob = read_archive(args.csv)
        doc = convert(io.StringIO(blob.decode("utf-8"), newline=""), args.league, args.season)
        doc["source_archive"].update(sha256=SOURCE_SHA256, publisher_mirror=PUBLISHER_MIRROR)
    except (OSError, ValueError, csv.Error) as exc:
        parser.exit(2, f"Could not import the archive. {exc}\n")
    sys.stdout.write(json.dumps(doc, ensure_ascii=True, indent=2) + "\n")


if __name__ == "__main__":
    main()
