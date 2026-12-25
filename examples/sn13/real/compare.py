"""Compare two result files row by row (e.g. the port vs SN13's own code): python compare.py rows-port.json rows-real.json [--md OUT]

Rows are matched by (case, strategy, n-th time that pair appears). Exit 1 if any share differs by more than --tol (default 1e-6), or if
the two files do not hold the same rows; 0 rows compared is a failure too.
"""
from __future__ import annotations

import argparse
import json
import sys


def keyed(rows):
    rows = rows["rows"] if isinstance(rows, dict) else rows          # the recorded files are from before the schema version
    seen, out = {}, {}
    for r in rows:
        k = (r["case"], r["strategy"])
        seen[k] = seen.get(k, 0) + 1
        out[k + (seen[k],)] = r
    return out


def compare_weights(fa: str, fb: str, scale_b: float = 1.0, tol: float = 1e-6) -> int:
    """Raw weight vectors (before consensus), one per run, same order: the largest relative difference per hotkey, both raw and after
    normalising each vector to sum 1 (`scale_b` divides b first, for a run whose units differ by a known factor)."""
    A, B = json.load(open(fa)), json.load(open(fb))
    if len(A) != len(B) or not A:
        print(f"weights: {len(A)} vs {len(B)} runs; failing")
        return 1
    raw = norm = 0.0
    n = 0
    for wa, wb in zip(A, B):
        if set(wa) != set(wb):
            print("weights: hotkeys differ between runs; failing")
            return 1
        ta, tb = sum(wa.values()), sum(wb.values()) / scale_b
        for h in wa:
            a, b = wa[h], wb[h] / scale_b
            n += 1
            if a or b:
                raw = max(raw, abs(a - b) / max(abs(a), abs(b)))
            if ta and tb:
                x, y = a / ta, b / tb
                if x or y:
                    norm = max(norm, abs(x - y) / max(x, y))
    print(f"weights: {len(A)} runs, {n} hotkey weights compared; largest relative difference raw {raw:.2e}, normalised {norm:.2e}")
    return 0 if n and raw <= tol and norm <= tol else 1


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("a"); ap.add_argument("b")
    ap.add_argument("--tol", type=float, default=1e-6)
    ap.add_argument("--md", default=None)
    ap.add_argument("--names", default="port,SN13 code")
    ap.add_argument("--weights", nargs=2, default=None, metavar=("WA", "WB"), help="also compare raw weight files")
    ap.add_argument("--scale-b", type=float, default=1.0)
    x = ap.parse_args(argv)
    if x.weights and compare_weights(*x.weights, scale_b=x.scale_b, tol=x.tol):
        return 1
    A, B = keyed(json.load(open(x.a))), keyed(json.load(open(x.b)))
    na, nb = x.names.split(",", 1)
    lines = [f"| case | strategy | hotkeys | per hotkey ({na}) | per hotkey ({nb}) | difference |", "|---|---|---|---|---|---|"]
    worst, over, n = 0.0, [], 0
    for k in A:
        if k not in B:
            continue
        a, b = A[k]["per_hotkey"], B[k]["per_hotkey"]
        d = max(abs(a - b), abs(A[k]["share"] - B[k]["share"]))
        n += 1
        worst = max(worst, d)
        flag = "" if d <= x.tol else " **differs**"
        if d > x.tol:
            over.append(k)
        lines.append(f"| {k[0]}{' (2nd run)' if k[2] > 1 else ''} | {k[1]} | {A[k]['hotkeys']} | {a:.5f} | {b:.5f} | {d:.1e}{flag} |")
    missing = sorted(set(A) ^ set(B))
    lines += ["", f"{n} rows compared; largest difference {worst:.2e}; {len(over)} over {x.tol:g}; {len(missing)} rows in only one file."]
    text = "\n".join(lines)
    print(text)
    if x.md:
        open(x.md, "w").write(text + "\n")
    return 0 if n and not over and not missing else 1


if __name__ == "__main__":
    sys.exit(main())
