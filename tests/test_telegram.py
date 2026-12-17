import unittest
from telegram_bot import APIError, poll_once, route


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
                return [update(8, '/gitball@GitBallDemoBot today', is_topic_message=True, message_thread_id=10),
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
