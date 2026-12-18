"""The Synth port (incentive_ci/ports/synth.py) pinned to Synth's own published tests (mode-network/synth-subnet @769abfd:
tests/test_calculate_crps.py, tests/test_rewards.py), plus the CRPS formula against a brute-force pairwise sum. No Synth code runs here."""
import math
import unittest

import numpy as np

from incentive_ci.ports import synth as s

I24 = s.SCORING_INTERVALS


def crps_bruteforce(y, x):
    x = np.asarray(x, dtype=float)
    return float(np.mean(np.abs(x - y)) - 0.5 * np.mean(np.abs(x[:, None] - x[None, :])))


class CRPS(unittest.TestCase):
    def test_formula_matches_bruteforce(self):
        rng = np.random.default_rng(3)
        for n in (1, 2, 5, 100):
            x, y = rng.normal(size=n), float(rng.normal())
            self.assertAlmostEqual(s.crps_ensemble(y, x), crps_bruteforce(y, x), places=12)
            cols = rng.normal(size=(n, 7))
            ys = rng.normal(size=7)
            np.testing.assert_allclose(s.crps_columns(ys, cols), [crps_bruteforce(ys[t], cols[:, t]) for t in range(7)], atol=1e-12)

    # tests/test_calculate_crps.py (Synth), expected values copied verbatim
    def check(self, pred, real, expected):
        got = s.crps_for_miner(np.array(pred, dtype=float), np.array(real, dtype=float), 300, I24)
        self.assertTrue(math.isclose(got, expected, rel_tol=1e-12, abs_tol=1e-12), (got, expected))

    def test_synth_1(self):
        self.check([[90000, 91000, 92000], [90000, 91000, 92000]], [92600, 92500, 93500], 284.1200564488584)

    def test_synth_1_b(self):
        self.check([[900, 910, 920], [900, 910, 920]], [926, 925, 935], 284.1200564488584)

    def test_synth_zero(self):
        self.check([[50, 60, 70]], [50, 60, 70], 0)

    def test_synth_2(self):
        self.check([[90000, 91000, 92000, 92500, 92600]], [92600, 92500, 92600, 92500, 93500], 479.6904902048716)

    def test_synth_3(self):
        self.check([[50000, 51000, 52000]], [92600, 92500, 93500], 4737.272133130346)

    def test_synth_4(self):
        self.check([[50000, 51000, 52000], [10000, 70000, 50000], [90000, 70000, 50000]],
                   [105165.69445825, 105016.21888945, 105066.94377502], 13413.599141058676)

    def test_synth_5_gaps(self):
        self.check([[50, 60, 70, 80, 90, 100, 110, 120, 130]], [50, 60, np.nan, 80, 90, np.nan, np.nan, 120, 130], 0.0)

    def test_zero_price_rejects_the_answer(self):
        self.assertEqual(s.crps_for_miner(np.array([[1.0, 0.0, 2.0]]), np.array([1.0, 1.0, 1.0]), 300, I24), -1.0)
        self.assertEqual(s.score_answer(None, np.array([1.0, 1.0])), -1.0)


class Rewards(unittest.TestCase):
    # tests/test_rewards.py (Synth)
    def test_softmax_1(self):
        np.testing.assert_almost_equal(s.softmax(np.array([1000, 1500, 2000]), -0.001), [0.506, 0.307, 0.186], decimal=3)

    def test_softmax_2(self):
        np.testing.assert_almost_equal(s.softmax(np.array([1000, 1500, 2000, -1]), -0.001), [0.213, 0.129, 0.078, 0.58], decimal=3)

    def test_prompt_scores(self):
        sc, p95, low, _ = s.prompt_scores(np.array([1000, 1500, 2000, -1]))
        self.assertEqual(p95, 1950.0)
        self.assertEqual(low, 1000)
        self.assertTrue(np.array_equal(sc, [0, 500, 1000, 950]))

    def test_prompt_scores_only_one_miner(self):
        sc, p95, low, _ = s.prompt_scores(np.array([1000, -1, -1, -1]))
        self.assertEqual((p95, low), (1000, 1000))
        self.assertTrue(np.array_equal(sc, [0, 0, 0, 0]))

    def test_absurd_response_does_not_poison_the_fill(self):
        legit = [20.0, 22.0, 25.0, 28.0, 30.0, 33.0, 36.0, 40.0, 45.0, 50.0, 60.0]
        sc, p95, low, capped = s.prompt_scores(np.array(legit + [1e12, 1e12] + [-1.0]))
        self.assertTrue(min(legit) <= p95 <= max(legit))
        self.assertAlmostEqual(sc[-1], p95 - low)
        self.assertTrue(sc[11] == sc[12] > sc[-1])

    def test_outlier_clipped_ordinary_untouched(self):
        sc, _, low, capped = s.prompt_scores(np.array([30.0] * 10 + [150.0, 1e12, 1e30]))
        self.assertAlmostEqual(sc[10], 150.0 - low)
        self.assertAlmostEqual(sc[11], 300.0 - low)
        self.assertEqual(int(capped.sum()), 2)

    def test_capped_flag_aligned(self):
        _, _, _, capped = s.prompt_scores(np.array([10.0, 12.0, 1e9, -1.0, 11.0]))
        self.assertEqual(list(capped), [False, False, True, False, False])

    def test_zero_median(self):
        sc, p95, _, _ = s.prompt_scores(np.array([0.0, 0.0, 0.0, 5.0]))
        self.assertTrue(np.all(np.isfinite(sc)))
        self.assertAlmostEqual(p95, 4.25)


class Smoothing(unittest.TestCase):
    def rows(self):
        r = lambda t, m, v, a="BTC": dict(scored_time=t, miner_id=m, asset=a, prompt_score_v3=v, percentile95=50.0, lowest_score=10.0)
        return [r(0, 1, 5.0), r(1, 1, 7.0, "ETH"), r(1, 2, 1.0, "ETH")]

    def test_new_miner_backfilled_with_worst(self):
        out = s.backfill(self.rows())
        self.assertIn(dict(scored_time=0, miner_id=2, prompt_score_v3=40.0, asset="BTC"), out)
        self.assertEqual(len(out), 4)

    def test_weighted_mean_softmax(self):
        w, avg = s.smoothed_rewards(s.backfill(self.rows()), [1, 2])
        c = s.ASSET_COEFFICIENTS
        self.assertAlmostEqual(avg[1], (5.0 * c["BTC"] + 7.0 * c["ETH"]) / (c["BTC"] + c["ETH"]))
        self.assertAlmostEqual(avg[2], (40.0 * c["BTC"] + 1.0 * c["ETH"]) / (c["BTC"] + c["ETH"]))
        self.assertAlmostEqual(sum(w.values()), s.SMOOTHED_SCORE_COEFFICIENT)
        self.assertGreater(w[1], w[2])


if __name__ == "__main__":
    unittest.main()
