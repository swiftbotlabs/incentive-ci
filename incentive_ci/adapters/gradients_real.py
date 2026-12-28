"""Gradients adapter over Gradients' OWN code (gradients-ai/G.O.D), not the port.

It executes the checkout you point it at: on your own machine, run it only on a checkout you trust or inside a sandbox. In
Gradients' own CI it would run Gradients' own code on every pull request (examples/gradients-in-repo/).

What it imports, unmodified, from the checkout:
  - validator/scoring/tournaments.py `pool_split`, `place_share`, `get_boss_round_pair_weights` (the place ladder, the bonus for
    each task won against the boss, the caps and the Affine task prize),
  - validator/scoring/constants.py (the shares themselves),
  - validator/tournament/models.py `PlaceBonusWins`, `TournamentResultsWithWinners` (the shapes those functions read).

One module is replaced, and only one: `minio`. The import chain is tournaments.py L19 -> validator/tournament/models.py L30
(DecoderSnapshot) -> validator/tournament/decoder_snapshot.py L43 -> validator/infrastructure/minio_client.py L10
`from minio import Minio`, which is an object store client the scoring path never calls. Everything else the path needs is pydantic
and the standard library: no database, no chain client, no bittensor.

The weight vector around the pools (validator/scoring/weights.py) reads the metagraph through fiber and is NOT run here; the port's
`node_weights` covers it, and the in-repo tests are about the ladder, which is where a scoring change lands.
"""
from __future__ import annotations

import os
import sys
from typing import Any, Dict, Mapping, Sequence

GOD_COMMIT = "bda7fa34efaaf3263327cd753728a07d4ce79be9"
MODULES = ("validator.scoring.tournaments", "validator.scoring.constants", "validator.tournament.models")


def _minio_stub() -> None:
    """`minio` is imported for an object store client the scoring path never calls (see the module docstring).

    The checkout builds that client AT IMPORT TIME (`validator/infrastructure/minio_client.py` L149 constructs
    `AsyncMinioClient`, whose `__init__` L33 constructs `Minio`), so the stub has to CONSTRUCT without complaint and refuse only
    when something is actually called on it. A stub that raised in its constructor would break the import of the scoring module,
    which is how this was found.
    """
    import types

    if "minio" in sys.modules:
        return

    class _Unused:
        """Constructs, keeps its arguments, and refuses every call made on it."""

        def __init__(self, *args: Any, **kwargs: Any):
            self._args = (args, kwargs)

        def __getattr__(self, name: str):
            def refuse(*args: Any, **kwargs: Any):
                raise RuntimeError(f"the scoring path called minio.{name}, which this stub does not provide")
            return refuse

    mod = types.ModuleType("minio")
    mod.Minio = _Unused
    mod.S3Error = type("S3Error", (Exception,), {})
    error = types.ModuleType("minio.error")
    error.S3Error = mod.S3Error
    sys.modules["minio"] = mod
    sys.modules["minio.error"] = error


def load_gradients(root: str) -> Any:
    """Import the checkout's own scoring module and return it. ``root`` is the repository root (the folder holding `validator/`)."""
    root = os.path.abspath(root)
    _minio_stub()
    if not os.path.isdir(os.path.join(root, "validator", "scoring")):
        raise FileNotFoundError(f"{root} does not look like a G.O.D checkout (no validator/scoring/)")
    if root not in sys.path:
        sys.path.insert(0, root)
    import importlib

    return importlib.import_module("validator.scoring.tournaments")


class GradientsReal:
    """The same questions the port answers, answered by the checkout's own functions.

    `pool_split(paid_ranks, bonus_wins, rule)` and `tournament_weights(final_positions, bonus_wins, rule)` mirror
    incentive_ci/ports/gradients.py, so one test file can be run against either and the numbers compared.
    """

    name = "gradients-real"

    def __init__(self, tournaments_module: Any):
        self.t = tournaments_module

    # ---------------------------------------------------------------- the ladder
    def rules(self) -> Dict[str, Any]:
        """The checkout's own two rules, by name."""
        return {"current": self.t.PLACE_SHARES, "legacy": self.t.LEGACY_PLACE_SHARES}

    def bonus_wins(self, second: int = 0, third: int = 0, second_affine: int = 0, third_affine: int = 0,
                   affine_prizes: Mapping[str, int] | None = None) -> Any:
        """Their own PlaceBonusWins, built from the same arguments the port's BonusWins takes."""
        from validator.tournament.models import PlaceBonusWins

        return PlaceBonusWins(second=second, third=third, second_affine=second_affine, third_affine=third_affine,
                              affine_prizes=dict(affine_prizes or {}))

    def pool_split(self, paid_ranks: int, bonus_wins: Any = None, rule: Any = None) -> Dict[str, Any]:
        split = self.t.pool_split(paid_ranks, bonus_wins, rule)
        return {"first": split.first, "second": split.second, "third": split.third, "prizes": dict(split.prizes)}

    def place_share(self, paid_ranks: int, position: int, bonus_wins: Any = None, rule: Any = None) -> float:
        return self.t.place_share(paid_ranks, position, bonus_wins, rule)

    def tournament_weights(self, final_positions: Mapping[str, int], bonus_wins: Any = None, rule: Any = None,
                           champion: str | None = None, shares_to_boss: Sequence[int] = ()) -> Dict[str, float]:
        """`get_boss_round_pair_weights`'s final_positions branch, reproduced through the checkout's own `place_share` and
        `pool_split` so that the ladder under test is theirs. Their function itself takes a TournamentResultsWithWinners built
        from a database row; the two differ only in where the positions come from."""
        rule = rule or self.t.LEGACY_PLACE_SHARES
        wins = bonus_wins if bonus_wins is not None else self.bonus_wins()
        paid_ranks = min(len(final_positions), rule.paid_ranks)
        split = self.t.pool_split(paid_ranks, wins, rule)
        weights: Dict[str, float] = {}
        for hotkey, position in final_positions.items():
            if position > rule.paid_ranks:
                continue
            resolved = champion if (champion and position in tuple(shares_to_boss)) else hotkey
            weights[resolved] = weights.get(resolved, 0.0) + self.t.place_share(paid_ranks, position, wins, rule)
        for hotkey, share in split.prizes.items():
            weights[hotkey] = weights.get(hotkey, 0.0) + share
        return weights
