"""python3 check_list.py : applies the rule of LIST.json to the chain again, at the same block, and compares. Read-only, about 10 seconds."""
import json, os, sys
H = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, os.path.join(H, "..", ".."))
from incentive_ci import epoch as E
L = json.load(open(os.path.join(H, "LIST.json"))); n = E.Node(); ns = range(1, 1200)
q = n.query([E.key(i, E.u16(x)) for x in ns for i in ("Incentive", "ValidatorPermit", "SubnetworkN")], n.hash(L["block"])); g = lambda i, x: q[E.key(i, E.u16(x))]
R = [x for x in ns if E.num(g("SubnetworkN", x)) and sum(v > 0 for v in E.vec(g("Incentive", x), 2)) >= 2 and sum(E.vec(g("ValidatorPermit", x), 1)) >= 2]
print(f"block {L['block']}: the rule gives {len(R)} subnets, the list has {len(L['netuids'])}:", "the same" if R == L["netuids"] else f"DIFFERENT, {sorted(set(R) ^ set(L['netuids']))}"); sys.exit(R != L["netuids"])
