"""Read-only, no SDK, no wallet. Dumps one epoch of a subnet from public chain storage, in the shape compare_chain.py reads.

  python3 -I chain_dump.py <netuid> [out.json]      dump the last epoch of one subnet
  python3 -I chain_dump.py <netuid> out.json --epoch <block>   a chosen epoch, if the node still serves that state
  python3 -I chain_dump.py --scan [first] [last]    list subnets whose last epoch is a real test (2+ validators, 2+ paid miners)

The epoch runs at the start of block E. Its INPUTS (stored weights, stake, permits, last_update) are read at block E-1 and its OUTPUT
(incentive, consensus) at block E. Reading stakes after the epoch would be wrong: the epoch itself pays dividends into them.
Public nodes keep about 256 blocks of state, so dump within ~50 minutes of the epoch.
Stake follows get_stake_weights_for_network: alpha on the subnet + TaoWeight x root stake, after child-key shares are moved from
parent to child (childkeys=true when any hotkey of the subnet has a parent or child). One reader at a time: the node rate-limits."""
import json, os, sys, time, hashlib
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import chain_read as C
if "--url" in sys.argv:
    i = sys.argv.index("--url"); C.RPC = sys.argv[i + 1]; del sys.argv[i:i + 2]
P = "0x" + C.twox128("SubtensorModule")
u16 = lambda n: int(n).to_bytes(2, "little").hex()
b2c = lambda b: hashlib.blake2b(b, digest_size=16).hexdigest() + b.hex()          # Blake2_128Concat
key = lambda item, *parts: P + C.twox128(item) + "".join(parts)
raw = lambda h: bytes.fromhex(h[2:]) if h else b""
num = lambda h, d=0: int.from_bytes(raw(h), "little") if h else d
def rpc(m, p):
    for k in range(4):
        try:
            return C.rpc(m, p)
        except Exception as e:
            if k == 3: raise SystemExit(f"node read failed after 4 tries: {e}")
            time.sleep(8 * (k + 1))          # the public node answers 429 when pushed: one reader at a time, long back-off
def query(keys, at=None):
    out = {}; time.sleep(0.4)
    for i in range(0, len(keys), 900):
        r = rpc("state_queryStorageAt", [keys[i:i + 900]] + ([at] if at else []))
        if r is None: raise SystemExit("node refused the storage query (state pruned? dump sooner after the epoch)")
        out.update({k: v for k, v in r[0]["changes"]})
    return out
def compact(b, i=0):
    m = b[i] & 3
    if m == 0: return b[i] >> 2, i + 1
    if m == 1: return int.from_bytes(b[i:i + 2], "little") >> 2, i + 2
    if m == 2: return int.from_bytes(b[i:i + 4], "little") >> 2, i + 4
    raise ValueError("compact")
def vec(h, size):
    b = raw(h)
    if not b: return []
    n, i = compact(b); assert len(b) == i + n * size, "vector length"
    return [int.from_bytes(b[i + k * size:i + (k + 1) * size], "little") for k in range(n)]
def pairs(h):
    b = raw(h)
    if not b: return []
    n, i = compact(b); assert len(b) == i + 4 * n, "weights length"
    return [[int.from_bytes(b[i + 4 * k:i + 4 * k + 2], "little"), int.from_bytes(b[i + 4 * k + 2:i + 4 * k + 4], "little")] for k in range(n)]
def relatives(h):                              # Vec<(u64 proportion, AccountId32)>
    b = raw(h)
    if not b: return []
    n, i = compact(b); assert len(b) == i + 40 * n, "childkey vector length"
    return [(int.from_bytes(b[i + 40 * k:i + 40 * k + 8], "little"), b[i + 40 * k + 8:i + 40 * k + 40]) for k in range(n)]
head = lambda: int(rpc("chain_getHeader", [])["number"], 16)
bhash = lambda n: rpc("chain_getBlockHash", [n])

def scan(a, b):
    h = head(); hh = bhash(h); ns = range(a, b + 1)
    q = query([key(i, u16(n)) for n in ns for i in ("Incentive", "ValidatorPermit", "BlocksSinceLastStep")], hh)
    for n in ns:
        inc = vec(q.get(key("Incentive", u16(n))), 2); per = vec(q.get(key("ValidatorPermit", u16(n))), 1)
        paid = len([x for x in inc if x]); vals = sum(per); ago = num(q.get(key("BlocksSinceLastStep", u16(n))))
        if paid >= 2 and vals >= 2:
            print(f"netuid {n}: {len(inc)} uids, {vals} permits, {paid} paid miners, epoch {ago} blocks ago", flush=True)

def dump(n, E=None):
    h = head(); hh = bhash(h) if E is None else bhash(E)
    ago = num(query([key("BlocksSinceLastStep", u16(n))], hh).get(key("BlocksSinceLastStep", u16(n))))
    if E is None: E = h - ago
    elif ago != 0: raise SystemExit(f"block {E} is not an epoch of netuid {n} (last one was {ago} blocks earlier)")
    hin, hout = bhash(E - 1), bhash(E)
    names = ("SubnetworkN", "ValidatorPermit", "LastUpdate", "Tempo", "ActivityCutoff", "Kappa", "CommitRevealWeightsEnabled", "SubnetOwnerHotkey", "NetworkRegisteredAt")
    q = query([key(i, u16(n)) for i in names] + [key("TaoWeight"), key("StakeThreshold")], hin); g = lambda i: q.get(key(i, u16(n)))
    N = num(g("SubnetworkN")); uids = list(range(N))
    q2 = query([key("Keys", u16(n), u16(u)) for u in uids] + [key("Weights", u16(n), u16(u)) for u in uids]
               + [key("BlockAtRegistration", u16(n), u16(u)) for u in uids], hin)
    hk = [raw(q2[key("Keys", u16(n), u16(u))]) for u in uids]
    q3 = query([key("TotalHotkeyAlpha", b2c(k), u16(s)) for k in hk for s in (n, 0)]
               + [key(i, b2c(k), u16(n)) for k in hk for i in ("ParentKeys", "ChildKeys")], hin)
    tw = num(q.get(key("TaoWeight")), int(0.18 * 2 ** 64)) / 2 ** 64
    alpha = [num(q3.get(key("TotalHotkeyAlpha", b2c(k), u16(n)))) / 1e9 for k in hk]
    root = [num(q3.get(key("TotalHotkeyAlpha", b2c(k), u16(0)))) / 1e9 for k in hk]
    fam = lambda item, k: relatives(q3.get(key(item, b2c(k), u16(n))))
    kids = any(fam(i, k) for k in hk for i in ("ParentKeys", "ChildKeys"))
    if kids:                                   # own - share given to children + share received from parents (proportion / 2^64)
        par = sorted({p for k in hk for _, p in fam("ParentKeys", k)} - set(hk))
        q4 = query([key("TotalHotkeyAlpha", b2c(k), u16(s)) for k in par for s in (n, 0)], hin) if par else {}
        bal = lambda k, s: num((q3 if k in hk else q4).get(key("TotalHotkeyAlpha", b2c(k), u16(s)))) / 1e9
        eff = lambda k, s: max(0.0, bal(k, s) * (1 - sum(x for x, _ in fam("ChildKeys", k)) / 2 ** 64)) \
            + sum(bal(p, s) * x / 2 ** 64 for x, p in fam("ParentKeys", k))
        alpha, root = [eff(k, n) for k in hk], [eff(k, 0) for k in hk]
    qo = query([key(i, u16(n)) for i in ("Incentive", "Consensus", "Dividends", "LastMechansimStepBlock")], hout)
    owner = raw(g("SubnetOwnerHotkey"))
    lu = vec(g("LastUpdate"), 8); reg = [num(q2.get(key("BlockAtRegistration", u16(n), u16(u)))) for u in uids]
    cutoff = num(g("ActivityCutoff"), 5000)
    return {"network": C.RPC, "netuid": n, "block": E, "input_block": E - 1, "uids": uids, "hotkeys": [k.hex() for k in hk],
            "S": [a + tw * r for a, r in zip(alpha, root)], "alpha_stake": alpha, "tao_stake": root, "tao_weight": tw,
            "stake_threshold": num(q.get(key("StakeThreshold"))), "validator_permit": [bool(x) for x in vec(g("ValidatorPermit"), 1)],
            "active": [x + cutoff >= E for x in lu], "last_update": lu, "registered_at": reg,
            "owner_uid": hk.index(owner) if owner in hk else None, "tempo": num(g("Tempo"), 360), "kappa": num(g("Kappa"), 32767),
            "commit_reveal": g("CommitRevealWeightsEnabled"), "childkeys": kids, "last_step": num(qo.get(key("LastMechansimStepBlock", u16(n)))),
            "weights": [[u, pairs(q2.get(key("Weights", u16(n), u16(u))))] for u in uids],
            "incentive_u16": vec(qo.get(key("Incentive", u16(n))), 2), "consensus_u16": vec(qo.get(key("Consensus", u16(n))), 2),
            "dividends_u16": vec(qo.get(key("Dividends", u16(n))), 2)}

if __name__ == "__main__":
    if sys.argv[1] == "--scan":
        scan(int(sys.argv[2]) if len(sys.argv) > 2 else 1, int(sys.argv[3]) if len(sys.argv) > 3 else 800); sys.exit()
    E = None
    if "--epoch" in sys.argv:
        i = sys.argv.index("--epoch"); E = int(sys.argv[i + 1]); del sys.argv[i:i + 2]
    n = int(sys.argv[1]); d = dump(n, E)
    nf = f"names-{n}.json"
    d["names"] = json.load(open(nf)) if os.path.exists(nf) else {}
    out = sys.argv[2] if len(sys.argv) > 2 else f"dump-{n}.json"
    json.dump(d, open(out, "w"), indent=1)
    print(f"netuid {n}: epoch block {d['block']}, {len(d['uids'])} uids, {sum(1 for _, r in d['weights'] if r)} weight rows, "
          f"incentive sum {sum(d['incentive_u16'])}, childkeys={d['childkeys']}, last_step={d['last_step']} -> {out}")
