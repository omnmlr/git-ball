"""Explicit opt-in private Telegram pilot; no webhook or saved messages."""
import argparse
from contextlib import closing
import hashlib
import json
import os
import re
import sqlite3
import stat
import time
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from urllib.request import HTTPRedirectHandler, Request, build_opener
from zoneinfo import ZoneInfo

from gitball import load_matches, reply


class APIError(Exception):
    pass


MESSAGE_MAX_AGE = 120


class ReplyJournal:
    """Local at-most-once *attempts* for fresh updates, not a delivery receipt."""

    def __init__(self, path, bot_id):
        folder = path.parent.lstat()
        if (not path.is_absolute() or not stat.S_ISDIR(folder.st_mode)
                or folder.st_uid != os.geteuid() or stat.S_IMODE(folder.st_mode) != 0o700
                or type(bot_id) is not int or bot_id <= 0):
            raise ValueError('Use an owned private reply-journal directory.')
        self.path = path
        self.scope = self.digest(f'gitball-telegram-reply-v1:{bot_id}')
        try:
            fd = os.open(path, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
        except FileExistsError:
            fd = None
        if fd is not None:
            os.close(fd)
            with closing(self.connect()) as db, db:
                db.execute('BEGIN IMMEDIATE')
                db.execute('CREATE TABLE scope (digest TEXT NOT NULL, latest INTEGER NOT NULL)')
                db.execute('INSERT INTO scope VALUES (?, 0)', (self.scope,))
                db.execute('CREATE TABLE claims (digest TEXT PRIMARY KEY, expiry INTEGER NOT NULL)')
        with closing(self.connect()) as db:
            self.latest(db)
            if db.execute('PRAGMA quick_check').fetchall() != [('ok',)]:
                raise ValueError('Invalid reply journal.')
            if db.execute('SELECT COUNT(*) FROM claims').fetchone()[0] > 4096:
                raise ValueError('Reply journal capacity exceeded.')

    @staticmethod
    def digest(value):
        return hashlib.sha256(value.encode('ascii')).hexdigest()

    def connect(self):
        info = self.path.lstat()
        if (not stat.S_ISREG(info.st_mode) or info.st_uid != os.geteuid()
                or stat.S_IMODE(info.st_mode) != 0o600 or info.st_nlink != 1):
            raise ValueError('Use an owned private reply journal.')
        db = sqlite3.connect(self.path.as_uri() + '?mode=rw', uri=True, timeout=1)
        try:
            db.execute('PRAGMA synchronous=FULL')
        except sqlite3.Error:
            db.close()
            raise
        return db

    def latest(self, db):
        records = db.execute('SELECT digest, latest FROM scope LIMIT 2').fetchall()
        if (len(records) != 1 or records[0][0] != self.scope
                or type(records[0][1]) is not int or records[0][1] < 0):
            raise ValueError('Reply journal does not match this bot.')
        return records[0][1]

    def claim(self, update_id, now):
        fingerprint = self.digest(f'{self.scope}:{update_id}')
        with closing(self.connect()) as db, db:
            db.execute('BEGIN IMMEDIATE')
            if now < self.latest(db):
                raise ValueError('Reply journal clock moved backwards.')
            db.execute('UPDATE scope SET latest = ?', (now,))
            db.execute('DELETE FROM claims WHERE expiry < ?', (now,))
            if db.execute('SELECT 1 FROM claims WHERE digest = ?', (fingerprint,)).fetchone():
                return False
            if db.execute('SELECT COUNT(*) FROM claims').fetchone()[0] >= 4096:
                raise ValueError('Reply journal capacity exceeded.')
            db.execute('INSERT INTO claims VALUES (?, ?)', (fingerprint, now + MESSAGE_MAX_AGE))
            return True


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


@dataclass(frozen=True)
class RoutedMessage:
    chat_id: int
    thread: int | None
    actor_id: int
    scope: str
    prompt: str

    def gateway_event(self):
        return {
            'platform': 'telegram', 'scope': self.scope, 'addressed': True,
            'conversation_id': f'telegram:chat:{self.chat_id}',
            'actor_id': f'telegram:user:{self.actor_id}',
            'text': self.prompt,
        }


def fields(value):
    return value if isinstance(value, dict) else {}


def read_route(update, bot, allowed, now_epoch):
    msg = fields(fields(update).get('message'))
    sender = fields(msg.get('from'))
    chat = fields(msg.get('chat'))
    text, stamp = msg.get('text'), msg.get('date')
    chat_id, actor_id = chat.get('id'), sender.get('id')
    kind = chat.get('type')
    if (sender.get('is_bot') is not False or 'sender_chat' in msg or
            kind not in ('private', 'group', 'supergroup') or
            type(actor_id) is not int or not 0 < actor_id < 2**52 or
            type(chat_id) is not int or chat_id not in allowed or
            type(stamp) is not int or not 0 <= now_epoch - stamp <= MESSAGE_MAX_AGE or
            not isinstance(text, str) or not 0 < len(text) <= 1000 or not text.strip() or
            any(0xD800 <= ord(ch) <= 0xDFFF for ch in text)):
        return None
    # Do not fall through to a chat-wide reply for unsupported topic formats.
    thread = msg.get('message_thread_id')
    if 'direct_messages_topic' in msg:
        return None
    if 'message_thread_id' in msg or msg.get('is_topic_message') is True:
        if kind not in ('private', 'supergroup') or type(thread) is not int or thread <= 0:
            return None
        if msg.get('is_topic_message') is False:
            return None
    command = re.fullmatch(r'/gitball(?:@([a-zA-Z0-9_]+))?(?:\s+(.+))?', text, re.S | re.I)
    identifies_bot = command and command[1] and command[1].casefold() == bot['username'].casefold()
    replied_to_bot = fields(fields(msg.get('reply_to_message')).get('from')).get('id') == bot['id']
    if ((kind != 'private' and not (identifies_bot or replied_to_bot)) or
            (command and command[1] and not identifies_bot)):
        return None
    prompt = (command[2] or 'Who dey play today?') if command else text
    return RoutedMessage(chat_id, thread, actor_id, 'direct' if kind == 'private' else 'group', prompt)


def route(update, bot, allowed, now_epoch):
    target = read_route(update, bot, allowed, now_epoch)
    return (target.chat_id, target.thread, target.prompt) if target else None


def poll_once(api, offset, bot, allowed, answer, epoch=time.time, *, gateway_answer=None, reply_journal=None):
    updates = api('getUpdates', {'offset': offset, 'timeout': 20, 'allowed_updates': ['message']})
    send_failures = 0
    if not isinstance(updates, list):
        raise APIError('Telegram response was not an updates list.')
    updates = [u for u in updates if isinstance(u, dict)
               and type(u.get('update_id')) is int and u['update_id'] >= 0]
    for update in sorted(updates, key=lambda x: x['update_id']):
        if update['update_id'] < offset:
            continue
        offset = update['update_id'] + 1
        now = epoch()
        target = read_route(update, bot, allowed, int(now))
        if target is None:
            continue
        if reply_journal is not None and not reply_journal.claim(update['update_id'], int(now)):
            continue
        if gateway_answer is None:
            text = answer(target.prompt)
        else:
            text = gateway_answer(target.gateway_event(), datetime.fromtimestamp(now, timezone.utc))
        if not isinstance(text, str) or not text.strip():
            continue  # Quota exhaustion and gateway failure must not send empty replies.
        message = {'chat_id': target.chat_id, 'text': text[:4000]}
        if target.thread is not None:
            message['message_thread_id'] = target.thread
        try:
            api('sendMessage', message)
        except APIError:
            # Sending may have succeeded server-side; avoid ambiguous retries.
            send_failures += 1
    return offset, send_failures


def gateway_from_config(path):
    """Load operator config and verify its core snapshot before connecting."""
    from gitball_gateway import bounded_json, response
    with path.open('rb') as source:
        cfg = bounded_json(source, 32_768)
    if (not isinstance(cfg, dict) or cfg.get('synthetic_demo', False) is not False
            or len(os.environ.get('GITBALL_QUOTA_KEY', '').encode()) < 32):
        raise ValueError('Use a non-demo config and a local quota secret.')
    if any(not isinstance(cfg.get(key), str) or not Path(cfg[key]).is_absolute()
           for key in ('data', 'quota_db')):
        raise ValueError('Use absolute data and quota database paths.')
    source_zone = ZoneInfo(cfg.get('source_zone', 'Europe/London'))
    ZoneInfo(cfg.get('timezone', 'Africa/Lagos'))
    with Path(cfg['data']).open('rb') as source:
        tuple(load_matches(bounded_json(source, 10_000_000), source_zone))
    if not isinstance(cfg.get('repo_url'), str) or not cfg['repo_url'].startswith('https://'):
        raise ValueError('Set the HTTPS GitBall repository URL.')

    def answer(event, now):
        try:
            return response(event, cfg, now)
        except (OSError, ValueError, KeyError, TypeError, sqlite3.Error):
            # Never print input, credentials or provider/gateway exception payloads.
            print('GitBall gateway could not answer a Telegram request.', flush=True)
            return ''
    return answer


def snapshot_from_path(path, source_zone, viewer_zone, source_label):
    """Create the same timestamped route callback for legacy snapshot-only mode."""
    source = ZoneInfo(source_zone)
    viewer = ZoneInfo(viewer_zone)
    matches = tuple(load_matches(json.loads(path.read_text(encoding='utf-8')), source))

    def answer(event, received_at):
        return reply(event['text'], matches, received_at, viewer, source_label, source_zone=source)

    return answer


def main():
    parser = argparse.ArgumentParser()
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument('--data', type=Path)
    mode.add_argument('--gateway-config', type=Path)
    parser.add_argument('--allow-chat', type=int, action='append', required=True)
    parser.add_argument('--source', default='local fixture file')
    parser.add_argument('--source-zone', default='Europe/London')
    parser.add_argument('--timezone', default='Africa/Lagos')
    parser.add_argument('--preflight', action='store_true',
                        help='Check core local inputs and exit before bot authentication or state writes.')
    parser.add_argument('--reply-journal', type=Path,
                        help='Opt in to a private absolute SQLite path for restart duplicate suppression. '
                             'A crash before send can miss a reply; no ambiguous sends are retried.')
    args = parser.parse_args()
    os.umask(0o077)
    gateway_answer = None
    if args.gateway_config is not None:
        try:
            gateway_answer = gateway_from_config(args.gateway_config)
        except (OSError, ValueError, TypeError, KeyError, AttributeError, RecursionError):
            parser.error('Invalid local gateway config or snapshot. Check non-demo settings, local data and quota secret.')
    if gateway_answer is None:
        try:
            gateway_answer = snapshot_from_path(args.data, args.source_zone, args.timezone, args.source)
        except (OSError, ValueError, TypeError, KeyError, AttributeError, RecursionError):
            parser.error('Invalid local fixture snapshot or time zone.')
    if args.preflight:
        print('Local Telegram inputs passed. No bot connection or state writes; chat access is not verified.')
        return
    token = os.environ.get('GITBALL_TELEGRAM_TOKEN', '')
    if not re.fullmatch(r'\d+:[a-zA-Z0-9_-]+', token):
        parser.error('Set GITBALL_TELEGRAM_TOKEN to a valid bot token.')
    api = make_api(token)
    try:
        bot = api('getMe', {})
        if not bot.get('id') or not bot.get('username'):
            raise APIError('Telegram did not return a bot identity.')
        journal = ReplyJournal(args.reply_journal, bot['id']) if args.reply_journal is not None else None
        # Never seed Telegram's server-side acknowledgement from an old local ID.
        offset = 0
        while True:
            try:
                offset, failures = poll_once(api, offset, bot, set(args.allow_chat), None,
                                             gateway_answer=gateway_answer, reply_journal=journal)
                if failures:
                    print('A response could not be confirmed.', flush=True)
            except APIError:
                print('Telegram polling failed; waiting before retry.', flush=True)
                time.sleep(10)
    except APIError as exc:
        parser.exit(1, str(exc) + '\n')
    except (OSError, ValueError, sqlite3.Error):
        parser.exit(1, 'Local Telegram state unavailable; no further messages will be sent.\\n')
    except KeyboardInterrupt:
        return


if __name__ == '__main__':
    main()
