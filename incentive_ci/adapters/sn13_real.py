"""SN13 adapter over SN13's OWN code (macrocosm-os/data-universe), not the port.

It executes the checkout you point it at: on your own machine, run it only on a checkout you trust or inside a sandbox
(examples/sn13/real/README.md). In a subnet's own CI it runs the subnet's own code on every pull request (examples/sn13/in-repo/).

Same strategies, same inputs and the same round structure as the port adapter (incentive_ci/adapters/sn13.py), but every number comes
from SN13's own classes, imported unmodified from a data-universe checkout:
  - storage/validator/sqlite_memory_validator_storage.py SqliteMemoryValidatorStorage: upsert_compressed_miner_index + read_miner_index
    (the size^2 / bucket-total SQL),
  - rewards/data_value_calculator.py DataValueCalculator (bucket value and age),
  - rewards/miner_scorer.py MinerScorer: on_miner_evaluated (growth penalty + credibility EMA) and get_scores_for_weights (caps),
  - scraping/scraper.py ValidationResult, common/data.py CompressedMinerIndex / TimeBucket.
What is replaced, and only that: `bittensor` (an offline stub that absorbs logging; no wallet, chain or network), and the clock that
on_miner_evaluated reads (miner_scorer.py L651-653) is fixed, so a run does not depend on the hour it starts. Service work (S3 and
OnDemand boosts and credibilities) is written into the scorer's own tensors as the strategy states it, exactly as the port takes it as
an input: SN13's S3 validation and OnDemand jobs need live miners and are not run.
The validator's intake is mirrored from vali_utils/miner_evaluator.py: an index that fails to read (L1376-1380) is evaluated as "no
index" with one failed validation result (L864-879).
"""
from __future__ import annotations

import datetime as dt
import os
import sys
import types
from typing import Dict, Mapping

from incentive_ci.adapters.sn13 import NOW, SN13, Burst, Honest, service_of
from incentive_ci.importmode import bittensor_stub

SN13_COMMIT = "588031c45e9ba63a5d374950db44f769dd515e2f"
FIXED_NOW = dt.datetime(2026, 12, 12, 0, 30, tzinfo=dt.timezone.utc)   # the clock on_miner_evaluated sees
MODULES = ("rewards.miner_scorer", "rewards.data_value_calculator", "rewards.data", "rewards.data_desirability_lookup",
           "storage.validator.sqlite_memory_validator_storage", "scraping.scraper", "common.data", "common.data_v2")


class _FixedDatetime(dt.datetime):
    @classmethod
    def now(cls, tz=None):
        return FIXED_NOW.astimezone(tz) if tz else FIXED_NOW.replace(tzinfo=None)


def load_sn13(du_path: str) -> types.SimpleNamespace:
    """Import SN13's own modules from `du_path`, with `bittensor` stubbed and a fixed clock. Fails if any module comes from elsewhere."""
    root = os.path.realpath(du_path)
    bt = sys.modules.get("bittensor")
    if bt is None:
        sys.modules["bittensor"] = bt = bittensor_stub()
    if vars(bt).get("__file__"):               # a real bittensor install must never be the one in use here
        raise RuntimeError("a real bittensor package is loaded; this runner needs the offline stub")
    if root not in sys.path:
        sys.path.insert(0, root)
    import importlib
    mods = {m: importlib.import_module(m) for m in MODULES}
    for name, m in mods.items():
        f = os.path.realpath(getattr(m, "__file__", "") or "")
        if not f.startswith(root + os.sep):
            raise RuntimeError(f"{name} was imported from {f}, not from the SN13 checkout {root}")
    ms = mods["rewards.miner_scorer"]
    ms.dt = types.SimpleNamespace(datetime=_FixedDatetime, timezone=dt.timezone, timedelta=dt.timedelta)
    d = mods["common.data"]
    return types.SimpleNamespace(
        root=root, MinerScorer=ms.MinerScorer, DataValueCalculator=mods["rewards.data_value_calculator"].DataValueCalculator,
        DataDesirabilityLookup=mods["rewards.data"].DataDesirabilityLookup,
        DataSourceDesirability=mods["rewards.data"].DataSourceDesirability,
        SHIPPED_LOOKUP=mods["rewards.data_desirability_lookup"].LOOKUP,
        Storage=mods["storage.validator.sqlite_memory_validator_storage"].SqliteMemoryValidatorStorage,
        ValidationResult=mods["scraping.scraper"].ValidationResult, CompressedMinerIndex=d.CompressedMinerIndex,
        CompressedEntityBucket=d.CompressedEntityBucket, DataSource=d.DataSource, TimeBucket=d.TimeBucket)


class RealSN13(SN13):
    """lookup="unit": one source (X) with weight 1 and default scale 1, so a byte is worth what the port assumes (bucket_value with
    source_weight = scale = 1). lookup="shipped": SN13's own fallback LOOKUP (rewards/data_desirability_lookup.py: X weight 0.4, default
    scale 0.0001); service inputs are then multiplied by the same factor so they stay in proportion to P2P, as in the port."""

    def __init__(self, sn, lookup: str = "unit", spot_checks: int = 10):
        super().__init__(spot_checks)
        self.sn = sn
        x = int(sn.DataSource.X)
        if lookup == "unit":
            self.lookup = sn.DataDesirabilityLookup(
                distribution={sn.DataSource.X: sn.DataSourceDesirability(weight=1.0, default_scale_factor=1.0)},
                max_age_in_hours=30 * 24)
            self.k = 1.0
        elif lookup == "shipped":
            self.lookup = sn.SHIPPED_LOOKUP
            src = self.lookup.distribution[x] if x in self.lookup.distribution else self.lookup.distribution[sn.DataSource.X]
            self.k = float(src.weight) * float(src.default_scale_factor)
        else:
            raise ValueError(f"lookup must be 'unit' or 'shipped', got {lookup!r}")
        self.name = f"sn13-data-universe (SN13's own code @{SN13_COMMIT[:7]}, lookup={lookup})"
        self.now_id = int(sn.TimeBucket.from_datetime(FIXED_NOW).id)

    def _compressed(self, idx):
        by_label: Dict[tuple, object] = {}
        for (source, label, tb), size in idx.items():
            b = by_label.get((source, label))
            if b is None:
                b = by_label[(source, label)] = self.sn.CompressedEntityBucket(label=label)
            b.time_bucket_ids.append(self.now_id - (NOW - tb))      # the port's NOW is this run's current hour
            b.sizes_bytes.append(int(size))
        sources: Dict[int, list] = {}
        for (source, _), b in by_label.items():
            sources.setdefault(int(source), []).append(b)
        return self.sn.CompressedMinerIndex(sources=sources)

    @staticmethod
    def _rows(storage) -> int:
        import contextlib
        with contextlib.closing(storage._create_connection()) as c:
            return int(c.execute("SELECT (SELECT COUNT(*) FROM Miner) + (SELECT COUNT(*) FROM MinerIndex)").fetchone()[0])

    def weights(self, population: Mapping[str, object], epochs: int) -> Dict[str, float]:
        sn = self.sn
        storage = sn.Storage()
        try:
            # SN13's storage is a shared-cache in-memory database: it lives while any connection is open. Each run must start empty,
            # or listings from the previous run would count in this run's bucket totals.
            if self._rows(storage) != 0:
                raise RuntimeError("SN13 validator storage is not empty at the start of a run")
            scorer = sn.MinerScorer(len(population), sn.DataValueCalculator(self.lookup))
            uid = {hk: i for i, hk in enumerate(population)}
            for hk, s in population.items():
                u = uid[hk]
                s3 = s.s3 if isinstance(s, Honest) and s.s3 is not None else service_of(s)
                scorer.ondemand_boosts[u] = service_of(s) * self.k
                scorer.s3_boosts[u] = s3 * self.k
                scorer.s3_credibility[u] = 1.0
                scorer.ondemand_credibility[u] = 1.0
            changing = any(isinstance(s, Burst) for s in population.values())
            for self._round in range(epochs):
                if self._round == 0 or changing:
                    for hk, s in population.items():
                        storage.upsert_compressed_miner_index(self._compressed(self._index(hk, s, population)), hk, 0.0)
                for hk, s in population.items():
                    try:
                        index = storage.read_miner_index(hk)
                    except Exception:                       # miner_evaluator.py L1376-1380: no index this round
                        index = None
                    if not index:                           # miner_evaluator.py L864-879
                        results = [sn.ValidationResult(is_valid=False, reason="No available miner index.",
                                                       content_size_bytes_validated=0)]
                    else:
                        results = [sn.ValidationResult(is_valid=ok, content_size_bytes_validated=n) for ok, n in self._checks(s)]
                    scorer.on_miner_evaluated(uid[hk], index, results)
            w = scorer.get_scores_for_weights()
            return {hk: float(w[uid[hk]]) for hk in population}
        finally:
            storage.continuous_connection_do_not_reuse.close()
