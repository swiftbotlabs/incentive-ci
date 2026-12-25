"""python3 compare.py : two rules against what the chain did, at every stored block.

price alone:  share = price share s, put through the runtime's gate s^3 / (s^3 + bar^3)
older rule:   the same, but the price is first multiplied by (1 - part of the miner pay that was withheld)

"off by" is the part of the emission that the rule gives to the wrong subnet. The bar is read from the chain. The exponent 3 is our fit: the
storage value is empty, so the runtime uses a default that cannot be read there. Subnets younger than 400,000 blocks are left out of the comparison,
because the chain ramps them up."""
import glob, gzip, json, os

H = os.path.dirname(os.path.abspath(__file__))
le = lambda h: int.from_bytes(bytes.fromhex(h[2:]), "little") if h else 0


def compare(d):
    bar = le(d["G"]["EmissionGateBar"]) / 2 ** 64
    R = [dict(r, withheld=min(1.0, le(r["raw_burn"]) / 2 ** 32), got=r["tao"] + r["ex"], age=d["block"] - le(r["first"])) for r in d["rows"] if r["on"] != "0x00" and r["first"]]
    old = [i for i, r in enumerate(R) if r["age"] > 400000]
    total = sum(R[i]["got"] for i in old)

    def off(weight):
        w = [weight(r) for r in R]
        s = [x / sum(w) for x in w]
        e = [x * x ** 3 / (x ** 3 + bar ** 3) if x else 0.0 for x in s]
        k = sum(e[i] for i in old)
        return sum(abs(R[i]["got"] / total - e[i] / k) for i in old) / 2
    everything = sum(r["got"] for r in R)
    return {"block": d["block"], "runtime": d["runtime"], "older rule": off(lambda r: r["price"] * (1 - r["withheld"])), "price alone": off(lambda r: r["price"]),
            "subnets": sum(r["withheld"] > 0.99 for r in R), "their share": sum(r["got"] for r in R if r["withheld"] > 0.99) / everything}


def load():
    return [json.loads(gzip.open(f).read()) for f in sorted(glob.glob(os.path.join(H, "data", "*.json.gz")))]


if __name__ == "__main__":
    print("| block | runtime | older rule off by | price alone off by | subnets that withhold all miner pay | their share of the emission |\n|---|---|---:|---:|---:|---:|")
    for c in map(compare, load()):
        print(f"| {c['block']} | {c['runtime']} | {c['older rule']:.2%} | {c['price alone']:.2%} | {c['subnets']} | {c['their share']:.2%} |")
