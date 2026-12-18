import json
import os
import sqlite3
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from datetime import datetime, timezone
from unittest.mock import patch

from telegram_bot import APIError, ReplyJournal, gateway_from_config, poll_once, route, snapshot_from_path


BOT = {'id': 7, 'username': 'GitBallDemoBot'}


def update(i, text, chat=-42, kind='group', stamp=990, **kw):
    return {'update_id': i, 'message': {'text': text, 'date': stamp,
        'chat': {'id': chat, 'type': kind}, 'from': {'id': 4, 'is_bot': False}, **kw}}


class TelegramTests(unittest.TestCase):
    def test_routing(self):
        self.assertEqual(route(update(1, 'Who dey play?', 42, 'private'), BOT, {42}, 1000),
                         (42, None, 'Who dey play?'))
        self.assertIsNone(route(update(1, 'fixtures'), BOT, {-42}, 1000))
        self.assertIsNone(route(update(1, '/gitball'), BOT, {-42}, 1000))
        self.assertIsNone(route(update(1, '/gitball@OtherBot'), BOT, {-42}, 1000))
        self.assertIsNone(route(update(1, '/gitball@GitBallDemoBot'), BOT, {42}, 1000))
        self.assertIsNone(route(update(1, '/gitball@GitBallDemoBot', stamp=800), BOT, {-42}, 1000))
        self.assertEqual(route(update(1, 'fixtures', reply_to_message={'from': {'id': 7}}),
                               BOT, {-42}, 1000), (-42, None, 'fixtures'))

    def test_poll_allowlist_offset_topic(self):
        calls = []
        def fake(method, params):
            calls.append((method, params))
            if method == 'getUpdates':
                return [update(8, '/gitball@GitBallDemoBot today', kind='supergroup', is_topic_message=True, message_thread_id=10),
                        update(6, '/gitball@GitBallDemoBot'), update(7, 'ambient chatter')]
            return {}
        self.assertEqual(poll_once(fake, 7, BOT, {-42}, lambda s: f'answer:{s}', lambda: 1000), (9, 0))
        self.assertEqual(calls, [('getUpdates', {'offset': 7, 'timeout': 20, 'allowed_updates': ['message']}),
                                 ('sendMessage', {'chat_id': -42, 'text': 'answer:today', 'message_thread_id': 10})])

    def test_send_failure_is_not_retried(self):
        def fake(method, params):
            if method == 'getUpdates':
                return [update(4, '/gitball@GitBallDemoBot')]
            raise APIError('failure')
        self.assertEqual(poll_once(fake, 0, BOT, {-42}, lambda s: s, lambda: 1000), (5, 1))

    def test_opt_in_restart_journal_prevents_repeat_and_allows_expired_id_reuse(self):
        calls = []
        at = 1000

        def fake(method, params):
            calls.append((method, params))
            if method == 'getUpdates':
                return [update(9, '/gitball@GitBallDemoBot fixtures', kind='supergroup',
                               stamp=at - 1, message_thread_id=10)]
            return {}

        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / 'private-replies.sqlite'
            def fresh_poll(answer):
                journal = ReplyJournal(path, BOT['id'])
                return poll_once(fake, 0, BOT, {-42}, answer, lambda: at, reply_journal=journal)
            self.assertEqual(fresh_poll(lambda _: 'first fixture reply'), (10, 0))
            self.assertEqual(fresh_poll(lambda _: self.fail('replayed handler')), (10, 0))
            at += 7 * 24 * 3600
            self.assertEqual(fresh_poll(lambda _: 'different fresh fixture reply'), (10, 0))
            gets = [params for method, params in calls if method == 'getUpdates']
            self.assertEqual([p['offset'] for p in gets], [0, 0, 0])
            sends = [params for method, params in calls if method == 'sendMessage']
            self.assertEqual([p['text'] for p in sends],
                             ['first fixture reply', 'different fresh fixture reply'])
            self.assertTrue(all(p['message_thread_id'] == 10 for p in sends))
            self.assertNotIn(b'first fixture reply', path.read_bytes())
            self.assertNotIn(b'GitBallDemoBot', path.read_bytes())
            with self.assertRaises(ValueError):
                ReplyJournal(path, BOT['id'] + 1)

    def test_claim_before_send_can_intentionally_miss_reply_after_crash(self):
        calls = []
        def fake(method, params):
            calls.append(method)
            return [update(9, '/gitball@GitBallDemoBot')]
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / 'private-replies.sqlite'
            def crash(_):
                raise RuntimeError('synthetic interrupted response')
            with self.assertRaises(RuntimeError):
                poll_once(fake, 0, BOT, {-42}, crash, lambda: 1000,
                          reply_journal=ReplyJournal(path, BOT['id']))
            self.assertEqual(poll_once(fake, 0, BOT, {-42}, lambda _: self.fail('not retried'),
                                       lambda: 1000, reply_journal=ReplyJournal(path, BOT['id'])), (10, 0))
            self.assertEqual(calls, ['getUpdates', 'getUpdates'])
            with self.assertRaises(ValueError):
                ReplyJournal(path, BOT['id']).claim(10, 999)
            path.write_bytes(b'invalid sqlite')
            with self.assertRaises(sqlite3.Error):
                ReplyJournal(path, BOT['id'])

    def test_bad_and_unsupported_topics_never_reply_to_whole_chat(self):
        prompt = '/gitball@GitBallDemoBot today'
        for extra in ({'is_topic_message': True}, {'message_thread_id': True},
                      {'message_thread_id': 12, 'is_topic_message': False},
                      {'direct_messages_topic': {'topic_id': 12}}):
            self.assertIsNone(route(update(1, prompt, kind='supergroup', **extra),
                                    BOT, {-42}, 1000))
        self.assertEqual((-42, 12, 'today'), route(update(1, prompt, kind='supergroup',
                                                        message_thread_id=12), BOT, {-42}, 1000))

    def test_optional_gateway_uses_real_shared_response_and_skip_on_quota(self):
        root = Path(__file__).resolve().parents[1]
        calls = []

        def fake(method, params):
            calls.append((method, params))
            if method == 'getUpdates':
                return [
                    update(3, '/gitball@GitBallDemoBot /support', kind='supergroup', message_thread_id=10),
                    update(4, '/gitball@GitBallDemoBot /support', kind='supergroup', message_thread_id=10),
                    update(1, '/gitball@GitBallDemoBot /support', chat=-99),
                    update(2, 'ambient chatter'),
                    update(5, '/gitball@GitBallDemoBot /support', kind='supergroup', is_topic_message=True),
                ]
            return {}

        with tempfile.TemporaryDirectory() as directory:
            cfg_path = Path(directory) / 'gateway.json'
            quota = Path(directory) / 'quota.sqlite3'
            cfg_path.write_text(json.dumps({
                'data': str(root / 'examples' / 'synthetic.json'),
                'quota_db': str(quota),
                'repo_url': 'https://github.com/omnmlr/git-ball',
                'limits': {'user': 1, 'chat': 8, 'global': 10},
            }), encoding='utf-8')
            with patch.dict(os.environ, {'GITBALL_QUOTA_KEY': 'synthetic-test-secret-do-not-use-for-real'}):
                self.assertEqual(poll_once(fake, 0, BOT, {-42}, None, lambda: 1000,
                                          gateway_answer=gateway_from_config(cfg_path)), (6, 0))
                with sqlite3.connect(quota) as db:
                    rows = db.execute('SELECT k, n FROM quota').fetchall()
            sends = [params for method, params in calls if method == 'sendMessage']
            self.assertEqual(1, len(sends))
            self.assertEqual(-42, sends[0]['chat_id'])
            self.assertEqual(10, sends[0]['message_thread_id'])
            self.assertIn('Support GitBall', sends[0]['text'])
            self.assertEqual(3, len(rows))
            self.assertTrue(all(n == 1 for _, n in rows))
            self.assertFalse(any('telegram:' in key for key, _ in rows))

    def test_legacy_snapshot_keeps_source_day_through_real_poll(self):
        at = datetime(2026, 12, 19, 3, tzinfo=timezone.utc).timestamp()
        rows = {"matches": [
            {"date": "2026-12-18", "team1": "Chelsea FC", "team2": "Everton FC"},
            {"date": "2026-12-19", "time": "18:00", "team1": "Chelsea FC", "team2": "Arsenal FC"},
        ]}
        with tempfile.TemporaryDirectory() as work:
            path = Path(work) / "fixture.json"
            path.write_text(json.dumps(rows), encoding="utf-8")

            def ask(source_zone, expected_epoch=at):
                sends = []

                def fake(method, params):
                    if method == 'getUpdates':
                        return [
                            update(4, 'When Chelsea dey play?', stamp=int(expected_epoch) - 2),
                            update(5, '/gitball@GitBallDemoBot When Chelsea dey play?',
                                   kind='supergroup', stamp=int(expected_epoch) - 2, message_thread_id=10),
                        ]
                    sends.append(params)
                    return {}

                answer = snapshot_from_path(path, source_zone, "Africa/Lagos", "Synthetic fixture dates")
                self.assertEqual(poll_once(fake, 0, BOT, {-42}, None, lambda: expected_epoch,
                                           gateway_answer=answer), (6, 0))
                self.assertEqual(len(sends), 1)
                self.assertEqual(sends[0]['chat_id'], -42)
                self.assertEqual(sends[0]['message_thread_id'], 10)
                self.assertIn('Synthetic fixture dates (snapshot, not live)', sends[0]['text'])
                return sends[0]['text']

            london = ask('Europe/London')
            self.assertNotIn('Everton', london)
            self.assertIn('2026-12-19 19:00 WAT', london)
            los_angeles = ask('America/Los_Angeles')
            self.assertIn('2026-12-18 · Chelsea FC vs Everton FC (time unknown; source date)', los_angeles)
            self.assertIn('2026-12-20 03:00 WAT', los_angeles)
            self.assertNotIn('Everton', ask('America/Los_Angeles', at + 5 * 3600))

    def test_cli_rejects_demo_config_before_bot_api_initialization(self):
        root = Path(__file__).resolve().parents[1]
        cmd = [sys.executable, 'telegram_bot.py', '--gateway-config', 'examples/gateway.json',
               '--allow-chat', '-42']
        env = {k: v for k, v in os.environ.items() if k != 'GITBALL_TELEGRAM_TOKEN'}
        result = subprocess.run(cmd, cwd=root, capture_output=True, text=True, env=env, timeout=5)
        self.assertEqual(2, result.returncode)
        self.assertIn('Invalid local gateway config', result.stderr)
        self.assertNotIn('bot token', result.stderr)

    def test_sports_only_direct_and_addressed_group_get_real_snapshot_answers(self):
        from adapters.telegram.rehearsal import ROOT, STAMP, PROMPT, fixture_update
        with tempfile.TemporaryDirectory() as directory:
            cfg = Path(directory) / 'gateway.json'
            cfg.write_text(json.dumps({'data': str(ROOT / 'examples' / 'synthetic.json'),
                                       'quota_db': str(Path(directory) / 'quota.sqlite'),
                                       'source': 'Synthetic demo',
                                       'repo_url': 'https://github.com/omnmlr/git-ball'}))
            sends = []

            def fake(method, params):
                if method == 'getUpdates':
                    return [fixture_update(1, 'ambient chatter'),
                            fixture_update(2, PROMPT),
                            update(3, 'Show results on 2025-08-16', 4, 'private', stamp=STAMP),
                            update(4, 'Show results on 2025-08-16', 5, 'private', stamp=STAMP)]
                self.assertEqual('sendMessage', method)
                sends.append(params)
                return {}

            with patch.dict(os.environ, {'GITBALL_QUOTA_KEY': 'fake-telegram-qa-key-not-for-operator-use'}):
                self.assertEqual((5, 0), poll_once(fake, 0, BOT, {-42, 4}, None, lambda: STAMP,
                                                  gateway_answer=gateway_from_config(cfg)))
            self.assertEqual([-42, 4], [reply['chat_id'] for reply in sends])
            self.assertEqual(19, sends[0]['message_thread_id'])
            self.assertNotIn('message_thread_id', sends[1])
            for reply in sends:
                self.assertIn('Aston Villa 0–0 Newcastle United', reply['text'])
                self.assertIn('Synthetic demo (snapshot, not live)', reply['text'])

    def test_cli_preflight_checks_snapshot_without_token_or_state(self):
        root = Path(__file__).resolve().parents[1]
        env = {**os.environ, 'GITBALL_QUOTA_KEY': 'fixture-only-gateway-secret-not-for-real-bots'}
        env.pop('GITBALL_TELEGRAM_TOKEN', None)
        with tempfile.TemporaryDirectory() as directory:
            folder = Path(directory)
            cfg = folder / 'gateway.json'
            data = folder / 'input.json'
            quota = folder / 'quota.sqlite'
            journal = folder / 'journal.sqlite'
            cfg.write_text(json.dumps({'data': str(data), 'quota_db': str(quota),
                                       'repo_url': 'https://github.com/omnmlr/git-ball'}))
            cmd = [sys.executable, 'telegram_bot.py', '--preflight', '--gateway-config', str(cfg),
                   '--allow-chat', '-42', '--reply-journal', str(journal)]

            def run(command):
                return subprocess.run(command, cwd=root, env=env, timeout=5,
                                      capture_output=True, text=True)

            missing = run(cmd)
            self.assertEqual(2, missing.returncode)
            self.assertIn('config or snapshot', missing.stderr)
            self.assertNotIn(str(data), missing.stderr)
            # The normal entry point also fails locally before bot initialization.
            self.assertIn('config or snapshot', run([a for a in cmd if a != '--preflight']).stderr)
            data.write_text((root / 'examples' / 'synthetic.json').read_text())
            result = run(cmd)
            self.assertEqual(0, result.returncode, result.stderr)
            self.assertIn('No bot connection or state writes', result.stdout)
            self.assertNotIn(str(folder), result.stdout)
            self.assertFalse(quota.exists())
            self.assertFalse(journal.exists())
