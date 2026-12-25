"""python3 compare.py : three rules against what the chain did, at every stored block, for every subnet.

Each rule starts from the subnet's price, times a factor:
  less the withheld pay   1 - (part of the miner pay that was withheld)                    runtime 498 and 502 (scale_price_shares_by_miner_burn)
  price alone             1                                                                runtime 506 to 509
  price x matured money   1 - (part of the TAO in the subnet's pool that is still fresh)   runtime 600 and 602 (FlowPriceMaturityLambda = 1)
Then, in all versions: s = the subnet's part of the sum; share = s x s^3 / (s^3 + bar^3), brought back to a sum of 1. The bar is read from the chain, the
exponent 3 is the runtime's default. A subnet whose emission is switched off stays in the first sum and gets nothing; its part goes to the others.
Source: pallets/subtensor/src/coinbase/subnet_emissions.rs at v502, v506, v600 and v602. "off by" is the part of the emission a rule gives to the wrong subnet."""
import glob, gzip, json, os

H = os.path.dirname(os.path.abspath(__file__))
le = lambda h: int.from_bytes(bytes.fromhex(h[2:]), "little") if h else 0
RULES = {"less the withheld pay": lambda r: r["price"] * (1 - r["withheld"]), "price alone": lambda r: r["price"],
         "price x matured money": lambda r: r["price"] * (1 - (min(r["fresh"], r["pool"]) / r["pool"] if r["pool"] else 1))}
rule_of = lambda runtime: "less the withheld pay" if runtime < 506 else "price alone" if runtime < 600 else "price x matured money"


def compare(d):
    bar = le(d["G"]["EmissionGateBar"]) / 2 ** 64
    R = [dict(r, withheld=min(1.0, le(r["raw_burn"]) / 2 ** 32), got=r["tao"] + r["ex"]) for r in d["rows"] if r["first"]]
    total = sum(r["got"] for r in R)

    def off(weight):
        w = [weight(r) for r in R]
        s = [x / sum(w) for x in w]
        e = [x * x ** 3 / (x ** 3 + bar ** 3) if x and r["on"] != "0x00" else 0.0 for x, r in zip(s, R)]
        return sum(abs(r["got"] / total - x / sum(e)) for x, r in zip(e, R)) / 2
    return {"block": d["block"], "runtime": d["runtime"], "subnets": sum(r["withheld"] > 0.99 for r in R), "their share": sum(r["got"] for r in R if r["withheld"] > 0.99) / total,
            "off": {k: off(f) if k != "price x matured money" or "maturity" in d else None for k, f in RULES.items()}}


def load():
    return [json.loads(gzip.open(f).read()) for f in sorted(glob.glob(os.path.join(H, "data", "*.json.gz")))]


def row(c):
    cells = ["not there yet" if v is None else f"**{v:.2%}**" if k == rule_of(c["runtime"]) else f"{v:.2%}" for k, v in c["off"].items()]
    return f"| {c['block']} | {c['runtime']} | {' | '.join(cells)} | {c['subnets']} | {c['their share']:.2%} |"


if __name__ == "__main__":
    print(f"| block | runtime | {' | '.join(RULES)} | subnets that withhold all miner pay | their share of the emission |\n|---|---|---:|---:|---:|---:|---:|")
    for c in map(compare, load()):
        print(row(c))
