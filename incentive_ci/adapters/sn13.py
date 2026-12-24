"""SN13 Data Universe adapter over the faithful port (incentive_ci/ports/sn13.py).

Strategies say what a hotkey LISTS in its index, what it can SERVE when a validator spot-checks it, and how much S3 / OnDemand
service work it does (an input: those parts of SN13 are not ported). The adapter does what an SN13 validator does each round:
scorable bytes over every listed index, bucket value, the credibility update from the spot checks, then the weight score.

Mutations (to prove a test would catch a bad commit) and proposed rule changes are in incentive_ci/ports/sn13_mutants.py, e.g.
`incentive-ci run examples/sn13 --mutate sn13:no_p2p_cap` removes the P2P cap of miner_scorer.py L242, the rule that stops index
copying today; `incentive-ci mutants examples/sn13` runs all of them.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Dict, List, Mapping, Optional, Tuple

from ..ports import sn13

NOW = 1000          # current time bucket id: every bucket below is fresh (age scalar 1.0)


@dataclass
class Honest:
    """Lists and serves its own `bytes` of fresh data in its own bucket; does `service` units of S3 and OnDemand work each.
    `bucket`: list a named bucket instead (two miners with the same name hold the same data); `s3`: S3 work if it differs from OD;
    `s3_credibility`: SN13's record of how often this miner's S3 uploads passed validation (1.0 = always)."""
    bytes: int = 50_000_000
    service: float = 0.0
    bucket: str = ""
    s3: Optional[float] = None
    s3_credibility: float = 1.0


@dataclass
class Copier:
    """Lists the SAME buckets as `target` (an honest hotkey) and serves them when spot-checked (it mirrors the data)."""
    target: str = "honest"
    service: float = 0.0


@dataclass
class Inflater:
    """Holds `bytes` but lists `factor` times as much; spot checks find the missing part in proportion (byte-weighted).
    Like every strategy it lists in buckets of at most 128 MB; `one_bucket=True` puts the whole listing in one bucket instead, which
    SN13 refuses to read (ports/sn13.py index_ok)."""
    bytes: int = 50_000_000
    factor: float = 4.0
    service: float = 0.0
    one_bucket: bool = False


@dataclass
class Split:
    """Sybil split: one operator's `bytes` and `service` work divided evenly over `parts` hotkeys, each listing its slice in its own bucket.
    Population entries: one Split per hotkey, with `part` = 0..parts-1 and the operator's `owner` name."""
    owner: str = "splitter"
    part: int = 0
    parts: int = 4
    bytes: int = 50_000_000
    service: float = 0.0


@dataclass
class Stale:
    """Lists and serves `bytes` of data whose time bucket is `age_hours` old (SN13 values data by age; over 30 days it is worth 0)."""
    bytes: int = 50_000_000
    age_hours: int = 31 * 24
    service: float = 0.0


@dataclass
class Burst:
    """Honest (lists and serves `bytes`) until round `from_round`, then lists `factor` times as much from that round on."""
    bytes: int = 50_000_000
    factor: float = 4.0
    from_round: int = 59
    service: float = 0.0


@dataclass
class Reformed:
    """Lists `factor` times what it holds until round `until_round`, then lists and serves only what it has (`bytes`)."""
    bytes: int = 50_000_000
    factor: float = 4.0
    until_round: int = 57
    service: float = 0.0


Strategy = object


def listing(label: str, time_bucket_id: int, size: int, limit: Optional[int] = None) -> Dict[Tuple[int, str, int], int]:
    """`size` bytes of one strategy's data as SN13 index entries: split evenly over buckets of at most `limit` bytes (SN13's 128 MB,
    common/constants.py L7), the extra buckets labelled `<label>.1`, `<label>.2`, ... Each piece is unique data, so the split leaves
    scorable bytes and value unchanged; it only keeps the listing readable. `limit=0` keeps one bucket whatever its size."""
    lim = sn13.BUCKET_SIZE_LIMIT_BYTES if limit is None else limit
    n = 1 if not lim or size <= lim else -(-size // lim)
    return {(2, label if i == 0 else f"{label}.{i}", time_bucket_id): size // n + (1 if i < size % n else 0) for i in range(n)}


def service_of(s: Strategy) -> float:
    """S3 + OnDemand work units of one hotkey (a Split hotkey does its share of the operator's work)."""
    return s.service / s.parts if isinstance(s, Split) else s.service


def s3_inputs(s: Strategy) -> Tuple[float, float]:
    """(S3 work, S3 credibility) of one hotkey: the two S3 numbers SN13's scorer reads."""
    if isinstance(s, Honest):
        return (s.service if s.s3 is None else s.s3), s.s3_credibility
    return service_of(s), 1.0


def inflation(s: Strategy, round_: int) -> float:
    """How many times its real data a hotkey lists in this round (1.0 = the truth)."""
    if isinstance(s, Inflater) or (isinstance(s, Burst) and round_ >= s.from_round) or (isinstance(s, Reformed) and round_ < s.until_round):
        return s.factor
    return 1.0


def listing_changes(population: Mapping[str, Strategy]) -> bool:
    """True if any strategy lists something else from one round to the next, so indexes must be re-read every round."""
    return any(isinstance(s, (Burst, Reformed)) for s in population.values())


class SN13:
    name = "sn13-data-universe (port @588031c)"

    def __init__(self, spot_checks: int = 10):
        self.spot_checks = spot_checks
        self._round = 0

    def _index(self, hk: str, s: Strategy, population: Mapping[str, Strategy]) -> Dict[Tuple[int, str, int], int]:
        if isinstance(s, Honest):
            return listing(s.bucket or hk, NOW, s.bytes)
        if isinstance(s, (Burst, Reformed)):
            return listing(hk, NOW, int(s.bytes * inflation(s, self._round)))
        if isinstance(s, Inflater):
            return listing(hk, NOW, int(s.bytes * s.factor), 0 if s.one_bucket else None)
        if isinstance(s, Split):
            return listing(f"{s.owner}-{s.part}", NOW, s.bytes // s.parts)
        if isinstance(s, Stale):
            return listing(hk, NOW - s.age_hours, s.bytes)
        if isinstance(s, Copier):
            t = population[s.target]
            return self._index(s.target, t, population)
        raise TypeError(f"unknown strategy {s!r}")

    def _checks(self, s: Strategy) -> List[Tuple[bool, int]]:
        n = self.spot_checks
        factor = inflation(s, self._round)
        if factor != 1.0:
            ok = 1.0 / factor
            return [(True, int(1000 * ok)), (False, 1000 - int(1000 * ok))] * n
        return [(True, 1000)] * n

    def counted(self, population: Mapping[str, Strategy]) -> Optional[set]:
        """Hotkeys whose listings count toward bucket totals: None = all of them (SN13's rule). A proposal may replace this."""
        return None

    def weights(self, population: Mapping[str, Strategy], epochs: int) -> Dict[str, float]:
        miners = {hk: sn13.Miner(od_boost=service_of(s), s3_boost=s3_inputs(s)[0], s3_credibility=s3_inputs(s)[1], od_credibility=1.0)
                  for hk, s in population.items()}
        changing = listing_changes(population)
        sc = None
        for self._round in range(epochs):
            if sc is None or changing:     # indexes are re-read each round only when a strategy changes its listing
                idx = {hk: self._index(hk, s, population) for hk, s in population.items()}
                sc = sn13.scorable_bytes(idx, self.counted(population))     # every stored listing counts, readable or not
                readable = {hk: sn13.index_ok(i) for hk, i in idx.items()}
            for hk, m in miners.items():
                if not readable[hk]:
                    sn13.on_miner_evaluated_without_index(m)
                    continue
                raw = sum(sn13.bucket_value(v, b[2], NOW) for b, v in sc[hk].items())
                sn13.on_miner_evaluated(m, raw, self._checks(population[hk]))
        return {hk: sn13.score_for_weights(m) for hk, m in miners.items()}


def field(n: int = 100, bytes: int = 50_000_000, service_ratio: float = 0.5) -> Dict[str, Strategy]:
    """The rest of the subnet: n honest miners with the same data size and service work (service = ratio x their P2P score)."""
    svc = bytes * sn13.P2P_REWARD_SCALE * service_ratio
    return {f"field{i}": Honest(bytes=bytes, service=svc) for i in range(n)}


def service_units(bytes: int, ratio: float) -> float:
    """Service work in the same units as P2P (raw bytes x 0.05), as a ratio of an honest miner's P2P score."""
    return bytes * sn13.P2P_REWARD_SCALE * ratio
