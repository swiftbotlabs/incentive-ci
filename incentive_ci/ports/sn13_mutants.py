"""SN13 rule mutations and proposals for the mutation report (`incentive-ci mutants examples/sn13`).

Each mutation breaks one rule of the port (incentive_ci/ports/sn13.py) the way a careless commit to SN13 could; the line cited is the
SN13 line the port reproduces (macrocosm-os/data-universe @588031c). Patches last for one test run.
"""
from __future__ import annotations

from ..adapters import sn13 as adapter
from ..mutants import register
from . import sn13

_orig = {k: getattr(sn13, k) for k in ("score_for_weights", "update_credibility", "on_miner_evaluated", "age_scalar",
                                        "s3_component", "scorable_bytes", "index_ok")}


@register("sn13:no_p2p_cap", "P2P credit no longer capped at the miner's S3 + OnDemand score", "rewards/miner_scorer.py L242")
def _no_p2p_cap():
    def score(m):
        p2p = m.raw_score * sn13.P2P_REWARD_SCALE * m.credibility ** sn13.CREDIBILITY_EXP
        od = m.od_boost * m.od_credibility * m.od_coverage_mult
        s3 = sn13.s3_component(m.s3_boost, m.s3_credibility ** sn13.CREDIBILITY_EXP, od)
        return p2p + s3 + od
    sn13.score_for_weights = score


@register("sn13:p2p_alone_counts", "P2P counts when a miner does no S3 or OnDemand work (cap applies only when service > 0)",
          "rewards/miner_scorer.py L242")
def _p2p_alone_counts():
    def score(m):
        p2p = m.raw_score * sn13.P2P_REWARD_SCALE * m.credibility ** sn13.CREDIBILITY_EXP
        od = m.od_boost * m.od_credibility * m.od_coverage_mult
        s3 = sn13.s3_component(m.s3_boost, m.s3_credibility ** sn13.CREDIBILITY_EXP, od)
        service = s3 + od
        return (min(p2p, service) if service > 0 else p2p) + s3 + od
    sn13.score_for_weights = score


@register("sn13:no_size_split", "a listing's scorable bytes = its full size (no size^2 / bucket total split)",
          "storage/validator/sqlite_memory_validator_storage.py L257-282")
def _no_size_split():
    sn13.scorable_bytes = lambda indexes, counted=None: {hk: dict(idx) for hk, idx in indexes.items()}


@register("sn13:no_spot_check_failures", "failed spot checks count as passed (credibility always rises to 1)",
          "rewards/miner_scorer.py L715-743")
def _no_spot_check_failures():
    orig = _orig["update_credibility"]
    sn13.update_credibility = lambda m, validation, cred_alpha=sn13.CRED_ALPHA: orig(m, [(True, n) for _, n in validation], cred_alpha)


@register("sn13:linear_credibility", "credibility enters P2P linearly (exponent 2.5 -> 1)", "rewards/miner_scorer.py L49")
def _linear_credibility():
    sn13.CREDIBILITY_EXP = 1.0


@register("sn13:no_growth_penalty", "a jump in raw score no longer scales credibility down by (previous/new)^(1/2.5)",
          "rewards/miner_scorer.py L664-670")
def _no_growth_penalty():
    def on_eval(m, raw, validation):
        m.raw_score = raw
        sn13.update_credibility(m, validation)
    sn13.on_miner_evaluated = on_eval


@register("sn13:no_age_limit", "data older than 30 days keeps full value (age scalar always 1)",
          "rewards/data_value_calculator.py L87-111")
def _no_age_limit():
    sn13.age_scalar = lambda time_bucket_id, current_time_bucket_id, max_age_in_hours=sn13.MAX_AGE_IN_HOURS: 1.0


@register("sn13:s3_uncapped", "S3 boost no longer capped at 2x the OnDemand component", "rewards/miner_scorer.py L202-213")
def _s3_uncapped():
    sn13.s3_component = lambda s3_boost, s3_cred, od_component: s3_boost * s3_cred if od_component > 0 else 0.0


@register("sn13:no_bucket_size_limit", "a listed bucket over 128 MB is read like any other (no size check)",
          "common/data_v2.py L57-64")
def _no_bucket_size_limit():
    sn13.index_ok = lambda index: True


@register("sn13:softer_credibility", "a weaker penalty for failed spot checks (exponent 2.5 -> 2.0)", "rewards/miner_scorer.py L49")
def _softer_credibility():
    sn13.CREDIBILITY_EXP = 2.0


@register("sn13:start_trusted", "a new hotkey starts with full credibility (STARTING_CREDIBILITY 0 -> 1)", "rewards/miner_scorer.py L43")
def _start_trusted():
    orig = sn13.Miner
    sn13.Miner = lambda **kw: orig(**{"credibility": 1.0, **kw})


@register("sn13:fast_trust_recovery", "credibility follows the last few rounds only (cred_alpha 0.15 -> 0.6)", "rewards/miner_scorer.py L77")
def _fast_trust_recovery():
    orig = _orig["update_credibility"]
    sn13.update_credibility = lambda m, validation: orig(m, validation, 0.6)


@register("sn13:no_ageing_inside_limit", "data keeps full value until day 30 (no straight-line fall to one half)",
          "rewards/data_value_calculator.py L113")
def _no_ageing_inside_limit():
    orig = _orig["age_scalar"]
    sn13.age_scalar = lambda *a, **kw: 1.0 if orig(*a, **kw) > 0 else 0.0


@register("sn13:bucket_limit_190mb", "the limit for one listed bucket raised from 128 to 190 MB", "common/constants.py L7")
def _bucket_limit_190mb():
    sn13.index_ok = lambda index: all(0 <= size <= 190 * 1024 * 1024 for size in index.values())


@register("sn13:s3_validation_ignored", "S3 credit no longer scaled by the miner's S3 credibility", "rewards/miner_scorer.py L213")
def _s3_validation_ignored():
    sn13.s3_component = lambda s3_boost, s3_cred, od_component: min(s3_boost, od_component * 2) if od_component > 0 else 0.0


@register("sn13:proposal_unserviced_not_counted",
          "PROPOSAL: listings of hotkeys with no S3 or OnDemand work are left out of each bucket's total (they earn 0 anyway)",
          "storage/validator/sqlite_memory_validator_storage.py L257-282 (the SUM over miners)", kind="proposal")
def _proposal_unserviced_not_counted():
    adapter.SN13.counted = lambda self, population: {hk for hk, s in population.items() if adapter.service_of(s) > 0}
