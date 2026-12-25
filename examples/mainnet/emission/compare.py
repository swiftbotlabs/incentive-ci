"""python3 compare.py : two rules against what the chain did, at every stored block, for every subnet.

price alone:  s = the subnet's part of the sum of all prices; share = s x s^3 / (s^3 + bar^3), brought back to a sum of 1
older rule:   the same, but each price is first multiplied by (1 - part of the miner pay that was withheld)

Both as in pallets/subtensor/src/coinbase/subnet_emissions.rs, runtime 506 and 502 (the function scale_price_shares_by_miner_burn is in 502 and gone in
506). The bar is read from the chain; the exponent 3 is the runtime's default. A subnet whose emission is switched off stays in the sum of the prices and
gets nothing; its part goes to the others. "off by" is the part of the emission that a rule gives to the wrong subnet."""
import glob, gzip, json, os

H = os.path.dirname(os.path.abspath(__file__))
le = lambda h: int.from_bytes(bytes.fromhex(h[2:]), "little") if h else 0


def compare(d):
    bar = le(d["G"]["EmissionGateBar"]) / 2 ** 64
    R = [dict(r, withheld=min(1.0, le(r["raw_burn"]) / 2 ** 32), got=r["tao"] + r["ex"]) for r in d["rows"] if r["first"]]
    total = sum(r["got"] for r in R)

    def off(weight):
        w = [weight(r) for r in R]
        s = [x / sum(w) for x in w]
        e = [x * x ** 3 / (x ** 3 + bar ** 3) if x and r["on"] != "0x00" else 0.0 for x, r in zip(s, R)]
        return sum(abs(r["got"] / total - x / sum(e)) for x, r in zip(e, R)) / 2
    return {"block": d["block"], "runtime": d["runtime"], "older rule": off(lambda r: r["price"] * (1 - r["withheld"])), "price alone": off(lambda r: r["price"]),
            "subnets": sum(r["withheld"] > 0.99 for r in R), "their share": sum(r["got"] for r in R if r["withheld"] > 0.99) / total}


def load():
    return [json.loads(gzip.open(f).read()) for f in sorted(glob.glob(os.path.join(H, "data", "*.json.gz")))]


def row(c):
    return f"| {c['block']} | {c['runtime']} | {c['older rule']:.2%} | {c['price alone']:.2%} | {c['subnets']} | {c['their share']:.2%} |"


if __name__ == "__main__":
    print("| block | runtime | older rule off by | price alone off by | subnets that withhold all miner pay | their share of the emission |\n|---|---|---:|---:|---:|---:|")
    for c in map(compare, load()):
        print(row(c))
