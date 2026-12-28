"""Faithful port of Vanta's (SN8, taoshidev) payout rule, from taoshidev/vanta-network at commit afe9855 (23 Dec 2026, MIT).

Every function cites the file and lines it reproduces. Vanta pays a DEBT, not a share of a pot: each hotkey is owed dollars for the
week it has just finished, and its weight is that debt over everyone's, so one miner being owed more does not take from another until
the emission cannot cover the total. There are two payout functions in the repository and both are live:

  * ``weekly_settlement``   - debt_based_scoring.py L283-425 ``generate_weekly_settlements``, the per-order path used for standard and
    pro hotkeys (weight_calculator_manager.py L461, L576).
  * ``payout_from_checkpoints`` - debt_based_scoring.py L231-280, used for ENTITY (permissionless venue) hotkeys as the difference of
    two cumulative totals a week apart (weight_calculator_manager.py L607-624), and for the share split at L505-510.

An entity's own checkpoints are built from its subaccounts by ``entity_realized``: debt_ledger_manager.py L1210-1245, where every
subaccount has its own cumulative and its own high-water mark, and L1276, which sets the entity's unrealized PnL to zero.

Not ported: the dust floors and the burn address (debt_based_scoring.py L1665-1900), which move weight between a miner and the burn
UID without changing which miner is owed more; the collateral ledger, which charges a subaccount's realized losses separately
(entity_collateral_manager.py ``get_max_slash``, capped at 5% of account size); and ``Scoring.compute_results_checkpoint``
(scoring.py L80-143), the percentile-and-softmax scorer that now feeds only the dashboard statistics.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Dict, List, Sequence

VANTA_COMMIT = "afe9855430a86f01e4eebd644aa5e943bba1e67a"

MS_IN_WEEK = 7 * 24 * 60 * 60 * 1000
CHECKPOINTS_PER_WEEK = 14          # 12-hour checkpoints, ValiConfig.TARGET_CHECKPOINT_DURATION_MS


@dataclass
class Checkpoint:
    """One 12-hour debt checkpoint. Fields as debt_ledger.py L111-141 and perf_ledger.py L355-375 define them:
    ``realized_pnl`` is this period's realized PnL (a delta), ``unrealized_pnl`` is a SNAPSHOT of the open PnL at the checkpoint's end,
    ``cumulative_fees_usd`` is cumulative, and ``total_penalty`` is the product of the checkpoint's penalties, each in [0, 1]
    (penalty_ledger.py L1010-1055)."""
    realized_pnl: float = 0.0
    unrealized_pnl: float = 0.0
    cumulative_fees_usd: float = 0.0
    total_penalty: float = 1.0
    emissions_usd: float = 0.0


@dataclass
class Order:
    """One order inside a week: its realized PnL and the penalty in force when it was processed (debt_based_scoring.py L348-356)."""
    realized_pnl: float = 0.0
    penalty: float = 1.0


def payout_from_checkpoints(checkpoints: Sequence[Checkpoint]) -> float:
    """debt_based_scoring.py L231-280.

    Only a new cumulative high of (realized PnL - fees) is paid, at the penalty of the checkpoint that made it; the open loss is taken
    once, from the LAST checkpoint, at that checkpoint's penalty.
    """
    if not checkpoints:
        return 0.0
    cumulative_realized = 0.0
    realized_hwm = 0.0
    realized_component = 0.0
    for cp in checkpoints:
        cumulative_realized += cp.realized_pnl
        net_realized = cumulative_realized - cp.cumulative_fees_usd
        if net_realized > realized_hwm:
            realized_component += (net_realized - realized_hwm) * cp.total_penalty
            realized_hwm = net_realized
    last = checkpoints[-1]
    return realized_component + min(0.0, last.unrealized_pnl) * last.total_penalty


def entity_week_target(checkpoints: Sequence[Checkpoint], week: int) -> float:
    """One ENTITY week: weight_calculator_manager.py L607-624.

    ``max(0, cumulative through this week - cumulative through the week before)``. ``week`` counts from 1, and a week is
    CHECKPOINTS_PER_WEEK checkpoints of the entity's own ledger.
    """
    this_week = checkpoints[:week * CHECKPOINTS_PER_WEEK]
    prior_week = checkpoints[:max(0, week - 1) * CHECKPOINTS_PER_WEEK]
    return max(0.0, payout_from_checkpoints(this_week) - payout_from_checkpoints(prior_week))


def weekly_settlement(orders: Sequence[Order], fees: float = 0.0, unrealized_pnl: float = 0.0,
                      balance_before: float = 0.0, hwm_before: float = 0.0) -> tuple[float, float, float]:
    """One week of the per-order path, single stretch: debt_based_scoring.py L283-425 with ``payout_scale`` 1.0, no rule change inside
    the week and ``miner_share`` 1.0.

    Returns (payout, balance after the week, high-water mark after the week). Two rules differ from the checkpoint path, and both are
    the reason this function is the one to copy:
      * a penalty multiplies a realized GAIN only; a realized loss is taken in full   (L357-358)
      * the open loss enters inside the high-water-mark gate, unpenalised             (L383-390)
    """
    penalized = sum(o.realized_pnl * o.penalty if o.realized_pnl > 0 else o.realized_pnl for o in orders) - fees
    raw = sum(o.realized_pnl for o in orders) - fees
    payout = max(0.0, balance_before + penalized - hwm_before + min(0.0, unrealized_pnl))
    balance_after = balance_before + raw
    hwm_after = max(hwm_before, balance_after)          # L396: the mark advances on the RAW balance
    return payout, balance_after, hwm_after


def entity_realized(subaccount_pnl: Dict[str, Sequence[float]], fees_per_checkpoint: float = 0.0) -> List[float]:
    """What an entity's aggregated checkpoints record as realized PnL: debt_ledger_manager.py L1210-1245.

    Every subaccount keeps its own cumulative and its own high-water mark, and only ``net_realized > subaccount_hwm`` adds anything, so
    a subaccount below its mark contributes zero rather than a negative and the entity's aggregate can only rise. Losses are charged to
    the collateral ledger instead, capped at 5% of the subaccount's account size (entity_collateral_manager.get_max_slash), which this
    port does not model.
    """
    names = list(subaccount_pnl)
    n = max((len(v) for v in subaccount_pnl.values()), default=0)
    cum = {k: 0.0 for k in names}
    hwm = {k: 0.0 for k in names}
    out: List[float] = []
    for i in range(n):
        earned = 0.0
        for k in names:
            series = subaccount_pnl[k]
            cum[k] += series[i] if i < len(series) else 0.0
            net = cum[k] - fees_per_checkpoint * (i + 1)
            if net > hwm[k]:
                earned += net - hwm[k]
                hwm[k] = net
        out.append(earned)
    return out


def raw_weights(required_usd: Dict[str, float], days_until_target: int = 7) -> Dict[str, float]:
    """Dollars owed into weights: debt_based_scoring.py L806-825 and L931-935 (``weight = daily_target / total_daily_target``).

    Pro rata, so an inflated target does take weight from everyone else once the emission is shared out. The dust floor and the burn
    address (L1665-1900) are left out: they move weight between a miner and the burn UID, never between two miners.
    """
    daily = {hk: max(0.0, usd) / days_until_target for hk, usd in required_usd.items()}
    total = sum(daily.values())
    if total <= 0:
        return {hk: 0.0 for hk in required_usd}
    return {hk: d / total for hk, d in daily.items()}


def underpayment_carry(payouts_owed: float, emissions_paid: float) -> float:
    """weight_calculator_manager.py L583-597 and L627-643: ``max(0.0, payouts_owed - emissions_paid)``.

    One-directional. An overpayment is never credited back, and the owed-minus-paid true-up at debt_based_scoring.py L737-744 is in
    ``compute_results``, which only the tests call.
    """
    return max(0.0, payouts_owed - emissions_paid)
