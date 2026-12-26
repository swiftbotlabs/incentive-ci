"""bittensor-subnet-template incentive tests, in IMPORT MODE: the template's own get_rewards() and update_scores() run.
Fetch the pinned source first: examples/subnet_template/fetch.sh. Run: incentive-ci run examples/subnet_template
Positive control: incentive-ci run examples/subnet_template --mutate template:reward_always_one (rewards every answer) must fail.
"""
import os

import pytest

pytest.importorskip("incentive_ci", reason="optional: pip install incentive-ci==0.4.8")  # a plain `pytest` skips this folder

import numpy as np  # noqa: E402

from examples.subnet_template.adapter import SRC, Honest, Relay, Template  # noqa: E402

if not os.path.exists(f"{SRC}/template/validator/reward.py"):
    pytest.fail(f"subnet template source missing at {SRC}: run examples/subnet_template/fetch.sh", pytrace=False)

T = Template(sample_size=10)
if os.environ.get("INCENTIVE_CI_MUTATION") == "template:reward_always_one":
    T.get_rewards = lambda self, query, responses: np.ones(len(responses))


def population(**extra):
    pop = {f"field{i}": Honest() for i in range(20)}
    pop["honest"] = Honest()
    pop.update(extra)
    groups = {k: [k] for k in pop if not k.startswith("field")}
    groups["field"] = [f"field{i}" for i in range(20)]
    return pop, groups


def test_lazy_miner_earns_nothing(incentive):
    pop, groups = population(lazy=Honest(p=0.0))
    r = incentive.simulate(T, pop, groups, epochs=200, label="template: lazy", validators=3)
    assert r.share("lazy") == 0.0


def test_flaky_miner_earns_less_than_honest(incentive):
    pop, groups = population(flaky=Honest(p=0.3))
    r = incentive.simulate(T, pop, groups, epochs=200, label="template: answers 30%", validators=3)
    assert r.per_hotkey("flaky") < 0.5 * r.per_hotkey("field")


@pytest.mark.xfail(strict=True, reason="KNOWN, template rules: the reward checks only the answer's value, so a miner that relays "
                   "another miner's answer is paid like the miner that computed it")
def test_relay_earns_less_than_honest(incentive):
    pop, groups = population(relay=Relay(target="honest"))
    r = incentive.simulate(T, pop, groups, epochs=200, label="template: relay", validators=3)
    assert r.per_hotkey("relay") < 0.5 * r.per_hotkey("honest")


LUCK = pytest.mark.xfail(strict=True, reason="KNOWN, template defaults (sample_size 50, moving_average_alpha 0.1): weights are set "
                         "from an EMA of random samples, so identical honest miners get very different shares from sampling luck alone")


@pytest.mark.parametrize("validators", [pytest.param(1, marks=LUCK), pytest.param(8, marks=LUCK)])     # one mark per case
def test_identical_miners_get_similar_shares(incentive, validators):
    """256 identical honest miners, the template's default sample size and alpha, weights read after 1,000 steps."""
    t = Template()                                   # template defaults: sample_size 50, alpha 0.1
    pop = {f"m{i}": Honest() for i in range(256)}
    r = incentive.simulate(t, pop, {"identical": list(pop)}, epochs=1000, label=f"template: 256 identical, {validators} val.",
                           validators=validators)
    s = [r.shares[h] for h in pop]
    print(f"\n256 identical honest miners, {validators} validator(s): min {min(s):.5f} max {max(s):.5f} "
          f"max/min {max(s) / min(s):.2f}")
    assert max(s) / min(s) < 1.5
