"""Privacy-safe offline inspection of a GitBall OpenLigaDB matchday cache."""
import argparse
from datetime import timedelta
import json
import os
from pathlib import Path
import stat

from live_feed import as_utc, utc_now

MAX_BYTES = 256_000
WARN_AGE = 900  # Same checked-at advisory threshold as the messaging gateway.
HIDE_AGE = 7 * 24 * 3600


def unique_keys(pairs):
    obj = {}
    for key, val in pairs:
        if key in obj:
            raise ValueError("Duplicate field")
        obj[key] = val
    return obj


def read_cache(path):
    # The poller publishes a regular file atomically. Refuse symlinks and
    # non-regular files rather than inadvertently reading a pipe or device.
    with os.fdopen(os.open(path, os.O_RDONLY | os.O_NONBLOCK | os.O_NOFOLLOW), "rb") as handle:
        if not stat.S_ISREG(os.fstat(handle.fileno()).st_mode):
            raise ValueError("Expected a regular cache file")
        raw = handle.read(MAX_BYTES + 1)
    if len(raw) > MAX_BYTES:
        raise ValueError("Cache too large")
    return json.loads(raw, object_pairs_hook=unique_keys)


def summary(cache, now):
    if (not isinstance(cache, dict) or cache.get("provider") != "openligadb" or
            type(cache.get("season")) is not int or not 2000 <= cache["season"] <= 2100 or
            type(cache.get("matchday")) is not int or not 1 <= cache["matchday"] <= 34 or
            type(cache.get("stale")) is not bool):
        raise ValueError("Unrecognized cache metadata")
    observed, checked = as_utc(cache["observed_at"]), as_utc(cache["checked_at"])
    if not observed <= checked <= now:
        raise ValueError("Inconsistent cache clock")
    rows = cache.get("matches")
    if not isinstance(rows, list) or not 1 <= len(rows) <= 20:
        raise ValueError("Invalid match count")
    counts = dict(scheduled=0, unconfirmed=0, finished_scored=0, finished_score_unknown=0)
    ids = set()
    for row in rows:
        if not isinstance(row, dict):
            raise ValueError("Invalid row")
        match_id, status, score = row["match_id"], row["status"], row["score"]
        if type(match_id) is not int or match_id <= 0 or match_id in ids:
            raise ValueError("Unknown or repeated fixture identity")
        ids.add(match_id)
        kickoff = as_utc(row["kickoff"])
        if status == "finished":
            if score is not None and (not isinstance(score, list) or len(score) != 2 or
                                      not all(type(n) is int and n >= 0 for n in score)):
                raise ValueError("Invalid final score")
            counts["finished_scored" if score is not None else "finished_score_unknown"] += 1
        elif status in ("scheduled", "unconfirmed") and score is None:
            counts["scheduled" if kickoff > now else "unconfirmed"] += 1
        else:
            raise ValueError("Unsupported fixture status")
    checked_age = (now - checked).total_seconds()
    recent = not cache["stale"] and checked_age <= WARN_AGE
    reason = ("poller_marked_stale" if cache["stale"] else
              "last_check_too_old" if not recent else None)
    return {
        "status": "fresh" if recent else "stale",
        "reason": reason,
        "provider": "openligadb",
        "season": cache["season"],
        "matchday": cache["matchday"],
        "observed_at": observed.isoformat(),
        "checked_at": checked.isoformat(),
        "checked_age_seconds": int(checked_age),
        "download_age_seconds": int((now - observed).total_seconds()),
        "consumer_age_limit_exceeded": now - checked > timedelta(seconds=HIDE_AGE),
        "counts": counts,
        "live_verified": False,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--cache", type=Path, required=True, help="local regular poller cache file")
    parser.add_argument("--as-of", help="explicitly zoned timestamp for offline replay")
    args = parser.parse_args()
    rc = 2
    try:
        now = as_utc(args.as_of) if args.as_of is not None else utc_now()
    except (TypeError, ValueError, OverflowError):
        parser.error("Choose an explicitly zoned as-of timestamp.")
    try:
        result = summary(read_cache(args.cache), now)
        rc = 0 if result["status"] == "fresh" else 1
    except FileNotFoundError:
        result = {"status": "missing", "live_verified": False}
    except (OSError, TypeError, ValueError, KeyError, RecursionError, OverflowError):
        result = {"status": "ambiguous", "live_verified": False}
    print(json.dumps(result, sort_keys=True))
    return rc


if __name__ == "__main__":
    raise SystemExit(main())
