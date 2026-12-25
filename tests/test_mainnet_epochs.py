"""The published mainnet table, recomputed offline from the stored inputs (examples/mainnet/). A miss has to stay a miss."""
import gzip, json, os, unittest

from incentive_ci import epoch as E

H = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "examples", "mainnet")
LIST = json.load(open(os.path.join(H, "LIST.json")))["netuids"]
inputs = lambda n: json.load(gzip.open(os.path.join(H, "inputs", f"{n}.json.gz"), "rt"))
result = lambda n: json.load(open(os.path.join(H, "results", f"{n}.json")))


class MainnetEpochs(unittest.TestCase):
    def test_every_listed_subnet_has_its_published_result(self):
        for n in LIST:
            c, r = E.compare(inputs(n)), result(n)
            self.assertEqual(c["verdict"], r["verdict"], n); self.assertAlmostEqual(c["max_diff"], r["max_diff"], delta=1e-9, msg=n)

    def test_the_only_miss_is_51(self):
        self.assertEqual([n for n in LIST if result(n)["verdict"] != "match"], [51])

    def test_a_wrong_input_is_noticed(self):
        d = inputs(13); u = max(d["weights"], key=lambda i: d["stake"][int(i)]); d["stake"][int(u)] = 0      # the largest validator goes missing
        self.assertEqual(E.compare(d)["verdict"], "miss")

    def test_idle_and_small_validators_carry_no_stake(self):
        d = inputs(13); n = len(E.rows_and_stakes(d)[0]); u = int(next(i for i in d["weights"] if d["validator_permit"][int(i)] and int(i) != d["owner_uid"]))
        self.assertEqual(len(E.rows_and_stakes({**d, "last_update": [0 if i == u else x for i, x in enumerate(d["last_update"])]})[0]), n - 1)
        self.assertEqual(len(E.rows_and_stakes({**d, "stake": [1.0 if i == u else x for i, x in enumerate(d["stake"])]})[0]), n - 1)

    def test_no_vote_for_a_miner_newer_than_the_oldest_waiting_vote(self):
        d = inputs(13); v = max((i for i in d["weights"] if int(i) != d["owner_uid"]), key=lambda i: d["stake"][int(i)]); u = max(dict(map(tuple, d["weights"][v])), key=lambda j: j != d["owner_uid"])
        d["registered_at"][u] = d["last_update"][int(v)] - 10; d["waiting_since"] = {**d.get("waiting_since", {}), v: d["last_update"][int(v)] - 5}; share = lambda x: E.compare(x)["shares"].get(u, 0)
        self.assertGreater(share(d), 0); d["waiting_since"][v] = d["registered_at"][u]; self.assertEqual(share(d), 0)      # the largest validator's vote is gone, so is the median


if __name__ == "__main__":
    unittest.main()
