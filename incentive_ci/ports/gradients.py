"""Faithful port of Gradients' (SN56, Rayon Labs) weight rule, from gradients-ai/G.O.D at commit bda7fa3 (28 Dec 2026).

Every function cites the file and lines it reproduces. Gradients pays tournaments: each of three types (text, quant, image) has a
pool, each pool is split over that tournament's paid places, every active participant is paid a flat participation weight, and
everything undistributed goes to one burn hotkey. The validator refuses to submit a vector that does not sum to 1.0, because the
chain would normalise a short one and hand the burn share to the miners.

Ported: validator/scoring/tournaments.py `_place_bonus_share` (L353-358), `_capped_prizes` (L374-390), `pool_split` (L393-427),
`place_share` (L430-440) and the `final_positions` branch of `get_boss_round_pair_weights` (L638-682); and
validator/scoring/weights.py `get_node_weights_from_tournament_audit_data` (L223-352) with `_apply_pool` (L156-186).

Not ported: how a tournament is won (the evaluation needs GPUs and their task database), `compute_dynamic_base_weights`, which sets
each type's pool from recent task participation, and the boss-rank comparisons that send a place's share to the boss. A port models
who is paid for a GIVEN set of tournament results, not who wins.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Dict, Mapping, Sequence

GOD_COMMIT = "bda7fa34efaaf3263327cd753728a07d4ce79be9"

# validator/scoring/constants.py L59, L63, L86-96
TOURNAMENT_PARTICIPATION_WEIGHT = 0.0001
WEIGHT_SUM_TOLERANCE = 1e-6


@dataclass(frozen=True)
class PlaceShareRule:
    """tournaments.py L303-316. How a pool is split: how many places are paid, 2nd's and 3rd's base, the bonus for each task won
    against the boss and their caps, and the Affine task prize. 1st is paid the rest."""
    paid_ranks: int
    second_base: float
    second_win_bonus: float
    second_max: float
    third_base: float = 0.0
    third_win_bonus: float = 0.0
    third_max: float = 0.0
    affine_task_prize: float | None = None


# constants.py L86-96: the rule for a tournament created at or after EMISSION_SPLIT_EFFECTIVE_FROM
PLACE_SHARES = PlaceShareRule(paid_ranks=2, second_base=0.05, second_win_bonus=0.05, second_max=0.25,
                              affine_task_prize=0.10)
# constants.py L101-107: what a tournament created before it, or with no known creation time, is paid
LEGACY_PLACE_SHARES = PlaceShareRule(paid_ranks=3, second_base=0.10, second_win_bonus=0.05, second_max=0.40,
                                     third_base=0.05, third_win_bonus=0.025, third_max=0.125)


@dataclass
class BonusWins:
    """tournaments.py L443-470 `place_bonus_wins`: the tasks 2nd and 3rd won against the boss, how many of those were Affine
    tasks, and the Affine task prizes by hotkey. A prize is never counted for the miner holding 1st."""
    second: int = 0
    third: int = 0
    second_affine: int = 0
    third_affine: int = 0
    affine_prizes: Dict[str, int] = field(default_factory=dict)


@dataclass
class PoolSplit:
    """tournaments.py L361-371. The places and the prizes always sum to 1.0."""
    first: float = 0.0
    second: float = 0.0
    third: float = 0.0
    prizes: Dict[str, float] = field(default_factory=dict)

    def total(self) -> float:
        return self.first + self.second + self.third + sum(self.prizes.values())


def place_bonus_share(base: float, win_bonus: float, maximum: float, wins: int, affine_wins: int,
                      rule: PlaceShareRule) -> float:
    """tournaments.py L353-358. Under a rule with the Affine prize, a win on an Affine task earns no bonus here: the prize is paid
    apart from the place share."""
    ordinary_wins = wins if rule.affine_task_prize is None else wins - affine_wins
    return min(base + ordinary_wins * win_bonus, maximum)


def capped_prizes(bonus_wins: BonusWins, rule: PlaceShareRule, available: float) -> Dict[str, float]:
    """tournaments.py L374-390. The prizes are scaled down together when they would take more than 1st has left, so no share is
    ever negative."""
    if rule.affine_task_prize is None:
        return {}
    prizes = {hk: n * rule.affine_task_prize for hk, n in bonus_wins.affine_prizes.items() if n}
    total = sum(prizes.values())
    available = max(available, 0.0)
    if total > available and total > 0:
        prizes = {hk: share * available / total for hk, share in prizes.items()}
    return prizes


def pool_split(paid_ranks: int, bonus_wins: BonusWins | None = None, rule: PlaceShareRule | None = None) -> PoolSplit:
    """tournaments.py L393-427. 2nd and 3rd are paid their base plus their bonus, capped; each Affine prize is paid to its miner on
    top; 1st is paid the rest. With fewer paid places the pool is still paid in full."""
    rule = rule or LEGACY_PLACE_SHARES
    paid_ranks = min(paid_ranks, rule.paid_ranks)
    if paid_ranks < 1:
        return PoolSplit()
    wins = bonus_wins or BonusWins()
    second = third = 0.0
    if paid_ranks > 1:
        second = place_bonus_share(rule.second_base, rule.second_win_bonus, rule.second_max,
                                   wins.second, wins.second_affine, rule)
    if paid_ranks > 2:
        third = place_bonus_share(rule.third_base, rule.third_win_bonus, rule.third_max,
                                  wins.third, wins.third_affine, rule)
    prizes = capped_prizes(wins, rule, 1.0 - second - third)
    first = max(1.0 - second - third - sum(prizes.values()), 0.0)
    return PoolSplit(first=first, second=second, third=third, prizes=prizes)


def place_share(paid_ranks: int, position: int, bonus_wins: BonusWins | None = None,
                rule: PlaceShareRule | None = None) -> float:
    """tournaments.py L430-440. A position outside the paid places is paid nothing; an Affine prize is not included here."""
    rule = rule or LEGACY_PLACE_SHARES
    if position < 1 or position > min(paid_ranks, rule.paid_ranks):
        return 0.0
    split = pool_split(paid_ranks, bonus_wins, rule)
    return {1: split.first, 2: split.second, 3: split.third}[position]


def tournament_weights(final_positions: Mapping[str, int], bonus_wins: BonusWins | None = None,
                       rule: PlaceShareRule | None = None, champion: str | None = None,
                       shares_to_boss: Sequence[int] = ()) -> Dict[str, float]:
    """The `final_positions` branch of tournaments.py `get_boss_round_pair_weights` (L658-682).

    Shares are summed BY HOTKEY rather than deduplicated and reindexed: a hotkey holding two nominal positions is paid the sum of
    them (the comment at L659-665 records the bug that rule fixes). Each Affine prize is then paid to its miner on top, even when
    that miner's place share went elsewhere, because pool_split already took it out of 1st's share.
    """
    rule = rule or LEGACY_PLACE_SHARES
    wins = bonus_wins or BonusWins()
    paid_ranks = min(len(final_positions), rule.paid_ranks)
    split = pool_split(paid_ranks, wins, rule)
    weights: Dict[str, float] = {}
    for hotkey, position in final_positions.items():
        if position > rule.paid_ranks:
            continue
        # L674: a place whose stored boss rank comparison sends its share to the boss is paid to the champion instead, so two
        # nominal positions can resolve to one hotkey and must be SUMMED
        resolved = champion if (champion and position in tuple(shares_to_boss)) else hotkey
        weights[resolved] = weights.get(resolved, 0.0) + place_share(paid_ranks, position, wins, rule)
    for hotkey, share in split.prizes.items():
        weights[hotkey] = weights.get(hotkey, 0.0) + share
    return weights


@dataclass
class NodeWeights:
    weights: Dict[str, float]
    burn: float
    undistributed: float


def node_weights(pools: Mapping[str, float], pool_weights: Mapping[str, Mapping[str, float]],
                 participants: Sequence[str], registered: Sequence[str], burn_hotkey: str,
                 burn_weight: float = 0.0) -> NodeWeights:
    """weights.py L223-352, the whole vector.

    ``pools`` is each type's share of the emission, ``pool_weights`` each type's hotkey shares (tournament_weights above). Every
    active participant is paid TOURNAMENT_PARTICIPATION_WEIGHT, and the pools are scaled by ``1 - participation_total`` so the
    vector still sums to 1.0 (L256-262). What the paid places do not take, what an unregistered participant cannot be paid, and the
    burn share itself all go to the burn hotkey (L318-330). Raises ValueError when the vector does not sum to 1.0 within
    WEIGHT_SUM_TOLERANCE, as the validator does, because a short vector would be normalised by the chain.
    """
    participation_total = len(participants) * TOURNAMENT_PARTICIPATION_WEIGHT
    scale = 1.0 - participation_total if participation_total > 0 else 1.0
    known = set(registered)

    weights: Dict[str, float] = {hk: 0.0 for hk in registered}
    undistributed = 0.0
    for pool_name, pool in pools.items():
        scaled = pool * scale
        shares = pool_weights.get(pool_name, {})
        taken = 0.0
        for hotkey, share in shares.items():
            if hotkey in known and hotkey != burn_hotkey:
                weights[hotkey] = weights.get(hotkey, 0.0) + share * scaled
                taken += share
        undistributed += (1.0 - taken) * scaled

    unpaid_participation = 0.0
    for hotkey in participants:
        if hotkey in known and hotkey != burn_hotkey:
            weights[hotkey] = weights.get(hotkey, 0.0) + TOURNAMENT_PARTICIPATION_WEIGHT
        else:
            unpaid_participation += TOURNAMENT_PARTICIPATION_WEIGHT

    burn = 0.0
    expected = 1.0 - unpaid_participation
    if burn_hotkey not in known and burn_weight * scale > 0:
        # weights.py L321-325: submitted without it, the chain would normalise the vector and hand the burn share to the miners
        raise ValueError(f"Burn hotkey is not registered and the burn weight is {burn_weight * scale:.6f}")
    if burn_hotkey in known:
        burn = max(0.0, burn_weight * scale + undistributed + unpaid_participation)
        weights[burn_hotkey] = burn
        expected = 1.0
    total = sum(weights.values())
    if abs(total - expected) > WEIGHT_SUM_TOLERANCE:
        raise ValueError(f"Node weights sum to {total:.10f}, not {expected:.10f}")
    return NodeWeights(weights=weights, burn=burn, undistributed=undistributed)
