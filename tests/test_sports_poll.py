from datetime import datetime, timedelta, timezone
from email.message import Message
import fcntl
import json
from pathlib import Path
import sqlite3
import tempfile
import unittest
from unittest.mock import Mock, patch
from urllib.error import HTTPError

from alerts import Alerts, Destination, Observation
from sports_poll import Round, RoundPoll, provider_read


class Interrupted(BaseException):
    pass


class PollTests(unittest.TestCase):
    season = Round(2026, 16)
    change_a = '2026-12-18T19:20:00'
    change_b = '2026-12-18T19:30:00+01:00'

    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.directory = Path(temp.name)
        self.panel = self.directory / 'public-cache.json'
        self.state = self.directory / 'poll.sqlite3'
        self.now = datetime(2026, 12, 18, 19, 20, tzinfo=timezone.utc)
        self.read = Mock()

    def poll(self, selected=None):
        return RoundPoll(self.state, selected or self.season, self.read,
                         lambda: self.now, lambda: 7).step(self.panel)[0]

    def advance(self, seconds):
        self.now += timedelta(seconds=seconds)

    def cache(self):
        return json.loads(self.panel.read_text())

    def fixture(self, **changes):
        return {'matchID': 1, 'leagueShortcut': 'bl1', 'leagueSeason': 2026,
                'group': {'groupOrderID': 16},
                'matchDateTimeUTC': '2026-12-18T19:30:00Z',
                'team1': {'teamName': 'Home'}, 'team2': {'teamName': 'Away'},
                'lastUpdateDateTime': '2026-12-17T07:00:00',
                'matchIsFinished': False, 'matchResults': [],
                'goals': [{'scoreTeam1': 1, 'scoreTeam2': 0}]} | changes

    def initial(self, *after):
        self.read.side_effect = [self.change_a, [self.fixture()], *after]
        self.assertEqual(self.poll(), 'change-detected')
        self.assertFalse(self.panel.exists())
        self.advance(66)
        self.assertEqual(self.poll(), 'deferred')
        self.advance(1)
        self.assertEqual(self.poll(), 'snapshot')
        self.assertEqual(self.cache()['matchday'], 16)
        self.assertFalse(self.cache()['stale'])
        return self.cache()

    def test_defers_full_fetch_and_unchanged_only_updates_checked_at(self):
        original = self.initial(self.change_a, self.change_b, [self.fixture(
            matchIsFinished=True, matchResults=[{'resultTypeID': 2,
                                                 'pointsTeam1': 2, 'pointsTeam2': 0}])])
        self.advance(67)
        self.assertEqual(self.poll(), 'unchanged')
        self.assertEqual(self.cache()['observed_at'], original['observed_at'])
        self.assertNotEqual(self.cache()['checked_at'], original['checked_at'])
        self.assertEqual(self.cache()['matches'][0]['status'], 'scheduled')
        self.advance(67)
        self.assertEqual(self.poll(), 'change-detected')
        self.assertTrue(self.cache()['stale'])
        self.assertEqual(self.cache()['matches'][0]['score'], None)
        self.advance(67)
        self.assertEqual(self.poll(), 'snapshot')
        self.assertEqual(self.cache()['matches'][0]['score'], [2, 0])
        self.assertEqual(self.cache()['matches'][0]['source_updated_at'], None)
        self.assertEqual([call.args[0] for call in self.read.call_args_list],
                         ['probe', 'snapshot', 'probe', 'probe', 'snapshot'])

    def test_old_snapshot_on_rate_limit_and_exponential_retry(self):
        headers = Message()
        headers['Retry-After'] = '150'
        original = self.initial(HTTPError('https://api.openligadb.de', 429, 'quota', headers, None),
                                HTTPError('https://api.openligadb.de', 503, 'failure', None, None),
                                self.change_a)
        self.advance(67)
        self.assertEqual(self.poll(), 'provider-unavailable')
        self.assertEqual(self.cache()['observed_at'], original['observed_at'])
        self.assertEqual(self.cache()['checked_at'], original['checked_at'])
        self.assertTrue(self.cache()['stale'])
        self.advance(156)
        self.assertEqual(self.poll(), 'deferred')
        self.advance(1)
        self.assertEqual(self.poll(), 'provider-unavailable')
        self.advance(246)
        self.assertEqual(self.poll(), 'deferred')
        self.advance(1)
        self.assertEqual(self.poll(), 'unchanged')
        self.assertFalse(self.cache()['stale'])
        self.assertEqual(self.cache()['observed_at'], original['observed_at'])
        self.assertEqual(len(self.read.call_args_list), 5)

    def test_authoritative_final_reaches_only_preexisting_subscribers_once(self):
        complete = self.fixture(
            matchIsFinished=True, lastUpdateDateTime="2026-12-18T21:16:00Z",
            matchResults=[{"resultTypeID": 2, "pointsTeam1": 2, "pointsTeam2": 1}],
        )
        alerts = Alerts(self.directory / "alerts.sqlite3")
        for platform, chat in (("wa", "one"), ("telegram", "two")):
            alerts.set_subscription("openligadb", "1", Destination(platform, chat))
        alerts.set_subscription("another-provider", "1", Destination("wa", "unrelated"))
        # Simulates an upgraded DB with the old path's silent score already
        # stored; the new fulltime must consume its version before legacy apply.
        self.assertEqual(alerts.apply_observation(Observation("openligadb", "1", 1, 1, 0)), 0)
        self.initial(self.change_b)
        self.now = datetime(2026, 12, 18, 21, 20, tzinfo=timezone.utc)
        def step():
            return RoundPoll(self.state, self.season, self.read,
                             lambda: self.now, lambda: 7).step(self.panel, alerts)
        self.assertEqual(step(), ("change-detected", 0))
        self.advance(67)

        def subscribe_during_download(*_args):
            alerts.set_subscription("openligadb", "1", Destination("wa", "late"))
            return [complete]
        self.read.side_effect = subscribe_during_download
        self.assertEqual(step(), ("snapshot", 2))
        self.assertEqual(step(), ("deferred", 0))  # Fresh RoundPoll instance.
        for platform, chat in (("wa", "one"), ("telegram", "two")):
            notice = alerts.claim(int(self.now.timestamp()), platform=platform)
            self.assertEqual((notice["chat_id"], notice["kind"], notice["home"], notice["away"]),
                             (chat, "fulltime", 2, 1))
            self.assertTrue(alerts.ack(notice["id"], notice["receipt"]))
            self.assertIsNone(alerts.claim(int(self.now.timestamp()), platform=platform))
        self.assertEqual(alerts.enqueue_openligadb_final("1", 2, (2, 1), 100, 0), 0)
        self.assertIsNone(alerts.claim(int(self.now.timestamp()), platform="wa"))
        self.advance(8 * 60 * 60 + 7)
        self.read.side_effect = ["2026-12-19T05:16:00Z", [complete | {
            "lastUpdateDateTime": "2026-12-19T05:16:00Z",
            "matchResults": [{"resultTypeID": 2, "pointsTeam1": 1, "pointsTeam2": 1}],
        }]]
        self.assertEqual(step(), ("change-detected", 0))
        self.advance(67)
        self.assertEqual(step(), ("snapshot", 0))
        self.assertIsNone(alerts.claim(int(self.now.timestamp()), platform="wa"))

    def test_final_abstains_without_fresh_matching_and_timed_unfinished_evidence(self):
        self.initial(self.change_b)
        from live_feed import normalize, as_utc
        from sports_poll import new_finals
        previous = normalize(self.fixture())
        checked = as_utc("2026-12-18T19:21:07Z")
        observed = as_utc("2026-12-18T21:30:00Z")
        good = self.fixture(
            matchIsFinished=True, lastUpdateDateTime="2026-12-18T21:16:00Z",
            matchResults=[{"resultTypeID": 2, "pointsTeam1": 2, "pointsTeam2": 1}],
        )
        complete = normalize(good)
        self.assertEqual(list(new_finals([previous], [complete], checked, observed)), [complete])
        self.assertEqual(list(new_finals([], [complete], checked, observed)), [])
        self.assertEqual(list(new_finals([complete], [complete], checked, observed)), [])
        for bad in ({"lastUpdateDateTime": "2026-12-18T21:16:00"},
                    {"lastUpdateDateTime": "2026-12-18T21:50:00Z"},
                    {"lastUpdateDateTime": "2026-12-18T19:14:00Z"},
                    {"team2": {"teamName": "Different away team"}}, {"matchResults": []}):
            with self.subTest(bad=bad):
                self.assertEqual(list(new_finals([previous], [normalize(good | bad)],
                                                 checked, observed)), [])

    def test_outside_kickoff_window_waits_eight_hours(self):
        self.now -= timedelta(days=2)
        self.initial(self.change_a)
        self.advance(8 * 3600)
        self.assertEqual(self.poll(), 'deferred')
        self.advance(7)
        self.assertEqual(self.poll(), 'unchanged')
        self.read.assert_called_with('probe', self.season)

    def test_unconfirmed_after_kickoff_and_explicit_bad_group(self):
        original = self.initial(self.change_a, self.change_b,
                                [self.fixture(group={'groupOrderID': 17})])
        self.advance(11 * 60)
        self.assertEqual(self.poll(), 'unchanged')
        match = self.cache()['matches'][0]
        self.assertEqual(match['status'], 'unconfirmed')
        self.assertIsNone(match['score'])
        self.advance(67)
        self.assertEqual(self.poll(), 'change-detected')
        self.advance(67)
        self.assertEqual(self.poll(), 'provider-unavailable')
        self.assertEqual(self.cache()['observed_at'], original['observed_at'])
        self.assertTrue(self.cache()['stale'])

    def test_restart_keeps_reservation_and_pending_operation(self):
        self.read.side_effect = [self.change_a, Interrupted(), [self.fixture()]]
        self.assertEqual(self.poll(), 'change-detected')
        self.advance(67)
        with self.assertRaises(Interrupted):
            self.poll()
        self.assertEqual(self.poll(), 'deferred')
        self.advance(126)
        self.assertEqual(self.poll(), 'deferred')
        self.advance(1)
        self.assertEqual(self.poll(), 'snapshot')
        self.assertEqual([call.args[0] for call in self.read.call_args_list],
                         ['probe', 'snapshot', 'snapshot'])

    def test_one_league_slot_and_immutable_round_state(self):
        self.initial()
        with self.assertRaises(ValueError):
            self.poll(Round(2026, 17))
        with self.state.with_name(self.state.name + '.lock').open('a') as lock:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
            self.advance(67)
            self.assertEqual(self.poll(), 'busy')
        self.assertEqual(len(self.read.call_args_list), 2)
        with sqlite3.connect(self.state) as db:
            self.assertEqual(db.execute('SELECT count(*) FROM openligadb_poll').fetchone(), (1,))

    @patch('sports_poll.build_opener')
    def test_official_urls_and_meaningful_user_agent(self, opener):
        open_ = opener.return_value.open
        file = open_.return_value.__enter__.return_value
        for kind, name in [('probe', 'getlastchangedate'), ('snapshot', 'getmatchdata')]:
            url = f'https://api.openligadb.de/{name}/bl1/2026/16'
            file.geturl.return_value = url
            file.read.return_value = b'"fixture-body"'
            provider_read(kind, self.season, 'operator@example.org')
            req, = open_.call_args.args
            self.assertEqual(req.full_url, url)
            self.assertEqual(req.get_header('User-agent'), 'GitBall/1.0 (operator@example.org)')
            self.assertEqual(open_.call_args.kwargs['timeout'], 12)
        with self.assertRaises(ValueError):
            provider_read('probe', self.season, 'bad\r\nHeader:value')
        self.assertEqual(open_.call_count, 2)
