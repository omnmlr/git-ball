from datetime import datetime, timedelta, timezone
from hashlib import sha256
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from analytics import player_compare as source, player_rollup as tool


class RollupTests(unittest.TestCase):
    def _patch(self, manager):
        manager.start()
        self.addCleanup(manager.stop)

    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        root = Path(temp.name)
        self.events = root / "events.json"
        self.players = root / "players.json"
        self.index = root / "player-rollup.json"
        self.at = datetime(2026, 12, 17, 21, tzinfo=timezone.utc)
        self.event_rows = [
            {"id": 1, "playerId": 1, "eventId": 8, "subEventId": 85,
             "matchPeriod": "1H", "matchId": 1, "tags": [{"id": 1801}]},
            {"id": 2, "playerId": 2, "eventId": 10, "subEventId": 100,
             "matchPeriod": "2H", "matchId": 1, "tags": [{"id": 101}]},
            {"id": 3, "playerId": 2, "eventId": 3, "subEventId": 35,
             "matchPeriod": "P", "matchId": 1, "tags": [{"id": 101}]},
        ]
        self.player_rows = [{"wyId": 1, "shortName": "P. García"}, {"wyId": 2, "shortName": "T. Leo"}]
        self.events.write_text(json.dumps(self.event_rows))
        self.players.write_text(json.dumps(self.player_rows))
        self._patch(patch.multiple(
            source, EVENT_DIGESTS={sha256(self.events.read_bytes()).hexdigest()},
            PLAYER_DIGESTS={sha256(self.players.read_bytes()).hexdigest()}))
        aggregate = source.aggregate_archive
        self._patch(patch.object(source, "aggregate_archive", side_effect=lambda events, players, **ignored:
                                       aggregate(events, players, coverage=(3, 1))))
        self.catalog = tool._catalog(*source.aggregate_archive(self.event_rows, self.player_rows))
        self._patch(patch.object(tool, "ROLLUP_SHA256", tool._digest(self.catalog)))

    def build(self):
        return tool.build_rollup(self.events, self.players, self.index, now=self.at)

    def test_compact_rollup_exact_comparison_and_provenance(self):
        self.assertEqual(self.build(), 2)
        compact = tool.load_rollup(self.index, now=self.at)
        report = compact.compare(("P. Garcia", "2"))
        direct = source.historical_report(source.compare(self.event_rows, self.player_rows, ["1", "2"]))
        stamp = report.pop("rollup_generated_at")
        self.assertEqual(stamp, "2026-12-17T21:00:00Z")
        self.assertEqual(report, direct)
        report["players"][0]["recorded_actions"] = -1
        self.assertEqual(compact.compare(["1", "2"])["players"][0]["recorded_actions"], 1)
        content = json.loads(self.index.read_text())["content"]
        self.assertEqual(set(content), {"archive", "aliases", "stats"})
        self.assertNotIn("matchId", self.index.read_text())
        self.assertNotIn("tags", content)
        self.assertEqual(report["snapshot"], "historical")

    def test_future_old_naive_or_noncanonical_generation_clock_rejected(self):
        self.build()
        with self.assertRaisesRegex(ValueError, "generation clock"):
            tool.load_rollup(self.index, now=self.at - timedelta(seconds=1))
        with self.assertRaisesRegex(ValueError, "timezone-aware"):
            tool.load_rollup(self.index, now=self.at.replace(tzinfo=None))
        payload = json.loads(self.index.read_text())
        for bad in ("2016-01-01T00:00:00Z", "2026-12-17T20:00:00+00:00"):
            payload["generated_at"] = bad
            self.index.write_text(json.dumps(payload))
            with self.assertRaises(ValueError):
                tool.load_rollup(self.index, now=self.at)

    def test_tampering_duplicate_fields_and_oversize_fail_closed(self):
        self.build()
        valid = self.index.read_text()
        payload = json.loads(valid)
        payload["content"]["stats"][0]["recorded_actions"] = 100
        self.index.write_text(json.dumps(payload))
        with self.assertRaisesRegex(ValueError, "pinned historical"):
            tool.load_rollup(self.index, now=self.at)
        self.index.write_text(valid.replace('"schema":', '"schema":"imposter","schema":'))
        with self.assertRaisesRegex(ValueError, "Duplicate"):
            tool.load_rollup(self.index, now=self.at)
        self.index.write_bytes(b" " * (tool.MAX_ROLLUP_BYTES + 1))
        with self.assertRaisesRegex(ValueError, "size limit"):
            tool.load_rollup(self.index, now=self.at)

    def test_bad_sources_cannot_overwrite_last_verified_rollup(self):
        self.build()
        valid = self.index.read_bytes()
        with self.assertRaisesRegex(ValueError, "distinct"):
            tool.build_rollup(self.events, self.players, self.events, now=self.at)
        self.events.write_text("[]")
        with self.assertRaisesRegex(ValueError, "pinned source"):
            self.build()
        self.assertEqual(self.index.read_bytes(), valid)

    def test_independent_operator_builds_same_stable_payload(self):
        self.build()
        first = json.loads(self.index.read_text())
        later = self.at + timedelta(seconds=30)
        tool.build_rollup(self.events, self.players, self.index, now=later)
        second = json.loads(self.index.read_text())
        self.assertEqual(first["content"], second["content"])
        self.assertNotEqual(first["generated_at"], second["generated_at"])
