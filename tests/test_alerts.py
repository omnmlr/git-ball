from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from alerts import Alerts, Destination, Observation


class AlertsTests(unittest.TestCase):
    def setUp(self):
        temporary = TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.path = Path(temporary.name) / 'alerts.sqlite3'
        self.alerts = Alerts(self.path)
        self.private = Destination('telegram', '1')

    def apply(self, seq, home, away=0, correction=False, provider='fixture'):
        return self.alerts.apply_observation(Observation(provider, 'game', seq, home, away, correction))

    def test_require_admin_and_share_polling(self):
        group = Destination('telegram', '-5', '9', group=True)
        with self.assertRaises(PermissionError):
            self.alerts.set_subscription('fixture', 'game', group)
        admin = Destination('telegram', '-5', '9', group=True, admin=True)
        self.assertTrue(self.alerts.set_subscription('fixture', 'game', admin))
        self.assertTrue(self.alerts.set_subscription('fixture', 'game', self.private))
        self.assertFalse(self.alerts.set_subscription('fixture', 'game', self.private))
        self.assertEqual(self.alerts.watched(), [('fixture', 'game')])
        self.assertEqual(self.apply(5, 1), 0)
        self.assertEqual(self.apply(6, 2), 2)
        self.assertEqual(self.alerts.claim(2)['topic_id'], '9')
        with self.assertRaises(PermissionError):
            self.alerts.set_subscription('fixture', 'game', group, enabled=False)

    def test_correct_order_and_retry_leases(self):
        self.alerts.set_subscription('fixture', 'game', self.private)
        self.assertEqual(self.apply(5, 1), 0)
        self.assertEqual(self.apply(6, 2), 1)
        self.assertEqual(self.apply(6, 2), 0)
        self.assertEqual(self.apply(5, 9), 0)
        self.assertEqual(self.apply(7, 1), 0)
        self.assertEqual(self.apply(7, 1, correction=True), 1)
        self.assertEqual(self.apply(8, 1, correction=True), 0)
        self.assertEqual(self.apply(800, 9, provider='different'), 0)
        first = self.alerts.claim(1, lease_seconds=5)
        self.assertEqual(first['kind'], 'score_update')
        recycled = Alerts(self.path)
        self.assertIsNone(recycled.claim(5))
        retry = recycled.claim(6)
        self.assertEqual(retry['id'], first['id'])
        self.assertFalse(recycled.ack(first['id'], first['receipt']))
        self.assertTrue(recycled.ack(retry['id'], retry['receipt']))
        correction = recycled.claim(7)
        self.assertEqual((correction['kind'], correction['home']), ('correction', 1))

    def test_unsubscribe_discards_outbox_and_restarts_baseline(self):
        self.alerts.set_subscription('fixture', 'game', self.private)
        self.apply(1, 0)
        self.apply(2, 1)
        self.alerts.set_subscription('fixture', 'game', self.private, enabled=False)
        self.assertIsNone(self.alerts.claim(5))
        self.assertEqual(self.alerts.watched(), [])
        self.assertEqual(self.apply(3, 5), 0)
        self.alerts.set_subscription('fixture', 'game', self.private)
        self.assertEqual(self.apply(4, 8), 0)
        self.assertEqual(self.apply(5, 9), 1)

    def test_invalid_score_or_sequence(self):
        for seq, score in ((True, 0), (-1, 0), (2, -1), (2, 1.5)):
            with self.assertRaises(ValueError):
                self.apply(seq, score)
