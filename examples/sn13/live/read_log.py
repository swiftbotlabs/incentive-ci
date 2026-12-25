"""Real miner scores from an SN13 validator's public log, numbers only.

  python3 read_log.py output.log [more.log, oldest first] --out state.json

SN13's validators publish their logs. Each time one sets weights it prints the weight list it sends (8 digits) and a table with the parts of
every miner's score. We keep only numbers per uid; the log also holds other people's posts, so never store or publish the log itself.

The parts, and where each comes from:
- raw (P2P bytes after weighting): the miner's last "score breakdown" line. Credibilities and boosts: the table. It cuts long numbers to
  seven digits; their length comes from the miner's last own line. On-demand credibility: the last od_* event (six decimals).
- coverage (the multiplier for miners that skip on-demand jobs): printed only when it changes. Where these logs never print it, it is worked
  out from the printed weight and marked "derived"; such a miner matches by construction and is NOT counted in the check.
The check: our score from the parts, turned into weights as the validator does it (sum to one, 70% to the owner), against the printed list."""
import argparse, json, math, re
EXP, SCALE, BURN = 2.5, 0.05, 0.7
CLEAN = re.compile(r"\x1b\[[0-9;]*m"); STAMP = re.compile(r"^(\d{4}-\d\d-\d\d \d\d:\d\d:\d\d)")
BREAK = re.compile(r"Miner (\d+) score breakdown: P2P=\d+ \(raw=(\d+), cred=([\d.]+)\), S3=\d+ \(boost=(\d+), cred=([\d.]+)\).*?OD=\d+ \(boost=(\d+), cred=([\d.]+)\)")
EVENT = re.compile(r'(\{"event": "od_(?:reward|penalty|credibility_bump|coverage_mult|coverage_mult_relaxed)".*?\})')
HOTKEY = re.compile(r'"event": "od_coverage_shadow", "uid": (\d+), "hotkey": "(\w+)"')


def score(m, coverage=None):
    """rewards/miner_scorer.py get_scores_for_weights (v1.18.77)"""
    od = m["od_boost"] * m["od_cred"] * (m.get("coverage", 1.0) if coverage is None else coverage)
    s3 = min(m["s3_boost"], 2 * od) * m["s3_cred"] ** EXP if od > 0 else 0.0
    p2p = m["raw"] * SCALE * m["p2p_cred"] ** EXP
    return (min(p2p, s3 + od) if s3 + od > 0 else 0.0) + s3 + od


def cut(cell, older):
    """a table cell: the number, or, where the table cut it to seven digits ("2682219…"), those digits at the length nearest to the older value"""
    if "…" not in cell: return float(cell)
    if not older: return None
    d = int(cell.rstrip("…")); return float(min((d * 10 ** n for n in range(8)), key=lambda v: abs(math.log(max(v, 1) / older))))      # nearest by ratio: a boost can double between two lines


def numbers(lines, k, mark):
    """the bracketed list that starts on line k after `mark`, over as many lines as it takes"""
    t = lines[k].split(mark, 1)[1]
    while "]" not in t: k += 1; t += " " + lines[k]
    return [float(x) for x in re.findall(r"[-\d.]+(?:e[-+]\d+)?", t[t.index("["):t.index("]")])]


def read(paths):
    M, cov, hot, out = {}, {}, {}, []; get = lambda u: M.setdefault(u, {})
    for p in paths:
        L = CLEAN.sub("", open(p, errors="replace").read()).splitlines(); k = 0
        while k < len(L):
            l = L[k]; b = BREAK.search(l)
            if b: u = int(b[1]); get(u).update(raw=int(b[2]), p2p_cred=float(b[3]), s3_boost=int(b[4]), s3_cred=float(b[5]), od_boost=float(b[6]), od_cred=float(b[7]))
            h = HOTKEY.search(l)
            if h:                                     # another miner took this uid: the validator starts it from zero, so do we
                if hot.get(int(h[1]), h[2]) != h[2]: M.pop(int(h[1]), None); cov.pop(int(h[1]), None)
                hot[int(h[1])] = h[2]
            e = EVENT.search(l)
            if e:
                try: j = json.loads(e[1])
                except ValueError: j = {}
                if j.get("event", "").startswith("od_coverage_mult"): cov[j["uid"]] = j["after"]
                elif "od_cred_after" in j: get(j["uid"]).update(od_cred=j["od_cred_after"], **({"od_boost": j["boost_after"]} if "boost_after" in j else {}))
            if "Attempting to set weights" in l:
                r = dict(time=STAMP.match(l)[1], uids=None, weights=None, miners={}); q = k + 1
                while q < len(L) and "Attempting to set weights" not in L[q]:
                    x = L[q]
                    if "non_zero_weight_uids: tensor(" in x: r["uids"] = [int(v) for v in numbers(L, q, "tensor(")]
                    elif "| final_weights: [" in x or "Committing weights [" in x: r["weights"] = numbers(L, q, "eights: " if "final_weights" in x else "weights ")
                    elif x.startswith("│"):
                        c = [v.strip() for v in x.strip("│").split("│")]
                        if len(c) == 8 and c[0].isdigit():
                            m = dict(get(int(c[0])), p2p_cred=float(c[3]), s3_cred=float(c[5])); b, o = cut(c[4], m.get("s3_boost")), cut(c[6], m.get("od_boost"))
                            if b is None: k_missing = True       # cut, and never seen in full before: we cannot know its length
                            else: m["s3_boost"] = b; k_missing = False
                            if o is not None:
                                m["od_boost"] = o; m.setdefault("od_cred", float(c[7]))
                            if k_missing or o is None: m.pop("od_boost", None)      # reported as "no parts"
                            m.setdefault("raw", 0); r["miners"][int(c[0])] = m
                    if "Finished setting weights" in x: break
                    q += 1
                r["coverage"] = dict(cov)
                if r["uids"] and r["weights"] and len(r["uids"]) == len(r["weights"]) and r["miners"]: out.append(r)
            k += 1
    return out


def check(r):
    """adds share (printed, without the owner), ours, error per miner"""
    w = dict(zip(r["uids"], r["weights"])); own = max(w, key=w.get); full = {u: m for u, m in r["miners"].items() if u != own and u in w and "od_boost" in m}
    miss = [u for u in w if u != own and u not in full]; tot = sum(v for u, v in w.items() if u != own)
    for u, m in full.items(): m["coverage"] = r["coverage"].get(u, 1.0); m["source"] = "printed" if u in r["coverage"] else "assumed 1"
    # points per unit of weight: the median over all miners, so a few odd ones cannot move it
    z = sorted(score(m) / w[u] for u, m in full.items()); unit = z[len(z) // 2]
    for u, m in full.items():
        target = w[u] * unit; e = score(m) / target - 1; m["printed_share"] = w[u] / tot
        if m["source"] == "assumed 1" and e > .02:                    # a multiplier we were never shown
            lo, hi = 0.0, 1.0
            for _ in range(50): mid = (lo + hi) / 2; lo, hi = (mid, hi) if score(m, mid) < target else (lo, mid)
            m["coverage"], m["source"] = hi, "derived"
        m["error"] = score(m) / target - 1
    return dict(time=r["time"], owner=own, owner_weight=w[own], miners=full, no_parts=miss)


if __name__ == "__main__":
    p = argparse.ArgumentParser(); p.add_argument("logs", nargs="+"); p.add_argument("--out"); a = p.parse_args(); C = [check(r) for r in read(a.logs)]
    for c in C:
        e = sorted(abs(m["error"]) for m in c["miners"].values() if m["source"] != "derived"); d = [u for u, m in c["miners"].items() if m["source"] == "derived"]
        print(f"{c['time']}  {len(e)} miners checked: median error {e[len(e) // 2]:.2e}, 99% {e[int(len(e) * .99)]:.2e}, worst {e[-1]:.2e}; coverage derived for {d}; no parts for {c['no_parts']}")
    if a.out: json.dump(C, open(a.out, "w"))
