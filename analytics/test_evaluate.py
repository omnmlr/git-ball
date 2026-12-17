import datetime
import math
import unittest
from evaluate import distribution, evaluate, score


class ExperimentTests(unittest.TestCase):
    def test_symmetric_probabilities_and_proper_scoring(self):
        p = distribution(1.2, 1.2)
        self.assertAlmostEqual(sum(p), 1.0)
        self.assertAlmostEqual(p[0], p[2])
        self.assertEqual(score([1, 0, 0], 0), (0, 0))

    def test_earlier_same_day_result_does_not_change_later_daymate_forecast(self):
        day = datetime.date(2025, 8, 5)
        seed = [(day - datetime.timedelta(days=1), 0, 'B', 'C', 1, 1)]
        later = [(day, 1, 'C', 'A', 0, 0)]
        row1 = evaluate(seed + [(day, 1, 'A', 'B', 0, 4)] + later)
        row2 = evaluate(seed + [(day, 1, 'A', 'B', 4, 0)] + later)
        self.assertEqual(row1['2023-24'][1], row2['2023-24'][1])
        self.assertTrue(all(math.isfinite(v) for v in row1['2023-24'][1]))


if __name__ == '__main__':
    unittest.main()
