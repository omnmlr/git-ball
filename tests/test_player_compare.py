import contextlib
from hashlib import sha256
import io
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from analytics import player_compare as tool


def e(i, p, kind=8, sub=85, tags=(), period="1H", match=1):
    return {"id": i, "playerId": p, "eventId": kind, "subEventId": sub,
            "matchPeriod": period, "matchId": match, "tags": [{"id": n} for n in tags]}


PLAYERS = [{"wyId": 1, "firstName": "Player", "lastName": r"Garc\u00eda", "shortName": r"P. Garc\u00eda"},
           {"wyId": 2, "firstName": "Other", "lastName": "One", "shortName": "O. One"}]
EVENTS = [e(1, 1, tags=(1801, 301)), e(2, 1, tags=(1802,)),
          e(3, 1, tags=(1801, 1802)), e(4, 1), e(5, 1, kind=3, sub=35, tags=(101,), period="E2"),
          e(6, 1, kind=3, sub=35, tags=(101,), period="P"),
          e(7, 1, kind=10, sub=100, tags=(101, 102)), e(8, 2, tags=(1801,)),
          e(9, 1, kind=6, sub="", match=2), e(10, 0, kind=1)]
COVERAGE = (len(EVENTS), 2)


class PlayerCompare(unittest.TestCase):
    def test_exact_names_and_explicit_denominators(self):
        left, right = tool.compare(EVENTS, PLAYERS, ("P. Garcia", "2"), coverage=COVERAGE)
        self.assertEqual(left["player"], "P. García")
        self.assertEqual(left["matches_with_recorded_actions"], 2)
        self.assertEqual(left["pass_actions"], 4)
        self.assertEqual(left["passes_with_accuracy_tag"], 2)
        self.assertEqual(left["pass_accuracy_percent"], 50.0)
        self.assertEqual(left["shot_actions"], 2)
        self.assertEqual(left["goal_tags_excluding_own_goals"], 1)
        self.assertEqual(left["assist_tags"], 1)
        self.assertEqual(right["pass_accuracy_percent"], 100.0)
        self.assertNotIn("per90", left)

    def test_reject_duplicate_event_incomplete_coverage_and_unknown(self):
        for bad, coverage in [(EVENTS[:-1] + [EVENTS[0]], COVERAGE),
                              (EVENTS[:-1], COVERAGE), (EVENTS, (len(EVENTS), 1))]:
            with self.assertRaises(ValueError):
                tool.compare(bad, PLAYERS, ("1", "2"), coverage=coverage)
        for selectors in [("missing", "1"), ("1", "P. García"), ("0", "1")]:
            with self.assertRaises(ValueError):
                tool.compare(EVENTS, PLAYERS, selectors, coverage=COVERAGE)

    def test_ambiguous_and_no_tag_is_not_zero_accuracy(self):
        ambiguous = [PLAYERS[0], {**PLAYERS[1], "lastName": "Garcia"}]
        with self.assertRaisesRegex(ValueError, "Ambiguous"):
            tool.compare(EVENTS, ambiguous, ("Garcia", "2"), coverage=COVERAGE)
        rows = tool.compare([e(1, 1), e(2, 2)], PLAYERS, ("1", "2"), coverage=(2, 1))
        self.assertIsNone(rows[0]["pass_accuracy_percent"])

    def test_file_pins_and_cli_attribution(self):
        with tempfile.TemporaryDirectory() as tmp:
            events, players = Path(tmp) / "events.json", Path(tmp) / "players.json"
            events.write_text(json.dumps(EVENTS), encoding="utf-8")
            players.write_text(json.dumps(PLAYERS), encoding="utf-8")
            epin = sha256(events.read_bytes()).hexdigest()
            ppin = sha256(players.read_bytes()).hexdigest()
            with self.assertRaisesRegex(ValueError, "size limit"):
                tool.load_pinned(events, 2, {epin})
            with self.assertRaisesRegex(ValueError, "pinned source"):
                tool.load_pinned(players, 10000, {epin})
            with patch.multiple(tool, EVENT_DIGESTS={epin}, PLAYER_DIGESTS={ppin}), patch.object(
                tool, "compare", wraps=lambda a,b,c: compare(a,b,c, coverage=COVERAGE)
            ), contextlib.redirect_stdout(io.StringIO()) as out:
                self.assertEqual(tool.main(["--events", str(events), "--players", str(players), "1", "2"]), 0)
            report = json.loads(out.getvalue())
            self.assertEqual(report["snapshot"], "historical")
            self.assertEqual(report["sources"]["license"], "https://creativecommons.org/licenses/by/4.0/")
            self.assertEqual(len(report["players"]), 2)


compare = tool.compare
