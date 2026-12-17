from datetime import datetime, timedelta, timezone
import unittest
from unittest.mock import Mock
from live_feed import OpenLigaDB


def row():
    return {'matchID': 1, 'leagueShortcut': 'bl1',
            'matchDateTimeUTC': '2026-12-18T19:30:00Z',
            'team1': {'teamName': 'Home'}, 'team2': {'teamName': 'Away'},
            'lastUpdateDateTime': '2026-12-17T07:00:00',
            'matchIsFinished': False, 'matchResults': []}


class LiveTests(unittest.TestCase):
    def test_schedule_to_unknown_not_live_even_inside_cache(self):
        start = datetime(2026, 12, 18, 19, 30, tzinfo=timezone.utc)
        now = [start - timedelta(seconds=1)]
        getter = Mock(return_value=[row()])
        provider = OpenLigaDB(fetcher=getter, clock=lambda: now[0])
        self.assertEqual(provider.current().matches[0].status, 'scheduled')
        now[0] = start
        match = provider.current().matches[0]
        self.assertEqual(match.status, 'unconfirmed')
        self.assertIsNone(match.source_updated_at)
        self.assertIsNone(match.score)
        getter.assert_called_once()

    def test_final_only_and_outage(self):
        fixture = row()
        fixture.update(matchIsFinished=True, matchResults=[
            {'resultTypeID': 1, 'pointsTeam1': 1, 'pointsTeam2': 0},
            {'resultTypeID': 2, 'pointsTeam1': 2, 'pointsTeam2': 2}])
        getter = Mock(side_effect=[[fixture], OSError(), OSError()])
        now = [datetime(2026, 12, 19, tzinfo=timezone.utc)]
        provider = OpenLigaDB(fetcher=getter, clock=lambda: now[0], ttl=1, max_age=2)
        self.assertEqual(provider.current().matches[0].score, (2, 2))
        now[0] += timedelta(seconds=1)
        self.assertTrue(provider.current().stale)
        self.assertTrue(provider.current().stale)
        now[0] += timedelta(seconds=2)
        with self.assertRaises(RuntimeError):
            provider.current()
        self.assertEqual(getter.call_count, 3)

    def test_duplicate_rows_and_failure_cooldown(self):
        getter = Mock(return_value=[row(), row()])
        provider = OpenLigaDB(fetcher=getter)
        for _ in range(2):
            with self.assertRaises(RuntimeError):
                provider.current()
        getter.assert_called_once()
