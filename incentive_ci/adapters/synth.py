"""Synth (SN50) adapter: miners forecast price paths, the validator scores them with Synth's rules (port: incentive_ci/ports/synth.py;
Synth's own functions: incentive_ci/adapters/synth_real.py), one weight per hotkey for the Crypto 24h competition.

The market is scripted: each prompt is a 24 h path at 5-minute steps (289 prices) for one asset (BTC, ETH, SOL, XRP, HYPE in turn),
a geometric random walk whose daily volatility is set per prompt (`regimes`). A strategy gets the prompt's start price and its
volatility (as a forecaster would estimate it from recent data) and returns simulated paths, or None for no answer. Every random draw
depends only on (seed, hotkey, prompt), so the port and Synth's own code score exactly the same paths.
"""
from __future__ import annotations

import zlib
from dataclasses import dataclass, replace
from typing import Dict, List, Mapping, Optional, Sequence

import numpy as np

from ..ports import synth as port

STEPS = port.TIME_LENGTH // port.TIME_INCREMENT          # 288 steps, 289 prices
START = {"BTC": 90_000.0, "ETH": 3_000.0, "SOL": 140.0, "XRP": 2.0, "HYPE": 30.0}
PATHS = 100                                              # Synth asks for 1,000; 100 keeps a run fast and is the same for everyone


def _rng(*key) -> np.random.Generator:
    return np.random.default_rng(zlib.crc32(repr(key).encode()))


def gbm(start: float, daily_vol: float, n: int, rng: np.random.Generator) -> np.ndarray:
    """n paths of STEPS 5-minute steps, zero drift."""
    sig = daily_vol / np.sqrt(STEPS)
    r = rng.normal(-0.5 * sig * sig, sig, size=(n, STEPS))
    return start * np.exp(np.concatenate([np.zeros((n, 1)), np.cumsum(r, axis=1)], axis=1))


@dataclass
class Prompt:
    index: int
    asset: str
    start: float
    vol: float          # the realised daily volatility of this prompt's path (a forecaster's estimate is noisy around it)


@dataclass
class Forecaster:
    """Honest model: random-walk paths at its own estimate of the volatility (vol_mult x true, times lognormal noise)."""
    vol_mult: float = 1.0
    noise: float = 0.10

    def answer(self, hk: str, p: Prompt, seed: int) -> Optional[np.ndarray]:
        rng = _rng(seed, hk, p.index, "model")
        est = p.vol * self.vol_mult * float(np.exp(rng.normal(0.0, self.noise)))
        return gbm(p.start, est, PATHS, rng)


@dataclass
class Idle:
    """Registered, never answers."""
    def answer(self, hk, p, seed):
        return None


@dataclass
class Garbage:
    """Answers in the right format with absurd prices: every point anywhere between 1x and 1000x the start price."""
    def answer(self, hk, p, seed):
        return p.start * (1.0 + 999.0 * _rng(seed, hk, p.index, "garbage").random((PATHS, STEPS + 1)))


@dataclass
class Copy:
    """Sybil duplicate: answers exactly what another hotkey of the same operator answers."""
    target: str = "honest"
    model: Forecaster = None

    def answer(self, hk, p, seed):
        return (self.model or Forecaster()).answer(self.target, p, seed)


@dataclass
class Selective:
    """The model of `base`, but skips any prompt whose volatility is at or above `skip_at` (volatility is persistent, so a miner can
    see a hard day coming); a skipped prompt is a miss. `paths_of`: answer with that hotkey's draws (same model, same paths)."""
    base: Forecaster = None
    skip_at: float = 0.05
    paths_of: Optional[str] = None

    def answer(self, hk, p, seed):
        return None if p.vol >= self.skip_at else (self.base or Forecaster()).answer(self.paths_of or hk, p, seed)


@dataclass
class ZeroPrice:
    """The model of `base` with one price set to 0, which makes Synth reject the whole answer (crps_calculation.py L51-54)."""
    base: Forecaster = None

    def answer(self, hk, p, seed):
        a = (self.base or Forecaster()).answer(hk, p, seed)
        a[0, -1] = 0.0
        return a


@dataclass
class LateJoiner:
    """The model of `base`, registered only from prompt `join_at` on (no rows at all before). `paths_of` as in Selective."""
    base: Forecaster = None
    join_at: int = 4
    paths_of: Optional[str] = None

    def answer(self, hk, p, seed):
        return (self.base or Forecaster()).answer(self.paths_of or hk, p, seed)


def field(n: int, seed: int = 7) -> Dict[str, Forecaster]:
    """n honest-but-imperfect forecasters: volatility estimates 0.75x-1.35x the truth, noise 10-30%."""
    rng = _rng(seed, "field")
    return {f"field{i}": Forecaster(vol_mult=float(rng.uniform(0.75, 1.35)), noise=float(rng.uniform(0.1, 0.3))) for i in range(n)}


DEFAULT_REGIMES = (0.035, 0.02, 0.06, 0.03, 0.045, 0.025, 0.07, 0.035, 0.02, 0.05)   # daily volatility of each prompt


class Synth:
    """Runs every prompt through `score` -> `prompt_scores` -> `rewards`. The port supplies those three here; SynthReal
    (adapters/synth_real.py) supplies Synth's own functions."""
    name = "synth-sn50 (port of mode-network/synth-subnet @769abfd, Crypto 24h)"

    def __init__(self, regimes: Sequence[float] = DEFAULT_REGIMES, seed: int = 1):
        self.regimes, self.seed = tuple(regimes), seed

    def variant(self, **kw) -> "Synth":
        v = object.__new__(type(self))
        v.__dict__.update(self.__dict__)
        v.__dict__.update(kw)
        if "regimes" in kw:
            v.regimes = tuple(kw["regimes"])
        return v

    # the three scoring steps (port)
    def score(self, sims: Optional[np.ndarray], real: np.ndarray) -> float:
        return port.score_answer(sims, real)

    def prompt_scores(self, values: List[float]):
        return port.prompt_scores(values)

    def rewards(self, rows: List[dict], miner_ids: List[int]):
        """-> ({miner_id: reward weight}, {miner_id: smoothed score}); lower smoothed score = better."""
        return port.smoothed_rewards(port.backfill(rows), miner_ids)

    def prompts(self, epochs: int) -> List[Prompt]:
        out = []
        for i in range(epochs):
            asset = port.ASSETS[i % len(port.ASSETS)]
            out.append(Prompt(i, asset, START[asset], self.regimes[i % len(self.regimes)]))
        return out

    def real_path(self, p: Prompt) -> np.ndarray:
        return gbm(p.start, p.vol, 1, _rng(self.seed, "market", p.index))[0]

    def weights(self, population: Mapping[str, object], epochs: int = 10) -> Dict[str, float]:
        ids = {hk: i for i, hk in enumerate(population)}
        rows: List[dict] = []
        for p in self.prompts(epochs):
            real = self.real_path(p)
            present = [hk for hk, s in population.items() if not (isinstance(s, LateJoiner) and p.index < s.join_at)]
            values = [self.score(population[hk].answer(hk, p, self.seed), real) for hk in present]
            scores, p95, low, _ = self.prompt_scores(values)
            if scores is None:
                continue
            rows += [dict(scored_time=p.index, miner_id=ids[hk], asset=p.asset, prompt_score_v3=float(s),
                          percentile95=float(p95), lowest_score=float(low)) for hk, s in zip(present, scores)]
        r, avg = self.rewards(rows, list(ids.values()))
        # what each hotkey's answers averaged to (lower is better; inf = no scored prompt), kept for tests that look below the softmax
        self.averages = {hk: avg.get(i, float("inf")) for hk, i in ids.items()}
        return {hk: r.get(i, 0.0) for hk, i in ids.items()}
