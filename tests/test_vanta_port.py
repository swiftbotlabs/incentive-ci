"""The Vanta (SN8) port against Vanta's own published tests and its own documented rules.

Pinned to taoshidev/vanta-network @ afe9855 (MIT): the numbers below are theirs, from
tests/vali_tests/test_debt_based_scoring.py and tests/vali_tests/test_debt_ledger.py, read and reproduced here. Their code is never
imported or run; a port that stops matching these numbers is wrong.
"""
from __future__ import annotations

import unittest

from incentive_ci.ports import vanta
from incentive_ci.ports.vanta import Checkpoint, Order


class TestAgainstVantasOwnTests(unittest.TestCase):
    def test_penalty_reduces_needed_payout(self):
        """Their test_debt_based_scoring.py L509-562: one checkpoint, +5,000 realized and -1,000 unrealized, is owed 4,000 with no
        penalty and 2,000 at a 50% penalty, "approximately 2:1"."""
        no_penalty = [Checkpoint(realized_pnl=5000.0, unrealized_pnl=-1000.0, total_penalty=1.0)]
        with_penalty = [Checkpoint(realized_pnl=5000.0, unrealized_pnl=-1000.0, total_penalty=0.5)]
        self.assertAlmostEqual(vanta.payout_from_checkpoints(no_penalty), 4000.0)
        self.assertAlmostEqual(vanta.payout_from_checkpoints(with_penalty), 2000.0)
        self.assertAlmostEqual(vanta.payout_from_checkpoints(no_penalty) / vanta.payout_from_checkpoints(with_penalty), 2.0)

    def test_the_entity_week_is_this_weeks_cumulative_minus_the_prior_weeks(self):
        """Their test_debt_ledger.py L817-831 spells the weight setter's arithmetic out:
        ``max(0.0, through_this - through_prior)`` over the aggregated entity ledger."""
        week = [Checkpoint(realized_pnl=70.0)] + [Checkpoint() for _ in range(vanta.CHECKPOINTS_PER_WEEK - 1)]
        two_weeks = week + [Checkpoint(realized_pnl=140.0)] + [Checkpoint() for _ in range(vanta.CHECKPOINTS_PER_WEEK - 1)]
        self.assertAlmostEqual(vanta.entity_week_target(two_weeks, week=1), 70.0)
        self.assertAlmostEqual(vanta.entity_week_target(two_weeks, week=2), 140.0)

    def test_only_a_new_high_is_paid(self):
        """debt_based_scoring.py L236-239: "Only pays for incremental gains above the prior realized PnL high water mark ... not when
        recovering from drawdowns"."""
        up_then_down = [Checkpoint(realized_pnl=1000.0) for _ in range(10)] + [Checkpoint(realized_pnl=-1000.0) for _ in range(10)]
        self.assertAlmostEqual(vanta.payout_from_checkpoints(up_then_down), 10_000.0)
        recovered = up_then_down + [Checkpoint(realized_pnl=1000.0) for _ in range(10)]
        self.assertAlmostEqual(vanta.payout_from_checkpoints(recovered), 10_000.0, msg="recovering to the old high pays nothing")
        new_high = recovered + [Checkpoint(realized_pnl=500.0)]
        self.assertAlmostEqual(vanta.payout_from_checkpoints(new_high), 10_500.0)

    def test_fees_are_netted_before_the_high_water_mark(self):
        """L265-266: the mark is read on ``cumulative_realized - cumulative_fees_usd``."""
        with_fees = [Checkpoint(realized_pnl=1000.0, cumulative_fees_usd=250.0)]
        self.assertAlmostEqual(vanta.payout_from_checkpoints(with_fees), 750.0)


class TestTheOtherPayoutPath(unittest.TestCase):
    """generate_weekly_settlements, the per-order path for standard and pro hotkeys (debt_based_scoring.py L283-425)."""

    def test_a_penalty_scales_a_gain_and_never_a_loss(self):
        """L357-358: ``realized_pnl * order_penalty if realized_pnl > 0 else realized_pnl``."""
        gain_only, _, _ = vanta.weekly_settlement([Order(1000.0, 0.5)])
        self.assertAlmostEqual(gain_only, 500.0)
        mixed, _, _ = vanta.weekly_settlement([Order(1000.0, 0.5), Order(-400.0, 0.5)])
        self.assertAlmostEqual(mixed, 100.0, msg="the loss is taken in full, not halved")

    def test_the_open_loss_is_not_multiplied_by_the_penalty(self):
        """L383-390: ``unrealized_losses = min(0, unrealized_pnl)`` enters inside the gate, unscaled. This is the line the checkpoint
        path gets wrong, so the two paths disagree exactly here. The orders carry the penalty, so that a mutation which scales the
        open loss by it has something to bite on."""
        for penalty in (1.0, 0.5, 0.2, 0.01):
            payout, _, _ = vanta.weekly_settlement([Order(10_000.0, penalty)], unrealized_pnl=-5_000.0)
            self.assertAlmostEqual(payout, max(0.0, 10_000.0 * penalty - 5_000.0),
                                   msg="the gain is penalised, the open loss is not")
            checkpoint_path = vanta.payout_from_checkpoints(
                [Checkpoint(realized_pnl=10_000.0, total_penalty=1.0), Checkpoint(unrealized_pnl=-5_000.0, total_penalty=penalty)])
            self.assertAlmostEqual(checkpoint_path, 10_000.0 - 5_000.0 * penalty)

    def test_an_entity_week_is_never_negative(self):
        """weight_calculator_manager.py L623-625 clamps the week at zero, so a week whose cumulative total falls carries nothing into
        the next one. Without the clamp a bad week would be a debt against the following week's target."""
        week_one = [Checkpoint(realized_pnl=10_000.0)] + [Checkpoint() for _ in range(vanta.CHECKPOINTS_PER_WEEK - 1)]
        week_two = [Checkpoint() for _ in range(vanta.CHECKPOINTS_PER_WEEK - 1)] + [Checkpoint(unrealized_pnl=-5_000.0)]
        series = week_one + week_two
        self.assertAlmostEqual(vanta.entity_week_target(series, week=1), 10_000.0)
        self.assertAlmostEqual(vanta.entity_week_target(series, week=2), 0.0,
                               msg="the week the open loss appears is clamped to zero, not carried as a debt")

    def test_the_mark_advances_on_the_raw_balance(self):
        """L396: ``stretch_hwm_raw = max(stretch_hwm_raw, balance_raw + weekly_pnl_raw)`` - the RAW balance, not the penalised one, so
        a penalised week leaves a bar the miner must out-earn before it is paid again."""
        _, balance, hwm = vanta.weekly_settlement([Order(1000.0, 0.5)])
        self.assertAlmostEqual(balance, 1000.0)
        self.assertAlmostEqual(hwm, 1000.0)
        next_week, _, _ = vanta.weekly_settlement([Order(400.0, 1.0)], balance_before=balance, hwm_before=hwm)
        self.assertAlmostEqual(next_week, 400.0)


class TestTheEntityAggregation(unittest.TestCase):
    """debt_ledger_manager.py L1210-1245: a per-subaccount cumulative and a per-subaccount high-water mark."""

    def test_a_subaccount_below_its_mark_contributes_nothing(self):
        realized = vanta.entity_realized({"a": [1000.0, -1000.0, 500.0]})
        self.assertEqual(realized, [1000.0, 0.0, 0.0])

    def test_two_subaccounts_are_not_netted(self):
        """The winner's gross gain is paid and the loser contributes zero; its loss is charged to the collateral ledger instead
        (docs/entity_miner.md L159), which this port does not model."""
        realized = vanta.entity_realized({"long": [1000.0] * 4, "short": [-1000.0] * 4})
        self.assertEqual(realized, [1000.0] * 4)
        self.assertAlmostEqual(vanta.payout_from_checkpoints([Checkpoint(realized_pnl=x) for x in realized]), 4000.0)

    def test_the_same_trading_in_one_subaccount_is_paid_once(self):
        realized = vanta.entity_realized({"one": [1000.0, -1000.0, 1000.0, -1000.0]})
        self.assertAlmostEqual(vanta.payout_from_checkpoints([Checkpoint(realized_pnl=x) for x in realized]), 1000.0)


class TestWeights(unittest.TestCase):
    def test_weights_are_pro_rata_over_what_each_is_owed(self):
        """debt_based_scoring.py L931-935."""
        w = vanta.raw_weights({"a": 300.0, "b": 100.0, "c": 0.0})
        self.assertAlmostEqual(w["a"], 0.75)
        self.assertAlmostEqual(w["b"], 0.25)
        self.assertAlmostEqual(w["c"], 0.0)
        self.assertAlmostEqual(sum(w.values()), 1.0)

    def test_the_carry_only_ever_adds(self):
        """weight_calculator_manager.py L586, L634: an overpayment is never credited back."""
        self.assertAlmostEqual(vanta.underpayment_carry(1000.0, 400.0), 600.0)
        self.assertAlmostEqual(vanta.underpayment_carry(400.0, 1000.0), 0.0)


if __name__ == "__main__":
    unittest.main()
