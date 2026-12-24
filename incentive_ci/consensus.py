"""Yuma-lite: the consensus step of Yuma Consensus, simplified, for offline tests.

For each miner, the consensus weight is the stake-weighted kappa-quantile (kappa = 0.5, a stake median) of the validators' weights;
each validator's weight is clipped to it; a miner's incentive is the stake-weighted sum of the clipped weights, normalised.
The median is used as it is, like the chain does (subtensor run_epoch.rs, read at spec 602; examples/testnet/ compares both forms with
real testnet epochs). yuma3_consensus=True normalises and quantises it first, as yuma-simulation's Yuma 3 does; that was our default
until v0.4.0.
Bonds, dividends and the EMA over time are not modelled. With identical validators this returns the normalised weights.
For full Yuma (bonds, dividends, liquid alpha), use bactensor/yuma-simulation (MIT) on the weights this tool produces.
"""
from typing import Dict, List, Mapping


def _weighted_quantile(values: List[float], stakes: List[float], kappa: float) -> float:
    """The highest weight that validators holding at least kappa of the stake give or exceed (walk weights from the top down).
    Matches yuma-simulation's consensus (optimized_compute_consensus_weights); an earlier bottom-up walk picked the lower median
    for an even number of equal-stake validators, which the bridge comparison (tests/test_consensus_bridge.py) caught."""
    pairs = sorted(zip(values, stakes), reverse=True)
    total = sum(stakes)
    acc = 0.0
    for v, s in pairs:
        acc += s
        if acc >= kappa * total - 1e-12:
            return v
    return pairs[-1][0] if pairs else 0.0


def yuma_lite(rows: List[Mapping[str, float]], stakes: List[float], kappa: float = 0.5,
              yuma3_consensus: bool = False) -> Dict[str, float]:
    """Default: clip to the plain stake median, as the chain does. It is within 1.6e-5 per miner of what 12 testnet subnets paid
    (tests/test_testnet_dumps.py).
    yuma3_consensus=True: normalise the median vector and quantise it to 1/65535 before clipping, as yuma-simulation's Yuma 3 does. With
    it, incentive matches Yuma 3 to < 1e-6 per miner (tests/test_consensus_bridge.py), but misses the chain by 1.3e-4 on netuid 504."""
    miners = sorted({m for r in rows for m in r})
    cons = {m: _weighted_quantile([r.get(m, 0.0) for r in rows], stakes, kappa) for m in miners}
    if yuma3_consensus:
        t = sum(cons.values())
        cons = {m: (int(v / t * 65_535) / 65_535 if t > 0 else 0.0) for m, v in cons.items()}
    out: Dict[str, float] = {}
    for m in miners:
        ws = [r.get(m, 0.0) for r in rows]
        c = cons[m]
        out[m] = sum(min(w, c) * s for w, s in zip(ws, stakes))
    t = sum(out.values())
    return {m: (v / t if t > 0 else 0.0) for m, v in out.items()}


YUMA_SIMULATION_PIN = "yuma-simulation 0.1.1 (bactensor/yuma-simulation @ 2b976fd)"


def yuma_simulation(rows: List[Mapping[str, float]], stakes: List[float], variant: str = "Yuma3", kappa: float = 0.5,
                    liquid_alpha: bool = False) -> Dict[str, float]:
    """Bridge: the same weight rows through bactensor/yuma-simulation (optional dependency, needs torch). Returns its server incentive.

    One epoch from zero bonds; incentive does not depend on bonds in Yuma 3, so one epoch is enough for incentive (dividends would not be).
    Tested against YUMA_SIMULATION_PIN. Install: pip install yuma-simulation==0.1.1 torch (Python 3.11-3.12), or put its src on PYTHONPATH."""
    import torch
    from yuma_simulation._internal import yumas
    fn = getattr(yumas, variant)
    miners = sorted({m for r in rows for m in r})
    W = torch.tensor([[float(r.get(m, 0.0)) for m in miners] for r in rows], dtype=torch.float32)
    S = torch.tensor([float(s) for s in stakes], dtype=torch.float32)
    cfg = yumas.YumaConfig(simulation=yumas.SimulationHyperparameters(kappa=kappa),
                           yuma_params=yumas.YumaParams(liquid_alpha=liquid_alpha))
    out = fn(W, S, num_servers=len(miners), num_validators=len(rows), use_full_matrices=True, config=cfg)
    inc = out["server_incentive"].tolist()
    return dict(zip(miners, inc))
