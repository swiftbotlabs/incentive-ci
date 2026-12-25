"""python3 run_table.py [part/of] : reads and compares every epoch in LIST.json, one line per subnet in results/<netuid>.json. Read-only.
Nothing is dropped: a miss stays a miss and a read that failed is written down as 'not read'. table.py prints the table from the files."""
import gzip, json, os, sys
H = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, os.path.join(H, "..", ".."))
from incentive_ci import epoch as E
L = json.load(open(os.path.join(H, "LIST.json"))); part, of = map(int, (sys.argv[1] if len(sys.argv) > 1 else "0/1").split("/"))
[os.makedirs(os.path.join(H, x), exist_ok=True) for x in ("results", "inputs")]; node = E.Node()
for n in L["netuids"][part::of]:
    f = os.path.join(H, "results", f"{n}.json")
    if os.path.exists(f) and json.load(open(f))["verdict"] != "not read": continue
    try:
        d = E.read(node, n, L["block"]); c = E.compare(d); old = E.compare(d, yuma3_consensus=True); c.pop("shares")
        r = dict(netuid=n, block=d["block"], mechanisms=d["mechanisms"], hidden_weights=d["hidden_weights"], **c, max_diff_old_default=old["max_diff"], max_diff_without_waiting_rule=E.compare({**d, "waiting_since": {}})["max_diff"]); json.dump(d, gzip.open(os.path.join(H, "inputs", f"{n}.json.gz"), "wt"))
    except E.ReadError as x: r = dict(netuid=n, verdict="not read", error=str(x))
    json.dump(r, open(f, "w")); print(n, r["verdict"], r.get("max_diff"), r.get("error", ""), flush=True)
