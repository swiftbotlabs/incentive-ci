"""python3 over_time.py <netuid> <first block> <last block> <step> [part/of] : the newest epoch before every `step`-th block. One line per epoch, nothing
dropped. Read-only. Results in over_time/<netuid>-<block>.json."""
import json, os, sys
H = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, os.path.join(H, "..", ".."))
from incentive_ci import epoch as E
net, a, b, s = map(int, sys.argv[1:5]); part, of = map(int, (sys.argv[5] if len(sys.argv) > 5 else "0/1").split("/")); os.makedirs(os.path.join(H, "over_time"), exist_ok=True); n = E.Node()
for k, at in enumerate(range(a, b + 1, s)):
    if k % of != part: continue
    try: d = E.read(n, net, at); c = E.compare(d); c.pop("shares"); o = E.compare({**d, "waiting_since": {}}); r = dict(without_waiting_rule=o["max_diff"], netuid=net, asked=at, block=d["block"], runtime=n.rpc("state_getRuntimeVersion", [n.hash(d["block"])])["specVersion"], **c)
    except E.ReadError as x: r = dict(netuid=net, asked=at, verdict="not read", error=str(x))
    json.dump(r, open(os.path.join(H, "over_time", f"{net}-{at}.json"), "w")); print(at, r["verdict"], r.get("runtime"), r.get("max_diff"), r.get("without_waiting_rule"), flush=True)
