"""incentive-ci impact: which real miners gain and lose if the scoring code changes, through one real mainnet epoch.

  incentive-ci impact --base-code DIR --head-code DIR --state state.json --epoch epoch.json --validator 227 [--md FILE]      (runs both checkouts)
  incentive-ci impact --base base.json --head head.json --epoch epoch.json --validator 227      (scores already made)

state.json: real miners' numbers, from a validator's log (examples/sn13/live/read_log.py). epoch.json: `incentive-ci epoch --json`.
The checkouts are executed: run it in the subnet's own CI, or in a sandbox. SN13 is the subnet it can do today (adapters/sn13_scores.py).

Two answers, never mixed:
1. "this validator only": its row is replaced, all others keep what they had stored. What would have happened if one validator had updated.
2. "ASSUMPTION: every validator": each other row is scaled by the same per-miner change (head / base) and keeps its owner part. An estimate:
   we can read only one validator's inputs, the others may score the same miners differently.
Without --epoch: that validator's weights only (its row, not pay), for a moment whose epoch we cannot reproduce. Miners then get no uid, only a rank.
With it, base must first reproduce the chain: with the base row in place, the epoch has to match what was paid, or no table is written.
One epoch, incentive share only, not a forecast: miners react to a change."""
import json, os, subprocess, sys, tempfile
from . import epoch as E
BURN = 0.7          # SN13 gives 70% of the weight to the subnet owner (common/constants.py EMISSION_CONTROL_PERCENTAGE)


def row(scores, owner, live):
    """scores -> a stored weight row, as the validator does it: sum to one, 70% to the owner, largest = 65535; replaced hotkeys get none"""
    t = sum(scores.values()); w = {int(u): v / t * (1 - BURN) for u, v in scores.items() if int(u) != owner and v > 0}; w[owner] = BURN; m = max(w.values())
    return [[u, round(v / m * 65535)] for u, v in sorted(w.items()) if u in live and round(v / m * 65535)]


def shares(d, weights): return E.compare({**d, "weights": weights})["shares"]


def run(d, v, base, head):
    own, st = d["owner_uid"], dict(d["weights"]); live = {u for u, _ in st[str(v)]}; b = row(base, own, live | {own}); h = row(head, own, live | {own})
    off = max(abs(dict(b).get(u, 0) - dict(map(tuple, st[str(v)])).get(u, 0)) for u in live | {u for u, _ in b}); c = E.compare({**d, "weights": {**st, str(v): b}})
    if c["verdict"] != "match" or off > 2: raise NoTable(f"the base does not reproduce the chain (row off by {off} steps, epoch {c['verdict']} {c['max_diff']:.1e}): no table")
    ratio = {int(u): head[u] / base[u] for u in base if base[u] > 0}; every = {}
    for i, r in st.items():
        w = {u: x * (ratio.get(u, 1.0) if u != own else 1.0) for u, x in r}; o0 = sum(x for u, x in r if u != own); o1 = sum(x for u, x in w.items() if u != own)
        every[i] = [[u, x if u == own or not o1 else x * o0 / o1] for u, x in w.items()]              # the owner part of the row stays what it was
    every[str(v)] = h; return dict(off=off, check=c["max_diff"], base=c["shares"], one=shares(d, {**st, str(v): h}), every=shares(d, every))


def table(d, v, R, title):
    own = d["owner_uid"]; us = [u for u in R["base"] if u != own and max(R["base"][u], R["every"].get(u, 0), R["one"].get(u, 0)) > 0]; T = sum(R["base"][u] for u in us)
    out = [f"### {title}", "", f"Subnet {d['netuid']}, epoch at block {d['block']}, {len(us)} paid miners. With today's code the epoch comes out as the chain paid it (largest difference {R['check']:.1e})."
           " Miners are shown by uid; shares are of what all miners get, without the owner's part.", ""]
    for name, k in ((f"If only validator {v} ran this change", "one"), ("ASSUMPTION: if every validator ran it", "every")):
        N = sum(R[k].get(u, 0) for u in us) or 1; ch = {u: (R[k].get(u, 0) / N) / (R["base"][u] / T) - 1 if R["base"][u] else float("inf") for u in us}; g = [u for u in us if ch[u] > .01]; l = [u for u in us if ch[u] < -.01]
        moved = sum(abs(R[k].get(u, 0) / N - R["base"][u] / T) for u in us) / 2
        out += [f"**{name}:** {len(g)} miners gain over 1%, {len(l)} lose over 1%, {moved * 100:.2f}% of miner pay moves."]
        if g or l:
            o = sorted(us, key=lambda u: ch[u]); s = [u for u in o[:5] if ch[u] < -.01] + [u for u in o[-5:] if ch[u] > .01]
            out += ["", "| uid | share now | share after | change |", "|---|---|---|---|"] + [f"| {u} | {R['base'][u] / T * 100:.3f}% | {R[k].get(u, 0) / N * 100:.3f}% | {ch[u] * 100:+.1f}% |" for u in dict.fromkeys(s)]
        out.append("")
    return "\n".join(out + ["One past epoch, not a forecast. Weights and incentive only; dividends are not modelled."])


def weights_table(s, base, head, title):
    """one validator's weights before and after, without the owner's part; miners by rank of their weight before, because no payout is claimed"""
    B, H = sum(base.values()), sum(head.values()); b, h = {u: v / B for u, v in base.items()}, {u: v / H for u, v in head.items()}; moved = sum(abs(h[u] - b[u]) for u in b) / 2
    ch = {u: h[u] / b[u] - 1 for u in b if b[u]}; g, l = sum(v > .01 for v in ch.values()), sum(v < -.01 for v in ch.values()); top = max(h, key=h.get); rank = {u: i + 1 for i, u in enumerate(sorted(b, key=b.get, reverse=True))}
    out = [f"### {title}", "", f"The weights of one SN13 validator at {s['time'][:16]} UTC, {len(b)} miners, without the owner's part. These are weights, not pay: the epoch of that time is not reproduced here.", "",
           f"**{moved * 100:.2f}% of this validator's miner weight moves.** {g} miners gain over 1%, {l} lose over 1%. The largest share afterwards is {h[top] * 100:.2f}%, of a miner that had {b.get(top, 0) * 100:.2f}% before; the largest before was {max(b.values()) * 100:.2f}%."]
    if g or l:
        o = sorted(ch, key=ch.get); q = [u for u in o[:3] if ch[u] < -.01] + [u for u in o[-3:] if ch[u] > .01]
        out += ["", "| miner (rank before) | share before | share after | change |", "|---|---|---|---|"] + [f"| {rank[u]} | {b[u] * 100:.3f}% | {h[u] * 100:.3f}% | {ch[u] * 100:+.0f}% |" for u in dict.fromkeys(q)]
    return "\n".join(out + [""])


class NoTable(RuntimeError): pass


def scores_from(code, state, when):
    """the checkout's own scorer in its own process, so that two versions of the same modules never meet"""
    here = os.path.dirname(os.path.abspath(__file__))
    with tempfile.TemporaryDirectory() as d:
        o = os.path.join(d, "s.json"); cmd = [sys.executable, "-B", os.path.join(here, "adapters", "sn13_scores.py"), "--ic", os.path.dirname(here), "--du", code, "--state", state, "--out", o] + (["--time", when] if when else [])
        r = subprocess.run(cmd, capture_output=True, text=True)
        if r.returncode: raise NoTable(f"the scorer in {code} did not run:\n{r.stderr[-1500:]}")
        return json.load(open(o))["scores"]


def main(a):
    if bool(a.base_code) != bool(a.head_code) or bool(a.base) != bool(a.head) or bool(a.base) == bool(a.base_code) or (a.base_code and not a.state):
        print("incentive-ci impact: give --base-code, --head-code and --state, or --base and --head", file=sys.stderr); return 2
    try:
        base, head = ([scores_from(c, a.state, a.time) for c in (a.base_code, a.head_code)] if a.base_code else [json.load(open(f))["scores"] for f in (a.base, a.head)])
        if a.epoch: d = json.load(open(a.epoch)); t = table(d, a.validator, run(d, a.validator, base, head), a.title)
        else: s = json.load(open(a.state)) if a.state else {"time": "an unnamed time "}; s = s if isinstance(s, dict) else next(x for x in s if x["time"].startswith(a.time or "")); t = weights_table(s, base, head, a.title)
    except NoTable as e: print(f"incentive-ci impact: {e}", file=sys.stderr); return 2
    print(t)
    if a.md:
        with open(a.md, "a", encoding="utf-8") as f: f.write(t + "\n")
    return 0
