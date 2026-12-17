"""Bounded public OpenLigaDB Bundesliga snapshot, never evidence of 'in play'."""
from dataclasses import dataclass, replace
from datetime import datetime, timedelta, timezone
import json
from threading import Lock
from urllib.request import build_opener, HTTPRedirectHandler

URL = 'https://api.openligadb.de/getmatchdata/bl1'
SOURCE = 'Data from OpenLigaDB (www.openligadb.de), licensed under ODbL 1.0'
MAX_BYTES = 2 * 1024 * 1024


@dataclass(frozen=True)
class Match:
    match_id: int
    kickoff: datetime
    home: str
    away: str
    status: str
    score: tuple | None
    source_updated_at: datetime | None


@dataclass(frozen=True)
class Snapshot:
    observed_at: datetime
    matches: tuple[Match, ...]
    stale: bool = False


def utc_now():
    return datetime.now(timezone.utc)


def as_utc(value):
    if not isinstance(value, str):
        raise ValueError('Invalid timestamp type')
    dt = datetime.fromisoformat(value.removesuffix('Z') + '+00:00' if value.endswith('Z') else value)
    if dt.tzinfo is None:
        raise ValueError('Timestamp has no explicit zone')
    return dt.astimezone(timezone.utc)


def normalize(row):
    match_id = row['matchID']
    if type(match_id) is not int or match_id <= 0 or row['leagueShortcut'] != 'bl1':
        raise ValueError('Unexpected match identity')
    kickoff = as_utc(row['matchDateTimeUTC'])
    home = row['team1']['teamName']
    away = row['team2']['teamName']
    if not all(isinstance(team, str) and 0 < len(team.strip()) <= 150
               and team.isprintable() for team in (home, away)):
        raise ValueError('Invalid team name')
    finished = row['matchIsFinished']
    if type(finished) is not bool:
        raise ValueError('Invalid completion marker')
    try:
        updated_at = as_utc(row['lastUpdateDateTime'])
    except (KeyError, TypeError, ValueError):
        # Many rows expose this as unzoned local time. Do not guess.
        updated_at = None
    score = None
    if finished:
        candidates = []
        if not isinstance(row['matchResults'], list):
            raise ValueError('Invalid match results list')
        for result in row['matchResults']:
            if not isinstance(result, dict):
                raise ValueError('Invalid match result')
            if result.get('resultTypeID') == 2:  # provider final result
                pair = result.get('pointsTeam1'), result.get('pointsTeam2')
                if all(type(n) is int and n >= 0 for n in pair):
                    candidates.append(pair)
        if len(candidates) == 1:
            score = candidates[0]
    return Match(match_id, kickoff, home, away,
                 'finished' if finished else 'unconfirmed', score, updated_at)


def classify(snapshot, now):
    # Reclassify the cached data as time moves past kickoff.
    return replace(snapshot, matches=tuple(
        match if match.status == 'finished' else replace(
            match, status='scheduled' if now < match.kickoff else 'unconfirmed')
        for match in snapshot.matches))


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def fetch():
    with build_opener(NoRedirect()).open(URL, timeout=12) as response:
        if response.geturl() != URL:
            raise ValueError('Provider changed endpoint')
        payload = response.read(MAX_BYTES + 1)
        if len(payload) > MAX_BYTES:
            raise ValueError('Provider response too large')
        return json.loads(payload)


class OpenLigaDB:
    def __init__(self, *, fetcher=fetch, clock=utc_now, ttl=60, max_age=900):
        if not 0 < ttl <= max_age:
            raise ValueError('Invalid cache settings')
        self._fetcher = fetcher
        self._clock = clock
        self._ttl = timedelta(seconds=ttl)
        self._max_age = timedelta(seconds=max_age)
        self._snapshot = None
        self._attempt = None
        self._failed = False
        self._lock = Lock()

    def current(self):
        """Return current-round Bundesliga records; raise on unavailability."""
        with self._lock:
            now = self._clock()
            if self._attempt is None or not timedelta(0) <= now - self._attempt < self._ttl:
                try:
                    rows = self._fetcher()
                    if not isinstance(rows, list) or not 0 < len(rows) <= 64:
                        raise ValueError('Not a nonempty bounded fixture list')
                    matches = tuple(normalize(row) for row in rows)
                    if len({m.match_id for m in matches}) != len(matches):
                        raise ValueError('Duplicate match IDs')
                    now = self._clock()
                    self._snapshot = Snapshot(now, matches)
                    self._failed = False
                except (OSError, KeyError, TypeError, ValueError) as exc:
                    now = self._clock()
                    self._failed = True
                    if self._snapshot is None:
                        self._attempt = now
                        raise RuntimeError('Bundesliga provider unavailable') from exc
                self._attempt = now
            if self._snapshot is None or not timedelta(0) <= now - self._snapshot.observed_at <= self._max_age:
                raise RuntimeError('Bundesliga provider unavailable')
            return classify(replace(self._snapshot, stale=self._failed), now)
