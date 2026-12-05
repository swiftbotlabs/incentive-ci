"""SN13 Data Universe incentive tests (on the faithful port, not SN13's own code). Run: incentive-ci run examples/sn13

Each test is a property an owner would want to hold on every commit. The positive control
`incentive-ci run examples/sn13 --mutate sn13:no_p2p_cap` removes the P2P cap (miner_scorer.py L242) and the copier tests fail.
"""
import pytest

from incentive_ci.adapters.sn13 import SN13, Copier, Honest, Inflater, Split, field, service_units

S = 50_000_000
SN = SN13()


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
    """Listing 4x what you hold: spot checks pass 1 in 4 by bytes, credibility falls, and it earns less than an honest miner."""
    pop, groups = population(inflater=4.0)
    r = incentive.simulate(SN, pop, groups, label="inflater 4x")
    assert r.per_hotkey("inflater") < r.per_hotkey("honest")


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


@pytest.mark.xfail(strict=True, reason="KNOWN, current SN13 rules: copies earn nothing but split the honest miner's scorable bytes "
                   "(size^2/total), so 9 zero-service copies cut its weight by ~45% when its P2P score is under its cap")
def test_copies_do_not_dilute_the_honest_miner(incentive):
    """Griefing: what 9 non-earning copies of one miner's index do to that miner. strict xfail: if a commit fixes it, CI says so."""
    base, g0 = population()
    r0 = incentive.simulate(SN, base, g0, label="honest, no copies (reference)")
    pop, groups = population(n_copies=9, copier_service=0.0)
    r = incentive.simulate(SN, pop, groups, label="honest vs 9 non-earning copies")
    assert r.per_hotkey("honest") >= 0.9 * r0.per_hotkey("honest")
