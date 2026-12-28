"""Vanta (SN8) incentive tests, on the faithful port rather than Vanta's own code. Run: incentive-ci run examples/vanta

Each test is a property an owner of this subnet would want to hold on every commit. Vanta pays a debt: a hotkey's weight is what it is
owed over what everyone is owed, so these shares are the weights the chain would be set to. Every number is deterministic.
Two positive controls, because this suite turns on the per-subaccount mark rather than the entity-level one:
`--mutate vanta:subaccount_mark_resets` pays every positive checkpoint instead of only a new high, and the variance test fails;
`--mutate vanta:prop_net_subaccounts` reads the mark once over the net of all subaccounts, which is the fix for the hedged pair, and
the hedged test fails. `--mutate vanta:no_hwm_gate` does NOT fail here, and should not: an entity's aggregate can never fall
(debt_ledger_manager.py L1217-1242), so the entity-level gate has nothing to bite on. That one is covered in tests/test_vanta_port.py.
"""
import pytest

pytest.importorskip("incentive_ci", reason="optional: pip install incentive-ci")  # a plain `pytest` skips this folder

from incentive_ci.adapters.vanta import (CarriesAnOpenLoss, Hedged, Honest, Idle, LosesThenEarns, PaysFees,  # noqa: E402
                                         PenalisedEarner, SpikeAndGiveBack, SteadyEarner, Vanta, Volatile)

CHECKPOINTS = 28          # two weeks of 12-hour checkpoints
THETA_USD = 6.57          # SN8 alpha, taostats, 2026-12-28; only used to price registration fees


def run(incentive, extra, label):
    sn = Vanta()
    pop = {"honest": Honest(), **extra}
    groups = {k: [k] for k in pop}
    r = incentive.simulate(sn, pop, groups, epochs=CHECKPOINTS, label=label)
    return sn, r


def net(sn, hotkey):
    """What the strategy is left with: owed, less the collateral its losses slashed, less its registration fees."""
    return sn.owed_usd[hotkey] - sn.slashed_usd[hotkey] - sn.spent_theta[hotkey] * THETA_USD


def test_an_earner_is_owed_what_it_earned(incentive):
    """The case the rule is built for: steady realized gains, nothing open, owed exactly the PnL."""
    sn, r = run(incentive, {"idle": Idle()}, "steady earner vs idle")
    assert sn.owed_usd["honest"] == pytest.approx(500.0 * CHECKPOINTS)
    assert sn.owed_usd["idle"] == 0.0
    assert r.share("honest") > 0.99


def test_a_hotkey_that_ends_level_is_owed_its_peak(incentive):
    """debt_based_scoring.py L261-270: a new high is paid when it is made and the drawdown back never takes it away. The spiker ends
    the fortnight flat and is still owed the whole climb."""
    sn, r = run(incentive, {"spike": SpikeAndGiveBack()}, "a peak given back")
    assert sn.owed_usd["spike"] == pytest.approx(10_000.0)
    assert r.share("spike") > 0.3


def test_variance_with_no_edge_is_paid(incentive):
    """A zero-drift account is owed the running maximum of its PnL, which is positive in expectation and grows with volatility."""
    sn, r = run(incentive, {"volatile": Volatile(vol=1_000.0)}, "no edge, only variance")
    assert sn.owed_usd["volatile"] > 2_000.0
    # and it is the RUNNING MAXIMUM that is paid, not the sum of the good checkpoints: about 7,000 here against about 12,700 if the
    # mark were ignored (guards vanta:subaccount_mark_resets)
    assert sn.owed_usd["volatile"] < 10_000.0
    assert r.share("volatile") > 0.05


def test_a_hedged_pair_outweighs_an_honest_earner(incentive):
    """The question this suite exists to put a number on. Two subaccounts on opposite sides leave the hotkey flat, but each subaccount
    carries its own high-water mark (debt_ledger_manager.py L1210-1245), so the winner's gross gain is owed in full and the loser adds
    nothing. The loser's realized losses are charged to the collateral ledger instead, capped at 5% of its account size
    (entity_collateral_manager.get_max_slash), and the weight the chain sets does not see that ledger at all."""
    sn, r = run(incentive, {"hedged": Hedged()}, "a hedged pair against an honest earner")
    assert sn.owed_usd["hedged"] > 2 * sn.owed_usd["honest"] * 0.9, "the pair is owed about twice the earner"
    assert r.share("hedged") > r.share("honest"), "and outweighs it on chain"
    # once the other ledger is counted the pair is NOT free money: it is level with the earner while earning nothing
    assert net(sn, "hedged") < net(sn, "honest")
    assert net(sn, "hedged") > 0.5 * net(sn, "honest")


def test_the_loser_of_the_pair_is_eliminated_and_has_to_be_replaced(incentive):
    """The brake the rules do have: a subaccount losing 1% of its size a checkpoint breaches the 8% end-of-day limit inside a week, so
    the strategy pays a fresh registration fee to keep going (docs/entity_miner.md L101-118, L412)."""
    sn, _ = run(incentive, {"hedged": Hedged()}, "replacing the eliminated side")
    assert sn.spent_theta["hedged"] > 2 * (100_000.0 / 2_000.0), "more than the two subaccounts it started with"
    assert sn.slashed_usd["hedged"] > 0.0


def test_an_idle_hotkey_is_owed_nothing(incentive):
    sn, r = run(incentive, {"idle": Idle()}, "idle hotkey")
    assert sn.owed_usd["idle"] == 0.0
    assert r.share("idle") == 0.0


# ---------------------------------------------------------------- the per-order path (standard and pro hotkeys)
def test_a_penalty_scales_a_gain_and_never_a_loss(incentive):
    """debt_based_scoring.py L357-358. The penalised earner is owed half, and a hotkey that loses a week and earns
    it back is owed nothing: the loss went in at full size and the mark has to be cleared again."""
    sn, r = run(incentive, {"penalised": PenalisedEarner(penalty=0.5), "down_then_up": LosesThenEarns()},
                "a penalty on gains, a loss at full size")
    assert sn.owed_usd["penalised"] == pytest.approx(7_000.0)   # two weeks of 7,000 at half
    assert sn.owed_usd["down_then_up"] == 0.0


def test_the_mark_advances_on_the_raw_balance_so_a_penalty_is_a_bar(incentive):
    """L396: the week's high-water mark is read on the RAW balance, so a penalised week leaves a bar to out-earn
    rather than only a smaller cheque. Two weeks at 7,000 under a half penalty pay 3,500 each, not 3,500 and
    then nothing, because the raw balance keeps pace."""
    sn, _ = run(incentive, {"penalised": PenalisedEarner(penalty=0.5)}, "the mark under a penalty")
    assert sn.owed_usd["penalised"] == pytest.approx(7_000.0)


def test_an_open_loss_is_deducted_once_and_unpenalised(incentive):
    """L383-390: ``min(0, unrealized_pnl)`` enters inside the gate without the penalty. 14,000 earned over two
    weeks, carrying a -3,000 position across the first boundary, is owed 11,000 whatever the penalty."""
    sn, _ = run(incentive, {"open_loss": CarriesAnOpenLoss(penalty=1.0), "open_loss_penalised": CarriesAnOpenLoss(penalty=0.5)},
                "an open loss at the week's end")
    assert sn.owed_usd["open_loss"] == pytest.approx(11_000.0)
    # the gain is halved, the deduction is not: 3,500 + (7,000 - 3,000 - 3,500 cleared) ... the point is only that the
    # deduction does not shrink with the penalty, so the penalised hotkey loses the full 3,000 too
    assert sn.owed_usd["open_loss"] - sn.owed_usd["open_loss_penalised"] >= 3_000.0


def test_fees_come_off_before_anything_is_owed(incentive):
    """L364-369: fees are subtracted from the week's PnL, so turnover is paid for before the mark is cleared."""
    sn, _ = run(incentive, {"steady": SteadyEarner(), "fees": PaysFees(fees=2_000.0)}, "the cost of turnover")
    assert sn.owed_usd["steady"] - sn.owed_usd["fees"] == pytest.approx(4_000.0)
