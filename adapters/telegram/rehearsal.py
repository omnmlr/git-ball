"""Credential-free Telegram rehearsal, using only fabricated Bot API updates."""
import json
from datetime import datetime, timezone
from pathlib import Path
from tempfile import TemporaryDirectory

from gitball_gateway import response
from telegram_bot import APIError, poll_once


ROOT = Path(__file__).resolve().parents[2]
BOT = {"id": 7, "username": "GitBallDemoBot"}
STAMP = int(datetime(2025, 8, 18, tzinfo=timezone.utc).timestamp())
CHAT = -42
TOPIC = 19
PROMPT = "/gitball@GitBallDemoBot Show results on 2025-08-16"


def fixture_update(update_id, text, *, chat=CHAT, stamp=STAMP):
    return {"update_id": update_id, "message": {
        "text": text, "date": stamp, "chat": {"id": chat, "type": "supergroup"},
        "from": {"id": 43, "is_bot": False},
        "message_thread_id": TOPIC, "is_topic_message": True,
    }}


def rehearse(config):
    sends = []

    def fake_api(method, params):
        if method == "getUpdates":
            if params["offset"] == 0:
                return [
                    fixture_update(4, PROMPT), fixture_update(1, "ambient chatter"),
                    fixture_update(2, PROMPT, chat=-99), fixture_update(3, PROMPT, stamp=STAMP - 121),
                ]
            # A repeat observation below offset must not cause another send.
            return [fixture_update(4, PROMPT)]
        if method == "sendMessage":
            sends.append(params)
            if len(sends) == 1:
                # An ambiguous upstream outcome must not be automatically resent.
                raise APIError("synthetic send acknowledgment failure")
            return {}
        raise ValueError("Unexpected operation in the fake Telegram API.")

    def answer(event, now):
        return response(event, config, now)

    initial = poll_once(fake_api, 0, BOT, {CHAT}, None, lambda: STAMP, gateway_answer=answer)
    resumed = poll_once(fake_api, initial[0], BOT, {CHAT}, None, lambda: STAMP, gateway_answer=answer)
    if (initial != (5, 1) or resumed != (5, 0) or len(sends) != 1
            or sends[0]["chat_id"] != CHAT or sends[0].get("message_thread_id") != TOPIC
            or "Aston Villa 0–0 Newcastle United" not in sends[0]["text"]
            or "Source: synthetic example (snapshot, not live)" not in sends[0]["text"]):
        raise ValueError("Telegram offline route, football reply, or send handling failed.")
    return {"mode": "offline synthetic Telegram", "send_attempts": 1,
            "ambiguous_send_retries": 0, "topic_preserved": True,
            "live_delivery_verified": False}


def main():
    from os import environ
    import sys

    if len(sys.argv) != 1:
        raise SystemExit("This offline rehearsal takes no credentials, chat IDs, or other arguments.")
    # This isolated process must not use operator credentials, even if inherited.
    environ.pop("GITBALL_QUOTA_KEY", None)
    with TemporaryDirectory(prefix="gitball-telegram-rehearsal-") as directory:
        config = {
            "synthetic_demo": True, "source": "synthetic example",
            "data": str(ROOT / "examples" / "synthetic.json"),
            "quota_db": str(Path(directory) / "quota.sqlite3"),
            "repo_url": "https://github.com/omnmlr/git-ball",
        }
        print(json.dumps(rehearse(config)))


if __name__ == "__main__":
    main()
