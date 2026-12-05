"""SN13 copier study on the faithful port (incentive_ci/ports/sn13.py, not SN13's own code).

An honest miner holds S bytes of fresh data and does the same S3 + OnDemand work as everyone. A copier lists the SAME buckets under
N hotkeys (it serves them when spot-checked, so its credibility is as good as the honest miner's) and does the same S3 + OnDemand
work on each hotkey. We report, after warm-up, each side's share of the weights, and what copying ADDS to a hotkey that does the
service work anyway: SN13 caps P2P at S3 + OD per hotkey (miner_scorer.py L242), so copying pays only up to that cap.
  python3 -m examples.sn13.copier
"""
from incentive_ci.ports import sn13

S = 50_000_000            # honest miner's bytes in fresh buckets
EPOCHS = 60               # evaluation rounds (credibility EMA warm-up)
CHECK = [(True, 1000)] * 10


def run(n_copies: int, service_od: float, service_s3: float, copier_does_service: bool = True):
    b = (2, None, 1000)   # one fresh bucket stands for the honest miner's data (age scalar 1.0)
    idx = {"honest": {b: S}}
    for i in range(n_copies):
        idx[f"copy{i}"] = {b: S}
    sc = sn13.scorable_bytes(idx)
    miners = {}
    for hk in idx:
        svc = hk == "honest" or copier_does_service
        miners[hk] = sn13.Miner(od_boost=service_od if svc else 0.0, s3_boost=service_s3 if svc else 0.0, s3_credibility=1.0, od_credibility=1.0)
    for _ in range(EPOCHS):
        for hk, m in miners.items():
            raw = sum(sn13.bucket_value(v, 1000, 1000) for v in sc[hk].values())
            sn13.on_miner_evaluated(m, raw, CHECK)
    w = {hk: sn13.score_for_weights(m) for hk, m in miners.items()}
    return w


def report():
    rows = []
    # per-hotkey service work, in the same units as P2P (raw bytes x 0.05): small, medium, large relative to the honest P2P score
    p2p_honest_alone = S * sn13.P2P_REWARD_SCALE
    for label, od in (("service << P2P", p2p_honest_alone * 0.05), ("service ~ P2P", p2p_honest_alone * 0.5), ("service >> P2P", p2p_honest_alone * 4)):
        base_w = run(0, od, od)["honest"]
        for n in (1, 3, 9):
            w = run(n, od, od)
            no_copy = run(n, od, od)  # same hotkeys, same service, but with no copied data: their weight = service only
            service_only = sn13.score_for_weights(sn13.Miner(od_boost=od, s3_boost=od, s3_credibility=1.0, od_credibility=1.0))
            gain = sum(w[k] for k in w if k != "honest") - n * service_only
            loss = base_w - w["honest"]
            rows.append((label, n, w["honest"] / base_w, gain / base_w, loss / base_w))
    print("service level      N copies  honest keeps  copiers gain (x honest alone)  honest loses")
    for r in rows:
        print(f"{r[0]:<18} {r[1]:>8}  {r[2]:>11.2f}  {r[3]:>28.2f}  {r[4]:>12.2f}")
    print("\nCopiers that do no S3/OnDemand work:", {k: round(v, 2) for k, v in run(3, p2p_honest_alone, p2p_honest_alone, copier_does_service=False).items()})


if __name__ == "__main__":
    report()
