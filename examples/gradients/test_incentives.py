"""Gradients (SN56) incentive tests: whom the rule pays, given a set of tournament results. Run: incentive-ci run examples/gradients

Each test is a property an owner of this subnet would want to hold on every commit. The shares are the weights the chain would be
set to, from the ported rule (incentive_ci/ports/gradients.py, gradients-ai/G.O.D @bda7fa3, read only). test_rules.py beside this file
pins the arithmetic itself; this file asks what the arithmetic means for a miner choosing what to do.
"""
import pytest

pytest.importorskip("incentive_ci", reason="optional: pip install incentive-ci")

from incentive_ci.adapters.gradients import (AffineSpecialist, Champion, ChampionWithPrizes, Gradients,  # noqa: E402
                                             Participant, RunnerUp, Unregistered)


def run(incentive, population, label):
    sn = Gradients()
    groups = {k: [k] for k in population}
    return sn, incentive.simulate(sn, population, groups, epochs=1, label=label)


def test_the_champion_takes_most_of_every_pool(incentive):
    sn, r = run(incentive, {"champ": Champion(), "second": RunnerUp()}, "a champion and a runner-up")
    assert r.share("champ") == pytest.approx(0.95, abs=1e-3)
    assert r.share("second") == pytest.approx(0.05, abs=1e-3)


def test_beating_the_boss_is_worth_up_to_a_quarter_of_a_pool(incentive):
    """constants.py L87-89: 0.05 a win, capped at 0.25. It comes out of the champion's share."""
    sn, r = run(incentive, {"champ": Champion(), "second": RunnerUp(boss_wins=4)}, "a runner-up that beat the boss")
    assert r.share("second") == pytest.approx(0.25, abs=1e-3)
    assert r.share("champ") == pytest.approx(0.75, abs=1e-3)


def test_a_miner_that_wins_no_round_can_take_a_large_share(incentive):
    """The property worth knowing: the Affine task prize follows the miner and needs no place, so a specialist that loses every
    round is paid 0.10 of each pool per task it top-scores, out of the champion's share."""
    sn, r = run(incentive, {"champ": Champion(), "second": RunnerUp(), "specialist": AffineSpecialist(affine_tasks=4)},
                "a specialist that wins no round")
    assert r.share("specialist") == pytest.approx(0.40, abs=1e-3)
    assert r.share("champ") == pytest.approx(0.55, abs=1e-3)
    assert r.share("specialist") < r.share("champ"), "winning the tournament still pays more than the prizes"


def test_a_champion_forfeits_the_prizes_it_won(incentive):
    """boss_head_to_heads.py L20-21: a top scorer holding 1st is paid nothing for it, 'the prize would come out of its own share'.
    So the same miner is paid the same whether or not it top-scored the Affine tasks, as long as it wins."""
    sn, with_prizes = run(incentive, {"champ": ChampionWithPrizes(affine_tasks=3), "second": RunnerUp()},
                          "a champion that also top-scored")
    sn2, without = run(incentive, {"champ": Champion(), "second": RunnerUp()}, "the same champion without them")
    assert with_prizes.share("champ") == pytest.approx(without.share("champ"), abs=1e-6)


def test_entering_and_placing_nowhere_is_paid_the_participation_weight(incentive):
    sn, r = run(incentive, {"champ": Champion(), "second": RunnerUp(), "entrant": Participant()},
                "a hotkey that only takes part")
    assert r.share("entrant") == pytest.approx(0.0001, abs=1e-6)
    assert r.share("entrant") > 0.0


def test_an_unregistered_participant_is_paid_nothing_and_the_weight_is_burned(incentive):
    """weights.py L311-316: a participant whose hotkey is not in the metagraph leaves its weight to the burn node."""
    sn, r = run(incentive, {"champ": Champion(), "second": RunnerUp(), "ghost": Unregistered()},
                "a participant outside the metagraph")
    assert r.share("ghost") == 0.0


def test_the_weights_always_add_up(incentive):
    """weights.py L339-347: the validator refuses to submit a vector that does not sum to 1.0, because the chain would normalise a
    short one and hand the burn share to the miners."""
    sn, r = run(incentive, {"champ": Champion(), "second": RunnerUp(boss_wins=2),
                            "specialist": AffineSpecialist(affine_tasks=2), "entrant": Participant()},
                "a full field")
    total = sum(r.share(k) for k in ("champ", "second", "specialist", "entrant"))
    assert total <= 1.0 + 1e-9
    assert total > 0.99, "the rest is the burn hotkey's"
