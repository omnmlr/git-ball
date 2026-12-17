"""Compare recorded Wyscout player events in the men's 2018 World Cup archive."""
import argparse
from collections import defaultdict
from dataclasses import dataclass, field
import hashlib
import json
from pathlib import Path
import re
import unicodedata


EVENTS_URL = "https://doi.org/10.6084/m9.figshare.7770599"
PLAYERS_URL = "https://doi.org/10.6084/m9.figshare.7765196.v3"
COLLECTION_URL = "https://doi.org/10.6084/m9.figshare.c.4415000.v5"
PAPER_URL = "https://doi.org/10.1038/s41597-019-0247-7"
LICENSE_URL = "https://creativecommons.org/licenses/by/4.0/"
EVENT_DIGESTS = {"d789b7cd80671a0dd1263150e997d1450e1ed22cddc8beb7bb2a6266b374a869"}
PLAYER_DIGESTS = {"877a111cb1005b73df5645e9338bd74fb4b496bace2fbc545a72abb3b73efa2e"}
MAX_EVENTS_BYTES = 32_000_000
MAX_PLAYERS_BYTES = 2_000_000
PERIODS = {"1H", "2H", "E1", "E2", "P"}
EXPECTED_EVENTS, EXPECTED_MATCHES = 101_759, 64


def load_pinned(path, limit, digests):
    with Path(path).open("rb") as stream:
        payload = stream.read(limit + 1)
    if len(payload) > limit:
        raise ValueError("Input exceeded the component size limit.")
    if hashlib.sha256(payload).hexdigest() not in digests:
        raise ValueError("Input did not match the pinned source. Use the documented unmodified JSON.")
    result = json.loads(payload)
    if not isinstance(result, list):
        raise ValueError("Expected an array of records.")
    return result


def as_int(value, minimum=1):
    if type(value) is not int or not minimum <= value <= 2**53 - 1:
        raise ValueError("Invalid event or entity identifier.")
    return value


def name_part(value):
    if not isinstance(value, str) or len(value) > 240:
        raise ValueError("Invalid player name field.")
    # Some published names contain the literal six-character Unicode escape.
    text = re.sub(r"\\u([0-9a-fA-F]{4})", lambda m: chr(int(m[1], 16)), value).replace("\u00ad", "").strip()
    if any(unicodedata.category(c).startswith("C") for c in text):
        raise ValueError("Invalid control in player name.")
    return text


def key_name(value):
    decomposed = unicodedata.normalize("NFKD", name_part(value).casefold())
    return " ".join(re.findall(r"[^\W_]+", "".join(
        ch for ch in decomposed if not unicodedata.combining(ch)), re.UNICODE))


def lookup_players(rows, candidates):
    names = {}
    aliases = defaultdict(set)
    for row in rows:
        player = as_int(row["wyId"])
        if player not in candidates:
            continue
        if player in names:
            raise ValueError("Duplicate player identifier.")
        short = name_part(row.get("shortName", row.get("shortName2", "")))
        last = name_part(row.get("lastName", ""))
        full = " ".join(filter(None, (name_part(row.get("firstName", "")),
                                     name_part(row.get("middleName", "")), last)))
        if not short and not full:
            raise ValueError("Player metadata is missing a name.")
        names[player] = short or full
        for name in (short, full, last):
            if name:
                aliases[key_name(name)].add(player)
    return names, aliases


def resolve(query, names, aliases):
    if len(query) > 160:
        raise ValueError("Player selector is too long.")
    if re.fullmatch(r"[0-9]{1,16}", query):
        player = int(query)
        if player in names:
            return player
        raise ValueError("No event-bearing player with that ID in the archive.")
    found = sorted(aliases.get(key_name(query), ()))
    if len(found) == 1:
        return found[0]
    if found:
        choices = ", ".join(f"{names[player]} ({player})" for player in found[:10])
        raise ValueError(f"Ambiguous player name. Use a Wyscout ID: {choices}")
    raise ValueError("No unique exact name found. Use a published full name or Wyscout ID.")


@dataclass
class Counts:
    matches: set = field(default_factory=set)
    actions: int = 0
    passes: int = 0
    accurate: int = 0
    inaccurate: int = 0
    shot_actions: int = 0
    goal_tags: int = 0
    assist_tags: int = 0

    def add(self, match, kind, sub, tags):
        self.matches.add(match)
        self.actions += 1
        if kind == 8:
            self.passes += 1
            if 1801 in tags and 1802 not in tags:
                self.accurate += 1
            if 1802 in tags and 1801 not in tags:
                self.inaccurate += 1
        # Shot event, or the labelled free-kick-shot and in-match penalty
        # subtypes. A shot statistic is not a shots-on-target statistic.
        if kind == 10 or (kind == 3 and sub in {33, 35}):
            self.shot_actions += 1
        self.goal_tags += 101 in tags and 102 not in tags
        self.assist_tags += 301 in tags

    def report(self, player, name):
        tagged = self.accurate + self.inaccurate
        return {"player_id": player, "player": name,
                "matches_with_recorded_actions": len(self.matches),
                "recorded_actions": self.actions, "pass_actions": self.passes,
                "passes_with_accuracy_tag": tagged, "accurate_passes": self.accurate,
                "pass_accuracy_percent": round(100 * self.accurate / tagged, 1) if tagged else None,
                "shot_actions": self.shot_actions, "goal_tags_excluding_own_goals": self.goal_tags,
                "assist_tags": self.assist_tags}


def aggregate_archive(events, players, *, coverage=(EXPECTED_EVENTS, EXPECTED_MATCHES)):
    """Return canonical event-bearing player summaries and exact-name aliases."""
    if len(events) != coverage[0] or not 1 <= len(players) <= 10_000:
        raise ValueError("Unexpected archive size.")
    match_ids, event_ids = set(), set()
    counts = defaultdict(Counts)
    for event in events:
        event_id = as_int(event["id"])
        match = as_int(event["matchId"])
        player = as_int(event["playerId"], minimum=0)
        kind = as_int(event["eventId"])
        sub = event.get("subEventId")
        sub = 0 if sub in (None, "") else as_int(sub, minimum=0)
        period = event["matchPeriod"]
        tags = event["tags"]
        if (event_id in event_ids or period not in PERIODS or
                not isinstance(tags, list) or len(tags) > 64):
            raise ValueError("Invalid or duplicate event in archive.")
        match_ids.add(match)
        event_ids.add(event_id)
        if period == "P" or not player:
            continue
        counts[player].add(match, kind, sub, {as_int(tag["id"]) for tag in tags})
    if len(match_ids) != coverage[1]:
        raise ValueError("Unexpected match coverage.")
    names, aliases = lookup_players(players, counts)
    return {player: counts[player].report(player, name) for player, name in names.items()}, aliases


def select_players(stats, aliases, selectors):
    if not isinstance(selectors, (tuple, list)) or not 2 <= len(selectors) <= 4 or not all(
            isinstance(query, str) for query in selectors):
        raise ValueError("Choose two to four players.")
    names = {player: row["player"] for player, row in stats.items()}
    resolved = [resolve(query, names, aliases) for query in selectors]
    if len(set(resolved)) != len(resolved):
        raise ValueError("Choose different players for a comparison.")
    return [dict(stats[player]) for player in resolved]


def compare(events, players, selectors, *, coverage=(EXPECTED_EVENTS, EXPECTED_MATCHES)):
    stats, aliases = aggregate_archive(events, players, coverage=coverage)
    return select_players(stats, aliases, selectors)


def historical_report(rows):
    return {
        "competition": "Men's FIFA World Cup", "year": 2018, "snapshot": "historical",
        "archive_coverage": {"matches": EXPECTED_MATCHES, "event_rows": EXPECTED_EVENTS},
        "players": rows,
        "archive_sha256": {"events": sorted(EVENT_DIGESTS), "players": sorted(PLAYER_DIGESTS)},
        "scope": "Wyscout-tagged in-match actions, not official totals; extra time included, shootouts excluded. "
                 "No physical minutes, appearances without events, per-90, xG or player ratings.",
        "sources": {"attribution": "Pappalardo and Massucco (2019), Wyscout-collected data; "
                                   "aggregated by GitBall",
                    "events": EVENTS_URL, "players": PLAYERS_URL,
                    "collection": COLLECTION_URL, "paper": PAPER_URL, "license": LICENSE_URL},
    }


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--events", type=Path, required=True, help="Pinned events_World_Cup.json")
    parser.add_argument("--players", type=Path, required=True, help="Pinned players.json")
    parser.add_argument("player", nargs="+", help="Exact archived name or Wyscout ID (two to four)")
    args = parser.parse_args(argv)
    try:
        if not 2 <= len(args.player) <= 4:
            raise ValueError("Choose two to four players.")
        players = load_pinned(args.players, MAX_PLAYERS_BYTES, PLAYER_DIGESTS)
        events = load_pinned(args.events, MAX_EVENTS_BYTES, EVENT_DIGESTS)
        rows = compare(events, players, args.player)
    except (OSError, KeyError, ValueError, TypeError, RecursionError) as exc:
        parser.exit(2, f"Historical comparison unavailable: {exc}\n")
    print(json.dumps(historical_report(rows), indent=2, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
