"""python3 read.py BLOCK... : what decides each subnet's share of the chain's emission, from mainnet storage at these blocks (read-only, public archive node)."""
import gzip, json, math, os, sys
from incentive_ci import epoch as E

H = os.path.dirname(os.path.abspath(__file__))
PER_SUBNET = ["NetworksAdded", "SubnetMovingPrice", "SubnetTaoInEmission", "SubnetExcessTao", "MinerBurned", "SubnetEmissionEnabled", "FirstEmissionBlockNumber",
              "SubnetAlphaOutEmission"]
GLOBAL = ["EmissionGateExponent", "EmissionGateBar", "EmissionBarRank", "EmissionBarQuantile", "FlowNormExponent", "FlowGateEnabled", "NetTaoFlowEnabled", "BlockEmission"]
fixed = lambda b, i: int.from_bytes(b[i:i + 16], "little") / 2 ** 64          # U64F64


def fresh_money(node, block, ids):
    """Runtime 600 and later: TAO in each pool, and how much of it still counts as fresh (coinbase/credited_flow.rs: unmatured_liquid_at and
    pending_initial_funding_at). Fresh money fades with exp(-(blocks/432,000 + blocks/216,000)). Read one block earlier: emission comes first in a block."""
    at = node.hash(block - 1)
    names = ["FlowPriceMaturityLambda", "PriceGateEnabled", "FlowDecayCheckpoint", "FlowDecayRate", "FlowMaturityCheckpoint", "FlowMaturityRate"]
    q = node.query([E.key(i) for i in names], at)
    g = {i: q[E.key(i)] for i in names}

    def clock(checkpoint, rate, default):
        b = E.raw(g[checkpoint])
        start, elapsed = (int.from_bytes(b[:8], "little"), fixed(b, 8)) if b else (0, 0.0)
        return elapsed + (block - start) / (E.num(g[rate]) or default)
    now = clock("FlowDecayCheckpoint", "FlowDecayRate", 432000), clock("FlowMaturityCheckpoint", "FlowMaturityRate", 216000)
    left = lambda b, i: math.exp(-(max(0.0, now[0] - fixed(b, i)) + max(0.0, now[1] - fixed(b, i + 16))))
    q = node.query([E.key(i, E.u16(n)) for n in ids for i in ("SubnetTAO", "FlowUnmatured", "SubnetInitialFunding")], at)
    out = {}
    for n in ids:
        bought, start = E.raw(q[E.key("FlowUnmatured", E.u16(n))]), E.raw(q[E.key("SubnetInitialFunding", E.u16(n))])
        fresh = (fixed(bought, 32) * left(bought, 0) if bought else 0.0) + (int.from_bytes(start[:8], "little") * left(start, 8) if start else 0.0)
        out[n] = {"pool": E.num(q[E.key("SubnetTAO", E.u16(n))]), "fresh": round(fresh)}
    return fixed(E.raw(g["FlowPriceMaturityLambda"]), 0) if g["FlowPriceMaturityLambda"] else 0.0, out


if __name__ == "__main__":
    for block in map(int, sys.argv[1:]):
        node = E.Node(pause=0.2)
        at = node.hash(block)
        key = lambda item, n: E.key(item, E.u16(n))
        r = node.query([key(i, n) for n in range(1, 200) for i in PER_SUBNET], at)
        q = node.query([E.key(i) for i in GLOBAL], at)
        rows = [dict(n=n, price=E.num(r[key("SubnetMovingPrice", n)]), raw_burn=r[key("MinerBurned", n)], tao=E.num(r[key("SubnetTaoInEmission", n)]),
                     ex=E.num(r[key("SubnetExcessTao", n)]), on=r[key("SubnetEmissionEnabled", n)], first=r[key("FirstEmissionBlockNumber", n)])
                for n in range(1, 200) if r[key("SubnetMovingPrice", n)]]
        d = dict(block=block, runtime=node.rpc("state_getRuntimeVersion", [at])["specVersion"], G={i: q[E.key(i)] for i in GLOBAL}, rows=rows)
        if d["runtime"] >= 600:
            d["maturity"], fresh = fresh_money(node, block, [x["n"] for x in rows])
            for x in rows:
                x.update(fresh[x["n"]])
        with open(os.path.join(H, "data", f"{block}.json.gz"), "wb") as f:
            f.write(gzip.compress(json.dumps(d).encode(), mtime=0))
        print(block, "runtime", d["runtime"], len(rows), "subnets")
