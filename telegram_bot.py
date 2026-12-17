"""Explicit opt-in private Telegram pilot; no webhook or saved messages."""
import argparse
import json
import os
import re
import time
from datetime import datetime, timezone
from pathlib import Path
from urllib.request import HTTPRedirectHandler, Request, build_opener
from zoneinfo import ZoneInfo

from gitball import load_matches, reply


class APIError(Exception):
    pass


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def make_api(token):
    opener = build_opener(NoRedirect())

    def call(method, params):
        try:
            request = Request(
                'https://api.telegram.org/bot' + token + '/' + method,
                json.dumps(params).encode(), {'Content-Type': 'application/json'})
            with opener.open(request, timeout=35) as result:
                payload = json.loads(result.read(2_000_000))
            if payload.get('ok') is True:
                return payload['result']
        except (OSError, ValueError, KeyError, AttributeError):
            pass
        raise APIError('Telegram request failed; inspect bot settings and connectivity.')
    return call


def route(update, bot, allowed, now_epoch):
    msg = update.get('message', {})
    sender = msg.get('from', {})
    chat = msg.get('chat', {})
    text = msg.get('text')
    stamp = msg.get('date')
    chat_id = chat.get('id')
    if (sender.get('is_bot') is not False or msg.get('sender_chat') or
            type(stamp) is not int or not 0 <= now_epoch - stamp <= 120 or
            chat_id not in allowed or not isinstance(text, str) or not 0 < len(text) <= 1000):
        return None
    command = re.fullmatch(r'/gitball(?:@([a-zA-Z0-9_]+))?(?:\s+(.+))?', text, re.S | re.I)
    identifies_bot = command and command[1] and command[1].casefold() == bot['username'].casefold()
    replied_to_bot = msg.get('reply_to_message', {}).get('from', {}).get('id') == bot['id']
    if (chat.get('type') not in ('private', 'group', 'supergroup') or
            (chat['type'] != 'private' and not (identifies_bot or replied_to_bot)) or
            (command and command[1] and not identifies_bot)):
        return None
    thread = msg.get('message_thread_id') if msg.get('is_topic_message') else None
    prompt = (command[2] or 'Who dey play today?') if command else text
    return chat_id, thread, prompt


def poll_once(api, offset, bot, allowed, answer, epoch=time.time):
    updates = api('getUpdates', {'offset': offset, 'timeout': 20, 'allowed_updates': ['message']})
    send_failures = 0
    for update in sorted(updates, key=lambda x: x['update_id']):
        if update['update_id'] < offset:
            continue
        offset = update['update_id'] + 1
        target = route(update, bot, allowed, int(epoch()))
        if target is None:
            continue
        chat_id, thread, prompt = target
        message = {'chat_id': chat_id, 'text': answer(prompt)[:4000]}
        if thread is not None:
            message['message_thread_id'] = thread
        try:
            api('sendMessage', message)
        except APIError:
            # Sending may have succeeded server-side; avoid ambiguous retries.
            send_failures += 1
    return offset, send_failures


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--data', type=Path, required=True)
    parser.add_argument('--allow-chat', type=int, action='append', required=True)
    parser.add_argument('--source', default='local fixture file')
    parser.add_argument('--source-zone', default='Europe/London')
    parser.add_argument('--timezone', default='Africa/Lagos')
    args = parser.parse_args()
    token = os.environ.get('GITBALL_TELEGRAM_TOKEN', '')
    if not re.fullmatch(r'\d+:[a-zA-Z0-9_-]+', token):
        parser.error('Set GITBALL_TELEGRAM_TOKEN to a valid bot token.')
    data = tuple(load_matches(json.loads(args.data.read_text(encoding='utf-8')), ZoneInfo(args.source_zone)))
    zone = ZoneInfo(args.timezone)
    api = make_api(token)
    def answer(prompt):
        return reply(prompt, data, datetime.now(timezone.utc), zone, args.source)
    try:
        bot = api('getMe', {})
        if not bot.get('id') or not bot.get('username'):
            raise APIError('Telegram did not return a bot identity.')
        offset = 0
        while True:
            try:
                offset, failures = poll_once(api, offset, bot, set(args.allow_chat), answer)
                if failures:
                    print('A response could not be confirmed.', flush=True)
            except APIError:
                print('Telegram polling failed; waiting before retry.', flush=True)
                time.sleep(10)
    except APIError as exc:
        parser.exit(1, str(exc) + '\n')
    except KeyboardInterrupt:
        return


if __name__ == '__main__':
    main()
