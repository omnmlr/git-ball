import json
from datetime import datetime, timezone
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

from sports_poll import Round, RoundPoll


ROOT = Path(__file__).resolve().parents[1]
AT = "2026-08-16T12:00:00+00:00"


class SnapshotStatusTests(unittest.TestCase):
    def run_status(self, path, as_of=AT):
        result = subprocess.run(
            [sys.executable, "-m", "gitball_snapshot_status", "--cache", str(path),
             "--as-of", as_of], cwd=ROOT, capture_output=True, text=True, timeout=5,
        )
        self.assertEqual(result.stderr, "")
        return result.returncode, json.loads(result.stdout)

    def test_actual_poller_cache_and_advisory_boundary(self):
        with tempfile.TemporaryDirectory() as temp:
            data = Path(temp)
            cache = data / "matchday.json"
            row = {"matchID": 42, "leagueShortcut": "bl1", "leagueSeason": 2026,
                   "group": {"groupOrderID": 1}, "matchDateTimeUTC": "2026-08-16T12:05:00Z",
                   "team1": {"teamName": "Hidden One"}, "team2": {"teamName": "Hidden Two"},
                   "matchIsFinished": False}
            pending = iter(["2026-08-16T12:00:00", [row]])
            now = datetime.fromisoformat("2026-08-16T11:58:00+00:00")
            poll = RoundPoll(data / "poll.db", Round(2026, 1), lambda *_: next(pending),
                             clock=lambda: now, jitter=lambda: 3)
            self.assertEqual(poll.step(cache)[0], "change-detected")
            self.assertEqual(self.run_status(cache)[1]["status"], "missing")
            now = datetime.fromisoformat(AT)
            self.assertEqual(poll.step(cache)[0], "snapshot")
            before = cache.read_bytes()
            code, view = self.run_status(cache)
            self.assertEqual((code, view["status"], view["counts"]["scheduled"]), (0, "fresh", 1))
            self.assertFalse(view["live_verified"])
            self.assertNotIn("Hidden", repr(view))
            self.assertEqual(self.run_status(cache, "2026-08-16T12:15:00Z")[0], 0)
            code, view = self.run_status(cache, "2026-08-16T12:15:00.1Z")
            self.assertEqual((code, view["reason"], view["counts"]["unconfirmed"]),
                             (1, "last_check_too_old", 1))
            self.assertEqual(cache.read_bytes(), before)

    def test_untrusted_metadata_and_stale_preserve_privacy(self):
        row = {"match_id": 42, "kickoff": AT, "status": "finished", "score": None}
        base = {"provider": "openligadb", "season": 2026, "matchday": 1, "stale": True,
                "observed_at": "2026-08-16T11:00:00Z", "checked_at": AT, "matches": [row]}
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / "private-source-name"
            path.write_text(json.dumps(base), encoding="utf-8")
            code, view = self.run_status(path)
            self.assertEqual((code, view["reason"], view["counts"]["finished_score_unknown"]),
                             (1, "poller_marked_stale", 1))
            self.assertEqual(view["checked_age_seconds"], 0)
            self.assertEqual(view["download_age_seconds"], 3600)
            for bad in (base | {"matches": [row, row]}, base | {"checked_at": "2026-08-16T12:00:01Z"},
                        base | {"matches": [row | {"score": [True, 1]}]},
                        base | {"checked_at": "2026-08-16T12:00:00"}):
                path.write_text(json.dumps(bad), encoding="utf-8")
                self.assertEqual(self.run_status(path),
                                 (2, {"status": "ambiguous", "live_verified": False}))
            path.write_text('{"provider":"openligadb","provider":"secret"}', encoding="utf-8")
            self.assertEqual(self.run_status(path)[1]["status"], "ambiguous")
            path.write_bytes(b" " * 256001)
            self.assertEqual(self.run_status(path)[1]["status"], "ambiguous")
            link = path.with_name("alias")
            link.symlink_to(path)
            self.assertEqual(self.run_status(link)[1]["status"], "ambiguous")
            import os
            pipe = path.with_name("pipe")
            os.mkfifo(pipe)
            self.assertEqual(self.run_status(pipe)[1]["status"], "ambiguous")
