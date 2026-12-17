"""Convert an authorized local Nigeria Premier Football League CSV; no website access."""
import argparse
import csv
from collections import Counter, defaultdict
from datetime import date, datetime, timezone
import hashlib
import io
import json
import os
from pathlib import Path
import re
import stat
import sys
import unicodedata
from urllib.parse import urlsplit
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

HEADER = ("round", "date", "kickoff_wat", "home", "away", "status", "home_goals", "away_goals")
EXCLUDED = ("postponed", "abandoned", "cancelled", "awarded")
MAX_BYTES = 300_000
MAX_ROWS = 1500
SOURCE_ZONE = "Africa/Lagos"


def read_local(path):
    fd = os.open(path, os.O_RDONLY | getattr(os, "O_NONBLOCK", 0))
    with os.fdopen(fd, "rb") as handle:
        st = os.fstat(handle.fileno())
        if not stat.S_ISREG(st.st_mode) or st.st_size > MAX_BYTES:
            raise ValueError("Expected a local regular CSV within 300 KB.")
        data = handle.read(MAX_BYTES + 1)
    if len(data) > MAX_BYTES:
        raise ValueError("CSV exceeds 300 KB.")
    return data


def _label(value, limit):
    if not 0 < len(value) <= limit or value != value.strip() or not value.isprintable():
        raise ValueError("Use a nonempty bounded printable label.")
    return unicodedata.normalize("NFC", value)


def _source_link(value):
    if value is None:
        return None
    _label(value, 180)
    link = urlsplit(value)
    if (link.scheme != "https" or not link.hostname or link.username or link.password
            or link.query or link.fragment or any(ch.isspace() for ch in value)):
        raise ValueError("Use a public HTTPS source URL without credentials, query or fragment.")
    return value


def convert(data, season, source, source_url=None):
    if len(data) > MAX_BYTES:
        raise ValueError("CSV exceeds 300 KB.")
    if not re.fullmatch(r"20[0-9]{2}-20[0-9]{2}", season) or int(season[5:]) != int(season[:4]) + 1:
        raise ValueError("Use a consecutive NPFL season such as 2025-2026.")
    source = _label(source, 100)
    source_url = _source_link(source_url)
    zone = ZoneInfo(SOURCE_ZONE)
    reader = csv.DictReader(io.StringIO(data.decode("utf-8-sig"), newline=""), strict=True)
    if tuple(reader.fieldnames or ()) != HEADER:
        raise ValueError("Expected the documented NPFL CSV header.")
    groups = defaultdict(set)
    input_status_counts = Counter()
    input_rows = 0
    for input_rows, row in enumerate(reader, 1):
        if input_rows > MAX_ROWS or None in row or None in row.values():
            raise ValueError("Too many or malformed CSV rows.")
        if not re.fullmatch(r"[1-9][0-9]?", row["round"]):
            raise ValueError("Use a matchday number from 1 to 99.")
        round_no = int(row["round"])
        d = date.fromisoformat(row["date"])
        if d.isoformat() != row["date"] or not int(season[:4]) <= d.year <= int(season[5:]):
            raise ValueError("Use an ISO fixture date within the selected season years.")
        clock = row["kickoff_wat"]
        if clock and not re.fullmatch(r"(?:[01][0-9]|2[0-3]):[0-5][0-9]", clock):
            raise ValueError("Use a WAT kickoff of HH:MM, or leave it blank if unknown.")
        home, away = _label(row["home"], 120), _label(row["away"], 120)
        h, a = home.casefold(), away.casefold()
        if h == a:
            raise ValueError("A fixture cannot contain the same club twice.")
        status = row["status"]
        goals = row["home_goals"], row["away_goals"]
        if status == "final":
            if not all(re.fullmatch(r"(?:0|[1-9][0-9]?)", n) for n in goals):
                raise ValueError("Final regular-time results require two numeric goals.")
        elif status not in ("scheduled", *EXCLUDED) or any(goals):
            raise ValueError("Non-final rows require a known status and blank goals.")
        input_status_counts[status] += 1
        groups[(round_no, h, a)].add((d.isoformat(), clock, home, away, status, *goals))

    if not input_rows:
        raise ValueError("No NPFL fixture rows were supplied.")
    # A repeated fixture can also be assigned inconsistent rounds. Ambiguity
    # is quarantined instead of choosing the lower number or latest entry.
    day_keys = defaultdict(set)
    for key, observations in groups.items():
        for obs in observations:
            day_keys[(obs[0], *key[1:])].add(key)
    conflicts = {key for key, observations in groups.items() if len(observations) != 1}
    conflicts.update(key for keys in day_keys.values() if len(keys) > 1 for key in keys)
    matches, disposition = [], Counter()
    for key, observations in sorted(groups.items()):
        if key in conflicts:
            continue
        day, clock, home, away, status, hg, ag = next(iter(observations))
        disposition[status] += 1
        if status in EXCLUDED:
            # The common loader treats every unscored row as scheduled.
            # These dispositions must therefore stay out of its match rows.
            continue
        match = {"round": f"Matchday {key[0]}", "date": day, "team1": home, "team2": away, "status": status}
        if clock:
            kickoff = datetime.fromisoformat(f"{day}T{clock}").replace(tzinfo=zone)
            match.update(time=clock, kickoff_utc=kickoff.astimezone(timezone.utc).isoformat().replace("+00:00", "Z"))
        if status == "final":
            match["score"] = {"ft": [int(hg), int(ag)]}
        matches.append(match)
    matches.sort(key=lambda m: (m["date"], m.get("time", ""), m["round"], m["team1"], m["team2"]))
    name = f"Nigeria Premier Football League {season}"
    return {
        "name": name, "competition": name, "source_zone": SOURCE_ZONE,
        "source": f"{source} · {source_url}" if source_url else source,
        "source_archive": {"operator_provided": True, "source_label": source, "source_url": source_url,
                           "input_sha256": hashlib.sha256(data).hexdigest(),
                           "scope": "Operator-supplied local data; no redistribution rights verified by GitBall."},
        "coverage": {"season": season, "input_rows": input_rows, "included_fixtures": len(matches),
                     "recorded_final": disposition["final"], "recorded_scheduled": disposition["scheduled"],
                     "without_kickoff_time": sum("time" not in m for m in matches),
                     "input_status_counts": dict(sorted(input_status_counts.items())),
                     "not_included_by_status": {s: disposition[s] for s in EXCLUDED},
                     "conflicting_fixture_keys_excluded": len(conflicts),
                     "exact_duplicate_rows": input_rows - sum(len(v) for v in groups.values()),
                     "first_included_local_date": matches[0]["date"] if matches else None,
                     "last_included_local_date": matches[-1]["date"] if matches else None,
                     "limits": "Not live or official standings. No administrative awards, penalties, "
                               "point/goal deductions, or official tie-breaks have been applied."},
        "matches": matches,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--authorized-local-data", action="store_true",
                        help="Confirm you may use this operator-provided CSV locally.")
    parser.add_argument("--csv", required=True, type=Path)
    parser.add_argument("--season", required=True)
    parser.add_argument("--source", required=True)
    parser.add_argument("--source-url")
    args = parser.parse_args()
    if not args.authorized_local_data:
        parser.error("Use --authorized-local-data only after confirming local-use rights.")
    try:
        doc = convert(read_local(args.csv), args.season, args.source, args.source_url)
    except (OSError, ValueError, csv.Error, ZoneInfoNotFoundError) as exc:
        parser.exit(2, f"Unable to convert local NPFL snapshot. {exc}\n")
    sys.stdout.write(json.dumps(doc, ensure_ascii=True, indent=2) + "\n")


if __name__ == "__main__":
    main()
