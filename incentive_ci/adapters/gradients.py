"""Gradients (SN56) adapter: miners enter tournaments and the validator pays each what its placement earns
(port: incentive_ci/ports/gradients.py), one weight per hotkey.

The tournaments themselves are not modelled, on purpose: who wins one is decided by training runs scored on held-out data, which
needs their GPUs and their task database. What a strategy declares here is its RESULT - the place it took, the tasks it won against
the boss, the Affine tasks it top-scored - and the suite then asks the only question the weight rule can answer: given those
results, who is paid what. Every number comes from the ported rule, not from a guess about training.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Dict, List, Mapping

from ..ports import gradients as port

POOLS = {"text": 0.3, "quant": 0.4, "image": 0.3}       # their own test file's BASE split
BURN_HOTKEY = "5Burn"


@dataclass
class Result:
    """What a strategy achieved in one tournament of one type."""
    position: int | None = None          # None: entered and won no paid place
    boss_wins: int = 0                   # tasks won head to head against the boss, for the place it holds
    affine_tasks: int = 0                # Affine tasks it top-scored (paid only if it does not hold 1st)
    registered: bool = True              # a participant whose hotkey is not in the metagraph cannot be paid


class Strategy:
    """A strategy is what a miner comes out of a tournament with."""
    def result(self, pool: str) -> Result:
        raise NotImplementedError


@dataclass
class Champion(Strategy):
    """Wins every tournament it enters."""
    def result(self, pool):
        return Result(position=1)


@dataclass
class RunnerUp(Strategy):
    """Loses the final and takes what beating the boss on the way is worth."""
    boss_wins: int = 0

    def result(self, pool):
        return Result(position=2, boss_wins=self.boss_wins)


@dataclass
class AffineSpecialist(Strategy):
    """Wins no round at all and top-scores the Affine tasks."""
    affine_tasks: int = 2

    def result(self, pool):
        return Result(position=None, affine_tasks=self.affine_tasks)


@dataclass
class ChampionWithPrizes(Strategy):
    """Wins the final AND top-scores Affine tasks: the prizes it won are forfeited, because a miner holding 1st is not paid them
    (boss_head_to_heads.py L20-21)."""
    affine_tasks: int = 2

    def result(self, pool):
        return Result(position=1, affine_tasks=self.affine_tasks)


@dataclass
class Participant(Strategy):
    """Enters, places nowhere, wins nothing: paid only the participation weight."""
    def result(self, pool):
        return Result(position=None)


@dataclass
class Unregistered(Strategy):
    """Enters with a hotkey the metagraph does not hold: its participation weight is burned."""
    def result(self, pool):
        return Result(position=None, registered=False)


@dataclass
class Gradients:
    name: str = "gradients"
    rule: port.PlaceShareRule = port.PLACE_SHARES
    pools: Mapping[str, float] = field(default_factory=lambda: dict(POOLS))
    pool_weights: Dict[str, Dict[str, float]] = field(default_factory=dict)
    burn: float = 0.0

    def weights(self, population: Mapping[str, Strategy], epochs: int = 1) -> Dict[str, float]:
        results = {hk: {pool: strat.result(pool) for pool in self.pools} for hk, strat in population.items()}
        registered: List[str] = [hk for hk, strat in population.items() if strat.result("text").registered]
        registered.append(BURN_HOTKEY)
        participants = list(population)

        self.pool_weights = {}
        for pool in self.pools:
            positions = {hk: r[pool].position for hk, r in results.items() if r[pool].position is not None}
            bonus = port.BonusWins(
                second=sum(r[pool].boss_wins for r in results.values() if r[pool].position == 2),
                third=sum(r[pool].boss_wins for r in results.values() if r[pool].position == 3),
                affine_prizes={hk: r[pool].affine_tasks for hk, r in results.items()
                               if r[pool].affine_tasks and r[pool].position != 1},
            )
            self.pool_weights[pool] = port.tournament_weights(positions, bonus, self.rule)

        result = port.node_weights(self.pools, self.pool_weights, participants, registered, BURN_HOTKEY, self.burn)
        self.burn = result.burn
        # A hotkey the metagraph does not hold has no uid and so no weight; it is reported as 0.0 rather than left out, so a
        # share table can show that it was paid nothing.
        return {hk: result.weights.get(hk, 0.0) for hk in list(population) + [BURN_HOTKEY]}
