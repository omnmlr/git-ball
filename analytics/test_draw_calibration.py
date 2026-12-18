import unittest

import draw_calibration as audit


class DrawCalibrationTests(unittest.TestCase):
    def test_rescales_draw_only(self):
        h, d, a = audit.adjust((0.5, 0.25, 0.25), 2)
        self.assertAlmostEqual(h + d + a, 1)
        self.assertAlmostEqual(d, 0.4)
        self.assertAlmostEqual(h / a, 2)

    def test_fit_matches_mean_and_rejects_separated_samples(self):
        rows = [(1, 1, (0.5, 0.25, 0.25)), (1, 0, (0.3, 0.4, 0.3))]
        scale = audit.fit_scale(rows)
        self.assertGreater(scale, 1)
        self.assertAlmostEqual(audit.summarize(rows, scale)["draw_probability"], 0.5)
        with self.assertRaises(ValueError):
            audit.fit_scale(rows[:1])

    def test_test_outcomes_never_change_fitted_intercept(self):
        p = (0.5, 0.25, 0.25)
        prefix = [(0, 1, p), (1, 1, p), (1, 0, p)]
        r1 = audit.report(prefix + [(2, 1, p), (3, 0, p)])
        r2 = audit.report(prefix + [(2, 2, p), (3, 2, p)])
        self.assertEqual(r1["frozen_draw_odds_multiplier"], r2["frozen_draw_odds_multiplier"])
        self.assertEqual(r1["fit_n"], 2)
        self.assertEqual(r1["test_only"]["pooled"]["adjusted"]["n"], 2)
        self.assertNotEqual(r1["test_only"]["pooled"], r2["test_only"]["pooled"])


if __name__ == "__main__":
    unittest.main()
