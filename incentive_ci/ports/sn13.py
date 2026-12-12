"""SN13 Data Universe miner scoring, PORTED for offline testing. This is a faithful port, NOT SN13's own code.

Ported from macrocosm-os/data-universe at commit 588031c45e9ba63a5d374950db44f769dd515e2f (27 Nov 2026, MIT licence), by reading it.
Every rule below cites the file and line it reproduces. tests/test_sn13_port.py pins the port to SN13's own published test
expectations (tests/storage/validator/test_sqlite_memory_validator_storage.py and tests/rewards/test_miner_scorer.py).
What is NOT ported: S3 upload validation and OnDemand job handling themselves. Their outputs (s3_boost, s3_credibility,
ondemand_boosts, ondemand_credibility, od_coverage_mult) are inputs of a strategy here, so a test states them explicitly.
"""
from dataclasses import dataclass, field
from typing import Dict, List, Optional, Set, Tuple

# rewards/miner_scorer.py
STARTING_CREDIBILITY = 0.0      # L43
CREDIBILITY_EXP = 2.5           # L49
P2P_REWARD_SCALE = 0.05         # L63
CRED_ALPHA = 0.15               # L77 (cred_alpha default)
# common/constants.py L22 + rewards/data_desirability_lookup.py L58
MAX_AGE_IN_HOURS = 30 * 24
# common/constants.py L7 (utils.mb_to_bytes(128)): the most one listed bucket may hold
BUCKET_SIZE_LIMIT_BYTES = 128 * 1024 * 1024

Bucket = Tuple[int, str, int]   # (source, label, time_bucket_id)


def scorable_bytes(indexes: Dict[str, Dict[Bucket, int]], counted: Optional[Set[str]] = None) -> Dict[str, Dict[Bucket, int]]:
    """storage/validator/sqlite_memory_validator_storage.py L257-282 (read_miner_index SQL) and L300 (int()):
    each miner's scorable bytes in a bucket = size * size * 1.0 / (sum of size over every miner holding that bucket), truncated to int.
    `counted` (NOT in SN13; default None = SN13's rule, every miner counts) limits the bucket totals to those hotkeys, for testing
    proposed rule changes (see ports/sn13_mutants.py)."""
    totals: Dict[Bucket, int] = {}
    for hk, idx in indexes.items():
        if counted is not None and hk not in counted:
            continue
        for b, size in idx.items():
            totals[b] = totals.get(b, 0) + size
    return {hk: {b: int(size * size * 1.0 / totals[b]) if totals.get(b) and (counted is None or hk in counted) else 0
                 for b, size in idx.items()} for hk, idx in indexes.items()}


def index_ok(index: Dict[Bucket, int]) -> bool:
    """common/data_v2.py L57-64: ScorableDataEntityBucket raises ValueError for a bucket over BUCKET_SIZE_LIMIT_BYTES. That happens
    inside read_miner_index, after the index was stored (the compressed index itself is not size-checked, common/data.py L192-211), so
    the miner's listings still count in every bucket total while the validator gets no index for it (vali_utils/miner_evaluator.py
    L1376-1380). Found by running SN13's own code (examples/sn13/real/); the port had no such rule before."""
    return all(0 <= size <= BUCKET_SIZE_LIMIT_BYTES for size in index.values())


def on_miner_evaluated_without_index(m: "Miner") -> None:
    """vali_utils/miner_evaluator.py L864-879 + rewards/miner_scorer.py L704-705: no index = one failed validation of 0 bytes, so the
    credibility EMA moves toward 0; the last raw score is kept (it is what get_scores_for_weights reads)."""
    update_credibility(m, [(False, 0)])


def age_scalar(time_bucket_id: int, current_time_bucket_id: int, max_age_in_hours: int = MAX_AGE_IN_HOURS) -> float:
    """rewards/data_value_calculator.py L87-111 (_scale_factor_for_age)."""
    age = max(0, current_time_bucket_id - time_bucket_id)
    if age > max_age_in_hours:
        return 0.0
    return 1.0 - (age / (2 * max_age_in_hours))


def bucket_value(scorable: int, time_bucket_id: int, now_bucket: int, source_weight: float = 1.0, scale: float = 1.0) -> float:
    """rewards/data_value_calculator.py L74-85 (no matching job): source weight * default scale factor * age scalar * scorable bytes.
    (With matching jobs, L44-70, `scale` is the sum of job weights; the factor is common to every miner in a bucket.)"""
    return source_weight * scale * age_scalar(time_bucket_id, now_bucket) * scorable


@dataclass
class Miner:
    """One uid's state, as MinerScorer keeps it (rewards/miner_scorer.py L81-110)."""
    credibility: float = STARTING_CREDIBILITY
    raw_score: float = 0.0          # self.scorable_bytes[uid]
    s3_boost: float = 0.0           # strategy input (S3 validation is not ported)
    s3_credibility: float = 0.1     # STARTING_S3_CREDIBILITY L46; strategy input
    od_boost: float = 0.0           # strategy input (OnDemand is not ported)
    od_credibility: float = 0.5     # STARTING_ONDEMAND_CREDIBILITY L57; strategy input
    od_coverage_mult: float = 1.0   # L104; strategy input
    history: List[float] = field(default_factory=list)


def update_credibility(m: Miner, validation: List[Tuple[bool, int]], cred_alpha: float = CRED_ALPHA) -> None:
    """rewards/miner_scorer.py L715-743 (_update_credibility): byte-weighted pass rate, EMA with alpha 0.15."""
    total = sum(n for _, n in validation)
    cred = sum(n for ok, n in validation if ok) / float(total) if total > 0 else 0.0
    m.credibility = cred_alpha * cred + (1 - cred_alpha) * m.credibility


def on_miner_evaluated(m: Miner, raw: float, validation: List[Tuple[bool, int]]) -> None:
    """rewards/miner_scorer.py L626-690: a raw score above the previous one scales credibility by (previous/new)^(1/2.5) (L664-670),
    then the credibility EMA (L680)."""
    prev = m.raw_score
    if prev > 0 and raw > prev:
        m.credibility *= (prev / raw) ** (1 / CREDIBILITY_EXP)
    m.raw_score = raw
    update_credibility(m, validation)


def s3_component(s3_boost: float, s3_cred: float, od_component: float) -> float:
    """rewards/miner_scorer.py L202-213: S3 boost capped at 2x the OD component, then scaled by credibility."""
    if od_component <= 0:
        return 0.0
    return min(s3_boost, od_component * 2) * s3_cred


def score_for_weights(m: Miner) -> float:
    """rewards/miner_scorer.py L215-246 (get_scores_for_weights): P2P = raw * 0.05 * cred^2.5, capped at S3 + OD (L242);
    P2P alone, with no S3 and no OD component, counts 0."""
    p2p = m.raw_score * P2P_REWARD_SCALE * m.credibility ** CREDIBILITY_EXP
    od = m.od_boost * m.od_credibility * m.od_coverage_mult
    s3 = s3_component(m.s3_boost, m.s3_credibility ** CREDIBILITY_EXP, od)
    service = s3 + od
    p2p_capped = min(p2p, service) if service > 0 else 0.0
    return p2p_capped + s3 + od


def evaluation_score(m: Miner) -> float:
    """rewards/miner_scorer.py L682-694 (self.scores after on_miner_evaluated): P2P + S3 + OD, P2P NOT capped (the cap is only in
    get_scores_for_weights); OD here has no coverage multiplier."""
    p2p = m.raw_score * P2P_REWARD_SCALE * m.credibility ** CREDIBILITY_EXP
    od = m.od_boost * m.od_credibility
    return p2p + s3_component(m.s3_boost, m.s3_credibility ** CREDIBILITY_EXP, od) + od
