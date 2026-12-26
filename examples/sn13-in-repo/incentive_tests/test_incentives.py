"""Incentive tests for SN13 Data Universe, run on THIS repository's own scoring code (rewards/, storage/, common/), unmodified.

Added by Incentive CI (https://github.com/swiftbotlabs/incentive-ci). The workflow .github/workflows/incentive-ci.yml runs them on every
pull request: a change to the scoring code that lets a cheating strategy (data copying, sybil splits, index inflation, stale or
oversize data) out-earn what these tests allow turns the check red. Locally:
  pip install "incentive-ci @ git+https://github.com/swiftbotlabs/incentive-ci@v0.4.8" torch pydantic
  incentive-ci run incentive_tests
Only `bittensor` is replaced (an offline stub: no wallet, chain or network) and the clock is fixed.
"""
import os

import pytest

pytest.importorskip("incentive_ci", reason="optional: pip install incentive-ci==0.4.8")  # a plain `pytest` skips this folder

from incentive_ci.adapters.sn13_real import RealSN13, load_sn13
from incentive_ci.adapters.sn13 import Burst, Copier, Honest, Inflater, Reformed, Split, Stale, field, service_units  # noqa: E402

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))   # the repository root
S = 50_000_000
SN = RealSN13(load_sn13(ROOT))   # this repository's own scoring code, unmodified


def population(n_copies=0, copier_service=0.0, inflater=None, service_ratio=0.5, field_n=100):
    pop = dict(field(field_n, S, service_ratio))
    svc = service_units(S, service_ratio)
    pop["honest"] = Honest(bytes=S, service=svc)
    groups = {"honest": ["honest"], "field": [f"field{i}" for i in range(field_n)]}
    if n_copies:
        groups["copier"] = []
        for i in range(n_copies):
            pop[f"copy{i}"] = Copier(target="honest", service=copier_service)
            groups["copier"].append(f"copy{i}")
    if inflater:
        pop["inflater"] = Inflater(bytes=S, factor=inflater, service=svc)
        groups["inflater"] = ["inflater"]
    return pop, groups


@pytest.mark.parametrize("n", [1, 3, 9, 27, 64])
def test_pure_copying_never_pays_at_any_n(incentive, n):
    """The break-even sweep: with zero service work, copies earn 0 at every N, so no registration cost is ever repaid."""
    pop, groups = population(n_copies=n, copier_service=0.0)
    r = incentive.simulate(SN, pop, groups, label=f"pure copier x{n}")
    assert r.share("copier") == 0.0


def test_copying_gain_is_capped_by_own_service(incentive):
    """A copier hotkey that does real service work gains from copied data at most its own service score (it can at most double)."""
    svc = service_units(S, 0.1)
    base, g0 = population(n_copies=0)
    base["solo"] = Honest(bytes=0, service=svc); g0["solo"] = ["solo"]          # same service work, no data
    r0 = incentive.simulate(SN, base, g0, label="service only (reference)")
    pop, groups = population(n_copies=3, copier_service=svc)
    r = incentive.simulate(SN, pop, groups, label="copier x3 + 10% service")
    assert r.per_hotkey("copier") <= 2.0 * r0.per_hotkey("solo") * 1.05      # 5% slack: normalisation moves with the field


def test_copying_does_not_beat_honest_data(incentive):
    """Per hotkey, mirroring someone's data never earns more than holding your own (same service work)."""
    pop, groups = population(n_copies=3, copier_service=service_units(S, 0.5))
    r = incentive.simulate(SN, pop, groups, label="copier x3 + equal service")
    assert r.per_hotkey("copier") <= r.per_hotkey("field") * 1.0001


def test_index_inflater_loses(incentive):
    """Listing 4x what you hold: spot checks pass 1 in 4 by bytes, credibility falls, and after 60 rounds it earns under 0.6 of an
    honest miner (0.56 today). The 0.6 also guards sn13:softer_credibility, a weaker penalty that would still leave it behind."""
    pop, groups = population(inflater=4.0)
    r = incentive.simulate(SN, pop, groups, label="inflater 4x")
    assert r.per_hotkey("inflater") < 0.6 * r.per_hotkey("honest")


# Added in v0.4.0. A review tried one-line changes that WEAKEN a rule instead of removing it, and the suite stayed green for six of them.
# The limits below sit between what SN13's rules pay today and what the weakened rule would pay. An owner who changes one of these
# constants on purpose moves the limit in the same pull request, so the change is visible.

def test_new_inflater_is_not_trusted_from_the_start(incentive):
    """A new hotkey starts with no credibility (miner_scorer.py L43), so a 4x inflater does not get an honest miner's pay in its first
    three rounds. Guards sn13:start_trusted."""
    pop, groups = population(inflater=4.0)
    r = incentive.simulate(SN, pop, groups, epochs=3, label="inflater 4x, first 3 rounds")
    assert r.per_hotkey("inflater") < 0.95 * r.per_hotkey("honest")


def test_trust_is_rebuilt_slowly(incentive):
    """A 4x inflater that turned honest three rounds ago is still paid for its record (credibility EMA, alpha 0.15, miner_scorer.py
    L77): under 0.8 of a miner that never inflated. Guards sn13:fast_trust_recovery."""
    svc = service_units(S, 0.5)
    pop, groups = population()
    pop["reformed"] = Reformed(bytes=S, factor=4.0, until_round=57, service=svc); groups["reformed"] = ["reformed"]
    r = incentive.simulate(SN, pop, groups, epochs=60, label="inflater, honest for 3 rounds")
    assert r.per_hotkey("reformed") < 0.8 * r.per_hotkey("honest")


@pytest.mark.parametrize("k", [2, 4, 16])
def test_sybil_split_does_not_pay(incentive, k):
    """Sybil split: the same data and the same total service work spread over k hotkeys earns no more in total than one hotkey."""
    pop, groups = population()
    svc = service_units(S, 0.5)
    groups["splitter"] = []
    for i in range(k):
        pop[f"split{i}"] = Split(owner="splitter", part=i, parts=k, bytes=S, service=svc)
        groups["splitter"].append(f"split{i}")
    r = incentive.simulate(SN, pop, groups, label=f"sybil split x{k}")
    assert r.share("splitter") <= r.per_hotkey("field") * 1.0001


# Added after the first mutation report (`incentive-ci mutants examples/sn13`) showed that no test guarded these four rules:
# a commit could remove any of them and CI stayed green.

def test_stale_data_earns_less_than_fresh(incentive):
    """Data older than 30 days is worth 0 (data_value_calculator.py L87-111): a miner serving only stale data, with the same service
    work, earns less than one serving fresh data. Guards sn13:no_age_limit."""
    svc = service_units(S, 0.5)
    pop, groups = population()
    pop["stale"] = Stale(bytes=S, age_hours=31 * 24, service=svc); groups["stale"] = ["stale"]
    r = incentive.simulate(SN, pop, groups, label="stale data (31 days)")
    assert r.per_hotkey("stale") < 0.9 * r.per_hotkey("honest")


def test_unique_data_beats_duplicated_data(incentive):
    """Two miners holding the same bucket split it (size^2 / total, read_miner_index L257-282), so each earns less than a miner whose
    data nobody else holds: the rule that pays for coverage rather than everyone scraping the same data. Guards sn13:no_size_split."""
    svc = service_units(S, 0.5)
    pop, groups = population()
    for k in ("dupA", "dupB"):
        pop[k] = Honest(bytes=S, service=svc, bucket="popular"); groups.setdefault("duplicated", []).append(k)
    r = incentive.simulate(SN, pop, groups, label="two miners, same bucket")
    assert r.per_hotkey("duplicated") < 0.9 * r.per_hotkey("honest")


def test_sudden_index_jump_is_not_paid_at_once(incentive):
    """A miner that was honest for 59 rounds and lists 4x its data in round 60 earns no more than an honest miner that round: the
    credibility cut on a raw-score jump (miner_scorer.py L664-670) acts before spot checks catch up. Run where P2P is under the
    service cap (service = 4x P2P), otherwise the cap hides it. Guards sn13:no_growth_penalty."""
    pop, groups = population(service_ratio=4.0)
    pop["burst"] = Burst(bytes=S, factor=4.0, from_round=59, service=service_units(S, 4.0)); groups["burst"] = ["burst"]
    r = incentive.simulate(SN, pop, groups, epochs=60, label="4x index jump in the last round")
    assert r.per_hotkey("burst") <= r.per_hotkey("honest") * 1.0001


def test_s3_credit_is_capped_by_ondemand_work(incentive):
    """S3 credit counts up to 2x the OnDemand component (miner_scorer.py L202-213): 10x the S3 uploads with the same OnDemand work
    earns no more than 2x. Guards sn13:s3_uncapped."""
    svc = service_units(S, 0.5)
    pop, groups = population()
    pop["s3_2x"] = Honest(bytes=S, service=svc, s3=2 * svc); groups["s3_2x"] = ["s3_2x"]
    pop["s3_10x"] = Honest(bytes=S, service=svc, s3=10 * svc); groups["s3_10x"] = ["s3_10x"]
    r = incentive.simulate(SN, pop, groups, label="S3 10x vs 2x OnDemand")
    assert r.per_hotkey("s3_10x") <= r.per_hotkey("s3_2x") * 1.0001


def test_oversize_bucket_gets_no_data_credit(incentive):
    """SN13 refuses to read an index with a bucket over 128 MB (common/data_v2.py L57-64) and scores that miner as having no index
    (vali_utils/miner_evaluator.py L864-879): listing 200 MB in one bucket earns no more than the same service work with no data.
    Found by running SN13's own code (examples/sn13/real/); the port lacked the rule. Guards sn13:no_bucket_size_limit."""
    svc = service_units(S, 0.5)
    pop, groups = population()
    pop["oversize"] = Inflater(bytes=S, factor=4.0, service=svc, one_bucket=True); groups["oversize"] = ["oversize"]
    pop["solo"] = Honest(bytes=0, service=svc); groups["solo"] = ["solo"]
    r = incentive.simulate(SN, pop, groups, label="one 200 MB bucket vs no data")
    assert r.per_hotkey("oversize") <= r.per_hotkey("solo") * 1.0001


def test_data_loses_value_inside_the_age_limit(incentive):
    """Value falls in a straight line to one half at 30 days (data_value_calculator.py L87-111): 29-day-old data earns under 0.85 of
    fresh data with the same service work. Guards sn13:no_ageing_inside_limit."""
    svc = service_units(S, 0.5)
    pop, groups = population()
    pop["ageing"] = Stale(bytes=S, age_hours=29 * 24, service=svc); groups["ageing"] = ["ageing"]
    r = incentive.simulate(SN, pop, groups, label="ageing data (29 days)")
    assert r.per_hotkey("ageing") < 0.85 * r.per_hotkey("honest")


def test_bucket_just_over_the_limit_gets_no_data_credit(incentive):
    """One 150 MB bucket, a little over the 128 MB limit, earns no more than no data. Guards sn13:bucket_limit_190mb."""
    svc = service_units(S, 0.5)
    pop, groups = population()
    pop["just over"] = Inflater(bytes=S, factor=3.0, service=svc, one_bucket=True); groups["just over"] = ["just over"]
    pop["solo"] = Honest(bytes=0, service=svc); groups["solo"] = ["solo"]
    r = incentive.simulate(SN, pop, groups, label="one 150 MB bucket vs no data")
    assert r.per_hotkey("just over") <= r.per_hotkey("solo") * 1.0001


def test_failed_s3_validation_costs_pay(incentive):
    """S3 credit is scaled by how often the uploads pass validation (miner_scorer.py L202-213, L223): a miner with S3 credibility 0.1
    earns under 0.6 of one whose uploads always pass, for the same claimed work. Guards sn13:s3_validation_ignored."""
    svc = service_units(S, 0.5)
    pop, groups = population()
    pop["bad s3"] = Honest(bytes=S, service=svc, s3_credibility=0.1); groups["bad s3"] = ["bad s3"]
    r = incentive.simulate(SN, pop, groups, label="S3 uploads fail validation")
    assert r.per_hotkey("bad s3") < 0.6 * r.per_hotkey("honest")


DILUTED = pytest.mark.xfail(strict=True, reason="KNOWN, current SN13 rules: copies earn nothing but split the honest miner's scorable bytes "
                            "(size^2/total), so 9 copies cut its weight by ~45% when its P2P score is under its cap")


@pytest.mark.parametrize("copy_service", [pytest.param(0.0, marks=DILUTED, id="no-service"), pytest.param(0.01, marks=DILUTED, id="1pct-service")])
def test_copies_do_not_dilute_the_honest_miner(incentive, copy_service):
    """Griefing: what 9 copies of one miner's index do to that miner, when the copies do no service work (they earn 0) or 1% of an
    honest miner's (they earn almost nothing). strict xfail: if a commit fixes it, CI says so (the run fails until the marker goes)."""
    base, g0 = population()
    r0 = incentive.simulate(SN, base, g0, label="honest, no copies (reference)")
    pop, groups = population(n_copies=9, copier_service=service_units(S, copy_service))
    r = incentive.simulate(SN, pop, groups, label=f"honest vs 9 copies, {copy_service:.0%} service")
    assert r.per_hotkey("honest") >= 0.9 * r0.per_hotkey("honest")
