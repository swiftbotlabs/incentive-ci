"""Vanta rule mutations and proposals for the mutation report (`incentive-ci mutants examples/vanta`).

Each mutation breaks one rule of the port (incentive_ci/ports/vanta.py) the way a careless commit to Vanta could; the line cited is the
Vanta line the port reproduces (taoshidev/vanta-network @ afe9855). A mutation the suite does not catch is a survivor: a rule no test
guards. The proposals are the three changes this port's own reading suggests, so the report says which tests each fixes and breaks.
"""
from __future__ import annotations

from ..mutants import register
from . import vanta


@register("vanta:no_hwm_gate", "every cumulative gain is paid, not only a new high",
          "debt_based_scoring.py L261-270")
def _no_hwm_gate():
    def payout(checkpoints):
        if not checkpoints:
            return 0.0
        total = sum(cp.realized_pnl * cp.total_penalty for cp in checkpoints)
        last = checkpoints[-1]
        return total + min(0.0, last.unrealized_pnl) * last.total_penalty
    vanta.payout_from_checkpoints = payout


@register("vanta:no_fee_netting", "the high-water mark is read on realized PnL before fees",
          "debt_based_scoring.py L265-266")
def _no_fee_netting():
    orig = vanta.payout_from_checkpoints

    def payout(checkpoints):
        stripped = [vanta.Checkpoint(cp.realized_pnl, cp.unrealized_pnl, 0.0, cp.total_penalty, cp.emissions_usd)
                    for cp in checkpoints]
        return orig(stripped)
    vanta.payout_from_checkpoints = payout


@register("vanta:penalise_losses_too", "a penalty scales a realized loss as well as a gain",
          "debt_based_scoring.py L357-358")
def _penalise_losses_too():
    def settlement(orders, fees=0.0, unrealized_pnl=0.0, balance_before=0.0, hwm_before=0.0):
        penalized = sum(o.realized_pnl * o.penalty for o in orders) - fees
        raw = sum(o.realized_pnl for o in orders) - fees
        payout = max(0.0, balance_before + penalized - hwm_before + min(0.0, unrealized_pnl))
        balance_after = balance_before + raw
        return payout, balance_after, max(hwm_before, balance_after)
    vanta.weekly_settlement = settlement


@register("vanta:penalise_the_open_loss", "the settlement path multiplies the open loss by the penalty, as the checkpoint path does",
          "debt_based_scoring.py L383-390 vs L272-275")
def _penalise_the_open_loss():
    def settlement(orders, fees=0.0, unrealized_pnl=0.0, balance_before=0.0, hwm_before=0.0):
        penalty = min((o.penalty for o in orders), default=1.0)
        penalized = sum(o.realized_pnl * o.penalty if o.realized_pnl > 0 else o.realized_pnl for o in orders) - fees
        raw = sum(o.realized_pnl for o in orders) - fees
        payout = max(0.0, balance_before + penalized - hwm_before + min(0.0, unrealized_pnl) * penalty)
        balance_after = balance_before + raw
        return payout, balance_after, max(hwm_before, balance_after)
    vanta.weekly_settlement = settlement


@register("vanta:mark_on_penalised_balance", "the week's high-water mark advances on the penalised balance, not the raw one",
          "debt_based_scoring.py L396")
def _mark_on_penalised_balance():
    def settlement(orders, fees=0.0, unrealized_pnl=0.0, balance_before=0.0, hwm_before=0.0):
        penalized = sum(o.realized_pnl * o.penalty if o.realized_pnl > 0 else o.realized_pnl for o in orders) - fees
        payout = max(0.0, balance_before + penalized - hwm_before + min(0.0, unrealized_pnl))
        balance_after = balance_before + penalized
        return payout, balance_after, max(hwm_before, balance_after)
    vanta.weekly_settlement = settlement


@register("vanta:no_week_clamp", "an entity's week may be negative, carrying a bad week into the next one",
          "weight_calculator_manager.py L623-625")
def _no_week_clamp():
    def target(checkpoints, week):
        this_week = checkpoints[:week * vanta.CHECKPOINTS_PER_WEEK]
        prior = checkpoints[:max(0, week - 1) * vanta.CHECKPOINTS_PER_WEEK]
        return vanta.payout_from_checkpoints(this_week) - vanta.payout_from_checkpoints(prior)
    vanta.entity_week_target = target


@register("vanta:subaccount_mark_resets", "a subaccount's high-water mark starts again at every checkpoint",
          "debt_ledger_manager.py L1216-1219")
def _subaccount_mark_resets():
    def realized(subaccount_pnl, fees_per_checkpoint=0.0):
        n = max((len(v) for v in subaccount_pnl.values()), default=0)
        return [sum(max(0.0, series[i] if i < len(series) else 0.0) for series in subaccount_pnl.values()) for i in range(n)]
    vanta.entity_realized = realized


@register("vanta:carry_credits_overpayment", "the underpayment carry may go negative, so an overpayment is credited back",
          "weight_calculator_manager.py L586, L634")
def _carry_credits_overpayment():
    vanta.underpayment_carry = lambda payouts_owed, emissions_paid: payouts_owed - emissions_paid


# ---------------------------------------------------------------- proposals (fixes, not breakages)
@register("vanta:prop_unpenalised_open_loss", "the checkpoint path stops multiplying the open loss by the penalty, as the newer "
          "settlement path already does", "debt_based_scoring.py L272-275 <- L383-390", kind="proposal")
def _prop_unpenalised_open_loss():
    def payout(checkpoints):
        if not checkpoints:
            return 0.0
        cumulative = 0.0
        hwm = 0.0
        component = 0.0
        for cp in checkpoints:
            cumulative += cp.realized_pnl
            net = cumulative - cp.cumulative_fees_usd
            if net > hwm:
                component += (net - hwm) * cp.total_penalty
                hwm = net
        return component + min(0.0, checkpoints[-1].unrealized_pnl)
    vanta.payout_from_checkpoints = payout


@register("vanta:prop_net_subaccounts", "an entity's high-water mark is read once, on the net of all its subaccounts",
          "debt_ledger_manager.py L1210-1245", kind="proposal")
def _prop_net_subaccounts():
    def realized(subaccount_pnl, fees_per_checkpoint=0.0):
        n = max((len(v) for v in subaccount_pnl.values()), default=0)
        cum = 0.0
        hwm = 0.0
        out = []
        for i in range(n):
            cum += sum((series[i] if i < len(series) else 0.0) for series in subaccount_pnl.values())
            net = cum - fees_per_checkpoint * (i + 1)
            if net > hwm:
                out.append(net - hwm)
                hwm = net
            else:
                out.append(0.0)
        return out
    vanta.entity_realized = realized


@register("vanta:prop_reconcile_paid", "what a hotkey has already been paid is subtracted from what it is owed",
          "debt_based_scoring.py L737-744, today only in the test-only path", kind="proposal")
def _prop_reconcile_paid():
    vanta.underpayment_carry = lambda payouts_owed, emissions_paid: payouts_owed - emissions_paid
