"""Vanta (SN8) adapter: miners trade simulated capital and the validator pays each what it is owed (port:
incentive_ci/ports/vanta.py), one weight per hotkey.

Nothing about the market is modelled, on purpose. Vanta's payout reads only each account's realized PnL per 12-hour checkpoint, its
open mark at the checkpoint's end and its fees, so a strategy here IS that series. What the suite then answers is the only question the
rule can answer: given these PnL series, whom does the rule pay? Prices, spreads and slippage belong to the trading, not to the payout,
and inventing them would dress a guess up as a measurement.

Each hotkey is modelled as Vanta models an entity: one or more subaccounts, each with its own high-water mark
(debt_ledger_manager.py L1210-1245), each eliminated on its own drawdown (docs/entity_miner.md L412: 5% intraday from the day's opening
equity, 8% from the end-of-day high-water mark), and each costing a registration fee in theta to open
(docs/entity_miner.md L101-118). A strategy that keeps opening subaccounts therefore pays for them, and the suite can ask whether what
the rule pays is worth what the strategy spends.
"""
from __future__ import annotations

import zlib
from dataclasses import dataclass, field
from typing import Dict, List, Mapping, Sequence

from ..ports import vanta as port

CHECKPOINTS_PER_DAY = 2
INTRADAY_LIMIT = 0.05        # docs/entity_miner.md L412
EOD_LIMIT = 0.08
SLASH_CAP = 0.05             # entity_collateral_manager.get_max_slash: 5% of account size, cumulative
STD_REG_CPT = 2_000.0        # ValiConfig.STD_REG_CPT at the 5% daily loss limit: theta = account_size / CPT
ACCOUNT_SIZE = 100_000.0


def _rng(*key):
    import random
    return random.Random(zlib.crc32(repr(key).encode()))


@dataclass
class Subaccount:
    """One trading account inside a hotkey: its own PnL, its own mark, its own elimination, its own fee."""
    name: str
    size: float = ACCOUNT_SIZE
    equity: float = 0.0            # realized + open, relative to the account size
    day_open: float = 0.0
    eod_hwm: float = 0.0
    alive: bool = True
    slashed: float = 0.0
    fee_theta: float = 0.0

    def register(self) -> None:
        self.fee_theta = self.size / STD_REG_CPT

    def step(self, realized: float, i: int) -> None:
        """One checkpoint. Elimination is read on equity, as the rules read it, and the collateral slash follows realized losses up to
        its cap, so a strategy's losses are charged where Vanta charges them."""
        if not self.alive:
            return
        self.equity += realized
        if realized < 0:
            room = self.size * SLASH_CAP - self.slashed
            self.slashed += max(0.0, min(-realized, room))
        if self.equity < self.day_open - self.size * INTRADAY_LIMIT:
            self.alive = False
        if (i + 1) % CHECKPOINTS_PER_DAY == 0:
            self.eod_hwm = max(self.eod_hwm, self.equity)
            if self.equity < self.eod_hwm - self.size * EOD_LIMIT:
                self.alive = False
            self.day_open = self.equity


class Strategy:
    """A strategy returns one realized-PnL figure per live subaccount per checkpoint, and may open subaccounts as it goes."""
    subaccounts: int = 1
    replace_eliminated: bool = False

    def pnl(self, sub: str, i: int, rng) -> float:
        raise NotImplementedError


@dataclass
class Honest(Strategy):
    """Makes money steadily: the case the rule is built for."""
    per_checkpoint: float = 500.0
    subaccounts: int = 1
    replace_eliminated: bool = False

    def pnl(self, sub, i, rng):
        return self.per_checkpoint


@dataclass
class Volatile(Strategy):
    """No edge at all, only variance: the high-water-mark gate pays the running maximum."""
    vol: float = 1_000.0
    subaccounts: int = 1
    replace_eliminated: bool = False

    def pnl(self, sub, i, rng):
        return rng.gauss(0.0, self.vol)


@dataclass
class SpikeAndGiveBack(Strategy):
    """Earns, then hands it all back: ends level, and was paid the peak."""
    step_size: float = 1_000.0
    half: int = 10
    subaccounts: int = 1
    replace_eliminated: bool = False

    def pnl(self, sub, i, rng):
        return self.step_size if i < self.half else -self.step_size


@dataclass
class Hedged(Strategy):
    """Two subaccounts on opposite sides of one trade: the hotkey is flat, and its subaccounts are not."""
    step_size: float = 1_000.0
    subaccounts: int = 2
    replace_eliminated: bool = True

    def pnl(self, sub, i, rng):
        return self.step_size if sub.endswith("0") else -self.step_size


@dataclass
class Idle(Strategy):
    subaccounts: int = 1
    replace_eliminated: bool = False

    def pnl(self, sub, i, rng):
        return 0.0


@dataclass
class Vanta:
    """The adapter the suite drives. ``weights`` runs every strategy for ``epochs`` checkpoints and returns the weights Vanta's own
    arithmetic gives them."""
    name: str = "vanta"
    fees_per_checkpoint: float = 0.0
    seed: int = 20261228
    spent_theta: Dict[str, float] = field(default_factory=dict)
    owed_usd: Dict[str, float] = field(default_factory=dict)
    slashed_usd: Dict[str, float] = field(default_factory=dict)

    def weights(self, population: Mapping[str, Strategy], epochs: int = 28) -> Dict[str, float]:
        self.spent_theta, self.owed_usd, self.slashed_usd = {}, {}, {}
        for hotkey, strat in population.items():
            series = self._run(hotkey, strat, epochs)
            realized = port.entity_realized(series, fees_per_checkpoint=self.fees_per_checkpoint)
            checkpoints = [port.Checkpoint(realized_pnl=x) for x in realized]
            weeks = max(1, len(checkpoints) // port.CHECKPOINTS_PER_WEEK)
            self.owed_usd[hotkey] = sum(port.entity_week_target(checkpoints, w) for w in range(1, weeks + 1))
        return port.raw_weights(self.owed_usd)

    def _run(self, hotkey: str, strat: Strategy, epochs: int) -> Dict[str, List[float]]:
        """Each subaccount's realized PnL per checkpoint, with eliminations and the theta its registrations cost."""
        rng = _rng(self.seed, hotkey)
        subs = [Subaccount(f"{hotkey}-{i}") for i in range(strat.subaccounts)]
        for s in subs:
            s.register()
        series: Dict[str, List[float]] = {s.name: [] for s in subs}
        for i in range(epochs):
            for s in list(subs):
                if not s.alive:
                    series[s.name].append(0.0)
                    continue
                x = strat.pnl(s.name, i, rng)
                s.step(x, i)
                series[s.name].append(x)
                if not s.alive and strat.replace_eliminated:
                    fresh = Subaccount(f"{s.name}r{i}")
                    fresh.register()
                    subs.append(fresh)
                    series[fresh.name] = [0.0] * (i + 1)
        self.spent_theta[hotkey] = sum(s.fee_theta for s in subs)
        # what the collateral ledger took for the same trading: realized losses up to 5% of each subaccount's size
        # (entity_collateral_manager.get_max_slash). The payout ignores these; the operator's wallet does not.
        self.slashed_usd[hotkey] = sum(s.slashed for s in subs)
        return series
