"""Bounded local entry point for messaging adapters; response text on stdout."""
import argparse
import json
import os
import hashlib
import hmac
import re
import sqlite3
import stat
import sys
import time
import unicodedata
from datetime import date, datetime, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

from football_analytics import season_table, team_report
from gitball import ALIASES, load_matches, reply


def bounded_json(stream, cap):
    data = stream.read(cap + 1)
    if len(data) > cap:
        raise ValueError("Input exceeds size limit.")
    return json.loads(data)


def allow(state, keys, now, window=60):
    """Consume per-window quotas together. No message contents are retained."""
    period = int(now // window)
    with sqlite3.connect(state, timeout=3) as db:
        db.execute("CREATE TABLE IF NOT EXISTS quota (period INTEGER, k TEXT, n INTEGER, PRIMARY KEY(period,k))")
        db.execute("BEGIN IMMEDIATE")
        db.execute("DELETE FROM quota WHERE period < ?", (period - 1,))
        for k, limit in keys:
            row = db.execute("SELECT n FROM quota WHERE period=? AND k=?", (period, k)).fetchone()
            if limit <= 0 or (row and row[0] >= limit):
                return False
        for k, _ in keys:
            db.execute("INSERT INTO quota VALUES (?, ?, 1) ON CONFLICT(period,k) DO UPDATE SET n=n+1", (period, k))
    return True


def safe_key(value, salt):
    if not isinstance(value, str) or not 0 < len(value) <= 160:
        raise ValueError("Invalid identity.")
    return hmac.new(salt, value.encode(), hashlib.sha256).hexdigest()


def bundesliga(cfg, now):
    path = cfg.get("bundesliga_cache")
    if not path:
        return "No Bundesliga feed has been configured."
    try:
        with Path(path).open("rb") as source:
            snapshot = bounded_json(source, 256_000)
        observed = datetime.fromisoformat(snapshot["observed_at"])
        checked = datetime.fromisoformat(snapshot.get("checked_at", snapshot["observed_at"]))
        if not observed <= checked <= now or type(snapshot.get("stale", False)) is not bool:
            raise ValueError("Invalid snapshot source clock.")
        checked_age = (now - checked).total_seconds()
        if checked_age > 7 * 24 * 3600:
            return "The Bundesliga feed needs a refresh; I can’t confirm current scores."
        zone = ZoneInfo(cfg.get("timezone", "Africa/Lagos"))
        verified = checked.astimezone(zone).strftime("%d %b %H:%M %Z")
        stale = snapshot.get("stale", False) or checked_age > 900
        status = "stale cached snapshot" if stale else "source snapshot"
        lines = [f"⚽ *Bundesliga* · {status}",
                 f"Last checked {verified}. Not live." + (" Data may be out of date." if stale else "")]
        for match in snapshot["matches"][:12]:
            when = datetime.fromisoformat(match["kickoff"]).astimezone(zone)
            teams = f'{match["home"]} vs {match["away"]}'
            if match["status"] == "finished" and match["score"]:
                a, b = match["score"]
                status = f"FT {a}–{b}"
            elif when > now:
                status = when.strftime("%a %H:%M %Z")
            else:
                status = "in-play status not confirmed"
            lines.append(f'{status} · {teams} · #{match["match_id"]}')
        lines.append("Source: https://www.openligadb.de/ · ODbL 1.0")
        return "\n".join(lines)
    except (OSError, TypeError, KeyError, ValueError):
        return "The Bundesliga feed is unavailable right now."


TABLE_REQUEST = re.compile(
    r"(?:/table|(?:abeg,? +)?(?:(?:show(?: me| us)?|give(?: me| us)?|make i see) +)?"
    r"(?:the +)?(?:(?P<league>[^\r\n?!.]{1,80}?) +)?(?:table|standings))"
    r"(?: +(?:as of +)?(?P<day>[0-9]{4}-[0-9]{2}-[0-9]{2}))?[?!.]?", re.I,
)
LEAGUE_SEASON = re.compile(r"(.+?) +((?:19|20)[0-9]{2})(?:[-/]([0-9]{2}|[0-9]{4}))?\Z")
PREMIER_LEAGUE_NAMES = {"premier league", "english premier league", "epl"}
FAVORITES_REQUEST = re.compile(r"/favorites(?: +(.+?))?", re.I)
AI_MODE_REQUEST = re.compile(r"/aimode(?:\s+([\s\S]*))?", re.I)
AI_MODE_LABELS = {"sports-only": "Sports Only", "minimal-ai": "Minimal AI", "full-ai": "Full AI"}
MYFIXTURES_REQUEST = re.compile(r"/myfixtures(?: +(.+?))?", re.I)
WA_DM_ID = re.compile(r"wa:[0-9]{1,30}@(?:lid|s\.whatsapp\.net)\Z", re.ASCII)
PRIVATE_BASENAME = re.compile(r"[a-zA-Z0-9_-][a-zA-Z0-9_.-]{0,63}\Z", re.ASCII)
FORM_REQUEST = re.compile(r"(?:/form|(?:show(?: me)? )?form for) +(.+?)", re.I)
# Preserve complete source labels, dates and scores; never cut a row mid-score.
ANALYTICS_RESPONSE_LIMIT = 1800


def _team_name(request, matches):
    def key(value):
        return " ".join(re.findall(r"[^\W_]+", unicodedata.normalize("NFC", value.casefold())))

    def short(value):
        words = value.split()
        if len(words) > 1 and words[-1] in ("fc", "afc"):
            return " ".join(words[:-1])
        return value

    token = key(request)
    token = ALIASES.get(token, token)
    clubs = {club for _, _, home, away, _ in matches for club in (home, away)}
    exact = [name for name in clubs if key(name) == token]
    if len(exact) == 1:
        return exact[0]
    if not exact:
        candidates = [name for name in clubs if short(key(name)) == short(token)]
        if len(candidates) == 1:
            return candidates[0]
    return None


def _favorites_store(reference):
    from gitball_preferences import PreferenceStore, read_key_file

    if not isinstance(reference, str) or not reference or os.name != "posix" or not hasattr(os, "O_NOFOLLOW"):
        raise ValueError("Invalid private favorites configuration.")
    path = Path(reference)
    if not path.is_absolute() or path.parent.resolve() != path.parent or path.is_relative_to(Path(__file__).resolve().parent):
        raise ValueError("Use a dedicated private directory outside the checkout.")
    parent = path.parent.stat()
    if not stat.S_ISDIR(parent.st_mode) or parent.st_uid != os.geteuid() or parent.st_mode & 0o077:
        raise PermissionError("The favorites configuration directory must be private.")
    flags = os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK | os.O_CLOEXEC
    with os.fdopen(os.open(path, flags), "rb") as stream:
        info = os.fstat(stream.fileno())
        if (not stat.S_ISREG(info.st_mode) or info.st_uid != os.geteuid()
                or info.st_mode & 0o077 or info.st_nlink != 1):
            raise PermissionError("The favorites configuration file must be private.")
        private = bounded_json(stream, 2048)
    if not isinstance(private, dict) or set(private) != {"database", "key_file"}:
        raise ValueError("Name a local database file and a key file.")
    names = (private["database"], private["key_file"], path.name)
    if (any(not isinstance(name, str) or PRIVATE_BASENAME.fullmatch(name) is None for name in names)
            or len(set(names)) != len(names)
            or any(name in {private["database"] + suffix for suffix in ("-journal", "-wal", "-shm")}
                   for name in names[1:])):
        raise ValueError("Use distinct local basenames, never inline credentials.")
    return PreferenceStore(path.parent / private["database"], read_key_file(path.parent / private["key_file"]))


def _verified_whatsapp_dm(event):
    actor = event.get("actor_id")
    if (event.get("scope") == "direct" and event.get("platform") == "whatsapp"
            and event.get("addressed") is True and isinstance(actor, str)
            and actor == event.get("conversation_id") and WA_DM_ID.fullmatch(actor)):
        return actor
    return None


def _private_favorites_actor(event, cfg):
    if event.get("scope") != "direct":
        return None, "Use a private message for your favorites."
    actor = _verified_whatsapp_dm(event)
    if actor is None:
        return None, "Favorites need a verified private WhatsApp chat."
    if not cfg.get("favorites_config"):
        return None, "Private favorites are not enabled in this chat."
    return actor, None


def _chat_ai_mode(command, event, cfg, now):
    actor = _verified_whatsapp_dm(event)
    if actor is None:
        return ""
    if cfg.get("ai_preferences_enabled") is not True or not cfg.get("favorites_config"):
        return "Private AI preferences are not enabled here. Sports questions still work without AI."
    action = (command or "").casefold()
    if action and action not in AI_MODE_LABELS:
        return "Use /aimode sports-only, /aimode minimal-ai, or /aimode full-ai. Don’t send API keys."
    from gitball_preferences import Actor, DM_EVENT, PreferenceConflict, PreferenceReplay

    event_id, event_at = event.get("whatsapp_event_id"), event.get("whatsapp_event_at")
    if action and (not isinstance(event_id, str) or DM_EVENT.fullmatch(event_id) is None
                   or type(event_at) is not int or event_at < 0):
        return "Send a new /aimode command from your verified private chat."
    try:
        store = _favorites_store(cfg["favorites_config"])
        identity = Actor("whatsapp", actor)
        current = store.read(identity)
        if action:
            current = store.update_whatsapp_ai_mode(
                identity, expected_revision=current.revision, ai_mode=action,
                event_id=event_id, occurred_at=event_at, received_at=int(now.timestamp()),
            )
        prefix = "Saved requested mode: " if action else "Requested mode: "
        return (prefix + AI_MODE_LABELS[current.ai_mode]
                + ". This is a preference only; inference is not enabled in this adapter. "
                  "Sports questions still work without AI.")
    except PreferenceReplay:
        return "No change. Please send a fresh /aimode command."
    except PreferenceConflict:
        return "Your preferences changed. Send /aimode to check them, then try again."
    except (OSError, sqlite3.Error, TypeError, ValueError, RecursionError):
        return "Private AI preferences are unavailable right now. Sports questions still work without AI."


def _snapshot_freshness(snapshot, now, zone):
    # OpenFootball-shaped historical snapshots may have no refresh clock.
    # Never use file mtime or match day as a provider check time.
    stale = snapshot.get("stale") is True
    checked_raw = snapshot.get("checked_at", snapshot.get("observed_at"))
    try:
        def aware(value):
            if not isinstance(value, str) or len(value) > 50:
                raise ValueError("Invalid snapshot clock.")
            clock = datetime.fromisoformat(value[:-1] + "+00:00" if value.endswith("Z") else value)
            if clock.utcoffset() is None:
                raise ValueError("An explicit offset is required.")
            return clock
        checked = aware(checked_raw)
        observed = aware(snapshot["observed_at"]) if "observed_at" in snapshot else checked
        if not observed <= checked <= now:
            raise ValueError("Invalid snapshot clock.")
        label = "Last checked: " + checked.astimezone(zone).strftime("%Y-%m-%d %H:%M %Z") + "."
        stale |= (now - checked).total_seconds() > 900
    except (ValueError, AttributeError, TypeError):
        label = "Snapshot check time unknown."
    return label + (" Stale snapshot; information may be out of date." if stale else "")


def _favorite_fixture_rows(matches, favorites, day, now, zone):
    def key(value):
        if not isinstance(value, str) or not 0 < len(value) <= 120 or not value.isprintable() or not value.strip():
            raise ValueError("Invalid snapshot team label.")
        return unicodedata.normalize("NFC", value.strip()).casefold()

    selected = {key(team) for team in favorites}
    observations = {}
    for index, (source_day, kickoff, home, away, score) in enumerate(matches):
        if index >= 10_000:
            raise ValueError("Snapshot exceeds the digest row limit.")
        h, a = key(home), key(away)
        if h == a or not {h, a} & selected:
            continue
        times, scores, labels = observations.setdefault((source_day, h, a), (set(), set(), set()))
        if kickoff is not None:
            times.add(kickoff)
        if score is not None:
            scores.add(tuple(score))
        labels.add((home.strip(), away.strip()))

    rows, conflict_count = [], 0
    today = now.astimezone(zone).date()
    for (source_day, _, _), (times, scores, labels) in observations.items():
        viewer_days = {when.astimezone(zone).date() for when in times} or {source_day}
        if day not in viewer_days:
            continue
        if len(times) > 1 or len(scores) > 1:
            conflict_count += 1
            continue
        kickoff = next(iter(times), None)
        score = next(iter(scores), None)
        home, away = min(labels)
        if score is not None and (kickoff <= now if kickoff else source_day <= today):
            context = "FT, recorded" if kickoff else "FT, recorded; source date"
            item = f"{home} {score[0]}–{score[1]} {away} ({context})"
        elif kickoff is None:
            item = f"{home} vs {away} · time unknown; source date"
        else:
            status = "scheduled snapshot" if kickoff > now else "kickoff passed; result unconfirmed"
            item = f"{kickoff.astimezone(zone):%H:%M %Z} · {home} vs {away} ({status})"
        rows.append((kickoff is None, kickoff, item))
    return [item for _, _, item in sorted(rows)], conflict_count


def _chat_myfixtures(raw_day, event, cfg, now):
    from gitball_preferences import Actor

    actor, denied = _private_favorites_actor(event, cfg)
    if denied:
        return denied
    try:
        zone = ZoneInfo(cfg.get("timezone", "Africa/Lagos"))
        try:
            if raw_day is not None and re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}", raw_day) is None:
                raise ValueError("Use ISO date.")
            day = date.fromisoformat(raw_day) if raw_day else now.astimezone(zone).date()
        except ValueError:
            return "Use /myfixtures with a valid date (YYYY-MM-DD)."
        store = _favorites_store(cfg["favorites_config"])
        prefs = store.read(Actor("whatsapp", actor), "user")
        if not prefs.favorite_teams:
            return "No favorite teams saved. Try /favorites Arsenal first."
        with Path(cfg["data"]).open("rb") as stream:
            snapshot = bounded_json(stream, 10_000_000)
        source_zone = ZoneInfo(cfg.get("source_zone", "Europe/London"))
        rows, conflicts = _favorite_fixture_rows(load_matches(snapshot, source_zone),
                                                  prefs.favorite_teams, day, now, zone)
        source = cfg.get("source") or "local fixture file"
        if not isinstance(source, str) or not 0 < len(source) <= 200 or not source.isprintable():
            raise ValueError("Invalid snapshot source label.")
        header = [f"⚽ Your fixtures and results · {day} ({zone.key})",
                  _snapshot_freshness(snapshot, now, zone)]
        footer = [f"Source: {source} (snapshot, not live)."]
        if conflicts:
            footer.insert(0, f"{conflicts} fixture(s) omitted because snapshot rows disagree.")
        chosen, size = [], len("\n".join(header + footer)) + 70
        for row in rows:
            if len(chosen) < 8 and size + len(row) + 1 <= ANALYTICS_RESPONSE_LIMIT:
                chosen.append(row)
                size += len(row) + 1
        if not rows:
            chosen.append("No matching fixtures or results in this snapshot.")
        elif len(rows) > len(chosen):
            chosen.append(f"{len(rows)-len(chosen)} more matches not shown.")
        return "\n".join(header + chosen + footer)
    except (OSError, KeyError, sqlite3.Error, TypeError, ValueError, RecursionError):
        return "Your fixture digest is unavailable right now. Ordinary sports queries still work."


def _read_favorite_restore(payload, matches):
    """Accept only the private DM export shape and exact current-feed team names."""
    # Keep objects as pairs to reject duplicate keys and unexpected fields.
    pairs = json.loads(payload, object_pairs_hook=lambda items: items)
    if (not isinstance(pairs, list) or len(pairs) != 1
            or not isinstance(pairs[0], tuple) or pairs[0][0] != "favorite_teams"):
        raise ValueError("Invalid favorites export.")
    items = pairs[0][1]
    if not isinstance(items, list) or not 1 <= len(items) <= 10:
        raise ValueError("Invalid favorites export.")
    def key_for(name):
        return " ".join(unicodedata.normalize("NFC", name.casefold()).split())

    available = {}
    for club in {club for _, _, home, away, _ in matches for club in (home, away)}:
        available.setdefault(key_for(club), []).append(club)
    teams = []
    seen = set()
    for item in items:
        if (not isinstance(item, str) or not 1 <= len(item) <= 80
                or item.strip() != item or any(unicodedata.category(ch)[0] == "C" for ch in item)):
            raise ValueError("Invalid favorite team.")
        key = key_for(item)
        candidates = available.get(key, [])
        if len(candidates) != 1 or key in seen:
            raise ValueError("Unknown, ambiguous or repeated favorite team.")
        seen.add(key)
        teams.append(candidates[0])
    return tuple(teams)


def _chat_favorites(command, event, cfg, now):
    from gitball_preferences import Actor, DM_EVENT, PreferenceConflict, PreferenceReplay

    actor, denied = _private_favorites_actor(event, cfg)
    if denied:
        return denied
    action = (command or "").casefold()
    mutation = action not in ("", "export")
    event_id, event_at = event.get("whatsapp_event_id"), event.get("whatsapp_event_at")
    if mutation and (not isinstance(event_id, str) or DM_EVENT.fullmatch(event_id) is None
                     or type(event_at) is not int or event_at < 0):
        return "Send a new /favorites command from your verified private chat."
    # Save only an exact, unambiguous club from the configured public
    # snapshot; unknown text (including pasted credentials) is not echoed
    # or stored. Control words are commands, not team names.
    team = None
    restored = None
    if action == "restore" or action.startswith("restore "):
        payload = command.partition(" ")[2].strip()
        try:
            with Path(cfg["data"]).open("rb") as stream:
                snapshot = bounded_json(stream, 10_000_000)
            restored = _read_favorite_restore(
                payload, load_matches(snapshot, ZoneInfo(cfg.get("source_zone", "Europe/London"))))
        except (OSError, KeyError, TypeError, ValueError, RecursionError):
            return ("No teams restored. Paste only a /favorites export containing "
                    "1–10 distinct teams from this instance’s configured football feed.")
    elif mutation and action not in ("clear", "delete"):
        if len(command) > 80 or any(unicodedata.category(ch)[0] == "C" for ch in command):
            return "Use /favorites followed by one team from this football feed."
        try:
            with Path(cfg["data"]).open("rb") as stream:
                snapshot = bounded_json(stream, 10_000_000)
            team = _team_name(command, load_matches(snapshot, ZoneInfo(cfg.get("source_zone", "Europe/London"))))
        except (OSError, KeyError, TypeError, ValueError):
            return "I couldn’t check the team against this football feed."
        if team is None:
            return "I couldn’t identify one team in this feed. Try its full club name."

    try:
        store = _favorites_store(cfg["favorites_config"])
        identity = Actor("whatsapp", actor)
        current = store.read(identity, "user")
        if action == "export":
            return json.dumps({"favorite_teams": current.favorite_teams}, ensure_ascii=False)
        if not action:
            if not current.favorite_teams:
                return "No favorite teams saved. Try /favorites Arsenal."
            return "Your favorite teams:\n" + "\n".join("• " + item for item in current.favorite_teams)
        mutation_fields = dict(expected_revision=current.revision, event_id=event_id,
                               occurred_at=event_at, received_at=int(now.timestamp()))
        if restored is not None:
            if current.favorite_teams:
                return "No teams restored. This command only works when your favorites are empty."
            store.update_whatsapp_favorites(identity, favorite_teams=restored, **mutation_fields)
            return f"Restored {len(restored)} private favorite team(s) on this GitBall instance."
        if action in ("clear", "delete"):
            store.update_whatsapp_favorites(identity, favorite_teams=(), delete_empty=True, **mutation_fields)
            return "Cleared your saved favorite teams on this GitBall instance."
        if any(name.casefold() == team.casefold() for name in current.favorite_teams):
            store.update_whatsapp_favorites(identity, favorite_teams=current.favorite_teams, **mutation_fields)
            return "That team is already in your favorites."
        if len(current.favorite_teams) >= 10:
            return "You can save up to 10 teams. Use /favorites clear to start over."
        store.update_whatsapp_favorites(identity, favorite_teams=(*current.favorite_teams, team), **mutation_fields)
        return "Saved " + team + " to your private favorites."
    except PreferenceReplay:
        return "No change. Please send a fresh /favorites command."
    except PreferenceConflict:
        return "Your favorites changed. Send /favorites to review them, then retry if needed."
    except (OSError, sqlite3.Error, TypeError, ValueError, RecursionError):
        return "Private favorites are unavailable right now. Ordinary sports queries still work."


def _league_identity(value):
    if not isinstance(value, str) or not value.strip():
        return None
    name = " ".join(unicodedata.normalize("NFKC", value).casefold().replace("–", "-").replace("·", " ").split())
    season = None
    if match := LEAGUE_SEASON.fullmatch(name):
        base, year, end = match.groups()
        if end is None:
            name, season = base, year
        elif int(end) == ((int(year) + 1) % 100 if len(end) == 2 else int(year) + 1):
            name, season = base, f"{year}/{int(year)+1}"
    if name in PREMIER_LEAGUE_NAMES:
        name = "english premier league"
    return name, season


def _listed_league(request, *metadata):
    wanted = _league_identity(request)
    given = {_league_identity(value) for value in metadata}
    given.discard(None)
    if wanted is None or not given:
        return False
    name, season = wanted
    declared_seasons = {year for _, year in given if year is not None}
    return (all(known == name for known, _ in given) and len(declared_seasons) <= 1
            and (season is None or season in declared_seasons))


def _chat_analytics(table_request, form_request, cfg, snapshot, matches, now, source_zone):
    source = cfg.get("source") or "local fixture file"
    competition = cfg.get("competition") or snapshot.get("name") or "Configured football snapshot"
    current_day = now.astimezone(source_zone).date()
    through = current_day
    if table_request and table_request["league"]:
        league = table_request["league"].strip()
        if league.casefold() != "league" and not _listed_league(league, cfg.get("competition"), snapshot.get("name")):
            return "I can’t verify that competition in this snapshot. Try /table for the configured competition."
    if table_request and table_request["day"]:
        try:
            through = date.fromisoformat(table_request["day"])
        except ValueError:
            return "Use a valid table cutoff date (YYYY-MM-DD)."
        if through > current_day:
            return "A snapshot table can’t include future dates."
    # No row before its known kickoff can count as a result, even if it
    # appears with a score in a downloaded snapshot for a replay.
    eligible = (row if row[1] is None or row[1] <= now else (*row[:4], None) for row in matches)
    metadata = {"competition": competition, "source": source}
    if table_request:
        report = season_table(eligible, through, **metadata)
        title = f"⚽ Table · {competition}"
        items = report["table"] if report["counted_results"] else []
        rows = [f'{row["snapshot_rank"]}. {row["team"]} · {row["points"]} pts · '
                f'GD {row["gd"]:+d} · P{row["played"]}' for row in items[:8]]
        omitted = len(items) - len(rows)
        if not rows:
            rows = ["No recorded results through that date."]
        context = "Computed from the snapshot. Not official or live."
    else:
        team = _team_name(form_request[1].rstrip("?!").strip(), (row for row in matches if row[0] <= through))
        if team is None:
            return "I can’t identify one club in this snapshot. Try /form with its full name."
        report = team_report(eligible, through, team=team, **metadata)
        title = f'⚽ {report["team"]} form · {competition}'
        rows = [f'{row["date"]} · {row["home"]} {row["score"][0]}–{row["score"][1]} {row["away"]}'
                for row in report["matches"]]
        sample = report["sample_totals"]
        omitted = 0
        context = (f'Last {sample["played"]} recorded · {sample["won"]}W {sample["drawn"]}D '
                   f'{sample["lost"]}L. Not live.')
        if not rows:
            rows = ["No recorded results for this club through that date."]
    details = [
        f'Excluded {report["unscored_fixtures_excluded"]} unscored, '
        f'{report["conflicting_fixtures_excluded"]} conflicting fixtures in scope.'
    ] if report["unscored_fixtures_excluded"] or report["conflicting_fixtures_excluded"] else []
    footer = [*details, f"Source: {source}"]
    header = [title, context, f"Source-date cutoff: {through.isoformat()} (not a refresh time)."]
    # Reserve capacity for a notice before choosing sections.
    reserved = len("\n".join(header + footer)) + 70
    chosen = []
    for row in rows:
        if reserved + len(row) + 1 <= ANALYTICS_RESPONSE_LIMIT:
            chosen.append(row)
            reserved += len(row) + 1
        else:
            omitted += 1
    if omitted:
        chosen.append(f"{omitted} more rows not shown.")
    return "\n".join(header + chosen + footer)


MATCH_FOLLOW = re.compile(
    r"(?:(?P<list>/follows|my followed matches)|"
    r"(?P<verb>/(?:subscribe|unsubscribe|follow|unfollow)|follow|unfollow) +(?P<target>[^?\n]{1,200}))[?]?",
    re.I | re.ASCII,
)
MATCH_CODE = re.compile(r"#?([1-9][0-9]{0,15})\Z", re.ASCII)


def _openligadb_follow_options(cfg, now):
    """The configured poller's recent snapshot is the sole writable match scope."""
    try:
        with Path(cfg["bundesliga_cache"]).open("rb") as source:
            snapshot = bounded_json(source, 256_000)
        if snapshot["provider"] != "openligadb" or snapshot["stale"] is not False:
            return None
        observed = datetime.fromisoformat(snapshot["observed_at"])
        checked = datetime.fromisoformat(snapshot["checked_at"])
        if not observed <= checked <= now or (now - checked).total_seconds() > 900:
            return None
        rows = snapshot["matches"]
        if not isinstance(rows, list) or len(rows) > 32:
            return None
        seen, candidates = set(), []
        for row in rows:
            # RoundPoll's cache serializes Match.match_id as a JSON integer.
            raw_id = row["match_id"]
            if type(raw_id) is not int or not 1 <= raw_id < 10**16:
                return None
            match_id = str(raw_id)
            if match_id in seen:
                return None
            seen.add(match_id)
            at = datetime.fromisoformat(row["kickoff"])
            if at.tzinfo is None:
                return None
            if row["status"] != "scheduled" or at <= now:
                continue
            teams = (row["home"], row["away"])
            if any(not isinstance(t, str) or not 0 < len(t) <= 100 or not t.isprintable() for t in teams):
                return None
            candidates.append((match_id, at, *teams))
        return sorted(candidates, key=lambda row: (row[1], row[0]))
    except (OSError, TypeError, KeyError, ValueError):
        return None


def _follow_restriction(event, cfg):
    """Return the existing scope gate without opening a cache or outbox."""
    unavailable = "The subscription pilot is not configured for this chat."
    if not cfg.get("alerts_db") or event.get("platform") != "whatsapp":
        return unavailable
    actor, chat = event.get("actor_id"), event.get("conversation_id")
    if not isinstance(actor, str) or not isinstance(chat, str) or not actor or not chat:
        return unavailable
    if event["scope"] == "group":
        if actor not in cfg.get("alert_admins", {}).get(chat, []):
            return "Only a configured group administrator can change subscriptions or view follows."
    elif actor != chat or (not cfg.get("synthetic_demo") and not WA_DM_ID.fullmatch(chat)):
        return unavailable
    return None


def _chat_help(event, cfg):
    lines = [
        "⚽ *GitBall* · Sports, for everyone.",
        "Try “Who dey play today?” or “Show results on 2025-08-16.”",
        "Try /table for a snapshot table or /form Arsenal for recent results.",
    ]
    if event["scope"] == "group":
        lines.append("Mention GitBall to ask, or reply to a recent GitBall message. "
                     "When quoting someone else’s dated score, mention GitBall and use /factcheck.")
    else:
        lines.append("Reply to a dated score with /factcheck to check it against the source.")
    if (cfg.get("ai_preferences_enabled") is True and cfg.get("favorites_config")
            and _verified_whatsapp_dm(event) is not None):
        lines.append("Use /aimode to check your private requested mode.")
    restriction = _follow_restriction(event, cfg)
    if restriction is None:
        if cfg.get("bundesliga_cache"):
            lines.append("To find a match, say “follow Bayern München”, then confirm its code. "
                         "New follows need a fresh configured snapshot.")
        lines.append("Use /follows to see saved matches and “unfollow #42” with a listed code to stop. "
                     "This does not enable WhatsApp alert delivery.")
    elif (event.get("platform") == "whatsapp" and event["scope"] == "group"
          and cfg.get("alerts_db")):
        lines.append("Only a configured group administrator can manage this group’s match follows.")
    lines.append("Coverage depends on the configured football feed.")
    return "\n".join(lines)


def _chat_follow(command, event, cfg, now):
    restriction = _follow_restriction(event, cfg)
    if restriction is not None:
        return restriction
    from alerts import Alerts, Destination
    group = event["scope"] == "group"
    chat = event["conversation_id"]
    destination = Destination("whatsapp", chat, group=group, admin=group)
    if command["list"]:
        match_ids = Alerts(cfg["alerts_db"]).followed_matches("openligadb", destination)
        if not match_ids:
            return "This chat has no followed matches in the local pilot."
        suffix = " (showing the first 10)" if len(match_ids) > 10 else ""
        ids = ", ".join("#" + code for code in match_ids[:10])
        return f"Followed matches in this chat{suffix}: {ids}.\nUse “unfollow #42” with a listed code."
    verb = command["verb"].lstrip("/").lower()
    target = command["target"].strip()
    code = MATCH_CODE.fullmatch(target)
    if verb in {"unfollow", "unsubscribe"}:
        # Prior versions accepted zero and leading zeroes. Remove the exact
        # stored legacy key without allowing it as a new subscription.
        code = re.fullmatch(r"#?([0-9]{1,16})", target, re.ASCII)
        if not code:
            return "Use /follows to find a code, then say “unfollow #42” with that code."
        changed = Alerts(cfg["alerts_db"]).set_subscription(
            "openligadb", code[1], destination, enabled=False)
        return "Subscription removed." if changed else "No subscription change."

    # Legacy numeric synthetic rehearsal does not need a monitored round.
    fixture_only = cfg.get("synthetic_demo") is True and not cfg.get("bundesliga_cache")
    options = _openligadb_follow_options(cfg, now) if not fixture_only else None
    if code and (fixture_only or any(row[0] == code[1] for row in options or ())):
        changed = Alerts(cfg["alerts_db"]).set_subscription("openligadb", code[1], destination)
        return ("Subscription saved for the local outbox pilot. WhatsApp alert delivery is not enabled."
                if changed else "No subscription change.")
    if options is None:
        return "I don’t have a fresh monitored fixture snapshot. No subscription changed."
    if code:
        return "That code is not an upcoming match in the configured feed. No subscription changed."
    names = re.split(r"\s+vs\.?\s+", target, maxsplit=1, flags=re.I)
    exact = [row for row in options if (
        (len(names) == 1 and names[0].casefold() in (row[2].casefold(), row[3].casefold()))
        or (len(names) == 2 and (names[0].casefold(), names[1].casefold())
            == (row[2].casefold(), row[3].casefold()))
    )]
    if not exact:
        return "No exact upcoming match found in the configured feed. Ask for Bundesliga fixtures to see codes."
    zone = ZoneInfo(cfg.get("timezone", "Africa/Lagos"))
    lines = ["Choose a match code. No subscription changed:"]
    for match_id, at, home, away in exact[:6]:
        lines.append(f"#{match_id} · {home} vs {away} · {at.astimezone(zone):%d %b %H:%M %Z}")
    lines.append("Then say “follow #42” with the correct code. WhatsApp delivery is not enabled.")
    lines.append("Source snapshot: https://www.openligadb.de/ · ODbL 1.0")
    return "\n".join(lines)


def response(event, cfg, now=None):
    now = now or datetime.now(timezone.utc)
    if not isinstance(event, dict):
        return ""
    raw = event.get("text")
    scope = event.get("scope")
    if scope not in ("direct", "group") or not isinstance(raw, str) or not 0 < len(raw) <= 1000:
        return ""
    if scope == "group" and event.get("addressed") is not True:
        return ""
    raw = raw.strip()
    if not raw:
        return ""
    # Real operators set a local secret; the demo key is only allowed when explicitly selected.
    secret = os.environ.get("GITBALL_QUOTA_KEY", "").encode()
    if len(secret) < 32:
        if not cfg.get("synthetic_demo"):
            raise ValueError("A local quota secret is required.")
        secret = b"synthetic-demo-do-not-use-for-real-chats"
    conversation = safe_key(event.get("conversation_id"), secret)
    actor = safe_key(event.get("actor_id"), secret)
    limits = cfg.get("limits", {})
    quota = [("global", int(limits.get("global", 180))), ("actor:" + actor, int(limits.get("user", 12))),
             ("chat:" + conversation, int(limits.get("chat", 36)))]
    if not allow(cfg["quota_db"], quota, now.timestamp()):
        return ""  # No spam amplification under quota exhaustion.
    if personalized := MYFIXTURES_REQUEST.fullmatch(raw):
        return _chat_myfixtures(personalized[1], event, cfg, now)
    if favorites := FAVORITES_REQUEST.fullmatch(raw):
        return _chat_favorites(favorites[1], event, cfg, now)
    if ai_mode := AI_MODE_REQUEST.fullmatch(raw):
        return _chat_ai_mode(ai_mode[1], event, cfg, now)
    if re.fullmatch(r"/?(?:support|github|star)", raw, re.I):
        return "💜 *Support GitBall*\nIf GitBall helps, a GitHub star is appreciated:\n" + cfg["repo_url"]
    if re.fullmatch(r"/?(?:help|start|hi|hello|hey|how far|wetin you fit do)[?!]?", raw, re.I):
        return _chat_help(event, cfg)
    if re.fullmatch(r"/?bundesliga(?: fixtures| scores)?", raw, re.I):
        return bundesliga(cfg, now)
    if subscription := MATCH_FOLLOW.fullmatch(raw):
        return _chat_follow(subscription, event, cfg, now)
    if watching := re.fullmatch(r"/?watch ([A-Za-z0-9_-]{1,80})(?: ([A-Z]{2}))?", raw, re.I):
        from gitball_presentation import ViewingRegistry
        if cfg.get("viewing_registry"):
            listed = ViewingRegistry.load(cfg["viewing_registry"]).lookup(
                watching[1], (watching[2] or cfg.get("country", "NG")).upper(), now=now)
            if listed:
                return "📺 *Watch here*\n" + "\n".join(
                    f"{r.service}: {r.watch_url}\nSource: {r.source_url}" for r in listed[:3])
        return "No verified viewing link for that match in your region."
    with Path(cfg["data"]).open("rb") as src:
        payload = bounded_json(src, 10_000_000)
    source_zone = ZoneInfo(cfg.get("source_zone", "Europe/London"))
    matches = tuple(load_matches(payload, source_zone))
    table_request = TABLE_REQUEST.fullmatch(raw)
    form_request = FORM_REQUEST.fullmatch(raw)
    if table_request or form_request:
        return _chat_analytics(table_request, form_request, cfg, payload, matches, now, source_zone)
    if re.fullmatch(r"/?fact[ -]?check", raw, re.I):
        quoted = event.get("quoted")
        claim = (re.fullmatch(r"([0-9]{4}-[0-9]{2}-[0-9]{2}) +(.+)", quoted.strip())
                 if isinstance(quoted, str) and len(quoted) <= 500 and quoted.strip().isprintable() else None)
        instruction = "Quote a claim like: 2025-08-15 Liverpool FC 4–2 AFC Bournemouth. Only dated full-time scores are supported."
        if not claim:
            return instruction
        day, body = claim.groups()
        # Require one stand-alone score token. Digits elsewhere belong to club names.
        # Do not guess where a claim with multiple score tokens should split.
        scores = list(re.finditer(r"(?<= )([0-9]{1,2})[-–]([0-9]{1,2})(?= )", body))
        if len(scores) != 1:
            return instruction
        token = scores[0]
        home, away = body[:token.start()].strip(), body[token.end():].strip()
        if not (1 <= len(home) <= 120 and 1 <= len(away) <= 120):
            return instruction
        a, b = token.groups()
        source = cfg.get("source", "local snapshot")
        caveat = f"Source: {source} (configured snapshot, not live)."
        try:
            claimed_day = date.fromisoformat(day)
        except ValueError:
            return "That date is invalid. Use YYYY-MM-DD."
        home_key, away_key = home.strip().casefold(), away.strip().casefold()
        evidence = None
        if claimed_day > now.astimezone(source_zone).date():
            return f"I couldn’t verify a full-time result for that future date.\n{caveat}"
        for match_day, kickoff, team1, team2, score in matches:
            if (match_day != claimed_day or score is None or (kickoff is not None and kickoff > now) or
                    (team1.casefold(), team2.casefold()) != (home_key, away_key)):
                continue
            if evidence is None:
                evidence = (team1, team2, score)
            elif score != evidence[2]:
                return f"I can’t verify that claim: the snapshot gives conflicting full-time scores.\n{caveat}"
        if evidence is None:
            return f"I couldn’t verify that exact fixture in the configured snapshot.\n{caveat}"
        team1, team2, score = evidence
        conclusion = "✅ Matches the source." if score == [int(a), int(b)] else "❌ The source gives a different score."
        return f"{conclusion}\n{team1} {score[0]}–{score[1]} {team2} (FT)\n{caveat}"
    line = reply(raw, matches, now, ZoneInfo(cfg.get("timezone", "Africa/Lagos")),
                 cfg.get("source", "local snapshot"), source_zone=source_zone)
    if "\nSource:" in line:
        home = cfg.get("home_url", cfg["repo_url"])
        line += "\n\n_Powered by GitBall_"
        if home != cfg["repo_url"]:
            line += " · " + home
    return line


def main():
    os.umask(0o077)
    parser = argparse.ArgumentParser()
    parser.add_argument("--config", required=True, type=Path)
    args = parser.parse_args()
    try:
        with args.config.open("rb") as source:
            cfg = bounded_json(source, 20_000)
        event = bounded_json(sys.stdin.buffer, 8_000)
        result = response(event, cfg)
        if result:
            print(result)
    except (KeyError, OSError, TypeError, ValueError, sqlite3.Error):
        print("GitBall could not process this request.", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
