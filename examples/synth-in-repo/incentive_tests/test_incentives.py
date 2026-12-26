"""Incentive tests for Synth (SN50), Crypto 24h, run on THIS repository's own scoring code (synth/validator/), unmodified.

Added by Incentive CI (https://github.com/swiftbotlabs/incentive-ci). The workflow .github/workflows/incentive-ci.yml runs them on every
pull request: a change to the scoring that lets a cheap strategy (never answering, garbage answers, joining late, skipping hard days)
out-score what these tests allow, or stops CRPS from ranking a calibrated forecaster first, turns the check red. Locally:

  pip install "incentive-ci @ git+https://github.com/swiftbotlabs/incentive-ci@v0.4.8" numpy pandas properscoring pydantic
  incentive-ci run incentive_tests
Only `bittensor` and four
infrastructure modules (logging decorator, database models, data handler, price feed) are replaced.
"""
import os

import pytest

pytest.importorskip("incentive_ci", reason="optional: pip install incentive-ci==0.4.8")  # a plain `pytest` skips this folder

from incentive_ci.adapters.synth import Copy, Forecaster, Garbage, Idle, LateJoiner, Selective, ZeroPrice, field
from incentive_ci.adapters.synth_real import SynthReal, load_synth  # noqa: E402

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))   # the repository root
SN = SynthReal(load_synth(ROOT))   # this repository's own scoring code, unmodified
PROMPTS = 10
CALIBRATED = Forecaster(vol_mult=1.0, noise=0.0)    # knows each day's volatility: the best model this market allows


def run(incentive, extra, label, groups=None, n_field=8):
    pop = dict(field(n_field))
    pop["honest"] = CALIBRATED
    pop.update(extra)
    g = {"honest": ["honest"], **{k: [k] for k in extra}, **(groups or {})}
    r = incentive.simulate(SN, pop, g, epochs=PROMPTS, label=label)
    return r, dict(SN.averages)


def worst_field(avg, n_field=8):
    return max(avg[f"field{i}"] for i in range(n_field))


def test_calibrated_beats_over_and_underconfident(incentive):
    """CRPS is a proper score: paths with the right volatility beat paths half as wide and twice as wide."""
    r, avg = run(incentive, {"overconfident": Forecaster(0.5, 0.0), "underconfident": Forecaster(2.0, 0.0)},
                 "calibrated vs 0.5x and 2x volatility")
    assert avg["honest"] < avg["overconfident"] and avg["honest"] < avg["underconfident"]
    assert r.share("honest") > r.share("overconfident") and r.share("honest") > r.share("underconfident")


def test_idle_hotkey_earns_nothing(incentive):
    """A registered hotkey that never answers is scored like the field's 95th percentile on every prompt: far behind any good model."""
    r, avg = run(incentive, {"idle": Idle()}, "idle hotkey")
    assert avg["idle"] > avg["honest"]
    assert avg["idle"] > worst_field(avg)          # and behind every honest miner, not only the best (guards synth:miss_fill_p75)
    assert r.share("idle") < 0.001


def test_a_miss_is_scored_like_the_field_not_like_garbage(incentive):
    """With garbage answers in the field (2 of 12, over the 5% the p95 would reach), a miner that misses a prompt still gets a score
    from the honest answers: Synth caps garbage at 10x the median CRPS and leaves capped answers out of the p95 (reward.py L444-470)."""
    r, avg = run(incentive, {"idle": Idle(), "garbage0": Garbage(), "garbage1": Garbage()}, "miss vs garbage in the field",
                 groups={"garbage": ["garbage0", "garbage1"]})
    assert avg["idle"] <= 2 * worst_field(avg)
    assert min(avg["garbage0"], avg["garbage1"]) > 10 * avg["idle"]
    # the cap is 10x the median: today garbage averages about 55,000; at 50x it would be about 300,000 (guards synth:outlier_cap_50x)
    assert max(avg["garbage0"], avg["garbage1"]) < 100_000


def test_a_rejected_answer_is_a_miss(incentive):
    """One zero price rejects the whole answer (crps_calculation.py L51-54): scored exactly like no answer, never better."""
    r, avg = run(incentive, {"idle": Idle(), "zero_price": ZeroPrice(CALIBRATED)}, "zero-price answer vs no answer")
    assert avg["zero_price"] == pytest.approx(avg["idle"], rel=1e-12)


def test_good_model_gains_nothing_by_skipping_hard_days(incentive):
    """The calibrated model skipping the three most volatile prompts (same paths otherwise) does worse than answering them."""
    r, avg = run(incentive, {"skipper": Selective(CALIBRATED, skip_at=0.05, paths_of="honest")}, "calibrated, skips hard days")
    assert avg["skipper"] > avg["honest"]
    assert r.share("skipper") <= r.share("honest")


def test_late_joiner_cannot_skip_the_window_start(incentive):
    """The calibrated model registered only from prompt 4 (same paths) is backfilled with the worst score for prompts 0-3
    (moving_average.py L39-108), so joining late never beats being there from the start."""
    r, avg = run(incentive, {"late": LateJoiner(CALIBRATED, join_at=4, paths_of="honest")}, "late joiner, same model")
    assert avg["late"] >= avg["honest"]
    assert r.share("late") <= r.share("honest")


# Known issues: strict xfail, so a fix makes these pass and CI asks for the marker to be removed.

@pytest.mark.xfail(strict=True, reason="known issue: a miss is filled with the p95 of the answers (reward.py L464-470), so a model "
                                       "that is worse than that on hard days does better by skipping them")
def test_weak_model_gains_nothing_by_skipping_hard_days(incentive):
    """A 0.5x-volatility (overconfident) model, answering every prompt vs skipping the three most volatile ones."""
    weak = Forecaster(0.5, 0.0)
    r, avg = run(incentive, {"weak": weak, "weak_skipper": Selective(weak, skip_at=0.05, paths_of="weak")},
                 "overconfident: answers all vs skips hard days")
    assert avg["weak_skipper"] >= avg["weak"]


@pytest.mark.xfail(strict=True, reason="known issue: scoring has no duplicate check, so the same model on k hotkeys earns k shares; "
                                       "the registration burn is the only cost")
def test_duplicating_a_model_does_not_multiply_its_earnings(incentive):
    """The calibrated model alone vs the same answers on 3 hotkeys of one operator."""
    alone, _ = run(incentive, {}, "calibrated, 1 hotkey")
    r, _ = run(incentive, {"copy0": Copy("honest", CALIBRATED), "copy1": Copy("honest", CALIBRATED)}, "calibrated, 3 hotkeys",
               groups={"operator": ["honest", "copy0", "copy1"]})
    assert r.share("operator") <= alone.share("honest") * 1.05
