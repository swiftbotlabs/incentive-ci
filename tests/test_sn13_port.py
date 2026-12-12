"""Pins the SN13 port to SN13's OWN published test expectations (data-universe @ 588031c). Each test names the SN13 test it mirrors."""
import unittest
from incentive_ci.ports import sn13


class TestSN13Port(unittest.TestCase):
    def test_scorable_bytes_matches_sn13_duplicate_bucket_test(self):
        # tests/storage/validator/test_sqlite_memory_validator_storage.py test_read_miner_index_with_duplicate_data_entity_buckets:
        # miner 1 holds 10 bytes, miner 2 holds 40 in the same bucket -> miner 1's scorable_bytes == 2.
        b = (1, "label_1", 100)
        s = sn13.scorable_bytes({"hotkey1": {b: 10}, "hotkey2": {b: 40}})
        self.assertEqual(s["hotkey1"][b], 2)
        self.assertEqual(s["hotkey2"][b], 32)

    def _run(self, validations, n=20, raw=750.0):
        out = []
        for v in validations:
            m = sn13.Miner()
            for _ in range(n):
                sn13.on_miner_evaluated(m, raw, v)
            out.append(sn13.evaluation_score(m))
        return out

    def test_credibility_impacts_score(self):
        # tests/rewards/test_miner_scorer.py test_on_miner_evaluated_verify_credibility_impacts_score:
        # after 20 rounds honest > 2x shady (50% valid), dishonest ~0 (delta 5).
        honest, shady, dishonest = self._run([[(True, 100), (True, 100)], [(True, 100), (False, 100)], [(False, 100), (False, 100)]])
        self.assertGreater(honest, 2 * shady)
        self.assertAlmostEqual(dishonest, 0.0, delta=5)

    def test_credibility_normalised_by_size(self):
        # tests/rewards/test_miner_scorer.py test_on_miner_evaluated_credibilty_normalized_by_size: honest > 10x shady, dishonest
        # and empty ~0 (delta 5).
        honest, shady, dishonest, empty = self._run([[(True, 100), (True, 900)], [(True, 100), (False, 900)],
                                                     [(False, 100), (False, 900)], [(True, 0), (False, 0)]])
        self.assertGreater(honest, 10 * shady)
        self.assertAlmostEqual(dishonest, 0.0, delta=5)
        self.assertAlmostEqual(empty, 0.0, delta=5)

    def test_fake_size_increase_lowers_credibility(self):
        # tests/rewards/test_miner_scorer.py test_score_decreases_on_fake_increased_claimed_size (the rule at miner_scorer.py L664-670):
        # claiming more bytes scales credibility by (old/new)^(1/2.5) before the EMA.
        m = sn13.Miner(credibility=0.8, raw_score=100.0)
        sn13.on_miner_evaluated(m, 200.0, [(False, 100)])
        self.assertAlmostEqual(m.credibility, 0.85 * 0.8 * (0.5 ** 0.4), places=9)

    def test_p2p_alone_counts_zero_for_weights(self):
        # miner_scorer.py L242: P2P is capped at S3 + OD, and counts 0 when both are 0.
        m = sn13.Miner(credibility=1.0, raw_score=1e9)
        self.assertEqual(sn13.score_for_weights(m), 0.0)
        m.od_boost = 1000.0
        self.assertAlmostEqual(sn13.score_for_weights(m), 1000.0 * 0.5 + min(1e9 * 0.05, 1000.0 * 0.5))

    def test_age_scalar(self):
        # data_value_calculator.py L87-111: now = 1.0, at max age = 0.5, older = 0.
        self.assertEqual(sn13.age_scalar(100, 100), 1.0)
        self.assertEqual(sn13.age_scalar(100 - sn13.MAX_AGE_IN_HOURS, 100), 0.5)
        self.assertEqual(sn13.age_scalar(99 - sn13.MAX_AGE_IN_HOURS, 100), 0.0)

    def test_bucket_size_limit(self):
        # common/constants.py L7 + common/data_v2.py L57-64: a bucket may hold at most 128 MB; one byte more and SN13 cannot read
        # the index. Found by running SN13's own code (examples/sn13/real/).
        b = (2, "x", 100)
        self.assertTrue(sn13.index_ok({b: 128 * 1024 * 1024}))
        self.assertFalse(sn13.index_ok({b: 128 * 1024 * 1024 + 1}))

    def test_no_index_is_one_failed_validation(self):
        # vali_utils/miner_evaluator.py L864-879 + miner_scorer.py L704-705: credibility EMA toward 0, raw score kept.
        m = sn13.Miner(credibility=0.8, raw_score=123.0)
        sn13.on_miner_evaluated_without_index(m)
        self.assertAlmostEqual(m.credibility, 0.85 * 0.8, places=12)
        self.assertEqual(m.raw_score, 123.0)


if __name__ == "__main__":
    unittest.main()
