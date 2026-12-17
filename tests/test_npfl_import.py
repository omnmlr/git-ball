import csv
from datetime import datetime, timezone
import io
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from zoneinfo import ZoneInfo

import import_npfl as npfl
from gitball import load_matches

ROOT = Path(__file__).resolve().parents[1]


def record(**change):
    return dict(zip(npfl.HEADER, ("1", "2025-08-22", "00:15", "Demo Home", "Demo Away", "final", "2", "1"))) | change


def csv_bytes(*rows):
    f = io.StringIO(newline="")
    writer = csv.DictWriter(f, fieldnames=npfl.HEADER)
    writer.writeheader()
    writer.writerows(rows)
    return f.getvalue().encode()


class NPFLImportTests(unittest.TestCase):
    def test_dates_rounds_score_and_excluded_dispositions(self):
        rows = [record(), record(round="4", date="2025-09-05", home="Demo Third", status="scheduled",
                                 kickoff_wat="", home_goals="", away_goals="")]
        for counter, status in enumerate(npfl.EXCLUDED, 10):
            rows.append(record(round=str(counter), date=f"2025-09-{counter}", status=status,
                               home_goals="", away_goals=""))
        report = npfl.convert(csv_bytes(*rows), "2025-2026", "Synthetic", "https://example.org/data")
        actual = report["matches"]
        self.assertEqual(actual[0]["round"], "Matchday 1")
        self.assertEqual(actual[0]["kickoff_utc"], "2025-08-21T23:15:00Z")
        self.assertEqual(actual[0]["score"]["ft"], [2, 1])
        self.assertNotIn("time", actual[1])
        self.assertNotIn("score", actual[1])
        self.assertEqual(report["coverage"]["not_included_by_status"], dict.fromkeys(npfl.EXCLUDED, 1))
        self.assertIn("deductions", report["coverage"]["limits"])
        self.assertIn("https://example.org/data", report["source"])
        converted = list(load_matches(report, ZoneInfo(report["source_zone"])))
        self.assertEqual(converted[0][1], datetime(2025, 8, 21, 23, 15, tzinfo=timezone.utc))
        self.assertIsNone(converted[1][1])

    def test_dedup_and_round_conflicts_are_deterministic(self):
        a = record()
        b = record(home="Another Home")
        c = record(round="2", date="2025-08-23", home="Other Club")
        rows = [a, a, b, record(round="3", home="Another Home"), c,
                record(round="2", date="2025-08-23", home="Other Club", home_goals="3")]
        r = npfl.convert(csv_bytes(*rows), "2025-2026", "Synthetic")
        changed = npfl.convert(csv_bytes(*reversed(rows)), "2025-2026", "Synthetic")
        self.assertEqual(r["matches"], changed["matches"])  # Only input-byte provenance differs.
        self.assertEqual(r["coverage"], changed["coverage"])
        self.assertEqual(r["coverage"]["exact_duplicate_rows"], 1)
        self.assertEqual(r["coverage"]["conflicting_fixture_keys_excluded"], 3)
        self.assertEqual([m["team1"] for m in r["matches"]], ["Demo Home"])

    def test_rejects_unknown_or_admin_score_and_bad_timestamps(self):
        for item in (record(status="awarded"), record(status="in_play", home_goals="", away_goals=""),
                     record(home_goals="-3"), record(round="0"), record(date="2024-12-01"),
                     record(kickoff_wat="24:00")):
            with self.subTest(item=item), self.assertRaises(ValueError):
                npfl.convert(csv_bytes(item), "2025-2026", "Synthetic")
        with self.assertRaises(ValueError):
            npfl.convert(csv_bytes(record()), "2024-2026", "Synthetic")
        with self.assertRaises(ValueError):
            npfl.convert(csv_bytes(record()), "2025-2026", "Synthetic", "https://example.org/x?token=fixture")

    def test_operator_cli_is_explicit_and_output_compatible(self):
        with tempfile.TemporaryDirectory() as d:
            path = Path(d) / "evidence.csv"
            path.write_bytes(csv_bytes(record()))
            args = [sys.executable, "import_npfl.py", "--csv", str(path),
                    "--season", "2025-2026", "--source", "Synthetic test"]
            denied = subprocess.run(args, cwd=ROOT, capture_output=True, text=True, timeout=4)
            self.assertEqual(denied.returncode, 2)
            self.assertEqual(denied.stdout, "")
            result = subprocess.check_output(args + ["--authorized-local-data"], cwd=ROOT,
                                             text=True, timeout=4)
            parsed = json.loads(result)
            self.assertEqual(parsed["coverage"]["recorded_final"], 1)
            self.assertEqual(parsed["source_zone"], "Africa/Lagos")
            self.assertTrue(parsed["source_archive"]["operator_provided"])
