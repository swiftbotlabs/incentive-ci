"""Synth adapter over Synth's OWN code (mode-network/synth-subnet), not the port.

It executes the checkout you point it at: on your own machine, run it only on a checkout you trust or inside a sandbox
(examples/synth/real/README.md). In Synth's own CI it runs Synth's own code on every pull request (examples/synth-in-repo/).

Same market, strategies and paths as the port adapter (incentive_ci/adapters/synth.py); every score comes from Synth's functions,
imported unmodified from the checkout:
  - synth/validator/crps_calculation.py calculate_total_score_for_miner (CRPS of the paths against the realised path),
  - synth/validator/reward.py compute_prompt_scores (outlier cap, miss fill, best subtracted),
  - synth/validator/moving_average.py prepare_df_for_moving_average (new-miner backfill) and compute_smoothed_score (weighted mean,
    softmax), with synth/validator/competition_config.py CRYPTO_24H.
What is replaced, and only that: `bittensor` (offline stub), and four modules the scoring files import for infrastructure but these
functions never call: synth.utils.logging (its print_execution_time decorator becomes a pass-through; the real one only logs the time
and pulls in Google Cloud logging), synth.db.models, synth.validator.miner_data_handler and synth.validator.price_data_provider
(database and price-feed classes). compute_smoothed_score's miner_data_handler argument is a stand-in whose
populate_miner_uid_in_miner_data maps miner_id to the same uid. The -1 rules of reward.py _crps_worker (no answer, an exception, a
non-finite total) are applied around calculate_total_score_for_miner as the worker does (L58-67, L110-145); the worker itself needs
the validator's shared memory and process pool and is not run.
"""
from __future__ import annotations

import datetime as dt
import os
import sys
import types
from typing import Dict, List, Tuple

import numpy as np

from incentive_ci.adapters.synth import Synth
from incentive_ci.importmode import bittensor_stub

SYNTH_COMMIT = "769abfd8e9041480647e48cfe09e27d53cbc2782"
MODULES = ("synth.validator.crps_calculation", "synth.validator.reward", "synth.validator.moving_average",
           "synth.validator.competition_config")
STUBBED = ("synth.utils.logging", "synth.db.models", "synth.validator.miner_data_handler", "synth.validator.price_data_provider")
T0 = dt.datetime(2026, 12, 1, 0, 0)        # prompt i is scored at T0 + i hours


def _stubs() -> Dict[str, types.ModuleType]:
    log = types.ModuleType("synth.utils.logging")
    log.print_execution_time = lambda f: f
    db = types.ModuleType("synth.db.models")
    db.MinerPrediction = type("MinerPrediction", (), {})
    db.ValidatorRequest = type("ValidatorRequest", (), {})
    mdh = types.ModuleType("synth.validator.miner_data_handler")
    mdh.MinerDataHandler = type("MinerDataHandler", (), {})
    pdp = types.ModuleType("synth.validator.price_data_provider")
    pdp.PriceDataProvider = type("PriceDataProvider", (), {})
    return {m.__name__: m for m in (log, db, mdh, pdp)}


def import_scoring(path: str) -> Tuple[str, Dict[str, types.ModuleType]]:
    """Import Synth's scoring modules from `path`, with `bittensor` and the four infrastructure modules stubbed. Fails if any scoring
    module comes from anywhere else."""
    root = os.path.realpath(path)
    bt = sys.modules.get("bittensor")
    if bt is None:
        sys.modules["bittensor"] = bt = bittensor_stub()
    if vars(bt).get("__file__"):
        raise RuntimeError("a real bittensor package is loaded; this runner needs the offline stub")
    for name, mod in _stubs().items():
        if name in sys.modules and vars(sys.modules[name]).get("__file__"):
            raise RuntimeError(f"{name} is already imported from {sys.modules[name].__file__}; load_synth must run first")
        sys.modules[name] = mod
    if root not in sys.path:
        sys.path.insert(0, root)
    import importlib
    mods = {m: importlib.import_module(m) for m in MODULES}
    for name, m in mods.items():
        f = os.path.realpath(getattr(m, "__file__", "") or "")
        if not f.startswith(root + os.sep):
            raise RuntimeError(f"{name} was imported from {f}, not from the Synth checkout {root}")
    return root, mods


def load_synth(path: str) -> types.SimpleNamespace:
    """Synth's scoring functions from `path`, as they are named at SYNTH_COMMIT (older commits: examples/synth/real/history.py)."""
    root, mods = import_scoring(path)
    cc = mods["synth.validator.competition_config"]
    return types.SimpleNamespace(
        root=root, total_score=mods["synth.validator.crps_calculation"].calculate_total_score_for_miner,
        compute_prompt_scores=mods["synth.validator.reward"].compute_prompt_scores,
        prepare_df=mods["synth.validator.moving_average"].prepare_df_for_moving_average,
        compute_smoothed_score=mods["synth.validator.moving_average"].compute_smoothed_score, comp=cc.CRYPTO_24H)


class _Handler:
    """Stand-in for MinerDataHandler: the only call compute_smoothed_score makes on it."""

    @staticmethod
    def populate_miner_uid_in_miner_data(rows):
        return [dict(r, miner_uid=r["miner_id"]) for r in rows]


class SynthReal(Synth):
    def __init__(self, sy, **kw):
        super().__init__(**kw)
        self.sy = sy
        self.name = f"synth-sn50 (Synth's own code @{SYNTH_COMMIT[:7]}, Crypto 24h)"

    def score(self, sims, real) -> float:
        if sims is None:                                        # reward.py L58-67
            return -1.0
        c = self.sy.comp
        try:
            s, _ = self.sy.total_score(np.array(sims).astype(float), real, int(c.time_increment), c.scoring_intervals,
                                       c.vol_scoring_blocks)
        except Exception:                                       # L136-145
            return -1.0
        return float(s) if np.isfinite(s) else -1.0             # L110-125

    def prompt_scores(self, values: List[float]):
        return self.sy.compute_prompt_scores(np.asarray(values, dtype=float))

    def rewards(self, rows: List[dict], miner_ids: List[int]):
        import pandas as pd
        if not rows:
            return {}, {}
        df = pd.DataFrame([dict(r, scored_time=T0 + dt.timedelta(hours=int(r["scored_time"]))) for r in rows])
        prepared = self.sy.prepare_df(df)
        out = self.sy.compute_smoothed_score(_Handler(), prepared, T0 + dt.timedelta(hours=int(max(r["scored_time"] for r in rows))),
                                             self.sy.comp) or []
        return ({int(r["miner_id"]): float(r["reward_weight"]) for r in out},
                {int(r["miner_id"]): float(r["smoothed_score"]) for r in out})
