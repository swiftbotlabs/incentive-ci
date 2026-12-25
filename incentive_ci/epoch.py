"""incentive-ci epoch --netuid N [--network test] [--block B] [-v]: one real epoch of a subnet, read-only, against our consensus step.

Reads what the validators had stored (weights, stake, permits) and what the chain paid, from a public node: no key, no SDK,
nothing is sent. Then runs incentive_ci.consensus on the same inputs and compares every miner's share.

What is read where (epoch block E):
- stake, permits, keys and settings at E-1: the epoch itself pays into the stakes, so E would be too late.
- weights and last updates at E when the subnet hides its weights (commit-reveal, on by default): the chain opens due weights at the start of
  a block, before the epoch in it, and such a subnet takes no plain weights. At E-1 when it does not: a plain update in E comes after the epoch.
- incentive at E.
- hidden votes still waiting to be opened, at E: a vote does not count for a miner who registered at or after that validator's oldest waiting one.
Stake is alpha on the subnet + TaoWeight x root stake, after child-key shares moved; a hotkey under StakeThreshold counts as zero.
Subnets with more than one mechanism: the first one is compared. Incentive only: bonds and dividends are not modelled."""
import hashlib, http.client, json, struct, sys, time, urllib.parse, urllib.request
from .consensus import yuma_lite

ARCHIVE = "https://archive.chain.opentensor.ai"
NODES = {"finney": ARCHIVE, "test": "https://test.finney.opentensor.ai"}      # the testnet node keeps only recent state: no old blocks there
STEP = 1 / 65535         # the chain stores each miner's share in steps of 1/65535
TOL = 3 * STEP           # our choice: room for the rounding of weights, stakes and shares on the way

M = (1 << 64) - 1
P1, P2, P3, P4, P5 = 11400714785074694791, 14029467366897019727, 1609587929392839161, 9650029242287828579, 2870177450012600261
rotl = lambda x, r: ((x << r) | (x >> (64 - r))) & M
def _round(a, v): a = (a + v * P2) & M; return (rotl(a, 31) * P1) & M
def _merge(a, v): a ^= _round(0, v); return (a * P1 + P4) & M
def xxh64(b, seed=0):
    n, i = len(b), 0
    if n >= 32:
        v = [(seed + P1 + P2) & M, (seed + P2) & M, seed & M, (seed - P1) & M]
        while i + 32 <= n:
            for k in range(4): v[k] = _round(v[k], struct.unpack_from("<Q", b, i + 8 * k)[0])
            i += 32
        h = (rotl(v[0], 1) + rotl(v[1], 7) + rotl(v[2], 12) + rotl(v[3], 18)) & M
        for k in range(4): h = _merge(h, v[k])
    else:
        h = (seed + P5) & M
    h = (h + n) & M
    while i + 8 <= n:
        h ^= _round(0, struct.unpack_from("<Q", b, i)[0]); h = (rotl(h, 27) * P1 + P4) & M; i += 8
    if i + 4 <= n:
        h ^= (struct.unpack_from("<I", b, i)[0] * P1) & M; h = (rotl(h, 23) * P2 + P3) & M; i += 4
    while i < n:
        h ^= (b[i] * P5) & M; h = (rotl(h, 11) * P1) & M; i += 1
    h ^= h >> 33; h = (h * P2) & M; h ^= h >> 29; h = (h * P3) & M; h ^= h >> 32
    return h
def twox128(s): b = s.encode(); return struct.pack("<QQ", xxh64(b, 0), xxh64(b, 1)).hex()
assert twox128("System") == "26aa394eea5630e07c48ae0c9558cef7"
P = "0x" + twox128("SubtensorModule")
u16 = lambda n: int(n).to_bytes(2, "little").hex()
b2c = lambda b: hashlib.blake2b(b, digest_size=16).hexdigest() + b.hex()          # Blake2_128Concat
t64c = lambda b: struct.pack("<Q", xxh64(b)).hex() + b.hex()                       # Twox64Concat
key = lambda item, *parts: P + twox128(item) + "".join(parts)
raw = lambda h: bytes.fromhex(h[2:]) if h else b""
num = lambda h, d=0: int.from_bytes(raw(h), "little") if h else d


class ReadError(RuntimeError): pass


class Node:
    def __init__(self, url=ARCHIVE, pause=0.4, say=lambda text: None): self.url, self.pause, self.say, self.con, self.calls, self.told = url, pause, say, None, 0, time.time()
    def post(self, body):
        """one connection for all requests: on a slow network a new TLS handshake for each of the 14 requests takes most of the time"""
        u, head = urllib.parse.urlsplit(self.url), {"Content-Type": "application/json"}
        if u.scheme != "https" or (u.scheme in urllib.request.getproxies() and not urllib.request.proxy_bypass(u.hostname)):      # behind a proxy: let urllib handle it
            return urllib.request.urlopen(urllib.request.Request(self.url, body, head), timeout=30).read()
        reused = self.con is not None
        try:
            if not self.con: self.con = http.client.HTTPSConnection(u.hostname, u.port, timeout=30)
            self.con.request("POST", (u.path or "/") + (f"?{u.query}" if u.query else ""), body, head); r = self.con.getresponse(); out = r.read()
            if r.status != 200: raise ReadError(f"HTTP {r.status} {r.reason}")
            return out
        except Exception as e:
            if self.con: self.con.close()
            self.con = None
            if reused and isinstance(e, ConnectionError): return self.post(body)      # the node had closed the idle connection: open a new one at once
            raise ReadError(f"connection: {e or type(e).__name__}") if isinstance(e, http.client.HTTPException) else e
    def rpc(self, method, params):
        body = json.dumps({"id": 1, "jsonrpc": "2.0", "method": method, "params": params}).encode()
        for k in range(4):
            time.sleep(self.pause)
            try:
                r = json.loads(self.post(body)); self.calls += 1
                if self.calls > 5 and time.time() - self.told > 5: self.told = time.time(); self.say(f"{self.calls} of about 14 requests answered")
                if "error" in r: raise ReadError(f"{method}: {str(r['error'])[:160]}")
                return r["result"]
            except (OSError, ValueError, ReadError) as e:
                if k == 3: raise ReadError(f"node read failed after 4 tries: {e}")
                self.say(f"no usable answer ({str(e)[:80]}), trying again in {6 * (k + 1)} s"); time.sleep(6 * (k + 1))      # public nodes answer 429 when pushed
    def head(self): return int(self.rpc("chain_getHeader", [])["number"], 16)
    def hash(self, n):
        h = self.rpc("chain_getBlockHash", [n])
        if not h: raise ReadError(f"no block {n}")
        return h
    def query(self, keys, at):
        out = {}
        for i in range(0, len(keys), 900):
            r = self.rpc("state_queryStorageAt", [keys[i:i + 900], at])
            if not r: raise ReadError("the node returned no state (not an archive node?)")
            got = {k: v for k, v in r[0]["changes"]}
            if len(got) != len(set(keys[i:i + 900])): raise ReadError("the node left out some keys")
            out.update(got)
        return out


def compact(b, i=0):
    m = b[i] & 3
    if m == 0: return b[i] >> 2, i + 1
    if m == 1: return int.from_bytes(b[i:i + 2], "little") >> 2, i + 2
    if m == 2: return int.from_bytes(b[i:i + 4], "little") >> 2, i + 4
    raise ReadError("unexpected length prefix")
def _items(h, size):
    b = raw(h)
    if not b: return []
    n, i = compact(b)
    if len(b) != i + n * size: raise ReadError("stored list has an unexpected length")
    return [b[i + k * size:i + (k + 1) * size] for k in range(n)]
vec = lambda h, size: [int.from_bytes(x, "little") for x in _items(h, size)]
pairs = lambda h: [[int.from_bytes(x[:2], "little"), int.from_bytes(x[2:], "little")] for x in _items(h, 4)]
relatives = lambda h: [(int.from_bytes(x[:8], "little"), x[8:]) for x in _items(h, 40)]       # (share / 2^64, hotkey)


def last_epoch(node, netuid, block=None):
    """the newest epoch block of this subnet at or before `block`"""
    b = node.head() if block is None else block
    k = key("BlocksSinceLastStep", u16(netuid)); return b - num(node.query([k], node.hash(b))[k])


def waiting_commits(node, netuid, at):
    """hotkey -> block of its oldest hidden vote that is not opened yet (TimelockedWeightCommits: epoch -> list of hotkey, block, data, round)"""
    pre = key("TimelockedWeightCommits", t64c(struct.pack("<H", netuid))); ks, out = node.rpc("state_getKeysPaged", [pre, 500, pre, at]) or [], {}
    for v in (node.query(ks, at) if ks else {}).values():
        b = raw(v); m, i = compact(b) if b else (0, 0)
        for _ in range(m):
            who, blk = b[i:i + 32].hex(), int.from_bytes(b[i + 32:i + 40], "little"); size, j = compact(b, i + 40); i = j + size + 8; out[who] = min(blk, out.get(who, blk))
        if i != len(b): raise ReadError("the waiting votes have an unexpected layout")
    return out


def read(node, n, block=None):
    node.say(f"asking {node.url} for the newest epoch of subnet {n}" + (f" at or before block {block}" if block is not None else ""))
    E = last_epoch(node, n, block); hin, hout = node.hash(E - 1), node.hash(E)
    names = ("SubnetworkN", "ValidatorPermit", "Tempo", "ActivityCutoffFactorMilli", "Kappa", "CommitRevealWeightsEnabled", "SubnetOwnerHotkey")
    mk = key("MechanismCountCurrent", t64c(struct.pack("<H", n)))
    q = node.query([key(i, u16(n)) for i in names] + [key("TaoWeight"), key("StakeThreshold"), mk], hin); g = lambda i: q.get(key(i, u16(n)))
    N = num(g("SubnetworkN")); uids = list(range(N)); hidden = num(g("CommitRevealWeightsEnabled"), 1) == 1
    if not N: raise ReadError(f"no subnet {n} at block {E}")
    node.say(f"block {E}: reading the weights, stakes and pay of {N} hotkeys"); node.told = time.time()
    q2 = node.query([key(i, u16(n), u16(u)) for u in uids for i in ("Keys", "BlockAtRegistration")], hin)
    hk = [raw(q2[key("Keys", u16(n), u16(u))]) for u in uids]
    qw = node.query([key("Weights", u16(n), u16(u)) for u in uids] + [key("LastUpdate", u16(n))], hout if hidden else hin)
    q3 = node.query([key("TotalHotkeyAlpha", b2c(k), u16(s)) for k in hk for s in (n, 0)] + [key(i, b2c(k), u16(n)) for k in hk for i in ("ParentKeys", "ChildKeys")], hin)
    fam = lambda item, k: relatives(q3.get(key(item, b2c(k), u16(n))))
    par = sorted({p for k in hk for _, p in fam("ParentKeys", k)} - set(hk))
    q4 = node.query([key("TotalHotkeyAlpha", b2c(k), u16(s)) for k in par for s in (n, 0)], hin) if par else {}
    own = set(hk); bal = lambda k, s: num((q3 if k in own else q4).get(key("TotalHotkeyAlpha", b2c(k), u16(s)))) / 1e9
    eff = lambda k, s: max(0.0, bal(k, s) * (1 - sum(x for x, _ in fam("ChildKeys", k)) / 2 ** 64)) + sum(bal(p, s) * x / 2 ** 64 for x, p in fam("ParentKeys", k))
    tw = num(q.get(key("TaoWeight")), int(0.18 * 2 ** 64)) / 2 ** 64
    qo = node.query([key("Incentive", u16(n)), key("BlocksSinceLastStep", u16(n))], hout)
    if num(qo[key("BlocksSinceLastStep", u16(n))]): raise ReadError(f"block {E} is not an epoch of subnet {n}")
    first = waiting_commits(node, n, hout) if hidden else {}
    tempo = num(g("Tempo"), 360); owner = raw(g("SubnetOwnerHotkey"))
    return {"network": "mainnet" if "test" not in node.url else "testnet", "netuid": n, "block": E, "hotkeys": [k.hex() for k in hk], "stake": [eff(k, n) + tw * eff(k, 0) for k in hk],
            "stake_threshold": num(q.get(key("StakeThreshold"))) / 1e9, "validator_permit": [bool(x) for x in vec(g("ValidatorPermit"), 1)],
            "last_update": vec(qw[key("LastUpdate", u16(n))], 8), "registered_at": [num(q2[key("BlockAtRegistration", u16(n), u16(u))]) for u in uids],
            "owner_uid": hk.index(owner) if owner in hk else None, "tempo": tempo, "activity_cutoff": num(g("ActivityCutoffFactorMilli"), 13889) * tempo // 1000,
            "kappa": num(g("Kappa"), 32767), "hidden_weights": hidden, "waiting_since": {str(u): first[k.hex()] for u, k in enumerate(hk) if k.hex() in first}, "mechanisms": num(q.get(mk), 1),
            "weights": {str(u): w for u in uids for w in [pairs(qw.get(key("Weights", u16(n), u16(u))))] if w}, "incentive_u16": vec(qo[key("Incentive", u16(n))], 2)}


def rows_and_stakes(d):
    """the masks subtensor applies before consensus: idle, unpermitted or under-threshold validators carry no stake, the owner always has a
    permit, self-weights drop (except the owner's), weights older than the target's registration drop, and with hidden weights also those for a
    miner who registered at or after the validator's oldest vote still waiting to be opened"""
    own = d["owner_uid"]; wait = d.get("waiting_since", {}); rows, st = [], []
    for i in range(len(d["hotkeys"])):
        if not ((d["validator_permit"][i] or i == own) and d["last_update"][i] + d["activity_cutoff"] >= d["block"] and d["stake"][i] > 0 and d["stake"][i] >= d["stake_threshold"]): continue
        r = {j: w for j, w in d["weights"].get(str(i), []) if w and j < len(d["hotkeys"]) and (j != i or i == own) and d["last_update"][i] > d["registered_at"][j]
             and d["registered_at"][j] < wait.get(str(i), float("inf"))}
        t = sum(r.values()); rows.append({j: w / t for j, w in r.items()} if t else {}); st.append(d["stake"][i])
    return rows, st


def compare(d, **kw):
    """-> dict: verdict 'match' | 'miss' | 'both pay nobody' | 'nothing to compare', the largest difference and whose it is"""
    rows, st = rows_and_stakes(d); inc = [x / 65535 for x in d["incentive_u16"]]; distinct = len({json.dumps(sorted(r.items())) for r in rows if r})
    p = yuma_lite(rows, st, kappa=d["kappa"] / 65535, **kw) if any(rows) else {}
    diff = [p.get(j, 0.0) - inc[j] for j in range(len(inc))]; w = max(range(len(diff)), key=lambda j: abs(diff[j]), default=None)
    paid = sum(1 for x in inc if x); ours = sum(1 for v in p.values() if v)
    v = "nothing to compare" if not any(rows) and not paid else "both pay nobody" if not paid and not ours else "match" if abs(diff[w]) <= TOL else "miss"
    return {"verdict": v, "max_diff": abs(diff[w]) if diff else 0.0, "uid": w, "paid": paid, "validators": sum(1 for r in rows if r), "distinct_rows": distinct, "shares": p}


def differences(d, c, top=5):
    """the miners where we are furthest from the chain: uid, share the chain paid, share we calculate, difference in steps of 1/65535"""
    rows = [(j, x * STEP, c["shares"].get(j, 0.0)) for j, x in enumerate(d["incentive_u16"])]
    return [(j, paid, ours, (ours - paid) / STEP) for j, paid, ours in sorted(rows, key=lambda r: -abs(r[2] - r[1]))[:top]]


def main(netuid, block=None, url=ARCHIVE, out=None, verbose=False):
    say = lambda text: print(f"incentive-ci epoch: {text}", file=sys.stderr, flush=True)      # not on stdout: the result stays easy to parse
    try: d = read(Node(url, pause=0.15, say=say), netuid, block)
    except ReadError as e: say(e); return 2
    c = compare(d)
    if out:          # the result first, then everything it was calculated from
        with open(out, "w") as f: json.dump({"verdict": c["verdict"], "max_diff": c["max_diff"], "max_diff_uid": c["uid"], "limit": TOL, "node": url, **d}, f)
    print(f"subnet {netuid}, epoch at block {d['block']}: {c['validators']} validators with {c['distinct_rows']} different weight lists, {c['paid']} paid miners"
          + (f", first of {d['mechanisms']} mechanisms" if d["mechanisms"] > 1 else ""))
    if c["verdict"] in ("match", "miss"):
        print(f"{c['verdict']}: largest difference {c['max_diff']:.2e} of the total, uid {c['uid']} (limit {TOL:.1e})")
        print(f"  compared: each miner's share of the pay, on the chain and calculated here from the same weights and stakes\n"
              f"  limit: 3 steps of 1/65535, the step in which the chain stores a share. Three is our choice, to leave room for rounding\n  node: {url}")
        if verbose:
            print(f"  the {min(5, len(d['hotkeys']))} largest differences:\n  {'uid':>5} {'chain paid':>11} {'calculated':>11} {'steps off':>10}")
            for j, paid, ours, steps in differences(d, c): print(f"  {j:>5} {paid:>11.4%} {ours:>11.4%} {steps:>+10.2f}")
    else: print(f"{c['verdict']} (node: {url})")
    return 1 if c["verdict"] == "miss" else 2 if c["verdict"] == "nothing to compare" else 0
