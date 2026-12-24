"""Synth rule mutations and proposals for the mutation report (`incentive-ci mutants examples/synth`).

Each mutation breaks one rule of the port (incentive_ci/ports/synth.py) the way a careless commit to Synth could; the line cited is the
Synth line the port reproduces (mode-network/synth-subnet @769abfd). examples/synth/real/run_real.py applies the same mutations as
one-line text patches to Synth's own files. Patches last for one test run.
"""
from __future__ import annotations

from ..mutants import register
from . import synth


@register("synth:softmax_sign", "the softmax pays the HIGHEST smoothed score (beta sign flipped)", "synth/validator/reward.py L481")
def _softmax_sign():
    orig = synth.softmax
    synth.softmax = lambda values, beta: orig(values, -beta)


@register("synth:miss_fill_lowest", "a missed prompt is filled with the best answer's score instead of the p95",
          "synth/validator/reward.py L470")
def _miss_fill_lowest():
    synth.prompt_scores = lambda values: synth._prompt_scores(values, fill="lowest")


@register("synth:no_outlier_cap", "no cap at 10x the median CRPS", "synth/validator/reward.py L444")
def _no_outlier_cap():
    synth.prompt_scores = lambda values: synth._prompt_scores(values, cap_outliers=False)


@register("synth:p95_over_capped", "the p95 that fills misses is taken over capped answers too", "synth/validator/reward.py L464")
def _p95_over_capped():
    synth.prompt_scores = lambda values: synth._prompt_scores(values, p95_of_uncapped=False)


@register("synth:no_new_miner_backfill", "miners first seen after the window start are not backfilled with the worst score",
          "synth/validator/moving_average.py L68")
def _no_backfill():
    synth.backfill = lambda rows: [dict(scored_time=r["scored_time"], miner_id=r["miner_id"], prompt_score_v3=r["prompt_score_v3"],
                                        asset=r["asset"]) for r in rows]


@register("synth:miss_fill_p75", "a missed prompt is filled with the 75th percentile instead of the 95th",
          "synth/validator/reward.py L465-467")
def _miss_fill_p75():
    synth.prompt_scores = lambda values: synth._prompt_scores(values, percentile=75)


@register("synth:outlier_cap_50x", "the outlier cap raised from 10x to 50x the median CRPS", "synth/validator/reward.py L418")
def _outlier_cap_50x():
    synth.OUTLIER_SCORE_MEDIAN_MULTIPLE = 50.0


@register("synth:proposal_miss_scored_as_worst", "fill a missed prompt with the WORST uncapped answer instead of the p95",
          "synth/validator/reward.py L464-470", kind="proposal")
def _miss_worst():
    synth.prompt_scores = lambda values: synth._prompt_scores(values, fill="worst")


