from datetime import date, datetime, timezone
import json
from pathlib import Path
import subprocess
import sys
import unittest

from football_analytics import season_table, team_report

THROUGH = date(2025, 1, 5)
SOURCE = {"source": "fixture dataset", "competition": "demo league"}
ROOT = Path(__file__).resolve().parents[1]


def game(day, home, away, score=None, hour=None):
    d = date(2025, 1, day)
    kickoff = datetime(2025, 1, day, hour, tzinfo=timezone.utc) if hour is not None else None
    return d, kickoff, home, away, score


class AnalyticsTests(unittest.TestCase):
    def test_excludes_unscored_future_and_conflicting_results_and_merges_duplicate(self):
        rows = [
            game(1, "A", "B", [2, 0]),
            game(1, "a", "b", [2, 0]),
            game(1, "A", "B"),
            game(2, "B", "A", [1, 1]),
            game(3, "A", "C", [1, 1]),
            game(3, "A", "C", [2, 1]),
            game(4, "D", "A"),
            game(5, "A", "D", [1, 0], 18),
            game(5, "A", "D", [1, 0], 19),
            game(6, "B", "D", [8, 0]),
        ]
        output = season_table(iter(rows), THROUGH, **SOURCE)
        repeat = season_table(iter(reversed(rows)), THROUGH, **SOURCE)
        self.assertEqual(output, repeat)
        self.assertTrue(output["snapshot_not_live"])
        self.assertEqual(output["source"], SOURCE["source"])
        self.assertEqual(output["through_source_date"], THROUGH.isoformat())
        self.assertEqual(output["counted_results"], 2)
        self.assertEqual(output["conflicting_fixtures_excluded"], 2)
        self.assertEqual(output["unscored_fixtures_excluded"], 1)
        self.assertEqual(output["merged_or_duplicate_rows"], 4)
        a, b, c, d = output["table"]
        self.assertEqual((a["team"], a["played"], a["points"], a["gd"]), ("A", 2, 4, 2))
        self.assertEqual((b["team"], b["played"], b["points"], b["gd"]), ("B", 2, 1, -2))
        self.assertEqual((c["snapshot_rank"], d["snapshot_rank"]), (3, 3))
        self.assertEqual(sum(row["gf"] for row in output["table"]), sum(row["ga"] for row in output["table"]))
        self.assertEqual(sum(row["played"] for row in output["table"]), 2 * output["counted_results"])

    def test_form_and_h2h_are_bounded_venue_aware_and_omit_future(self):
        rows = [
            game(1, "São", "B", [2, 0]),
            game(2, "B", "Sa\u0303o", [1, 3]),
            game(3, "São", "C", [1, 3]),
            game(4, "B", "C", [0, 0]),
            game(6, "B", "São", [8, 0]),
        ]
        h2h = team_report(rows, THROUGH, team="são", opponent="B", **SOURCE)
        self.assertEqual(h2h["matching_results"], 2)
        self.assertEqual(h2h["matches"][0]["venue_for_team"], "away")
        self.assertEqual(h2h["sample_away"]["gd"], 2)
        self.assertEqual(h2h["sample_home"]["points"], 3)
        form = team_report(rows, THROUGH, team="São", limit=2, **SOURCE)
        self.assertEqual(form["matching_results"], 3)
        self.assertEqual(form["sample_totals"]["played"], 2)
        self.assertEqual(form["sample_totals"]["gd"], 0)
        self.assertEqual(form["sample_home"]["points"], 0)
        self.assertEqual(form["sample_away"]["points"], 3)

    def test_inclusive_period_totals_are_not_capped_by_sample_limit(self):
        data = [game(1, "A", "B", [7, 0]), game(2, "B", "A", [1, 2]),
                game(3, "A", "B", [3, 3]), game(4, "B", "A", [0, 2]),
                game(5, "B", "A", [2, 0])]
        result = team_report(data, date(2025, 1, 4), team="A", opponent="B",
                             since=date(2025, 1, 2), limit=1, **SOURCE)
        self.assertEqual(result["since_source_date"], "2025-01-02")
        self.assertEqual(result["matching_results"], 3)
        self.assertEqual(result["period_totals"]["gf"], 7)
        self.assertEqual(result["period_home"]["drawn"], 1)
        self.assertEqual(result["period_away"]["won"], 2)
        self.assertEqual(result["sample_totals"]["played"], 1)
        self.assertEqual(result["sample_totals"]["gf"], 2)
        empty = team_report(data[:1], THROUGH, team="A", since=date(2025, 1, 2), **SOURCE)
        self.assertEqual(empty["period_totals"]["played"], 0)
        with self.assertRaisesRegex(ValueError, "Since"):
            team_report(data, THROUGH, team="A", since=date(2025, 1, 6), **SOURCE)

    def test_bad_queries_and_empty_scope(self):
        data = [game(1, "A", "B", [1, 0])]
        self.assertEqual(season_table(data, date(2024, 1, 1), **SOURCE)["table"], [])
        for extra in ({"team": "missing"}, {"team": "A", "opponent": " a "}, {"team": "A", "limit": True}):
            with self.subTest(extra=extra), self.assertRaises(ValueError):
                team_report(data, THROUGH, **extra, **SOURCE)

    def test_cli_uses_existing_snapshot_format(self):
        result = subprocess.check_output(
            [sys.executable, "football_analytics.py", "--data", "examples/synthetic.json",
             "--competition", "Synthetic league", "--source", "synthetic", "--through", "2025-08-17",
             "--team", "Arsenal", "--opponent", "Manchester United", "--since", "2025-08-15"], cwd=ROOT, text=True,
        )
        doc = json.loads(result)
        self.assertEqual(doc["snapshot_not_live"], True)
        self.assertEqual(doc["since_source_date"], "2025-08-15")
        self.assertEqual(doc["period_totals"]["played"], 1)
        self.assertEqual(doc["sample_away"]["points"], 3)
        self.assertEqual(doc["unscored_fixtures_excluded"], 1)
