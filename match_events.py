"""Durable replay of explicit football events; no polling or alert delivery."""
import argparse
import json
import os
import re
import sqlite3
from contextlib import closing
from datetime import datetime, timezone
from pathlib import Path

MAX_INPUT = 128 * 1024
MAX_BATCH = 128
MAX_SEQUENCE = 1024
IDENTIFIER = re.compile(r"[A-Za-z0-9][A-Za-z0-9._:/-]{0,159}", re.ASCII)
ZONED = re.compile(r"[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}"
                   r"(?:\.[0-9]{1,6})?(?:Z|[+-](?:0[0-9]|1[0-4]):[0-5][0-9])", re.ASCII)
KINDS = {
    "kickoff", "goal", "halftime", "second_half_kickoff", "fulltime", "goal_overturned",
    "red_card", "postponed", "rescheduled", "abandoned",
}
EXTRA_FIELDS = {"goal": {"side"}, "red_card": {"side"}, "goal_overturned": {"corrects_sequence"},
                "rescheduled": {"scheduled_kickoff"}}
IN_PROGRESS = {"first_half", "halftime", "second_half"}
BASE_FIELDS = {"provider", "match_id", "source_ref", "sequence", "event_time", "observed_at", "kind", "score"}


class ReplayError(ValueError):
    """Invalid evidence or sequence for the supplied match stream."""


def utc(value):
    if (not isinstance(value, str) or not ZONED.fullmatch(value)
            or value.endswith("-00:00") or re.search(r"[+-]14:(?!00)[0-5][0-9]$", value)):
        raise ReplayError("Use an explicit RFC 3339 date and known time-zone offset.")
    try:
        return datetime.fromisoformat(value.replace("Z", "+00:00")).astimezone(timezone.utc).isoformat(
            timespec="microseconds").replace("+00:00", "Z")
    except (ValueError, OverflowError):
        raise ReplayError("Invalid time.") from None


def event(value):
    if not isinstance(value, dict):
        raise ReplayError("Expected a football event object.")
    kind = value.get("kind")
    if not isinstance(kind, str) or kind not in KINDS:
        raise ReplayError("Unsupported event kind.")
    extras = EXTRA_FIELDS.get(kind, set())
    if value.keys() != BASE_FIELDS | extras:
        raise ReplayError("Unexpected or missing event fields.")
    for key in ("provider", "match_id", "source_ref"):
        if not isinstance(value[key], str) or not IDENTIFIER.fullmatch(value[key]):
            raise ReplayError("Invalid event provenance or match ID.")
    seq = value["sequence"]
    if type(seq) is not int or not 1 <= seq <= MAX_SEQUENCE:
        raise ReplayError("Invalid provider sequence.")
    score = value["score"]
    if not isinstance(score, list) or len(score) != 2 or any(type(n) is not int or not 0 <= n <= 99 for n in score):
        raise ReplayError("Expected [home, away] score.")
    if kind in ("goal", "red_card") and value["side"] not in ("home", "away"):
        raise ReplayError("A goal or red card must name the side supplied by the source.")
    if kind == "goal_overturned":
        target = value["corrects_sequence"]
        if type(target) is not int or not 1 <= target < seq:
            raise ReplayError("A correction must reference an earlier goal sequence.")
    e = dict(value, score=list(score), event_time=utc(value["event_time"]), observed_at=utc(value["observed_at"]))
    if kind == "rescheduled":
        e["scheduled_kickoff"] = utc(value["scheduled_kickoff"])
        if e["scheduled_kickoff"] <= e["event_time"]:
            raise ReplayError("A rescheduling decision must give a later planned kickoff.")
    if e["event_time"] > e["observed_at"]:
        raise ReplayError("Event time cannot be after the observation time.")
    return e


class EventLedger:
    """Provider-scoped event audit and derived state, committed as one transaction."""

    def __init__(self, path):
        self.path = path
        with closing(sqlite3.connect(path)) as db, db:
            db.executescript("""
                CREATE TABLE IF NOT EXISTS match_event (
                  provider TEXT NOT NULL, match_id TEXT NOT NULL, seq INTEGER NOT NULL,
                  evidence TEXT NOT NULL, phase TEXT NOT NULL, correction_for INTEGER,
                  PRIMARY KEY(provider, match_id, seq),
                  UNIQUE(provider, match_id, correction_for));
            """)

    def apply(self, values):
        if not isinstance(values, list) or not 1 <= len(values) <= MAX_BATCH:
            raise ReplayError("A replay batch must contain 1 to 128 events.")
        batch = [event(item) for item in values]
        accepted, duplicates = [], 0
        with closing(sqlite3.connect(self.path)) as db, db:
            db.execute("BEGIN IMMEDIATE")
            for e in batch:
                key = e["provider"], e["match_id"]
                seq = e["sequence"]
                evidence = json.dumps(e, sort_keys=True, separators=(",", ":"))
                previous = db.execute(
                    "SELECT seq, evidence, phase FROM match_event WHERE provider=? AND match_id=? "
                    "ORDER BY seq DESC LIMIT 1", key).fetchone()
                if previous and seq <= previous[0]:
                    original = db.execute(
                        "SELECT evidence FROM match_event WHERE provider=? AND match_id=? AND seq=?",
                        (*key, seq)).fetchone()
                    recorded = json.loads(original[0]) if original else None
                    if not recorded or {**e, "observed_at": recorded["observed_at"]} != recorded:
                        raise ReplayError("Conflicting evidence at an existing sequence.")
                    duplicates += 1
                    continue
                if seq != (previous[0] + 1 if previous else 1):
                    raise ReplayError("Sequence gap; submit the missing source events first.")
                prior = json.loads(previous[1]) if previous else None
                if prior and e["observed_at"] < prior["observed_at"]:
                    raise ReplayError("Observation times must not move backward.")
                phase = _phase_and_score(db, key, e, prior, previous[2] if previous else None)
                db.execute("INSERT INTO match_event VALUES(?,?,?,?,?,?)",
                           (*key, seq, evidence, phase, e.get("corrects_sequence")))
                self._after_insert(db, e)
                accepted.append({**e, "phase": phase})
        return {"accepted": accepted, "duplicates": duplicates}

    def _after_insert(self, db, evidence):
        """Optional projection owned by the caller; it shares this transaction."""


def _phase_and_score(db, key, e, prior, phase):
    kind = e["kind"]
    earlier_score = prior["score"] if prior else [0, 0]
    expected = list(earlier_score)
    if kind == "postponed" and phase in (None, "scheduled"):
        next_phase = "postponed"
    elif kind == "rescheduled" and phase == "postponed":
        next_phase = "scheduled"
    elif kind == "kickoff" and phase in (None, "scheduled"):
        next_phase = "first_half"
    elif kind == "halftime" and phase == "first_half":
        next_phase = "halftime"
    elif kind == "second_half_kickoff" and phase == "halftime":
        next_phase = "second_half"
    elif kind == "fulltime" and phase == "second_half":
        next_phase = "fulltime"
    elif kind == "abandoned" and phase in IN_PROGRESS:
        next_phase = "abandoned"
    elif kind == "red_card" and phase in IN_PROGRESS:
        next_phase = phase
    elif kind == "goal" and phase in ("first_half", "second_half"):
        next_phase = phase
        expected[0 if e["side"] == "home" else 1] += 1
    elif kind == "goal_overturned" and phase is not None:
        next_phase = phase
        seq = e["corrects_sequence"]
        target = db.execute(
            "SELECT evidence FROM match_event WHERE provider=? AND match_id=? AND seq=?",
            (*key, seq)).fetchone()
        previous_correction = db.execute(
            "SELECT 1 FROM match_event WHERE provider=? AND match_id=? AND correction_for=?",
            (*key, seq)).fetchone()
        goal = json.loads(target[0]) if target else None
        if (not goal or goal["kind"] != "goal" or previous_correction
                or goal["event_time"] > e["event_time"]):
            raise ReplayError("Correction target is not an active goal in this stream.")
        expected[0 if goal["side"] == "home" else 1] -= 1
    else:
        raise ReplayError("Event is incompatible with the previous match phase.")
    if e["score"] != expected:
        raise ReplayError("Score does not match the explicit event; missing evidence is not inferred.")
    return next_phase


def _unique_object(pairs):
    out = {}
    for key, value in pairs:
        if key in out:
            raise ReplayError("Duplicate JSON field.")
        out[key] = value
    return out


def read_batch(path):
    with path.open("rb") as source:
        raw = source.read(MAX_INPUT + 1)
    if len(raw) > MAX_INPUT:
        raise ReplayError("Replay input exceeds the size limit.")
    return json.loads(raw.decode("utf-8"), object_pairs_hook=_unique_object)


def main():
    os.umask(0o077)
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--db", required=True, type=Path)
    parser.add_argument("--replay", required=True, type=Path)
    args = parser.parse_args()
    try:
        receipt = EventLedger(args.db).apply(read_batch(args.replay))
    except (OSError, sqlite3.Error) as exc:
        parser.exit(2, f"Match-event replay could not read or write its local files ({type(exc).__name__}).\n")
    except (UnicodeError, RecursionError, ValueError) as exc:
        message = str(exc) if isinstance(exc, ReplayError) else "Malformed replay JSON."
        parser.exit(2, f"{message}\n")
    print(json.dumps(receipt, indent=2))


if __name__ == "__main__":
    main()
