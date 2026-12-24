"""Faithful port of Synth's (SN50) scoring for one competition, from mode-network/synth-subnet at commit 769abfd (24 Nov 2026, MIT).

Every function cites the file and lines it reproduces. Synth scores each miner's simulated price paths against the realised path with
CRPS over several horizons, turns each prompt's CRPS values into prompt scores (outliers capped, misses filled, best subtracted), takes a
per-miner weighted mean over the scoring window (new miners backfilled with the worst score) and pays by a softmax with negative beta.
`examples/synth/real/` runs the same suite on Synth's own functions and compares them with this port number by number.

Ported: synth/validator/crps_calculation.py (price CRPS; the volatility CRPS of the 1h competition is not ported, the Crypto 24h
competition used here has none), synth/validator/reward.py compute_prompt_scores + compute_softmax, synth/validator/moving_average.py
prepare_df_for_moving_average + compute_smoothed_score (without pandas), and the -1 cases of reward.py _crps_worker. CRPS is
properscoring.crps_ensemble with equal weights: mean|x - y| - 0.5 * mean over all pairs |x_i - x_j|.
"""
from __future__ import annotations

from typing import Dict, List, Optional, Sequence, Tuple

import numpy as np

SYNTH_COMMIT = "769abfd8e9041480647e48cfe09e27d53cbc2782"

OUTLIER_SCORE_MEDIAN_MULTIPLE = 10.0     # synth/validator/reward.py L418
SMOOTHED_SCORE_COEFFICIENT = 1 / 4       # synth/validator/competition_config.py L8
# CRYPTO_24H, synth/validator/competition_config.py L55-75
TIME_LENGTH = 86400
TIME_INCREMENT = 300
SCORING_INTERVALS = {"5min": 300, "30min": 1800, "3hour": 10800, "24hour_abs": 86400}
SOFTMAX_BETA = -0.15
ASSETS = ["BTC", "ETH", "SOL", "XRP", "HYPE"]
# synth/validator/moving_average.py L20-34 (the crypto assets)
ASSET_COEFFICIENTS = {"BTC": 1.0, "ETH": 0.7064366394033871, "SOL": 0.6310037175639559, "XRP": 0.5658394110809131,
                      "HYPE": 0.4784547133706857}


def crps_ensemble(y: float, x: np.ndarray) -> float:
    """properscoring.crps_ensemble(y, x), equal weights, no NaN in x."""
    x = np.sort(np.asarray(x, dtype=float))
    n = x.size
    spread = float(np.sum(x * (2 * np.arange(n) - n + 1))) / (n * n)      # 0.5 * mean |x_i - x_j| over all n*n pairs
    return float(np.mean(np.abs(x - y))) - spread


def crps_columns(y: np.ndarray, sims: np.ndarray) -> np.ndarray:
    """crps_ensemble for each column t of sims (shape runs x T) against y[t]; the same numbers, vectorised."""
    s = np.sort(sims, axis=0)
    n = s.shape[0]
    spread = (s * (2 * np.arange(n) - n + 1)[:, None]).sum(axis=0) / (n * n)
    return np.mean(np.abs(s - y[None, :]), axis=0) - spread


def label_observed_blocks(arr: np.ndarray) -> np.ndarray:
    """crps_calculation.py L259-269."""
    not_nan = ~np.isnan(arr)
    block_start = not_nan & np.concatenate(([True], ~not_nan[:-1]))
    group_numbers = np.cumsum(block_start) - 1
    return np.where(not_nan, group_numbers, -1)


def price_changes(paths: np.ndarray, steps: int, absolute: bool = False, gap: bool = False) -> np.ndarray:
    """crps_calculation.py L272-302 (calculate_price_changes_over_intervals)."""
    p = paths[:, ::steps]
    if gap:
        p = p[:, :2]
    if absolute:
        return p[:, 1:]
    return (np.diff(p, axis=1) / p[:, :-1]) * 10_000


def sum_crps_over_blocks(sim: np.ndarray, real: np.ndarray, blocks: np.ndarray, absolute: bool, real_path: np.ndarray) -> float:
    """crps_calculation.py L218-256."""
    total = 0.0
    for b in np.unique(blocks):
        if b == -1:
            continue
        m = blocks == b
        v = crps_columns(real[0, m], sim[:, m])
        if absolute:
            v = v / real_path[-1] * 10_000                                  # L250-252
        total += float(v.sum())
    return total


def crps_for_miner(sims: np.ndarray, real_path: np.ndarray, time_increment: int = TIME_INCREMENT,
                   intervals: Dict[str, int] = SCORING_INTERVALS) -> float:
    """crps_calculation.py L12-110 (calculate_crps_for_miner), the total only."""
    total = 0.0
    for name, seconds in intervals.items():
        steps = int(seconds / time_increment)
        absolute, gap = name.endswith("_abs"), name.endswith("_gaps")
        if absolute:
            while real_path[::steps].shape[0] == 1 and steps > 1:          # L44-48
                steps -= 1
        if np.any(sims == 0):                                               # L51-54: a zero price rejects the whole answer
            return -1.0
        sim_c = price_changes(sims, steps, absolute, gap)
        real_c = price_changes(real_path.reshape(1, -1), steps, absolute, gap)
        blocks = label_observed_blocks(real_c[0])
        if len(blocks) == 0:
            continue
        total += float(sum_crps_over_blocks(sim_c, real_c, blocks, absolute, real_path))
    return total


def score_answer(sims: Optional[np.ndarray], real_path: np.ndarray) -> float:
    """reward.py L40-151 (_crps_worker): no answer -> -1 (L58-67); a score that is not finite -> -1 (L110-125)."""
    if sims is None:
        return -1.0
    try:
        s = crps_for_miner(np.asarray(sims, dtype=float), real_path)
    except Exception:                                                       # L136-145
        return -1.0
    return s if np.isfinite(s) else -1.0


def prompt_scores(values: Sequence[float]) -> Tuple[Optional[np.ndarray], float, float, Optional[np.ndarray]]:
    """reward.py L422-472 (compute_prompt_scores): cap at 10x the median raw CRPS, fill misses (-1) with the p95 of the UNCAPPED
    answers, subtract the lowest."""
    return _prompt_scores(values)


def _prompt_scores(values, cap_outliers=True, p95_of_uncapped=True, fill="p95", percentile=95):
    """The keyword arguments exist for the mutation catalogue (ports/synth_mutants.py); Synth's rule is the default."""
    v = np.asarray(values, dtype=float)
    if np.all(v == -1):
        return None, 0, 0, None
    valid = v[v != -1]
    median = float(np.median(valid))
    capped = np.zeros(v.shape, dtype=bool)
    if median > 0 and cap_outliers:                                         # L444
        cap = median * OUTLIER_SCORE_MEDIAN_MULTIPLE                        # L445
        capped = v > cap
        v = np.minimum(v, cap)
    uncapped = v[(v != -1) & ~capped] if p95_of_uncapped else v[v != -1]    # L464
    p95 = np.percentile(uncapped if uncapped.size else v[v != -1], percentile)      # L465-467
    fill_value = {"p95": p95, "lowest": np.min(v[v != -1]), "worst": np.max(uncapped if uncapped.size else v[v != -1])}[fill]
    filled = np.where(v == -1, fill_value, v)                               # L470
    low = np.min(filled)
    return filled - low, p95, low, capped


def softmax(values: np.ndarray, beta: float) -> np.ndarray:
    """reward.py L475-485 (compute_softmax)."""
    if len(values) == 0:
        return np.array([])
    s = beta * np.asarray(values, dtype=float)
    s -= np.max(s)
    e = np.exp(s)
    return e / np.sum(e)


Row = Dict[str, object]       # scored_time (int), miner_id, asset, prompt_score_v3, percentile95, lowest_score


def backfill(rows: List[Row]) -> List[Row]:
    """moving_average.py L39-108 (prepare_df_for_moving_average): a miner first seen after the window start gets the worst score of
    the prompt (percentile95 - lowest_score) for every earlier prompt."""
    times = sorted({r["scored_time"] for r in rows})
    if not times:
        return []
    first_row = {}
    for r in sorted(rows, key=lambda r: (r["scored_time"], r["miner_id"])):
        first_row.setdefault(r["scored_time"], r)                           # L59: the first row of each scored_time
    worst = {t: (first_row[t]["percentile95"] - first_row[t]["lowest_score"], first_row[t]["asset"]) for t in times}
    first = {}
    for r in rows:
        first[r["miner_id"]] = min(first.get(r["miner_id"], r["scored_time"]), r["scored_time"])
    out = [dict(scored_time=r["scored_time"], miner_id=r["miner_id"], prompt_score_v3=r["prompt_score_v3"], asset=r["asset"])
           for r in rows]
    start = times[0]
    for mid, f in first.items():
        if f > start:                                                       # L68
            out += [dict(scored_time=t, miner_id=mid, prompt_score_v3=worst[t][0], asset=worst[t][1]) for t in times if t < f]
    return out


def smoothed_rewards(rows: List[Row], miner_ids: Sequence[int],
                     beta: float = SOFTMAX_BETA) -> Tuple[Dict[int, float], Dict[int, float]]:
    """moving_average.py L111-203 (compute_smoothed_score): per-miner coefficient-weighted mean of prompt scores, inf for a miner
    with none, softmax(beta), times SMOOTHED_SCORE_COEFFICIENT; a miner with an infinite average gets no reward row.
    Returns ({miner_id: reward_weight}, {miner_id: smoothed_score}) for the miners that get a row."""
    rows = [r for r in rows if r["prompt_score_v3"] is not None and not np.isnan(r["prompt_score_v3"])]
    coef_sum: Dict[int, float] = {}
    acc: Dict[int, float] = {}
    for r in rows:
        c = ASSET_COEFFICIENTS.get(r["asset"], 1.0)                         # L140
        coef_sum[r["miner_id"]] = coef_sum.get(r["miner_id"], 0.0) + c
    for r in rows:
        c = ASSET_COEFFICIENTS.get(r["asset"], 1.0)
        acc[r["miner_id"]] = acc.get(r["miner_id"], 0.0) + r["prompt_score_v3"] * c / coef_sum[r["miner_id"]]   # L141-146
    ids = sorted(acc)                                                       # groupby order
    ids += [m for m in miner_ids if m not in acc]                           # L150-155: inf, appended after
    avgs = np.array([acc.get(m, float("inf")) for m in ids])
    w = softmax(avgs, beta)
    keep = [(m, x, a) for m, x, a in zip(ids, w, avgs) if np.isfinite(a)]  # L189
    return {m: float(x) * SMOOTHED_SCORE_COEFFICIENT for m, x, a in keep}, {m: float(a) for m, x, a in keep}
