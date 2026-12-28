"""NOVA rule mutations and proposals for the mutation report (`incentive-ci mutants examples/nova`).

Each mutation breaks one rule of the port (incentive_ci/ports/nova.py) the way a careless commit to NOVA could; the line cited is
the NOVA line the port reproduces (metanova-labs/NOVA @888e7e4). NOVA ships no tests, so today every one of these would land
unnoticed.
"""
from __future__ import annotations

import math

from ..mutants import register
from . import nova as n

_ORIGINAL_RANK = n.rank_uids


@register("nova:block_not_in_the_tiebreak", "the commitment block is dropped from the order, leaving the claimed commit date",
          "ranking.py L205-211")
def _block_not_in_the_tiebreak():
    def rank(submissions, num_items=1, mode="max", item_type="molecule"):
        scores = {}
        for uid, sub in submissions.items():
            s = n.final_score(sub, num_items, mode)
            if s is not None and s not in (math.inf, -math.inf):
                scores[uid] = s

        def key(uid):
            sub = submissions[uid]
            primary = -scores[uid] if mode == "max" else scores[uid]
            cats = tuple(n.category_score(sub, c) for c in n.NANOBODY_TIEBREAK_CATEGORIES) if item_type == "nanobody" else ()
            return (primary, *cats, n.parse_timestamp(sub.push_time), uid)
        return {uid: i + 1 for i, uid in enumerate(sorted(scores, key=key))}
    n.rank_uids = rank
    _rebuild_winner()


@register("nova:a_missing_block_wins", "a missing commitment block sorts first instead of last", "ranking.py L95-102")
def _a_missing_block_wins():
    n.block_or_inf = lambda block: -math.inf if block is None else float(block)


@register("nova:a_missing_category_wins", "a missing nanobody category sorts first instead of last", "ranking.py L124-131")
def _a_missing_category_wins():
    n.category_score = lambda sub, category: float(sub.categories.get(category, -math.inf))


@register("nova:an_unparseable_date_wins", "an unparseable commit date sorts first instead of last", "ranking.py L87-93")
def _an_unparseable_date_wins():
    import datetime
    original = n.parse_timestamp

    def parse(ts):
        try:
            return datetime.datetime.fromisoformat((ts or "").replace("Z", "+00:00"))
        except Exception:
            return datetime.datetime.min.replace(tzinfo=datetime.timezone.utc)
    n.parse_timestamp = parse


@register("nova:a_missing_score_is_skipped_not_lost", "an item with a missing score is averaged over the targets that have one",
          "ranking.py L61-64")
def _a_missing_score_is_skipped_not_lost():
    def combined(sub, num_items, mode):
        losing = -math.inf if mode == "max" else math.inf
        targets = [[losing if not s else s for s in row] for row in sub.target_scores]
        if not targets or any(len(row) < num_items for row in targets):
            return []
        out = []
        for i in range(num_items):
            per_target = [row[i] for row in targets if row[i] not in (math.inf, -math.inf)]
            out.append(sum(per_target) / len(per_target) if per_target else losing)
        return out
    n.combined_scores = combined
    _rebuild_final_score()


@register("nova:a_short_submission_is_ranked", "a submission with fewer scores than items is ranked on what it has",
          "ranking.py L49-55")
def _a_short_submission_is_ranked():
    def combined(sub, num_items, mode):
        losing = -math.inf if mode == "max" else math.inf
        targets = [[losing if not s else s for s in row] for row in sub.target_scores]
        if not targets:
            return []
        out = []
        for i in range(num_items):
            per_target = [row[i] for row in targets if i < len(row)]
            if not per_target or any(s in (math.inf, -math.inf) for s in per_target):
                out.append(losing if per_target else 0.0)
                continue
            out.append(sum(per_target) / len(per_target))
        return out
    n.combined_scores = combined
    _rebuild_final_score()


@register("nova:the_loser_is_paid_too", "the runner-up of each category is paid as well as the winner", "weights.py L13-129")
def _the_loser_is_paid_too():
    original = n.weights

    def weights(molecule_winner, nanobody_winner, nanobody_weight=0.5, burn_rate=0.0, burn_uid=0):
        w = original(molecule_winner, nanobody_winner, nanobody_weight, burn_rate, burn_uid)
        for uid in list(w):
            if uid != burn_uid and w[uid] > 0:
                w[uid] *= 0.5
                w[uid + 1] = w.get(uid + 1, 0.0) + w[uid]
        return w
    n.weights = weights


# ---------------------------------------------------------------- proposal
@register("nova:prop_block_then_uid", "the tie-break stops at the commitment block and the uid",
          "ranking.py L210", kind="proposal")
def _prop_block_then_uid():
    """Leaves the order resting on the score, the categories, the commitment block and the uid."""
    def rank(submissions, num_items=1, mode="max", item_type="molecule"):
        scores = {}
        for uid, sub in submissions.items():
            s = n.final_score(sub, num_items, mode)
            if s is not None and s not in (math.inf, -math.inf):
                scores[uid] = s

        def key(uid):
            sub = submissions[uid]
            primary = -scores[uid] if mode == "max" else scores[uid]
            cats = tuple(n.category_score(sub, c) for c in n.NANOBODY_TIEBREAK_CATEGORIES) if item_type == "nanobody" else ()
            return (primary, *cats, n.block_or_inf(sub.block_submitted), uid)
        return {uid: i + 1 for i, uid in enumerate(sorted(scores, key=key))}
    n.rank_uids = rank
    _rebuild_winner()


def _rebuild_winner() -> None:
    """`winner` calls rank_uids as a module global, so replacing rank_uids is enough; this only keeps that explicit."""
    def winner(submissions, num_items=1, mode="max", item_type="molecule"):
        ranks = n.rank_uids(submissions, num_items, mode, item_type)
        return next((uid for uid, rank in ranks.items() if rank == 1), None)
    n.winner = winner


def _rebuild_final_score() -> None:
    """`final_score` reads combined_scores as a module global; rebuilt here so a replaced combined_scores is used."""
    def final_score(sub, num_items, mode):
        combined = n.combined_scores(sub, num_items, mode)
        return sum(combined) if combined else None
    n.final_score = final_score
