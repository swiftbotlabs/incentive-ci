"""Real miners' parts (read_log.py) through SN13's OWN scorer, from any checkout. Numbers in, numbers out.

  python -B sn13_scores.py --ic <incentive-ci> --du <data-universe checkout> --state state.json --out scores.json [--time "2026-12-25 06:07"] [--site <deps>]

RUN THIS ONLY INSIDE A SANDBOX, or in the subnet's own CI: it imports the checkout. It fills MinerScorer's own tensors with the logged parts and calls
its get_scores_for_weights(); nothing in the scorer is replaced (bittensor is an offline stub, for logging)."""
import argparse, json, sys


def pick(states, when=None):
    if isinstance(states, dict): states = [states]
    if when is None and len(states) == 1: return states[0]
    r = [s for s in states if s["time"].startswith(when or "")]
    if len(r) != 1: raise SystemExit(f"{len(r)} weight settings start with {when!r}")
    return r[0]


def main():
    p = argparse.ArgumentParser(); [p.add_argument("--" + x, required=x not in ("site", "time")) for x in ("ic", "du", "site", "state", "time", "out")]; a = p.parse_args()
    if a.site: import site; site.addsitedir(a.site)
    sys.path.insert(0, a.ic)
    from incentive_ci.adapters.sn13_real import load_sn13
    s = pick(json.load(open(a.state)), a.time); sn = load_sn13(a.du); m = sn.MinerScorer(256, sn.DataValueCalculator(sn.SHIPPED_LOOKUP))
    for t in (m.scorable_bytes, m.miner_credibility, m.s3_boosts, m.s3_credibility, m.ondemand_boosts, m.ondemand_credibility): t.zero_()
    for u, x in s["miners"].items():
        u = int(u); m.scorable_bytes[u] = x["raw"]; m.miner_credibility[u] = x["p2p_cred"]; m.s3_boosts[u] = x["s3_boost"]; m.s3_credibility[u] = x["s3_cred"]
        m.ondemand_boosts[u] = x["od_boost"]; m.ondemand_credibility[u] = x["od_cred"]; m.od_coverage_mult[u] = x["coverage"]
    v = m.get_scores_for_weights(); json.dump({"time": s["time"], "scores": {u: float(v[int(u)]) for u in s["miners"]}}, open(a.out, "w")); print("own scorer:", len(s["miners"]), "miners, sum %.6g" % sum(float(v[int(u)]) for u in s["miners"]))


if __name__ == "__main__": main()
