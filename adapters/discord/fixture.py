"""Offline Discord application-command fixtures for the shared GitBall gateway.

This module is not an HTTP handler, Discord client, or authentication boundary.
"""
import argparse
import json
import os
import re
import sys
from datetime import datetime
from pathlib import Path
from tempfile import TemporaryDirectory

from gitball_gateway import bounded_json, response

BODY_LIMIT = 16_384
INPUT_LIMIT = 1_000
OUTPUT_LIMIT_UTF16 = 1_900
SCOPE_ID = re.compile(r"[1-9][0-9]{0,19}", re.ASCII)


def snowflake(value):
    return (
        isinstance(value, str)
        and SCOPE_ID.fullmatch(value) is not None
        and int(value) < 2**64
    )


def event_from_interaction(payload, *, channels=(), direct=False):
    """Map one explicit slash command to a quota-bearing gateway event."""
    if not isinstance(payload, dict) or type(payload.get("type")) is not int or payload["type"] != 2:
        return None
    data = payload.get("data")
    if not isinstance(data, dict) or data.get("name") != "gitball" or type(data.get("type")) is not int or data["type"] != 1:
        return None
    options = data.get("options")
    if not isinstance(options, list) or len(options) != 1 or not isinstance(options[0], dict):
        return None
    option = options[0]
    text = option.get("value")
    if (option.get("name") != "ask" or type(option.get("type")) is not int or option["type"] != 3
            or not isinstance(text, str) or not 0 < len(text) <= INPUT_LIMIT or not text.strip()
            or any(0xD800 <= ord(char) <= 0xDFFF for char in text)):
        return None
    channel_id = payload.get("channel_id")
    if not snowflake(channel_id):
        return None
    if "guild_id" in payload:
        if not snowflake(payload["guild_id"]) or channel_id not in channels:
            return None
        scope = "group"
        member = payload.get("member")
        user = member.get("user") if isinstance(member, dict) else None
    else:
        if not direct:
            return None
        scope = "direct"
        user = payload.get("user")
    if not isinstance(user, dict) or not snowflake(user.get("id")) or user.get("bot", False) is not False:
        return None

    return {
        "platform": "discord",
        "scope": scope,
        "addressed": True,
        "conversation_id": "discord:channel:" + channel_id,
        "actor_id": "discord:user:" + user["id"],
        "text": text.strip(),
    }


def bounded_content(text):
    size = 0
    for index, char in enumerate(text):
        size += 2 if ord(char) > 0xFFFF else 1
        if size > OUTPUT_LIMIT_UTF16 - 1:
            return text[:index].rstrip() + "…"
    return text


def fixture_callback(payload, config, *, now, channels=(), direct=False):
    """Produce a Discord-shaped ephemeral reply, or None if ignored/exhausted."""
    if config.get("synthetic_demo") is not True:
        raise ValueError("Only local fixture configurations are supported.")
    event = event_from_interaction(payload, channels=channels, direct=direct)
    if event is None:
        return None
    text = response(event, config, now)
    if not text:
        return None
    return {
        "type": 4,
        "data": {
            "content": bounded_content(text),
            "flags": 64,
            "allowed_mentions": {"parse": [], "replied_user": False},
        },
    }


def main():
    os.umask(0o077)
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--config", required=True, type=Path)
    parser.add_argument("--now", required=True, help="Fixed timezone-aware timestamp for repeatable replay")
    parser.add_argument("--allow-channel", action="append", default=[])
    parser.add_argument("--allow-direct", action="store_true")
    args = parser.parse_args()
    try:
        now = datetime.fromisoformat(args.now)
        if now.utcoffset() is None:
            raise ValueError("An explicit time-zone offset is required.")
        if len(args.allow_channel) > 32 or not all(map(snowflake, args.allow_channel)):
            raise ValueError("Invalid test allowlist.")
        with args.config.open("rb") as stream:
            cfg = bounded_json(stream, BODY_LIMIT)
        if not isinstance(cfg, dict):
            raise ValueError("Expected a fixture configuration.")
        payload = bounded_json(sys.stdin.buffer, BODY_LIMIT)
        with TemporaryDirectory(prefix="gitball-discord-fixture-") as temp:
            cfg["quota_db"] = str(Path(temp) / "quota.sqlite3")
            result = fixture_callback(payload, cfg, now=now, channels=args.allow_channel, direct=args.allow_direct)
    except (KeyError, OSError, TypeError, ValueError):
        parser.exit(2, "GitBall Discord fixture: invalid fixture, config, or time.\n")
    print(json.dumps(result))


if __name__ == "__main__":
    main()
