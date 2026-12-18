"""Exercise real user-facing snapshot entry points across calendar midnight."""
import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest


ROOT = Path(__file__).resolve().parents[1]
RANGE = {"date_from": "2025-08-16", "date_to": "2025-08-17"}


class SourceDateParity(unittest.TestCase):
    def run_backends(self, rows, *, now, source, viewer):
        with TemporaryDirectory() as tmp:
            fixture = Path(tmp) / "archive.json"
            fixture.write_text(json.dumps({"matches": rows}), encoding="utf-8")
            common = ["--data", str(fixture), "--source", "Synthetic calendar fixture",
                      "--source-zone", source, "--timezone", viewer]
            def run(entry, *args, stdin=""):
                return subprocess.run([sys.executable, str(ROOT / entry), *common, *args],
                                      cwd=ROOT, input=stdin, capture_output=True, text=True,
                                      encoding="utf-8", check=True, timeout=5).stdout
            first = run("gitball.py", "--now", now, "--ask", "Results on 2025-08-16")
            last = run("gitball.py", "--now", now, "--ask", "Results on 2025-08-17")
            packets = [{"jsonrpc":"2.0", "id":1, "method":"initialize",
                        "params":{"protocolVersion":"2025-11-25"}},
                       {"jsonrpc":"2.0", "method":"notifications/initialized"}]
            packets.extend({"jsonrpc":"2.0", "id":i, "method":"tools/call",
                            "params":{"name":name, "arguments":RANGE}}
                           for i, name in enumerate(("find_results", "find_fixtures"), 2))
            output = run("gitball_mcp.py", "--as-of", now, "--synthetic",
                         stdin="".join(json.dumps(row) + "\n" for row in packets))
            replies = [json.loads(row)["result"] for row in output.splitlines()][1:]
            for result in replies:
                self.assertEqual(json.loads(result["content"][0]["text"]),
                                 result["structuredContent"])
                self.assertFalse(result["structuredContent"]["live"])
            return first, last, *(r["structuredContent"]["items"] for r in replies)

    def test_later_viewer_day_does_not_reveal_future_source_score(self):
        first, last, results, fixtures = self.run_backends([
            {"date":"2025-08-16", "team1":"West City", "team2":"West Rovers", "score":[1,0]},
            {"date":"2025-08-17", "team1":"Tomorrow FC", "team2":"Future United", "score":[8,9]},
            {"date":"2025-08-16", "team1":"Calendar FC", "team2":"Coast United"},
        ], now="2025-08-17T01:00:00Z", source="America/Los_Angeles", viewer="Africa/Lagos")
        self.assertIn("West City 1–0 West Rovers", first)
        self.assertNotIn("Tomorrow FC", last)
        self.assertIn("snapshot, not live", last)
        self.assertEqual([(x["home"], x["date_basis"]) for x in results], [("West City","source_date")])
        self.assertEqual([(x["home"], x["status"]) for x in fixtures], [("Calendar FC","scheduled_snapshot")])

    def test_earlier_viewer_day_keeps_known_source_score_and_timed_cutoff(self):
        first, last, results, fixtures = self.run_backends([
            {"date":"2025-08-17", "team1":"East City", "team2":"East Rovers", "score":[2,1]},
            {"date":"2025-08-17", "time":"20:00", "team1":"Later FC", "team2":"Later United", "score":[7,8]},
            {"date":"2025-08-16", "team1":"Calendar FC", "team2":"Coast United"},
        ], now="2025-08-17T01:00:00Z", source="Asia/Tokyo", viewer="America/Los_Angeles")
        self.assertNotIn("Later FC", first+last)
        self.assertIn("East City 2–1 East Rovers", last)
        self.assertEqual([(x["home"], x["date_basis"]) for x in results], [("East City","source_date")])
        self.assertEqual([(x["home"], x["status"]) for x in fixtures], [("Calendar FC","past_kickoff_unconfirmed")])


if __name__ == "__main__":
    unittest.main()
