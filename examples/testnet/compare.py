"""Offline. What the chain paid vs Incentive CI's consensus step on the same stored weights and stakes (dump from chain_dump.py).
Applies the masks subtensor applies before consensus (run_epoch.rs, spec 602): inactive or unpermitted validators carry no stake, the
owner always has a permit, self-weights drop (except the owner's), and weights older than the target's registration drop.
Prints max |difference| per miner for both consensus variants. rc 0 = plain median within TOL, 1 = not, 2 = unusable,
3 = the chain paid nobody and our step on the same inputs pays nobody either (agreement, but no split to compare)."""
import json, os, sys
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", ".."))
from incentive_ci.consensus import yuma_lite
TOL = 3 / 65535
def rows_and_stakes(d):
    own = d["owner_uid"]; rows, st = [], []
    for i, row in d["weights"]:
        if not ((d["validator_permit"][i] or i == own) and d["active"][i] and d["S"][i] > 0): continue
        r = {j: w for j, w in row if w and j < len(d["uids"]) and (j != i or i == own) and d["last_update"][i] > d["registered_at"][j]}
        t = sum(r.values()); rows.append({j: w / t for j, w in r.items()} if t else {}); st.append(d["S"][i])
    return rows, st
def compare(d):
    rows, st = rows_and_stakes(d)
    inc = [x / 65535 for x in d["incentive_u16"]]
    if not any(rows): return 2, {}
    if not any(inc):        # nobody was paid: usable only if our step, on the same inputs, also pays nobody
        z = {k: (0.0 if not any(p.values()) else 1.0, p) for k, y3 in (("plain", False), ("normalised", True))
             for p in [yuma_lite(rows, st, kappa=d["kappa"] / 65535, yuma3_consensus=y3)]}
        return (3 if z["plain"][0] == 0 else 1), z
    out = {}
    for name, y3 in (("plain", False), ("normalised", True)):
        p = yuma_lite(rows, st, kappa=d["kappa"] / 65535, yuma3_consensus=y3)
        # the chain stores incentive as a share of the sum; compare shares
        out[name] = (max(abs(p.get(j, 0.0) - inc[j]) for j in range(len(inc))), p)
    return (0 if out["plain"][0] <= TOL else 1), out
if __name__ == "__main__":
    worst = 0
    for f in sys.argv[1:]:
        d = json.load(open(f)); rc, o = compare(d); worst = max(worst, rc)
        rows, st = rows_and_stakes(d); distinct = len({json.dumps(sorted(r.items())) for r in rows if r})
        print(f"netuid {d['netuid']} block {d['block']}: setters {sum(1 for r in rows if r)} ({distinct} distinct rows), paid {sum(1 for x in d['incentive_u16'] if x)}, "
              f"childkeys {d['childkeys']}, " + (", ".join(f"{k} max|diff| {v[0]:.2e}" for k, v in o.items()) if o else "UNUSABLE") + f" rc={rc}")
    sys.exit(worst)
