from datetime import datetime, timedelta, timezone
import json
from pathlib import Path
import tempfile
import unittest

from gitball_gateway import bundesliga


class BundesligaFreshnessTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.cache = Path(self.tmp.name) / "snapshot.json"
        self.now = datetime(2026, 12, 17, 23, tzinfo=timezone.utc)
        self.snapshot = {
            "observed_at": (self.now - timedelta(hours=2)).isoformat(),
            "checked_at": (self.now - timedelta(minutes=2)).isoformat(),
            "matches": [{
                "match_id": 5, "home": "Home", "away": "Away",
                "kickoff": (self.now - timedelta(minutes=30)).isoformat(),
                "status": "unconfirmed", "score": None,
            }],
        }

    def read(self):
        self.cache.write_text(json.dumps(self.snapshot))
        return bundesliga({"bundesliga_cache": self.cache}, self.now)

    def test_unchanged_probe_does_not_infer_in_play(self):
        result = self.read()
        self.assertIn("Last checked 17 Dec 23:58 WAT. Not live.", result)
        self.assertIn("in-play status not confirmed", result)
        self.assertNotIn("stale", result)

    def test_failed_refresh_admits_stale_and_keeps_last_check(self):
        self.snapshot.update(stale=True)
        result = self.read()
        self.assertIn("stale cached snapshot", result)
        self.assertIn("Last checked 17 Dec 23:58 WAT", result)

    def test_legacy_reader_marks_old_data_explicitly(self):
        del self.snapshot["checked_at"]
        self.assertIn("stale cached snapshot", self.read())
        self.snapshot["observed_at"] = (self.now - timedelta(days=8)).isoformat()
        self.assertIn("needs a refresh", self.read())

    def test_reject_clock_in_future_or_before_observation(self):
        for minutes in (1, -180):
            self.snapshot["checked_at"] = (self.now + timedelta(minutes=minutes)).isoformat()
            self.assertIn("unavailable", self.read())
