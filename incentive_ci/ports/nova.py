"""Faithful port of NOVA's (SN68, Metanova Labs) ranking and payout, from metanova-labs/NOVA at commit 888e7e4 (20 Nov 2026).

Every function cites the file and lines it reproduces. NOVA is winner-takes-all: the best molecule submission takes one share of the
emission and the best nanobody submission takes the other, so everything turns on the order `rank_uids` puts the uids in, and on the
tie-breaks it uses when two submissions score the same.

Ported: neurons/validator/ranking.py `calculate_scores_for_type` (L11-85), `_block_or_inf` (L95-102), `_nanobody_category_score`
(L115-148) and `rank_uids` (L151-233); and the split of neurons/validator/weights.py `set_weights` (L13-129).

Not ported: the scoring of a molecule or a nanobody (Boltz and BoltzGen, GPUs and external tools), the commitment and decryption
path, and the chain call itself. A port models who WINS for a given set of scores, not which molecule is better.
"""
from __future__ import annotations

import datetime
import math
from dataclasses import dataclass, field
from typing import Any, Dict, Iterable, List, Mapping, Optional, Sequence

NOVA_COMMIT = "888e7e4618ba1ec91764ea99ea894de0aeb030df"

#: ranking.py L9. The nanobody tie-breaks, in order, each a sum of rank sums where lower is better.
NANOBODY_TIEBREAK_CATEGORIES = ("confidence", "physical_interaction", "developability")


@dataclass
class Submission:
    """One uid's submission of one type, as the ranking reads it.

    ``target_scores`` is one list per target, each holding one score per item (molecule or sequence); a falsy score is replaced by
    the mode's losing value, exactly as ranking.py L47 does. ``block_submitted`` is the block of the on-chain commitment
    (commitments.py L349) and ``push_time`` the submission's commit date as the validator reads it
    (commitments.py L252).
    """
    target_scores: Sequence[Sequence[float | None]] = ()
    block_submitted: int | None = None
    push_time: str = ""
    categories: Mapping[str, float] = field(default_factory=dict)   # nanobody rank sums, lower is better


def combined_scores(sub: Submission, num_items: int, mode: str) -> List[float]:
    """ranking.py L36-70: a missing score becomes the losing value, then each item is averaged across the targets, and an item with
    a losing value on any target keeps it."""
    losing = -math.inf if mode == "max" else math.inf
    targets = [[losing if not s else s for s in row] for row in sub.target_scores]
    if not targets or any(len(row) < num_items for row in targets):
        return []                                  # L49-55: the uid is skipped entirely
    out: List[float] = []
    for i in range(num_items):
        per_target = [row[i] for row in targets]
        if any(s in (math.inf, -math.inf) for s in per_target):
            out.append(losing)
            continue
        out.append(sum(per_target) / len(per_target))
    return out


def final_score(sub: Submission, num_items: int, mode: str) -> float | None:
    """ranking.py L68: the sum of the combined item scores. None when the uid is skipped."""
    combined = combined_scores(sub, num_items, mode)
    if not combined:
        return None
    return sum(combined)


def block_or_inf(block: Any) -> float:
    """ranking.py L95-102: a missing block loses every tie-break."""
    if block is None:
        return math.inf
    try:
        return float(block)
    except (TypeError, ValueError):
        return math.inf


def parse_timestamp(ts: str) -> datetime.datetime:
    """ranking.py L87-93: an ISO timestamp, with an unparseable one losing. The real function logs and returns datetime.max."""
    try:
        return datetime.datetime.fromisoformat((ts or "").replace("Z", "+00:00"))
    except Exception:
        return datetime.datetime.max.replace(tzinfo=datetime.timezone.utc)


def category_score(sub: Submission, category: str) -> float:
    """ranking.py L115-148: the sum of that category's rank sums, +inf when it is missing, lower is better."""
    value = sub.categories.get(category)
    if value is None:
        return math.inf
    try:
        return float(value)
    except (TypeError, ValueError):
        return math.inf


def rank_uids(submissions: Mapping[int, Submission], num_items: int = 1, mode: str = "max",
              item_type: str = "molecule") -> Dict[int, int]:
    """ranking.py L151-233. Rank 1 is the best; a uid with no finite final score is left out.

    The sort key, in order: the score, then for nanobodies the three category tie-breaks, then the commitment block, then the
    submission's commit date, then the uid.
    """
    scores: Dict[int, float] = {}
    for uid, sub in submissions.items():
        score = final_score(sub, num_items, mode)
        if score is None or score in (math.inf, -math.inf):
            continue
        scores[uid] = score
    if not scores:
        return {}

    def sort_key(uid: int):
        sub = submissions[uid]
        primary = -scores[uid] if mode == "max" else scores[uid]
        categories = tuple(category_score(sub, c) for c in NANOBODY_TIEBREAK_CATEGORIES) if item_type == "nanobody" else ()
        return (primary, *categories, block_or_inf(sub.block_submitted), parse_timestamp(sub.push_time), uid)

    ordered = sorted(scores, key=sort_key)
    return {uid: i + 1 for i, uid in enumerate(ordered)}


def winner(submissions: Mapping[int, Submission], num_items: int = 1, mode: str = "max",
           item_type: str = "molecule") -> Optional[int]:
    ranks = rank_uids(submissions, num_items, mode, item_type)
    return next((uid for uid, rank in ranks.items() if rank == 1), None)


def weights(molecule_winner: Optional[int], nanobody_winner: Optional[int], nanobody_weight: float = 0.5,
            burn_rate: float = 0.0, burn_uid: int = 0) -> Dict[int, float]:
    """weights.py L13-129: the two winners take the emission between them and nobody else is paid.

    ``nanobody_weight`` is the nanobody share; the molecule share is the rest. ``burn_rate`` (0 in the code) goes to uid 0.
    """
    out: Dict[int, float] = {burn_uid: burn_rate}
    molecule_share = (1.0 - burn_rate) * (1.0 - nanobody_weight)
    nanobody_share = (1.0 - burn_rate) * nanobody_weight
    if molecule_winner is not None:
        out[molecule_winner] = out.get(molecule_winner, 0.0) + molecule_share
    if nanobody_winner is not None:
        out[nanobody_winner] = out.get(nanobody_winner, 0.0) + nanobody_share
    return out
