"""The consensus step against what the Bittensor testnet paid (stored dumps, offline). See examples/testnet/README.md."""
import glob, importlib.util, json, os, unittest

from incentive_ci.consensus import yuma_lite

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "examples", "testnet")
spec = importlib.util.spec_from_file_location("testnet_compare", os.path.join(ROOT, "compare.py"))
cmp = importlib.util.module_from_spec(spec); spec.loader.exec_module(cmp)
load = lambda *p: json.load(open(os.path.join(ROOT, *p)))


class TestnetDumps(unittest.TestCase):
    def test_own_subnet_paid_epochs_match(self):
        for b in (8727999, 8728359):
            rc, out = cmp.compare(load("netuid-764", f"dump-{b}.json"))
            self.assertEqual(rc, 0, b); self.assertLess(out["plain"][0], 2e-5, b)

    def test_own_subnet_unpaid_epochs_are_unpaid_here_too(self):
        for b in (8726199, 8726559, 8726919, 8727279, 8727639):
            self.assertEqual(cmp.compare(load("netuid-764", f"dump-{b}.json"))[0], 3, b)

    def test_owner_majority_is_the_reason(self):
        d = load("netuid-764", "dump-8727999.json"); d["active"][d["owner_uid"]] = True
        self.assertEqual(cmp.compare(d)[0], 1)      # with the idle owner counted we would pay nobody, and the chain did pay

    def test_other_subnets_match(self):
        files = sorted(glob.glob(os.path.join(ROOT, "other-subnets", "*.json")))
        self.assertEqual(len(files), 11)
        for f in files:
            self.assertEqual(cmp.compare(json.load(open(f)))[0], 0, f)

    def test_the_default_is_the_form_that_matches_the_chain(self):
        rows, stakes = [{"a": 0.6, "b": 0.4}, {"a": 0.2, "b": 0.8}, {"a": 0.5, "b": 0.5}], [3.0, 2.0, 2.0]
        self.assertEqual(yuma_lite(rows, stakes), yuma_lite(rows, stakes, yuma3_consensus=False))
        self.assertNotEqual(yuma_lite(rows, stakes), yuma_lite(rows, stakes, yuma3_consensus=True))

    def test_normalised_form_misses_the_chain_on_504(self):
        out = cmp.compare(load("other-subnets", "netuid-504.json"))[1]
        self.assertLess(out["plain"][0], cmp.TOL); self.assertGreater(out["normalised"][0], cmp.TOL)


if __name__ == "__main__":
    unittest.main()
