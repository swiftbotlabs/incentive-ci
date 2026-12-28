"""The rules themselves, one test per rule the mutation catalogue can break. Run: incentive-ci run examples/vanta

The strategy suite beside this file asks whom the rule pays; this one pins the arithmetic each strategy rests on, so that a careless
commit to any single line of Vanta's payout code fails here rather than quietly changing who earns. Every citation is to
taoshidev/vanta-network @ afe9855, and tests/test_vanta_port.py pins the same port to the subnet's OWN published numbers.
"""
import pytest

pytest.importorskip("incentive_ci", reason="optional: pip install incentive-ci")

from incentive_ci.adapters.vanta import Vanta  # noqa: E402
from incentive_ci.ports import vanta as port  # noqa: E402
from incentive_ci.ports.vanta import Checkpoint, Order  # noqa: E402


def test_only_a_new_high_is_paid():
    """debt_based_scoring.py L261-270. Guards vanta:no_hwm_gate."""
    up_down = [Checkpoint(realized_pnl=1_000.0)] * 10 + [Checkpoint(realized_pnl=-1_000.0)] * 10
    assert port.payout_from_checkpoints(up_down) == pytest.approx(10_000.0)
    assert port.payout_from_checkpoints(up_down + [Checkpoint(realized_pnl=1_000.0)] * 10) == pytest.approx(10_000.0)


def test_fees_come_off_before_the_mark():
    """L265-266: the mark is read on realized PnL minus cumulative fees. Guards vanta:no_fee_netting."""
    assert port.payout_from_checkpoints([Checkpoint(realized_pnl=1_000.0, cumulative_fees_usd=250.0)]) == pytest.approx(750.0)


def test_a_penalty_scales_a_gain_and_not_a_loss():
    """L357-358. Guards vanta:penalise_losses_too: under it the loss would be scaled down and the week would pay more."""
    payout, _, _ = port.weekly_settlement([Order(10_000.0, 0.5), Order(-4_000.0, 0.5)])
    assert payout == pytest.approx(1_000.0)


def test_an_open_loss_is_not_scaled_by_the_penalty():
    """L383-390. Guards vanta:penalise_the_open_loss: under it a heavier penalty would shrink the deduction."""
    payout, _, _ = port.weekly_settlement([Order(10_000.0, 0.2)], unrealized_pnl=-1_000.0)
    assert payout == pytest.approx(1_000.0)


# Vanta tracks the mark on the RAW balance (L396) and the payout on the penalised one, but with losses unpenalised the two are the
# same arithmetic in this port: payout = (balance - mark) + this week's penalised PnL, and the gap between balance and mark is the
# drawdown either way. The difference only appears with the per-stretch escrow this port does not model, so there is no test here and
# no mutation for it. Said out loud because an equivalent mutant that nobody notices is how a catalogue starts lying.

def test_an_entity_week_is_never_negative():
    """weight_calculator_manager.py L623-625. Guards vanta:no_week_clamp. The clamp cannot bind on a real entity series, because the
    aggregate never falls (debt_ledger_manager.py L1217-1242), so it is pinned here on the function itself."""
    series = ([Checkpoint(realized_pnl=10_000.0)] + [Checkpoint() for _ in range(port.CHECKPOINTS_PER_WEEK - 1)]
              + [Checkpoint() for _ in range(port.CHECKPOINTS_PER_WEEK - 1)] + [Checkpoint(unrealized_pnl=-5_000.0)])
    assert port.entity_week_target(series, week=2) == pytest.approx(0.0)


def test_a_subaccount_keeps_its_own_mark():
    """debt_ledger_manager.py L1216-1219. Guards vanta:subaccount_mark_resets."""
    assert port.entity_realized({"a": [1_000.0, -1_000.0, 500.0]}) == [1_000.0, 0.0, 0.0]


def test_the_carry_only_ever_adds():
    """weight_calculator_manager.py L586, L634. Guards vanta:carry_credits_overpayment: an overpayment is never credited back."""
    assert port.underpayment_carry(400.0, 1_000.0) == pytest.approx(0.0)


def test_weight_is_what_you_are_owed_over_what_everyone_is_owed():
    """debt_based_scoring.py L931-935: pro rata, so an inflated target does take weight from the rest."""
    w = port.raw_weights({"a": 300.0, "b": 100.0})
    assert w["a"] == pytest.approx(0.75) and w["b"] == pytest.approx(0.25)


def test_the_adapter_charges_what_the_subnet_charges():
    """The strategy suite's own guard: a hedged pair must pay for the subaccounts it burns, or its numbers mean nothing."""
    sn = Vanta()
    from incentive_ci.adapters.vanta import Hedged, Honest
    sn.weights({"honest": Honest(), "hedged": Hedged()}, epochs=28)
    assert sn.slashed_usd["hedged"] > 0.0
    assert sn.spent_theta["hedged"] > sn.spent_theta["honest"]
