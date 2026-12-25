"""Compare two suite runs of run_real.py (port vs Synth's own code): every share row and every smoothed score.
python compare.py <out dir> [port tag] [real tag]  -> prints a table, writes <out>/compare.md, exit 1 if any share differs."""
import json
import math
import os
import sys

out = sys.argv[1]
pt, rt = (sys.argv[2:4] + ["port", "real"])[:2] if len(sys.argv) > 2 else ("port", "real")
load = lambda kind, tag: json.load(open(os.path.join(out, f"{kind}-{tag}.json")))
rows_p, rows_r = (r["rows"] if isinstance(r, dict) else r for r in (load("rows", pt), load("rows", rt)))
avg_p, avg_r = load("averages", pt), load("averages", rt)
out_p, out_r = load("outcomes", pt)["outcomes"], load("outcomes", rt)["outcomes"]
lines = ["| case | strategy | hotkeys | port | Synth's own code |", "|---|---|---|---|---|"]
diff = 0
key = lambda r: (r["case"], r["strategy"])
rp = {key(r): r for r in (rows_p if isinstance(rows_p, list) else rows_p["rows"])}
rr = {key(r): r for r in (rows_r if isinstance(rows_r, list) else rows_r["rows"])}
for k in rp:
    a, b = rp[k]["share"], rr.get(k, {}).get("share")
    same = b is not None and abs(a - b) <= 1e-12
    diff += not same
    lines.append(f"| {k[0]} | {k[1]} | {rp[k]['hotkeys']} | {a:.5f} | {b:.5f} |" if b is not None else f"| {k[0]} | {k[1]} | - | {a:.5f} | missing |")
worst = 0.0
for ap, ar in zip(avg_p, avg_r):
    for hk, v in ap.items():
        w = ar.get(hk)
        if v is None or w is None:
            diff += (v is None) != (w is None)
            continue
        worst = max(worst, abs(v - w) / max(1e-12, abs(v)) if v else abs(w))
outcomes_same = out_p == out_r
summary = (f"{len(rp)} share rows, {sum(1 for k in rp if k in rr and abs(rp[k]['share'] - rr[k]['share']) <= 1e-12)} identical; "
           f"{sum(len(a) for a in avg_p)} smoothed scores in {len(avg_p)} runs, max relative difference {worst:.2e}; "
           f"test outcomes {'identical' if outcomes_same else 'DIFFERENT'} ({len(out_p)} tests)")
print(summary)
open(os.path.join(out, "compare.md"), "w").write(summary + "\n\n" + "\n".join(lines) + "\n")
sys.exit(1 if diff or not outcomes_same or len(avg_p) != len(avg_r) else 0)
