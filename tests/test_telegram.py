import json
import os
import sqlite3
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from telegram_bot import APIError, gateway_from_config, poll_once, route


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

    def test_cli_rejects_demo_config_before_bot_api_initialization(self):
        root = Path(__file__).resolve().parents[1]
        cmd = [sys.executable, 'telegram_bot.py', '--gateway-config', 'examples/gateway.json',
               '--allow-chat', '-42']
        env = {k: v for k, v in os.environ.items() if k != 'GITBALL_TELEGRAM_TOKEN'}
        result = subprocess.run(cmd, cwd=root, capture_output=True, text=True, env=env, timeout=5)
        self.assertEqual(2, result.returncode)
        self.assertIn('Invalid local gateway config', result.stderr)
        self.assertNotIn('bot token', result.stderr)
