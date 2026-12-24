"""Synth's scoring code at OLDER commits, for replaying real changes (replay.py). Same market, strategies and tests as
incentive_ci/adapters/synth_real.py; only the calls that had another shape before the pinned commit are adapted:

  - before 2cfb24b (14 Sep 2026) there is no calculate_total_score_for_miner: the worker called calculate_crps_for_miner, without
    volatility blocks (the Crypto 24h competition has none after that commit either);
  - before fbb82e2 (31 Aug 2026) compute_prompt_scores returns three values, not four (no list of capped answers);
  - before 55ca11d (5 Oct 2026) compute_smoothed_score leaves out every miner whose reward weight is exactly 0. Its smoothed score is
    still computed, but not returned, and the tests read it. So the smoothed scores come from a second call of the same function with
    the softmax strength set close to 0, which changes no smoothed score and leaves nobody out. Rewards come from the unchanged call.
"""
from __future__ import annotations

import copy
import datetime as dt
import types
from typing import List

import numpy as np

from incentive_ci.adapters.synth_real import T0, SynthReal, _Handler, import_scoring


def load_history(path: str) -> types.SimpleNamespace:
    root, mods = import_scoring(path)
    crps, reward = mods["synth.validator.crps_calculation"], mods["synth.validator.reward"]
    ma, comp = mods["synth.validator.moving_average"], mods["synth.validator.competition_config"].CRYPTO_24H
    total = getattr(crps, "calculate_total_score_for_miner", None)
    if total is None:
        total = lambda sims, real, step, intervals, blocks: crps.calculate_crps_for_miner(sims, real, step, intervals)
    comp = copy.copy(comp)
    if not hasattr(comp, "vol_scoring_blocks"):
        comp.vol_scoring_blocks = {}
    return types.SimpleNamespace(root=root, total_score=total, compute_prompt_scores=reward.compute_prompt_scores,
                                 prepare_df=ma.prepare_df_for_moving_average, compute_smoothed_score=ma.compute_smoothed_score, comp=comp)


class SynthHistory(SynthReal):
    def __init__(self, sy, **kw):
        super().__init__(sy, **kw)
        self.name = "synth-sn50 (Synth's own code at an older commit, Crypto 24h)"

    def prompt_scores(self, values: List[float]):
        out = tuple(super().prompt_scores(values))
        return out if len(out) == 4 else out + (None,)

    def rewards(self, rows: List[dict], miner_ids: List[int]):
        import pandas as pd
        weights, avg = super().rewards(rows, miner_ids)
        if not rows:
            return weights, avg
        flat = copy.copy(self.sy.comp)
        flat.softmax_beta = -1e-15
        df = pd.DataFrame([dict(r, scored_time=T0 + dt.timedelta(hours=int(r["scored_time"]))) for r in rows])
        out = self.sy.compute_smoothed_score(_Handler(), self.sy.prepare_df(df),
                                             T0 + dt.timedelta(hours=int(max(r["scored_time"] for r in rows))), flat) or []
        full = {int(r["miner_id"]): float(r["smoothed_score"]) for r in out}
        for m, v in avg.items():                                  # the two calls must agree wherever both return a score
            if not np.isclose(full[m], v, rtol=1e-12, atol=0.0):
                raise RuntimeError(f"smoothed score of miner {m} depends on the softmax strength: {v} vs {full[m]}")
        return weights, full
