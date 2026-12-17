import json
import subprocess
import sys
import unittest
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

from gitball import load_matches, reply, whatsapp_text


ROOT = Path(__file__).resolve().parent.parent
ZONE = ZoneInfo('Africa/Lagos')
CLOCK = datetime.fromisoformat('2025-08-16T18:30:00+01:00')
DATA = tuple(load_matches(json.loads((ROOT/'examples/synthetic.json').read_text()), ZoneInfo('Europe/London')))


class GitBallTests(unittest.TestCase):
    def answer(self, prompt, clock=CLOCK):
        return reply(prompt, DATA, clock, ZONE, 'synthetic')

    def test_fixture_window(self):
        result = self.answer('Who dey play within the next hour?')
        self.assertIn('19:00 WAT · Arsenal vs Everton', result)
        self.assertNotIn('Newcastle', result)

    def test_unsupported_live(self):
        self.assertIn('Live scores are unavailable', self.answer('Who dey play now?'))

    def test_historical_filter(self):
        self.assertIn('Manchester United 0–1 Arsenal', self.answer('Wetin Man Utd play yesterday?', datetime.fromisoformat('2025-08-18T18:30:00+01:00')))
        self.assertIn('Aston Villa 0–0 Newcastle United', self.answer('results on 2025-08-16'))

    def test_timezone_midnight(self):
        self.assertIn('Arsenal vs Everton', reply('fixtures on 2025-08-17', DATA, CLOCK, ZoneInfo('Asia/Tokyo'), 'synthetic'))

    def test_invalid_dates_and_windows(self):
        self.assertIn('invalid', self.answer('fixtures 2025-02-31'))
        self.assertIn('Choose a window', self.answer('matches next 10000 hours'))

    def test_scope_guards(self):
        self.assertIn('not recognized', self.answer('Fixtures for Real Madrid tomorrow'))
        self.assertIn('not supported', self.answer('Where can I watch the Arsenal game?'))
        self.assertIn('not supported', self.answer('Did Arsenal score first on 2025-08-16?'))
        self.assertIn('No matching', self.answer('Who dey play tomorrow?'))
        self.assertIn('No matching', self.answer('Arsenal result on 2025-08-16'))
        self.assertNotIn('Newcastle', self.answer('Who dey play tonight?'))

    def test_group_silence(self):
        group = dict(scope='group', from_bot=False, text='hello')
        self.assertIsNone(whatsapp_text(group))
        self.assertIsNone(whatsapp_text(dict(group, addressed='true')))
        self.assertIsNone(whatsapp_text(dict(group, from_bot=True, addressed=True)))
        self.assertEqual(whatsapp_text(dict(group, addressed=True)), 'hello')

    def test_cli_as_user(self):
        entry = [sys.executable, str(ROOT/'gitball.py'), '--data', str(ROOT/'examples/synthetic.json'),
                 '--now', CLOCK.isoformat(), '--whatsapp-fixture', str(ROOT/'examples/addressed.json')]
        result = subprocess.run(entry, check=True, capture_output=True, text=True)
        self.assertIn('Arsenal vs Everton', result.stdout)
        self.assertIn('not live', result.stdout)


if __name__ == '__main__':
    unittest.main()
