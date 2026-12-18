"""Read-only, single-competition audit of two approved local snapshots."""
import argparse
from collections import Counter, defaultdict
from datetime import date, datetime, timezone
import hashlib
import json
from pathlib import Path
import re
import sys
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

MAX_BYTES = 4_000_000
MAX_ROWS = 15_000
PAIR_LIMIT = 100
DAY = re.compile(r"[0-9]{4}-[0-9]{2}-[0-9]{2}")
TIME = re.compile(r"(?:[01][0-9]|2[0-3]):[0-5][0-9](?::[0-5][0-9])?")


def unique_fields(items):
    out = {}
    for key, value in items:
        if key in out:
            raise ValueError("Duplicate JSON field")
        out[key] = value
    return out


def read_json(path):
    with Path(path).open("rb") as f:
        data = f.read(MAX_BYTES + 1)
    if len(data) > MAX_BYTES:
        raise ValueError("Input exceeds size limit")
    return json.loads(data.decode("utf-8"), object_pairs_hook=unique_fields), hashlib.sha256(data).hexdigest()


def label(value):
    if not isinstance(value, str) or not 1 <= len(value) <= 120 or value.strip() != value or not value.isprintable():
        raise ValueError("Invalid label")
    return value


def day_value(value):
    if not isinstance(value, str) or not DAY.fullmatch(value):
        raise ValueError("Invalid date")
    return date.fromisoformat(value)


def scopes(mapping):
    if not isinstance(mapping, dict) or set(mapping) != {"left", "right"}:
        raise ValueError("Map must have independent left and right scopes")
    for aliases in mapping.values():
        if not isinstance(aliases, dict) or not 2 <= len(aliases) <= 400:
            raise ValueError("Invalid aliases")
        for original, canonical in aliases.items():
            label(original)
            label(canonical)
        # One spelling per source/canonical per comparison. An operator can
        # first reconcile historical alias changes in a separate input copy.
        if len(set(aliases.values())) != len(aliases):
            raise ValueError("One-to-one mapping required within each source")


def kickoff_utc(day, clock, zone):
    if not isinstance(clock, str) or not TIME.fullmatch(clock):
        raise ValueError("Invalid local time")
    local = datetime.fromisoformat(f"{day}T{clock}")
    # Ambiguous fold and nonexistent wall times are not silently assigned.
    choices = {
        aware
        for fold in (0, 1)
        if (aware := local.replace(tzinfo=zone, fold=fold).astimezone(timezone.utc))
        .astimezone(zone).replace(tzinfo=None) == local
    }
    return choices.pop() if len(choices) == 1 else None


def score_value(value):
    if isinstance(value, dict):
        value = value.get("ft")
    if value is None:
        return None
    if not isinstance(value, list) or len(value) != 2 or any(type(x) is not int or not 0 <= x <= 99 for x in value):
        raise ValueError("Invalid score")
    return tuple(value)


def index(doc, aliases, zone, audit_zone, since, through):
    if not isinstance(doc, dict) or not isinstance(rows := doc.get("matches"), list) or len(rows) > MAX_ROWS:
        raise ValueError("Invalid snapshot")
    observed = defaultdict(set)
    omissions = Counter(dict.fromkeys(("unmapped_rows", "unalignable_rows", "outside_range_rows"), 0))
    for row in rows:
        if not isinstance(row, dict):
            raise ValueError("Invalid match")
        home, away = (label(row.get(k)) for k in ("team1", "team2"))
        source_day = day_value(row.get("date"))
        score = score_value(row.get("score"))
        if home == away:
            raise ValueError("Invalid match orientation")
        if home not in aliases or away not in aliases:
            omissions["unmapped_rows"] += 1
            continue
        clock = row.get("time")
        kickoff = kickoff_utc(source_day, clock, zone) if clock not in (None, "") else None
        if kickoff is None and (clock not in (None, "") or zone.key != audit_zone.key):
            omissions["unalignable_rows"] += 1
            continue
        local_day = kickoff.astimezone(audit_zone).date() if kickoff else source_day
        if not since <= local_day <= through:
            omissions["outside_range_rows"] += 1
            continue
        key = (local_day, aliases[home], aliases[away])
        observed[key].add((kickoff, score))
    return observed, omissions


def audit(left, right, start, end):
    counts = Counter(dict.fromkeys(("agreed_final", "divergent_final", "left_only", "right_only",
                                    "left_has_score", "right_has_score", "both_unscored", "kickoff_disagreement",
                                    "ambiguous"), 0))
    details = []
    for key in sorted(set(left) | set(right)):
        a, b = left.get(key), right.get(key)
        sa = next(iter(a))[1] if a is not None and len(a) == 1 else None
        sb = next(iter(b))[1] if b is not None and len(b) == 1 else None
        if any(side is not None and len(side) > 1 for side in (a, b)):
            kind = "ambiguous"
        elif a is None:
            kind = "right_only"
        elif b is None:
            kind = "left_only"
        elif (ka := next(iter(a))[0]) is not None and (kb := next(iter(b))[0]) is not None and ka != kb:
            kind = "kickoff_disagreement"
        elif sa is None and sb is None:
            kind = "both_unscored"
        elif sb is None:
            kind = "left_has_score"
        elif sa is None:
            kind = "right_has_score"
        else:
            kind = "agreed_final" if sa == sb else "divergent_final"
        counts[kind] += 1
        if kind not in ("agreed_final", "both_unscored") and len(details) < PAIR_LIMIT:
            details.append({"date": key[0].isoformat(), "home": key[1], "away": key[2],
                            "finding": kind, "left_score": sa, "right_score": sb})
    return {"date_start": start.isoformat(), "date_end": end.isoformat(), "counts": counts,
            "details": details, "details_truncated": len(details) < sum(counts.values()) -
            counts["agreed_final"] - counts["both_unscored"]}


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    for flag in ("left", "right", "left-label", "right-label", "left-zone", "right-zone",
                 "audit-zone", "competition", "aliases", "start", "end"):
        parser.add_argument("--" + flag, required=True)
    parser.add_argument("--authorized-local-data", action="store_true")
    opts = parser.parse_args(argv)
    if not opts.authorized_local_data:
        parser.error("Confirm both snapshots are authorized for local use.")
    try:
        start, end = day_value(opts.start), day_value(opts.end)
        if start > end or (end - start).days > 730:
            raise ValueError("Invalid date range")
        zone = ZoneInfo(opts.audit_zone)
        mapping, map_digest = read_json(opts.aliases)
        scopes(mapping)
        records, observations = {}, {}
        for side in ("left", "right"):
            doc, digest = read_json(getattr(opts, side))
            side_zone = ZoneInfo(getattr(opts, side + "_zone"))
            rows, omissions = index(doc, mapping[side], side_zone, zone, start, end)
            observations[side] = rows
            records[side] = {"label": label(getattr(opts, side + "_label")), "sha256": digest,
                             "source_zone": side_zone.key, "omissions": omissions}
        out = audit(observations["left"], observations["right"], start, end)
        out.update({"sources": records, "aliases_sha256": map_digest, "audit_zone": zone.key,
                    "competition": label(opts.competition), "live": False,
                    "note": "Operator-selected local snapshots. Matching records do not establish authority or rights. "
                            "Coverage gaps and date shifts are not proof that a fixture did not take place."})
        print(json.dumps(out, ensure_ascii=True, sort_keys=True, allow_nan=False))
        return 0
    except (ValueError, OSError, OverflowError, ZoneInfoNotFoundError, RecursionError):
        print("Could not compare local snapshots. Check the documented input, date and timezone formats.", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
