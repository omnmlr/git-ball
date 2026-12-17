import math
import unittest
from datetime import date

from reliability import LABELS, aligned, paired_blocks, reliability


def g(day, season, home, away, score):
    return date(2024, 1 + season, day), season, home, away, *score


class ReliabilityTests(unittest.TestCase):
    def test_same_day_and_future_scores_cannot_change_a_prediction(self):
        prefix = [g(1, 0, "A", "B", (1, 0))]
        future = [g(4, 1, "A", "C", (2, 2))]
        a = prefix + [g(2, 1, "A", "B", (0, 0)), g(2, 1, "B", "C", (0, 2))] + future
        b = prefix + [g(2, 1, "A", "B", (7, 0)), g(2, 1, "B", "C", (1, 0)),
                      g(4, 1, "A", "C", (4, 0))]
        first, second = list(aligned(a)), list(aligned(reversed(b)))
        self.assertEqual([r[3] for r in first[:2]], [r[3] for r in second[:2]])
        for i in range(3):
            for distribution in first[i][3].values():
                self.assertTrue(all(math.isfinite(v) and 0 < v < 1 for v in distribution))
                self.assertAlmostEqual(1, sum(distribution))
        self.assertNotEqual(first[2][3], second[2][3])

    def test_bins_partition_forecasts_and_use_correct_outcomes(self):
        rows = [(date(2025, 1, 5), 1, 0, {LABELS[0]: (.70, .20, .10)}),
                (date(2025, 1, 6), 1, 2, {LABELS[0]: (.60, .20, .20)})]
        found = reliability(rows, LABELS[0])
        self.assertEqual(found["home"][0]["n"], 2)
        self.assertAlmostEqual(found["home"][0]["mean_p"], .65)
        self.assertAlmostEqual(found["home"][0]["observed"], .50)
        self.assertEqual(found["draw"][0]["observed"], 0)

    def test_paired_identical_models_have_zero_difference(self):
        same = (.45, .30, .25)
        rows = [(date(2025, 1, 5), 1, 0, {LABELS[0]: same, LABELS[1]: same}),
                (date(2025, 2, 5), 1, 2, {LABELS[0]: same, LABELS[1]: same}),
                (date(2025, 3, 5), 2, 1, {LABELS[0]: same, LABELS[1]: same})]
        a = paired_blocks(rows, LABELS[0], LABELS[1], repeats=30)
        self.assertEqual(a, paired_blocks(rows, LABELS[0], LABELS[1], repeats=30))
        self.assertEqual(a["blocks_per_season"], {"2023-24": 2, "2024-25": 1})
        self.assertEqual(a["log_loss"], {"difference": 0, "p025": 0, "p975": 0})
        self.assertEqual(a["brier"], {"difference": 0, "p025": 0, "p975": 0})
