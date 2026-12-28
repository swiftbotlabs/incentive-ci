"""Gradients rule mutations and proposals for the mutation report (`incentive-ci mutants examples/gradients`).

Each mutation breaks one rule of the port (incentive_ci/ports/gradients.py) the way a careless commit to Gradients could; the line
cited is the Gradients line the port reproduces (gradients-ai/G.O.D @ bda7fa3). A mutation the suite does not catch is a survivor: a
rule no test guards.
"""
from __future__ import annotations

from ..mutants import register
from . import gradients as g

_ORIGINAL_POOL_SPLIT = g.pool_split


@register("gradients:no_prize_cap", "the Affine task prizes are paid in full even when they take more than 1st has left",
          "tournaments.py L374-390")
def _no_prize_cap():
    def capped(bonus_wins, rule, available):
        if rule.affine_task_prize is None:
            return {}
        return {hk: n * rule.affine_task_prize for hk, n in bonus_wins.affine_prizes.items() if n}
    g.capped_prizes = capped


@register("gradients:no_second_place_cap", "2nd place's bonus is not capped at its maximum",
          "tournaments.py L353-358")
def _no_second_place_cap():
    g.place_bonus_share = lambda base, win_bonus, maximum, wins, affine_wins, rule: (
        base + (wins if rule.affine_task_prize is None else wins - affine_wins) * win_bonus)


@register("gradients:affine_wins_earn_a_bonus_too", "a win on an Affine task earns the ordinary bonus as well as the prize",
          "tournaments.py L357")
def _affine_wins_earn_a_bonus_too():
    g.place_bonus_share = lambda base, win_bonus, maximum, wins, affine_wins, rule: min(base + wins * win_bonus, maximum)


@register("gradients:prizes_come_out_of_second", "the Affine prizes are taken from 2nd place instead of 1st",
          "tournaments.py L425-426")
def _prizes_come_out_of_second():
    def split(paid_ranks, bonus_wins=None, rule=None):
        rule = rule or g.LEGACY_PLACE_SHARES
        s = _ORIGINAL_POOL_SPLIT(paid_ranks, bonus_wins, rule)
        taken = sum(s.prizes.values())
        return g.PoolSplit(first=s.first + taken, second=max(0.0, s.second - taken), third=s.third, prizes=s.prizes)
    g.pool_split = split


@register("gradients:positions_past_the_paid_ranks_are_paid", "a position outside the paid places is paid the last place's share",
          "tournaments.py L672-673")
def _positions_past_the_paid_ranks_are_paid():
    def weights(final_positions, bonus_wins=None, rule=None, champion=None, shares_to_boss=()):
        rule = rule or g.LEGACY_PLACE_SHARES
        wins = bonus_wins or g.BonusWins()
        paid_ranks = min(len(final_positions), rule.paid_ranks)
        s = g.pool_split(paid_ranks, wins, rule)
        out = {}
        for hotkey, position in final_positions.items():
            out[hotkey] = out.get(hotkey, 0.0) + g.place_share(paid_ranks, min(position, rule.paid_ranks), wins, rule)
        for hotkey, share in s.prizes.items():
            out[hotkey] = out.get(hotkey, 0.0) + share
        return out
    g.tournament_weights = weights


@register("gradients:dedup_then_reindex", "a hotkey holding two positions is paid once and the later ranks move up",
          "tournaments.py L659-665, the comment that records this exact bug")
def _dedup_then_reindex():
    def weights(final_positions, bonus_wins=None, rule=None, champion=None, shares_to_boss=()):
        rule = rule or g.LEGACY_PLACE_SHARES
        wins = bonus_wins or g.BonusWins()
        seen, ordered = set(), []
        for hotkey, position in sorted(final_positions.items(), key=lambda kv: kv[1]):
            resolved = champion if (champion and position in tuple(shares_to_boss)) else hotkey
            if resolved not in seen:
                seen.add(resolved)
                ordered.append(resolved)
        paid_ranks = min(len(ordered), rule.paid_ranks)
        s = g.pool_split(paid_ranks, wins, rule)
        out = {hk: g.place_share(paid_ranks, i, wins, rule) for i, hk in enumerate(ordered, start=1)}
        for hotkey, share in s.prizes.items():
            out[hotkey] = out.get(hotkey, 0.0) + share
        return out
    g.tournament_weights = weights


@register("gradients:undistributed_to_the_miners", "what the paid places do not take is shared out instead of burned",
          "weights.py L318-330")
def _undistributed_to_the_miners():
    original = g.node_weights

    def weights(pools, pool_weights, participants, registered, burn_hotkey, burn_weight=0.0):
        r = original(pools, pool_weights, participants, registered, burn_hotkey, burn_weight)
        if r.undistributed <= 0:
            return r
        miners = [hk for hk in r.weights if hk != burn_hotkey]
        if not miners:
            return r
        r.weights[burn_hotkey] -= r.undistributed
        for hk in miners:
            r.weights[hk] += r.undistributed / len(miners)
        return r
    g.node_weights = weights


@register("gradients:no_participation_scaling", "the pools are not scaled down for the participation weights",
          "weights.py L256-262")
def _no_participation_scaling():
    original = g.node_weights

    def weights(pools, pool_weights, participants, registered, burn_hotkey, burn_weight=0.0):
        scaled = {k: v for k, v in pools.items()}
        total = sum(scaled.values()) or 1.0
        bump = len(participants) * g.TOURNAMENT_PARTICIPATION_WEIGHT
        return original({k: v + v / total * bump for k, v in scaled.items()}, pool_weights, participants,
                        registered, burn_hotkey, burn_weight)
    g.node_weights = weights


# ---------------------------------------------------------------- proposal
@register("gradients:prop_winning_always_pays_most", "the Affine prizes are capped so that 1st is never paid less than 2nd",
          "tournaments.py L374-390", kind="proposal")
def _prop_winning_always_pays_most():
    """Today a champion forfeits the prizes it won (boss_head_to_heads.py L20-21) while a runner-up keeps its own, so enough
    prizes in one tournament make second place worth more than first. Capping the prizes at what 1st has above 2nd removes the
    inversion without changing anything below it."""
    def capped(bonus_wins, rule, available):
        prizes = _ORIGINAL_CAPPED(bonus_wins, rule, available)
        if not prizes:
            return prizes
        second = max(0.0, 1.0 - available)          # available is 1 - second - third
        room = max(0.0, available - second)
        total = sum(prizes.values())
        if total > room:
            prizes = {hk: share * room / total for hk, share in prizes.items()}
        return prizes
    g.capped_prizes = capped


_ORIGINAL_CAPPED = g.capped_prizes
