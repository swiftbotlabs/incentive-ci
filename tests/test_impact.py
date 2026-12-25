"""incentive-ci impact on stored numbers, offline, with our copy of SN13's formula standing in for the scorer (examples/sn13/live/read_log.py)."""
import importlib.util, json, os, unittest

from incentive_ci import impact as I

R = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "examples"); K = os.path.join(R, "sn13-in-repo", "incentive_tests", "real_miners")
spec = importlib.util.spec_from_file_location("read_log", os.path.join(R, "sn13", "live", "read_log.py")); L = importlib.util.module_from_spec(spec); spec.loader.exec_module(L)
load = lambda n: json.load(open(os.path.join(K, n)))
DAY, NIGHT, EPOCH = load("ordinary-day.json"), load("padding-night.json"), load("ordinary-day.epoch.json")
score = lambda s, f=L.score: {u: f(m) for u, m in s["miners"].items()}


def no_cap(m):
    service = L.score({**m, "raw": 0}); return service + m["raw"] * L.SCALE * m["p2p_cred"] ** L.EXP


class Impact(unittest.TestCase):
    def test_no_change_moves_nothing(self):
        b = score(DAY); r = I.run(EPOCH, 227, b, dict(b)); self.assertLessEqual(r["off"], 2)
        for k in ("one", "every"): self.assertLess(max(abs(r[k].get(u, 0) - v) for u, v in r["base"].items()), 1e-6)

    def test_a_base_that_is_not_the_chains_gets_no_table(self):
        b = score(DAY); u = max(b, key=b.get); b[u] *= 3
        with self.assertRaises(I.NoTable): I.run(EPOCH, 227, b, b)

    def test_a_miner_the_change_favours_gains_in_both_answers(self):
        b = score(DAY); u = sorted(b, key=b.get)[100]; r = I.run(EPOCH, 227, b, {**b, u: b[u] * 2})
        self.assertGreater(r["every"][int(u)], 1.5 * r["base"][int(u)]); self.assertGreaterEqual(r["one"][int(u)], r["base"][int(u)])
        self.assertLess(r["one"][int(u)], r["every"][int(u)])           # one validator alone is clipped to the median of the others

    def test_the_cap_matters_on_the_bad_night_only(self):
        self.assertIn("**0.00% of this validator", I.weights_table(DAY, score(DAY), score(DAY, no_cap), "x"))
        t = I.weights_table(NIGHT, score(NIGHT), score(NIGHT, no_cap), "x"); self.assertIn("**14.84% of this validator", t); self.assertIn("not pay", t)

    def test_the_bad_night_names_nobody(self):
        self.assertEqual(sorted(NIGHT), ["miners", "time"]); self.assertNotIn("uid", I.weights_table(NIGHT, score(NIGHT), score(NIGHT, no_cap), "x"))


if __name__ == "__main__":
    unittest.main()
