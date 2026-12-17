"""Read-only transfer evidence from an operator-curated local file."""
import argparse
from datetime import date
import json
from pathlib import Path
import re
import sys
import unicodedata
from urllib.parse import urlsplit

MAX_BYTES = 128 * 1024
HOST = re.compile(r"(?=.{1,253}\Z)(?:[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?\.)+[a-z]{2,63}\Z")
DAY = re.compile(r"[0-9]{4}-[0-9]{2}-[0-9]{2}\Z")
FIELDS = {"player", "from_club", "to_club", "published", "type", "url"}


def calendar_day(value):
    if type(value) is not str or not DAY.fullmatch(value):
        raise ValueError("Use an exact calendar date (YYYY-MM-DD).")
    return date.fromisoformat(value)


def name(value):
    # No markup, line breaks, formatting controls or instructions from a record.
    if (type(value) is not str or not 1 <= len(value) <= 100 or value != value.strip()
            or not any(c.isalpha() for c in value)
            or any(not (unicodedata.category(c)[0] in "LMN" or c in " .-'’&") for c in value)):
        raise ValueError("Invalid player or club label.")
    return unicodedata.normalize("NFC", value).casefold()


def pairs_into_object(pairs):
    output = {}
    for key, value in pairs:
        if key in output:
            raise ValueError("Duplicate field in evidence file.")
        output[key] = value
    return output


def source_host(value):
    if (type(value) is not str or not 1 <= len(value) <= 512
            or any(not 33 <= ord(c) <= 126 or c in '<>"\\`' for c in value)):
        raise ValueError("Invalid source URL.")
    parsed = urlsplit(value)
    if (parsed.scheme != "https" or not HOST.fullmatch(parsed.netloc)
            or not parsed.path.startswith("/") or parsed.path == "/" or parsed.path.startswith("//")
            or parsed.query or parsed.fragment or "?" in value or "#" in value):
        raise ValueError("Use a direct HTTPS article URL without credentials, port, query or fragment.")
    return parsed.netloc


def read_catalog(path):
    with Path(path).open("rb") as source:
        raw = source.read(MAX_BYTES + 1)
    if len(raw) > MAX_BYTES:
        raise ValueError("Evidence file exceeds 128 KiB.")
    data = json.loads(raw.decode("utf-8"), object_pairs_hook=pairs_into_object)
    if (type(data) is not dict or data.keys() != {"synthetic", "records"}
            or type(data["synthetic"]) is not bool or type(data["records"]) is not list
            or len(data["records"]) > 400):
        raise ValueError("Use a synthetic flag and a list of at most 400 records.")
    return data


def records(data, official_hosts, reporting_hosts):
    for row in data["records"]:
        if type(row) is not dict or row.keys() != FIELDS:
            raise ValueError("Invalid evidence record fields.")
        kind = row["type"]
        if kind not in ("club_announcement", "media_report"):
            raise ValueError("Invalid evidence type.")
        host = source_host(row["url"])
        if host not in (official_hosts if kind == "club_announcement" else reporting_hosts):
            raise ValueError("Source host not allowed for this evidence type.")
        player, origin, target = (name(row[key]) for key in ("player", "from_club", "to_club"))
        if origin == target:
            raise ValueError("A transfer must have distinct source and destination clubs.")
        yield (player, origin, target), calendar_day(row["published"]), row


def lookup(path, official_hosts, reporting_hosts, player, origin, target, as_of):
    key = tuple(map(name, (player, origin, target)))
    if key[1] == key[2]:
        raise ValueError("A transfer must have distinct source and destination clubs.")
    cutoff = calendar_day(as_of)
    if cutoff > date.today():
        raise ValueError("An as-of date cannot be in the future.")
    catalog = read_catalog(path)
    matches = set()
    for identity, published, row in records(catalog, official_hosts, reporting_hosts):
        if identity == key and published <= cutoff:
            matches.add((published.isoformat(), row["type"], row["url"]))
    ordered = sorted(matches, reverse=True)
    announcements = [e for e in ordered if e[1] == "club_announcement"]
    reports = [e for e in ordered if e[1] == "media_report"]
    if announcements:
        status = "recorded_club_announcement"
        label = "The local catalogue records a club announcement for this move."
        evidence = announcements[:5]
    elif reports:
        status = "reported_only"
        label = "The local catalogue has reporting only. No club announcement recorded."
        evidence = reports[:5]
    else:
        status = "unsupported"
        label = "No supporting exact-match record in the local catalogue by that date. This does not disprove the move."
        evidence = []
    return {
        "status": status, "label": ("SYNTHETIC EXAMPLE. " if catalog["synthetic"] else "") + label,
        "synthetic": catalog["synthetic"], "as_of": as_of,
        "evidence": [{"published": day, "type": kind, "url": url} for day, kind, url in evidence],
        "caveat": "Operator-curated historical evidence only; links and claims are not checked live. An announcement does not certify registration.",
    }


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--records", required=True)
    parser.add_argument("--official-host", action="append", default=[])
    parser.add_argument("--reporting-host", action="append", default=[])
    parser.add_argument("--player", required=True)
    parser.add_argument("--from-club", required=True)
    parser.add_argument("--to-club", required=True)
    parser.add_argument("--as-of", required=True)
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args(argv)
    hosts = args.official_host + args.reporting_host
    if (not hosts or len(hosts) > 20 or any(not HOST.fullmatch(v) for v in hosts)
            or set(args.official_host) & set(args.reporting_host)):
        parser.error("Configure up to 20 exact, disjoint official and reporting hostnames.")
    try:
        result = lookup(args.records, set(args.official_host), set(args.reporting_host),
                        args.player, args.from_club, args.to_club, args.as_of)
    except (OSError, ValueError, RecursionError):
        print("Invalid or unreadable local evidence or query. No conclusion.", file=sys.stderr)
        return 2
    if args.json:
        print(json.dumps(result, ensure_ascii=True))
    else:
        print(f"As of {result['as_of']}: {result['label']}")
        for row in result["evidence"]:
            print(f"{row['published']} | {row['type']} | {row['url']}")
        print(result["caveat"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
