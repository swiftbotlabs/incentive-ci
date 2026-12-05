"""Incentive CI core: run scripted miner strategies through a subnet's scoring rules and say what each one earns.

An adapter turns {hotkey: strategy} into per-hotkey weights (the vector a validator would set). Yuma-lite (consensus.py) turns
validators' weight rows into miner incentive shares. Economics turns a share into TAO per day and a registration payback.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Dict, List, Mapping, Optional, Protocol


class Adapter(Protocol):
    """Implement `weights` (every validator scores the same way) or `weight_rows` (one row per validator, e.g. own sampling)."""
    name: str

    def weights(self, population: Mapping[str, object], epochs: int) -> Dict[str, float]:
        """Run the subnet's scoring for `epochs` evaluation rounds and return the raw weight score per hotkey."""


@dataclass
class Economics:
    """Live chain parameters, as inputs (a test states them; examples/<subnet>/economics.toml keeps a dated snapshot with sources)."""
    miner_tao_per_day: float          # TAO-equivalent paid to ALL miners of the subnet per day (alpha emission x miner share x price)
    registration_tao: float           # burn to register one hotkey
    horizon_days: float = 30.0        # how long a registered hotkey is assumed to stay (deregistration risk is not modelled)
    source: str = ""

    def tao_per_day(self, share: float) -> float:
        return share * self.miner_tao_per_day

    def payback_days(self, share: float) -> Optional[float]:
        d = self.tao_per_day(share)
        return self.registration_tao / d if d > 0 else None


@dataclass
class Result:
    adapter: str
    epochs: int
    shares: Dict[str, float]                       # hotkey -> share of all miner incentive (sums to 1 over miners)
    groups: Dict[str, List[str]] = field(default_factory=dict)  # strategy label -> its hotkeys

    def share(self, label: str) -> float:
        """Total share of a strategy (all its hotkeys)."""
        return sum(self.shares[h] for h in self.groups.get(label, [label]))

    def per_hotkey(self, label: str) -> float:
        hks = self.groups.get(label, [label])
        return self.share(label) / len(hks) if hks else 0.0


def normalise(w: Mapping[str, float]) -> Dict[str, float]:
    t = sum(max(0.0, v) for v in w.values())
    return {k: (max(0.0, v) / t if t > 0 else 0.0) for k, v in w.items()}


def simulate(adapter: Adapter, population: Mapping[str, object], groups: Mapping[str, List[str]] | None = None,
             epochs: int = 60, validators: int = 1) -> Result:
    """All validators run the same scoring on the same miners (an offline run), so Yuma-lite consensus returns the normalised weights;
    `validators` > 1 goes through consensus.yuma_lite anyway, so a custom adapter with per-validator noise can be plugged in."""
    from .consensus import yuma_lite
    if hasattr(adapter, "weight_rows"):        # adapters that model each validator separately (own sampling, own state)
        rows = [normalise(r) for r in adapter.weight_rows(population, epochs, max(1, validators))]
    else:
        w = adapter.weights(population, epochs)
        rows = [normalise(w) for _ in range(max(1, validators))]
    shares = yuma_lite(rows, [1.0] * len(rows))
    return Result(adapter.name, epochs, shares, {k: list(v) for k, v in (groups or {}).items()})
