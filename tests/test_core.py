import unittest

from incentive_ci.consensus import yuma_lite
from incentive_ci.core import Economics, normalise


class TestCore(unittest.TestCase):
    def test_identical_validators_give_normalised_weights(self):
        row = normalise({"a": 3.0, "b": 1.0})
        self.assertEqual(yuma_lite([row, row, row], [1, 1, 1], yuma3_consensus=False), {"a": 0.75, "b": 0.25})
        out = yuma_lite([row, row, row], [1, 1, 1])            # Yuma 3 quantises consensus to 1/65535
        self.assertAlmostEqual(out["a"], 0.75, places=4)

    def test_outlier_validator_is_clipped_to_the_stake_median(self):
        honest = {"a": 0.5, "b": 0.5}
        colluder = {"a": 0.0, "b": 1.0}         # one small validator pushes b
        out = yuma_lite([honest, honest, colluder], [10, 10, 1])
        self.assertAlmostEqual(out["a"], 0.5 * 20 / (0.5 * 20 + 0.5 * 21), places=9)
        self.assertLess(out["b"], 0.52)

    def test_economics(self):
        e = Economics(miner_tao_per_day=100.0, registration_tao=1.0)
        self.assertEqual(e.tao_per_day(0.01), 1.0)
        self.assertEqual(e.payback_days(0.01), 1.0)
        self.assertIsNone(e.payback_days(0.0))


if __name__ == "__main__":
    unittest.main()
