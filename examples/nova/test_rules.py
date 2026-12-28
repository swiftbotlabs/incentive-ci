"""NOVA (SN68) rules, one test per line a careless commit could change. Run: incentive-ci run examples/nova

NOVA is winner-takes-all: the best molecule submission takes one share of the emission and the best nanobody submission the other,
so the ranking IS the payout. The port is incentive_ci/ports/nova.py (metanova-labs/NOVA @888e7e4, read only, never run).

There is nothing to pin to in the repository itself: it ships no tests at all, for the payout path or anything else. So these pin
what `rank_uids` documents about itself (ranking.py L151-170, which names the tie-breaks in order) and what the code does line by
line. That absence is why a subnet like this is worth a suite at all.
Positive control: `incentive-ci run examples/nova --mutate nova:block_not_in_the_tiebreak` drops the commitment block from the
order and the tie-break tests fail.
"""
import math

import pytest

pytest.importorskip("incentive_ci", reason="optional: pip install incentive-ci")

from incentive_ci.ports import nova  # noqa: E402
from incentive_ci.ports.nova import Submission  # noqa: E402


def test_the_best_score_wins_and_mode_decides_which_end_is_best():
    subs = {1: Submission([[0.2]]), 2: Submission([[0.9]])}
    assert nova.winner(subs, mode="max") == 2
    assert nova.winner(subs, mode="min") == 1


def test_a_score_is_averaged_across_the_targets_and_summed_across_the_items():
    """ranking.py L57-68."""
    sub = Submission([[1.0, 3.0], [3.0, 5.0]])       # two targets, two items
    assert nova.combined_scores(sub, 2, "max") == [2.0, 4.0]
    assert nova.final_score(sub, 2, "max") == 6.0


def test_a_missing_score_loses_the_whole_item():
    """ranking.py L47 and L61-64: a falsy score becomes the mode's losing value, and an item that has one keeps it."""
    sub = Submission([[1.0, None], [3.0, 5.0]])
    assert nova.combined_scores(sub, 2, "max") == [2.0, -math.inf]


def test_a_short_submission_is_not_ranked_at_all():
    """ranking.py L49-55: fewer scores than items and the uid is skipped."""
    subs = {1: Submission([[1.0]]), 2: Submission([[1.0, 2.0], [1.0, 2.0]])}
    ranks = nova.rank_uids(subs, num_items=2, mode="max")
    assert 1 not in ranks and ranks[2] == 1


def test_a_tie_on_score_is_broken_by_the_commitment_block():
    """ranking.py L205-211: the earlier block wins. Guards nova:block_not_in_the_tiebreak."""
    subs = {1: Submission([[1.0]], block_submitted=200), 2: Submission([[1.0]], block_submitted=100)}
    assert nova.winner(subs) == 2


def test_a_missing_block_loses_the_tie():
    """ranking.py L95-102."""
    subs = {1: Submission([[1.0]], block_submitted=None), 2: Submission([[1.0]], block_submitted=999_999)}
    assert nova.winner(subs) == 2


def test_a_tie_on_score_and_block_is_broken_by_the_submission_time():
    """ranking.py L210: after the score and the commitment block, the order reads `push_time`. This pins the behaviour as it is,
    so that a change to the order of the tie-breaks is a deliberate one, and so that the `nova:prop_block_then_uid` proposal has
    something to break."""
    subs = {1: Submission([[1.0]], block_submitted=100, push_time="2026-11-20T10:00:00Z"),
            2: Submission([[1.0]], block_submitted=100, push_time="2001-01-01T00:00:00Z")}
    assert nova.winner(subs) == 2, "the earlier submission time comes first"


def test_an_unparseable_date_loses_rather_than_crashes():
    """ranking.py L87-93."""
    subs = {1: Submission([[1.0]], block_submitted=100, push_time="not a date"),
            2: Submission([[1.0]], block_submitted=100, push_time="2026-01-01T00:00:00Z")}
    assert nova.winner(subs) == 2


def test_the_uid_is_the_last_word():
    subs = {7: Submission([[1.0]], block_submitted=100, push_time="2026-01-01T00:00:00Z"),
            3: Submission([[1.0]], block_submitted=100, push_time="2026-01-01T00:00:00Z")}
    assert nova.winner(subs) == 3


def test_a_nanobody_tie_is_broken_by_the_three_categories_in_order():
    """ranking.py L9 and L199-204: confidence, then physical interaction, then developability, lower being better, and each one
    before the block."""
    subs = {
        1: Submission([[1.0]], block_submitted=1, categories={"confidence": 5.0}),
        2: Submission([[1.0]], block_submitted=999, categories={"confidence": 4.0}),
    }
    assert nova.winner(subs, item_type="nanobody") == 2, "the category beats the block"
    tied = {
        1: Submission([[1.0]], block_submitted=1, categories={"confidence": 4.0, "physical_interaction": 9.0}),
        2: Submission([[1.0]], block_submitted=999, categories={"confidence": 4.0, "physical_interaction": 1.0}),
    }
    assert nova.winner(tied, item_type="nanobody") == 2


def test_a_missing_category_loses_gracefully():
    """ranking.py L124-131: +inf, so the uid loses that tie-break rather than erroring."""
    subs = {1: Submission([[1.0]], block_submitted=1, categories={}),
            2: Submission([[1.0]], block_submitted=999, categories={"confidence": 1.0})}
    assert nova.winner(subs, item_type="nanobody") == 2


def test_the_winner_of_each_category_takes_it_all():
    """weights.py L13-129: two winners, nobody else, split by nanobody_weight."""
    w = nova.weights(molecule_winner=4, nanobody_winner=9, nanobody_weight=0.3)
    assert w[4] == pytest.approx(0.7)
    assert w[9] == pytest.approx(0.3)
    assert sum(v for k, v in w.items() if k not in (4, 9)) == pytest.approx(0.0)


def test_a_category_with_no_winner_pays_nobody():
    w = nova.weights(molecule_winner=None, nanobody_winner=9, nanobody_weight=0.3)
    assert sum(w.values()) == pytest.approx(0.3), "the molecule share is simply not set"
