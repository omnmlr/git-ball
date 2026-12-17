import unittest
from football_data import normalize_live, query


class ProviderStatusTests(unittest.TestCase):
    def test_only_explicit_states_and_no_guessed_score(self):
        fixture = {"id": 123, "homeTeam": {"name": "Home"}, "awayTeam": {"name": "Away"}, "status": "IN_PLAY"}
        result = normalize_live({"matches": [fixture, dict(fixture, status="TIMED")]})
        self.assertEqual(1, len(result))
        self.assertIsNone(result[0]["score"])
        self.assertEqual("IN_PLAY", result[0]["status"])

    def test_missing_token_stops_before_network(self):
        with self.assertRaises(ValueError):
            query("")
