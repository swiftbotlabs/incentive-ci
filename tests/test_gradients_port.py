"""The Gradients (SN56) port against the subnet's own published numbers.

Pinned to rayonlabs/G.O.D @ bda7fa3: the shares below are the ones their own tests/validator/scoring/test_tournament_pools.py
names (`FIRST_SHARE, SECOND_SHARE, THIRD_SHARE = 0.85, 0.10, 0.05`, "the base shares, no bonus") and the properties their tests
assert. Their code is never imported or run.
"""
from __future__ import annotations

import unittest

from incentive_ci.ports import gradients as g


class TestTheirPublishedShares(unittest.TestCase):
    def test_the_base_shares_of_a_three_place_tournament(self):
        """Their test file's own constants: 0.85 / 0.10 / 0.05 under the legacy rule with no bonus."""
        split = g.pool_split(3, rule=g.LEGACY_PLACE_SHARES)
        self.assertAlmostEqual(split.first, 0.85)
        self.assertAlmostEqual(split.second, 0.10)
        self.assertAlmostEqual(split.third, 0.05)
        self.assertAlmostEqual(split.total(), 1.0)

    def test_a_pool_always_adds_up(self):
        """Their test_pools_sum_to_one_and_distributed_plus_undistributed_equal_the_total."""
        for paid in (1, 2, 3):
            for wins in (0, 1, 4, 9):
                for rule in (g.PLACE_SHARES, g.LEGACY_PLACE_SHARES):
                    split = g.pool_split(paid, g.BonusWins(second=wins, third=wins), rule)
                    self.assertAlmostEqual(split.total(), 1.0, places=12, msg=f"{paid=} {wins=} {rule.paid_ranks=}")

    def test_an_unfilled_place_leaves_its_share_undistributed(self):
        """Their test asserts `undistributed == pools[TEXT] * THIRD_SHARE` when the third place is unfilled: here the same thing,
        from the other end - two filled places of a three-place rule pay 0.85 and 0.10, and the rest is undistributed."""
        weights = g.tournament_weights({"a": 1, "b": 2}, rule=g.LEGACY_PLACE_SHARES)
        self.assertAlmostEqual(weights["a"] + weights["b"], 1.0)
        weights3 = g.tournament_weights({"a": 1, "b": 2, "c": 3}, rule=g.LEGACY_PLACE_SHARES)
        self.assertAlmostEqual(weights3["a"], 0.85)
        self.assertAlmostEqual(weights3["b"], 0.10)
        self.assertAlmostEqual(weights3["c"], 0.05)

    def test_a_position_outside_the_paid_places_is_paid_nothing(self):
        weights = g.tournament_weights({"a": 1, "b": 2, "c": 3, "d": 4}, rule=g.PLACE_SHARES)
        self.assertNotIn("c", weights)
        self.assertNotIn("d", weights)
        self.assertAlmostEqual(sum(weights.values()), 1.0)


class TestTheLadder(unittest.TestCase):
    def test_second_place_earns_a_bonus_per_task_won_against_the_boss(self):
        """constants.py L87-89: base 0.05, 0.05 a win, capped at 0.25 (reached at 4 wins)."""
        shares = [g.pool_split(2, g.BonusWins(second=w), g.PLACE_SHARES).second for w in range(7)]
        self.assertEqual([round(s, 10) for s in shares], [0.05, 0.10, 0.15, 0.20, 0.25, 0.25, 0.25])

    def test_the_bonus_comes_out_of_first(self):
        split = g.pool_split(2, g.BonusWins(second=4), g.PLACE_SHARES)
        self.assertAlmostEqual(split.first, 0.75)
        self.assertAlmostEqual(split.total(), 1.0)

    def test_a_win_on_an_affine_task_earns_the_prize_and_no_ordinary_bonus(self):
        """tournaments.py L353-358: under a rule with the prize, an Affine win is not an ordinary win."""
        split = g.pool_split(2, g.BonusWins(second=3, second_affine=2, affine_prizes={"b": 2}), g.PLACE_SHARES)
        self.assertAlmostEqual(split.second, 0.10)       # 3 wins, 2 of them Affine -> one ordinary bonus
        self.assertAlmostEqual(split.prizes["b"], 0.20)
        self.assertAlmostEqual(split.total(), 1.0)

    def test_prizes_are_scaled_down_rather_than_making_first_negative(self):
        """tournaments.py L374-390."""
        split = g.pool_split(2, g.BonusWins(second=4, affine_prizes={"x": 20}), g.PLACE_SHARES)
        self.assertAlmostEqual(split.first, 0.0)
        self.assertAlmostEqual(split.prizes["x"], 0.75)
        self.assertAlmostEqual(split.total(), 1.0)

    def test_a_miner_that_won_no_round_is_paid_for_an_affine_task(self):
        """boss_head_to_heads.py L19-20: a top scorer outside the top three gets a row of its own, and the prize follows the miner.
        Four of them leave the champion 0.55 and the runner-up 0.05."""
        weights = g.tournament_weights({"champ": 1, "second": 2},
                                       g.BonusWins(affine_prizes={"specialist": 4}), g.PLACE_SHARES)
        self.assertAlmostEqual(weights["specialist"], 0.40)
        self.assertAlmostEqual(weights["champ"], 0.55)
        self.assertAlmostEqual(weights["second"], 0.05)
        self.assertAlmostEqual(sum(weights.values()), 1.0)

    def test_coming_second_does_not_yet_pay_more_than_winning(self):
        """A champion is not paid its own Affine prizes (boss_head_to_heads.py L20-21), so holding enough of them would make second
        place worth more. It takes 8 prizes in one tournament, and a tournament plays one task per round plus the boss round's.
        This test fails the day the ladder makes it reachable."""
        champion = g.pool_split(2, g.BonusWins(), g.PLACE_SHARES).first
        for k in range(0, 8):
            split = g.pool_split(2, g.BonusWins(second=4, affine_prizes={"me": k}), g.PLACE_SHARES)
            runner_up = split.second + split.prizes.get("me", 0.0)
            self.assertLessEqual(runner_up, champion + 1e-9, msg=f"second pays more than first at {k} prizes")

    def test_a_hotkey_holding_two_positions_is_paid_both(self):
        """tournaments.py L659-665: summed by hotkey, never deduplicated and reindexed."""
        weights = g.tournament_weights({"same": 1, "same#2": 2}, rule=g.PLACE_SHARES)
        one = g.tournament_weights({"same": 1, "other": 2}, rule=g.PLACE_SHARES)
        self.assertAlmostEqual(weights["same"] + weights["same#2"], one["same"] + one["other"])


class TestTheVector(unittest.TestCase):
    POOLS = {"text": 0.3, "quant": 0.4, "image": 0.3}
    BURN = "5Burn"

    def _vector(self, **kwargs):
        pool_weights = {t: g.tournament_weights({"champ": 1, "second": 2, "third": 3}, rule=g.LEGACY_PLACE_SHARES)
                        for t in self.POOLS}
        args = dict(pools=self.POOLS, pool_weights=pool_weights, participants=[], burn_weight=0.0,
                    registered=["champ", "second", "third", self.BURN], burn_hotkey=self.BURN)
        args.update(kwargs)
        return g.node_weights(**args)

    def test_a_champion_is_paid_the_first_place_share_of_every_pool(self):
        """Their test_a_real_champion_is_paid_the_first_place_share_of_the_base_pool_in_every_type."""
        r = self._vector()
        self.assertAlmostEqual(r.weights["champ"], 0.85)
        self.assertAlmostEqual(r.weights["second"], 0.10)
        self.assertAlmostEqual(r.weights["third"], 0.05)
        self.assertAlmostEqual(sum(r.weights.values()), 1.0)

    def test_participation_is_paid_and_the_pools_are_scaled_for_it(self):
        r = self._vector(participants=["champ", "second"], registered=["champ", "second", "third", self.BURN])
        self.assertAlmostEqual(sum(r.weights.values()), 1.0)
        self.assertAlmostEqual(r.weights["champ"], 0.85 * (1 - 2 * g.TOURNAMENT_PARTICIPATION_WEIGHT)
                               + g.TOURNAMENT_PARTICIPATION_WEIGHT)

    def test_an_unregistered_participant_leaves_its_weight_to_the_burn(self):
        r = self._vector(participants=["champ", "ghost"])
        self.assertAlmostEqual(sum(r.weights.values()), 1.0)
        self.assertGreaterEqual(r.weights[self.BURN], g.TOURNAMENT_PARTICIPATION_WEIGHT)

    def test_an_unfilled_place_goes_to_the_burn_not_to_the_miners(self):
        """weights.py L318-330: undistributed weight is burned. Two filled places of a three-place rule leave nothing here, so the
        test uses a pool whose shares do not add up."""
        r = self._vector(pool_weights={t: {"champ": 0.85} for t in self.POOLS})
        self.assertAlmostEqual(r.weights["champ"], 0.85)
        self.assertAlmostEqual(r.weights[self.BURN], 0.15)
        self.assertAlmostEqual(sum(r.weights.values()), 1.0)

    def test_a_vector_that_does_not_add_up_is_refused(self):
        """weights.py L339-347: the validator raises rather than submit, because the chain would normalise a short vector and hand
        the burn share to the miners."""
        with self.assertRaises(ValueError):
            g.node_weights(pools={"text": 0.5}, pool_weights={"text": {"a": 1.0}}, participants=[],
                           registered=["a"], burn_hotkey="5Burn", burn_weight=0.5)


if __name__ == "__main__":
    unittest.main()
