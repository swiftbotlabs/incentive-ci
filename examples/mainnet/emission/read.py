"""python3 read.py BLOCK... : what decides each subnet's share of the chain's emission, from mainnet storage at these blocks (read-only, public archive node)."""
import gzip, json, os, sys
from incentive_ci import epoch as E

H = os.path.dirname(os.path.abspath(__file__))
PER_SUBNET = ["NetworksAdded", "SubnetMovingPrice", "SubnetTaoInEmission", "SubnetExcessTao", "MinerBurned", "SubnetEmissionEnabled", "FirstEmissionBlockNumber",
              "SubnetAlphaOutEmission"]
GLOBAL = ["EmissionGateExponent", "EmissionGateBar", "EmissionBarRank", "EmissionBarQuantile", "FlowNormExponent", "FlowGateEnabled", "NetTaoFlowEnabled", "BlockEmission"]

for block in map(int, sys.argv[1:]):
    node = E.Node(pause=0.2)
    at = node.hash(block)
    key = lambda item, n: E.key(item, E.u16(n))
    r = node.query([key(i, n) for n in range(1, 200) for i in PER_SUBNET], at)
    G = {i: node.query([E.key(i)], at)[E.key(i)] for i in GLOBAL}
    rows = [dict(n=n, price=E.num(r[key("SubnetMovingPrice", n)]), raw_burn=r[key("MinerBurned", n)], tao=E.num(r[key("SubnetTaoInEmission", n)]),
                 ex=E.num(r[key("SubnetExcessTao", n)]), on=r[key("SubnetEmissionEnabled", n)], first=r[key("FirstEmissionBlockNumber", n)])
            for n in range(1, 200) if r[key("SubnetMovingPrice", n)]]
    d = dict(block=block, runtime=node.rpc("state_getRuntimeVersion", [at])["specVersion"], G=G, rows=rows)
    with open(os.path.join(H, "data", f"{block}.json.gz"), "wb") as f:
        f.write(gzip.compress(json.dumps(d).encode(), mtime=0))
    print(block, "runtime", d["runtime"], len(rows), "subnets")
