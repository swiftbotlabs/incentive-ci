"""Yuma-lite: the consensus step of Yuma Consensus, simplified, for offline tests.

For each miner, the consensus weight is the stake-weighted kappa-quantile (kappa = 0.5, a stake median) of the validators' weights;
each validator's weight is clipped to it; a miner's incentive is the stake-weighted sum of the clipped weights, normalised.
Bonds, dividends and the EMA over time are not modelled. With identical validators this returns the normalised weights.
For full Yuma (bonds, dividends, liquid alpha), use bactensor/yuma-simulation (MIT) on the weights this tool produces.
"""
from typing import Dict, List, Mapping


def _weighted_quantile(values: List[float], stakes: List[float], kappa: float) -> float:
    pairs = sorted(zip(values, stakes))
    total = sum(stakes)
    acc = 0.0
    for v, s in pairs:
        acc += s
        if acc >= kappa * total - 1e-12:
            return v
    return pairs[-1][0] if pairs else 0.0


def yuma_lite(rows: List[Mapping[str, float]], stakes: List[float], kappa: float = 0.5) -> Dict[str, float]:
    miners = sorted({m for r in rows for m in r})
    out: Dict[str, float] = {}
    for m in miners:
        ws = [r.get(m, 0.0) for r in rows]
        c = _weighted_quantile(ws, stakes, kappa)
        out[m] = sum(min(w, c) * s for w, s in zip(ws, stakes))
    t = sum(out.values())
    return {m: (v / t if t > 0 else 0.0) for m, v in out.items()}
