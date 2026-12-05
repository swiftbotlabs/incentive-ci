"""SN13 Data Universe adapter over the faithful port (incentive_ci/ports/sn13.py).

Strategies say what a hotkey LISTS in its index, what it can SERVE when a validator spot-checks it, and how much S3 / OnDemand
service work it does (an input: those parts of SN13 are not ported). The adapter does what an SN13 validator does each round:
scorable bytes over every listed index, bucket value, the credibility update from the spot checks, then the weight score.

Mutations (to prove a test would catch a bad commit): INCENTIVE_CI_MUTATION=sn13:no_p2p_cap removes the P2P cap of
miner_scorer.py L242, the rule that stops index copying today.
"""
from __future__ import annotations

import os
from dataclasses import dataclass
from typing import Dict, List, Mapping, Optional, Tuple

from ..ports import sn13

NOW = 1000          # current time bucket id: every bucket below is fresh (age scalar 1.0)


@dataclass
class Honest:
    """Lists and serves its own `bytes` of fresh data in its own bucket; does `service` units of S3 and OnDemand work each."""
    bytes: int = 50_000_000
    service: float = 0.0


@dataclass
class Copier:
    """Lists the SAME buckets as `target` (an honest hotkey) and serves them when spot-checked (it mirrors the data)."""
    target: str = "honest"
    service: float = 0.0


@dataclass
class Inflater:
    """Holds `bytes` but lists `factor` times as much; spot checks find the missing part in proportion (byte-weighted)."""
    bytes: int = 50_000_000
    factor: float = 4.0
    service: float = 0.0


@dataclass
class Split:
    """Sybil split: one operator's `bytes` and `service` work divided evenly over `parts` hotkeys, each listing its slice in its own bucket.
    Population entries: one Split per hotkey, with `part` = 0..parts-1 and the operator's `owner` name."""
    owner: str = "splitter"
    part: int = 0
    parts: int = 4
    bytes: int = 50_000_000
    service: float = 0.0


Strategy = object


def _mutation() -> str:
    return os.environ.get("INCENTIVE_CI_MUTATION", "")


class SN13:
    name = "sn13-data-universe (port @588031c)"

    def __init__(self, spot_checks: int = 10):
        self.spot_checks = spot_checks

    def _index(self, hk: str, s: Strategy, population: Mapping[str, Strategy]) -> Dict[Tuple[int, str, int], int]:
        if isinstance(s, Honest):
            return {(2, hk, NOW): s.bytes}
        if isinstance(s, Inflater):
            return {(2, hk, NOW): int(s.bytes * s.factor)}
        if isinstance(s, Split):
            return {(2, f"{s.owner}-{s.part}", NOW): s.bytes // s.parts}
        if isinstance(s, Copier):
            t = population[s.target]
            return self._index(s.target, t, population)
        raise TypeError(f"unknown strategy {s!r}")

    def _checks(self, s: Strategy) -> List[Tuple[bool, int]]:
        n = self.spot_checks
        if isinstance(s, Inflater):
            ok = 1.0 / s.factor if s.factor > 0 else 1.0
            return [(True, int(1000 * ok)), (False, 1000 - int(1000 * ok))] * n
        return [(True, 1000)] * n

    def weights(self, population: Mapping[str, Strategy], epochs: int) -> Dict[str, float]:
        idx = {hk: self._index(hk, s, population) for hk, s in population.items()}
        sc = sn13.scorable_bytes(idx)
        def svc(s):
            return s.service / s.parts if isinstance(s, Split) else s.service
        miners = {hk: sn13.Miner(od_boost=svc(s), s3_boost=svc(s), s3_credibility=1.0, od_credibility=1.0)
                  for hk, s in population.items()}
        for _ in range(epochs):
            for hk, m in miners.items():
                raw = sum(sn13.bucket_value(v, b[2], NOW) for b, v in sc[hk].items())
                sn13.on_miner_evaluated(m, raw, self._checks(population[hk]))
        if _mutation() == "sn13:no_p2p_cap":
            return {hk: m.raw_score * sn13.P2P_REWARD_SCALE * m.credibility ** sn13.CREDIBILITY_EXP + 2 * m.od_boost
                    for hk, m in miners.items()}
        return {hk: sn13.score_for_weights(m) for hk, m in miners.items()}


def field(n: int = 100, bytes: int = 50_000_000, service_ratio: float = 0.5) -> Dict[str, Strategy]:
    """The rest of the subnet: n honest miners with the same data size and service work (service = ratio x their P2P score)."""
    svc = bytes * sn13.P2P_REWARD_SCALE * service_ratio
    return {f"field{i}": Honest(bytes=bytes, service=svc) for i in range(n)}


def service_units(bytes: int, ratio: float) -> float:
    """Service work in the same units as P2P (raw bytes x 0.05), as a ratio of an honest miner's P2P score."""
    return bytes * sn13.P2P_REWARD_SCALE * ratio
