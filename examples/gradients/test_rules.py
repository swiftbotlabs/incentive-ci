"""Gradients (SN56) rules, one test per line a careless commit could change. Run: incentive-ci run examples/gradients

The port is incentive_ci/ports/gradients.py (gradients-ai/G.O.D @ bda7fa3, read only, never run). tests/test_gradients_port.py pins
the same port to the subnet's OWN published numbers; this file guards each rule the mutation catalogue breaks.
Positive control: `incentive-ci run examples/gradients --mutate gradients:dedup_then_reindex` pays a hotkey holding two positions
once and moves every later rank up, and the ladder tests fail.
"""
import pytest

pytest.importorskip("incentive_ci", reason="optional: pip install incentive-ci")

from incentive_ci.ports import gradients as g  # noqa: E402

CURRENT = g.PLACE_SHARES
LEGACY = g.LEGACY_PLACE_SHARES
BURN = "5Burn"


def test_the_published_base_shares():
    """Their own test file names these: 0.85 / 0.10 / 0.05, the base shares with no bonus."""
    split = g.pool_split(3, rule=LEGACY)
    assert (split.first, split.second, split.third) == pytest.approx((0.85, 0.10, 0.05))


def test_second_places_bonus_is_capped():
    """constants.py L87-89. Guards gradients:no_second_place_cap."""
    assert g.pool_split(2, g.BonusWins(second=9), CURRENT).second == pytest.approx(0.25)


def test_a_win_on_an_affine_task_earns_the_prize_and_not_the_ordinary_bonus():
    """tournaments.py L353-358. Guards gradients:affine_wins_earn_a_bonus_too."""
    split = g.pool_split(2, g.BonusWins(second=3, second_affine=2, affine_prizes={"b": 2}), CURRENT)
    assert split.second == pytest.approx(0.10)
    assert split.prizes["b"] == pytest.approx(0.20)


def test_the_prizes_are_capped_so_first_is_never_negative():
    """tournaments.py L374-390. Guards gradients:no_prize_cap."""
    split = g.pool_split(2, g.BonusWins(second=4, affine_prizes={"x": 20}), CURRENT)
    assert split.first == pytest.approx(0.0)
    assert split.total() == pytest.approx(1.0)


def test_the_prizes_come_out_of_first_and_not_second():
    """tournaments.py L425-426. Guards gradients:prizes_come_out_of_second."""
    split = g.pool_split(2, g.BonusWins(second=2, affine_prizes={"x": 2}), CURRENT)
    assert split.second == pytest.approx(0.15)
    assert split.first == pytest.approx(1.0 - 0.15 - 0.20)


def test_a_place_outside_the_paid_ranks_is_paid_nothing():
    """tournaments.py L672-673. Guards gradients:positions_past_the_paid_ranks_are_paid."""
    weights = g.tournament_weights({"a": 1, "b": 2, "c": 3, "d": 9}, rule=CURRENT)
    assert "c" not in weights and "d" not in weights
    assert sum(weights.values()) == pytest.approx(1.0)


def test_a_hotkey_in_two_positions_is_paid_the_sum_of_them():
    """tournaments.py L659-665, the comment that records this exact bug. Guards gradients:dedup_then_reindex."""
    # the runner-up's share is sent to the boss, who is also the champion: one hotkey, two nominal positions
    two = g.tournament_weights({"champ": 1, "runner_up": 2}, rule=LEGACY, champion="champ", shares_to_boss=(2,))
    assert two["champ"] == pytest.approx(1.0), "paid 1st AND the 2nd place share that came back to it"
    assert "runner_up" not in two
    three = g.tournament_weights({"a": 1, "b": 2, "c": 3}, rule=LEGACY)
    assert three["c"] == pytest.approx(0.05), "a third place is paid 0.05, not promoted into 2nd's share"


def test_what_the_places_do_not_take_is_burned():
    """weights.py L318-330. Guards gradients:undistributed_to_the_miners."""
    r = g.node_weights(pools={"text": 1.0}, pool_weights={"text": {"champ": 0.85}}, participants=[],
                       registered=["champ", BURN], burn_hotkey=BURN)
    assert r.weights["champ"] == pytest.approx(0.85)
    assert r.weights[BURN] == pytest.approx(0.15)
    assert sum(r.weights.values()) == pytest.approx(1.0)


def test_the_pools_are_scaled_down_for_the_participation_weights():
    """weights.py L256-262. Guards gradients:no_participation_scaling."""
    r = g.node_weights(pools={"text": 1.0}, pool_weights={"text": {"champ": 1.0}}, participants=["champ", "second"],
                       registered=["champ", "second", BURN], burn_hotkey=BURN)
    assert r.weights["champ"] == pytest.approx(1.0 * (1 - 2 * g.TOURNAMENT_PARTICIPATION_WEIGHT)
                                               + g.TOURNAMENT_PARTICIPATION_WEIGHT)
    assert sum(r.weights.values()) == pytest.approx(1.0)


def test_a_miner_that_won_no_round_is_paid_for_an_affine_task():
    """boss_head_to_heads.py L19-20: the prize follows the miner and needs no place. Four of them leave the champion 0.55."""
    weights = g.tournament_weights({"champ": 1, "second": 2}, g.BonusWins(affine_prizes={"specialist": 4}), CURRENT)
    assert weights["specialist"] == pytest.approx(0.40)
    assert weights["champ"] == pytest.approx(0.55)
    assert sum(weights.values()) == pytest.approx(1.0)


def test_winning_still_pays_more_than_coming_second():
    """A champion is not paid its own prizes, so enough of them would make second place worth more. It takes 8 in one tournament
    today. This fails the day the ladder makes it reachable."""
    champion = g.pool_split(2, g.BonusWins(), CURRENT).first
    for k in range(0, 8):
        split = g.pool_split(2, g.BonusWins(second=4, affine_prizes={"me": k}), CURRENT)
        assert split.second + split.prizes.get("me", 0.0) <= champion + 1e-9, f"second pays more at {k} prizes"
