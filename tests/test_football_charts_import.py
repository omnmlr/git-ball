from datetime import datetime, timezone
from pathlib import Path
import csv
import io
import subprocess
import sys
import tempfile
import unittest
from zoneinfo import ZoneInfo

import import_football_charts as archive
from gitball import load_matches


ROOT = Path(__file__).resolve().parents[1]


def row(**values):
    default = dict(zip(archive.HEADER, (
        "example1", "Demonstration League", "Demo Country", "2024-2025",
        "2025-01-03", "23:45", "2025-01-03T23:45:00Z", "Home W", "Away W",
        "0:0", "2:0", "2", "0", "2", "H", "54", "54,92",
    )))
    return {**default, **values}


def stream(*rows):
    memory = io.StringIO(newline="")
    writer = csv.DictWriter(memory, fieldnames=archive.HEADER)
    writer.writeheader()
    writer.writerows(rows)
    memory.seek(0)
    return memory


class FootballChartsArchiveTests(unittest.TestCase):
    def test_selects_one_season_and_preserves_explicit_utc(self):
        result = archive.convert(stream(row(league="ignored"), row(season="2025-2026"), row(),
                                        row(match_date="2025-01-04", time="", kickoff_utc="", home_team="Other W")),
                                 "example1", "2024-2025")
        self.assertEqual(result["coverage"]["input_rows"], 4)
        self.assertEqual(result["coverage"]["recorded_results"], 2)
        self.assertEqual(result["coverage"]["without_kickoff_time"], 1)
        self.assertEqual(result["source_zone"], "UTC")
        self.assertEqual(result["source_archive"]["doi"], "10.5281/zenodo.23348754")
        self.assertIn("CC BY 4.0", result["source"])
        games = list(load_matches(result, ZoneInfo(result["source_zone"])))
        self.assertEqual(games[0][1], datetime(2025, 1, 3, 23, 45, tzinfo=timezone.utc))
        self.assertEqual(games[0][1].astimezone(ZoneInfo("Africa/Lagos")).day, 4)
        self.assertIsNone(games[1][1])
        self.assertNotIn("all_goal_times", result["matches"][0])
        self.assertEqual(result["matches"][0]["score"], {"ft": [2, 0]})

    def test_duplicate_and_conflicting_keys_are_bounded_and_deterministic(self):
        a, b = row(), row(home_team="Third W")
        bad_a = row(ft_result="1:0", home_goals="1", total_goals="1")
        r = archive.convert(stream(a, b, b, bad_a), "example1", "2024-2025")
        rev = archive.convert(stream(bad_a, b, b, a), "example1", "2024-2025")
        self.assertEqual(r, rev)
        self.assertEqual(r["coverage"]["extra_rows_sharing_fixture_key"], 2)
        self.assertEqual(r["coverage"]["conflicting_fixture_keys_excluded"], 1)
        self.assertEqual([m["team1"] for m in r["matches"]], ["Third W"])

    def test_disagreement_unsupported_and_unverified_inputs_fail(self):
        for source in (stream(row(time="03:00")), stream(row(total_goals="5")),
                       stream(row(league="unselected")), io.StringIO("league,season\nexample1,2024-2025\n")):
            with self.assertRaises(ValueError):
                archive.convert(source, "example1", "2024-2025")
        with tempfile.TemporaryDirectory() as private:
            path = Path(private) / "fixture.csv"
            path.write_text(stream(row()).getvalue(), encoding="utf-8")
            proc = subprocess.run([sys.executable, "import_football_charts.py", "--csv", str(path),
                                   "--league", "example1", "--season", "2024-2025"], cwd=ROOT,
                                  capture_output=True, text=True, timeout=4)
            self.assertEqual(proc.returncode, 2)
            self.assertIn("does not match the pinned", proc.stderr)
            self.assertEqual(proc.stdout, "")
