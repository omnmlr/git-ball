"""Bounded local entry point for messaging adapters; response text on stdout."""
import argparse
import json
import os
import hashlib
import hmac
import re
import sqlite3
import sys
import time
from datetime import datetime, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

from gitball import load_matches, reply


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
    if re.fullmatch(r"/?(?:support|github|star)", raw, re.I):
        return "💜 *Support GitBall*\nIf GitBall helps, a GitHub star is appreciated:\n" + cfg["repo_url"]
    if re.fullmatch(r"/?(?:help|start|hi|hello|hey|how far|wetin you fit do)[?!]?", raw, re.I):
        return ("⚽ *GitBall* · Sports, for everyone.\n"
                "Try “Who dey play today?” or “Show results on 2025-08-16.”\n"
                "Reply to a dated score with /factcheck to check it against the source.\n"
                "Coverage depends on the configured football feed.")
    if re.fullmatch(r"/?bundesliga(?: fixtures| scores)?", raw, re.I):
        return bundesliga(cfg, now)
    if subscription := re.fullmatch(r"/(subscribe|unsubscribe) ([0-9]{1,16})", raw, re.I):
        from alerts import Alerts, Destination
        if not cfg.get("alerts_db") or event.get("platform") != "whatsapp":
            return "The subscription pilot is not configured for this chat."
        group = scope == "group"
        # Operator-configured group delegation is not inferred from message text.
        if group and event.get("actor_id") not in cfg.get("alert_admins", {}).get(event.get("conversation_id"), []):
            return "Only a configured group administrator can change subscriptions."
        changed = Alerts(cfg["alerts_db"]).set_subscription(
            "openligadb", subscription[2], Destination("whatsapp", event["conversation_id"],
            group=group, admin=group), enabled=subscription[1].lower() == "subscribe")
        if changed and subscription[1].lower() == "subscribe":
            return "Subscription saved for the local outbox pilot. WhatsApp alert delivery is not enabled."
        return "Subscription removed." if changed else "No subscription change."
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
    matches = tuple(load_matches(payload, ZoneInfo(cfg.get("source_zone", "Europe/London"))))
    if re.fullmatch(r"/?fact[ -]?check", raw, re.I):
        quoted = event.get("quoted")
        claim = re.fullmatch(r"(\d{4}-\d{2}-\d{2}) +([^\d\n]{1,120}) +(\d{1,2})[-–](\d{1,2}) +([^\d\n]{1,120})",
                             quoted.strip()) if isinstance(quoted, str) and len(quoted) <= 500 else None
        if not claim:
            return "Quote a claim like: 2025-08-15 Liverpool FC 4–2 AFC Bournemouth. Only dated full-time scores are supported."
        day, home, a, b, away = claim.groups()
        for date, _, team1, team2, score in matches:
            if date.isoformat() == day and score and team1.casefold() == home.strip().casefold() and team2.casefold() == away.strip().casefold():
                conclusion = "✅ Matches the source." if tuple(score) == (int(a), int(b)) else "❌ The source gives a different score."
                return f'{conclusion}\n{team1} {score[0]}–{score[1]} {team2} (FT)\nSource: {cfg.get("source", "local snapshot")}'
        return "I couldn’t verify that exact fixture in the configured snapshot."
    line = reply(raw, matches, now, ZoneInfo(cfg.get("timezone", "Africa/Lagos")), cfg.get("source", "local snapshot"))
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
