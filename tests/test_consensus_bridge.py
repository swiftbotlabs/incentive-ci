"""Yuma-lite vs bactensor/yuma-simulation (Yuma 3) on the same weight rows. Skipped when yuma-simulation (and torch) are not installed:
pip install yuma-simulation==0.1.1 torch   (Python 3.11-3.12), or put its src on PYTHONPATH."""
import random
import unittest

from incentive_ci.consensus import yuma_lite

try:
    from incentive_ci.consensus import yuma_simulation
    import yuma_simulation as _ys  # noqa: F401
    import torch  # noqa: F401
    HAVE = True
except Exception:
    HAVE = False


def rows(validators, miners=64, seed=1):
    rnd = random.Random(seed)
    out = []
    for _ in range(validators):
        w = {f"m{i}": rnd.random() ** 3 for i in range(miners)}
        t = sum(w.values())
        out.append({k: v / t for k, v in w.items()})
    return out


@unittest.skipUnless(HAVE, "yuma-simulation + torch not installed")
class Bridge(unittest.TestCase):
    def test_lite_with_yuma3_consensus_matches_yuma3(self):
        for v in (1, 2, 3, 8):
            for stakes in ([1.0] * v, [float(i + 1) for i in range(v)]):
                r = rows(v)
                a, b = yuma_lite(r, stakes, yuma3_consensus=True), yuma_simulation(r, stakes, "Yuma3")
                self.assertLess(max(abs(a[k] - b[k]) for k in a), 1e-6, f"{v} validators, stakes {stakes}")

    def test_default_lite_matches_yuma3(self):
        r = rows(8, seed=2)
        a, b = yuma_lite(r, [1.0] * 8), yuma_simulation(r, [1.0] * 8, "Yuma3")
        self.assertLess(max(abs(a[k] - b[k]) for k in a), 1e-6)

    def test_plain_median_is_not_enough(self):
        """Positive control: without Yuma 3's consensus normalisation the gap is visible, so the first test is not vacuous."""
        r = rows(2)
        a, b = yuma_lite(r, [1.0, 1.0], yuma3_consensus=False), yuma_simulation(r, [1.0, 1.0], "Yuma3")
        self.assertGreater(sum(abs(a[k] - b[k]) for k in a), 0.01)


if __name__ == "__main__":
    unittest.main()
