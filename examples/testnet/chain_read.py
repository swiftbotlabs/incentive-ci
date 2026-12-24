"""Read-only testnet storage reads (no SDK): pure-python xxhash64 -> twox128 storage keys, state_getStorage over JSON-RPC."""
import json, struct, sys, urllib.request
RPC = "https://test.finney.opentensor.ai"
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
def rpc(method, params):
    r = urllib.request.Request(RPC, json.dumps({"id": 1, "jsonrpc": "2.0", "method": method, "params": params}).encode(),
                               {"Content-Type": "application/json"})
    return json.load(urllib.request.urlopen(r, timeout=20)).get("result")
def plain(item, pallet="SubtensorModule"):
    return rpc("state_getStorage", ["0x" + twox128(pallet) + twox128(item)])
def u16_key(item, netuid, pallet="SubtensorModule"):   # Identity-hashed u16 map key
    return rpc("state_getStorage", ["0x" + twox128(pallet) + twox128(item) + struct.pack("<H", netuid).hex()])
def le(h): return None if h is None else int.from_bytes(bytes.fromhex(h[2:]), "little")
assert twox128("System") == "26aa394eea5630e07c48ae0c9558cef7", twox128("System")   # known key: positive control
if __name__ == "__main__":
    print("head block", int(rpc("chain_getHeader", [])["number"], 16))
    for it in ("StartCallDelay", "NetworkMinLockCost", "NetworkLastLockCost", "NetworkRateLimit", "NetworkLastRegistered",
               "TotalNetworks", "SubnetLimit", "StakeThreshold", "NominatorMinRequiredStake", "DefaultBurn", "MinBurn"):
        print(it, le(plain(it)))
    for n in [int(x) for x in sys.argv[1:]]:
        for it in ("Burn", "MinBurn", "MaxBurn", "Tempo", "SubnetworkN", "MaxAllowedUids", "ImmunityPeriod", "MaxAllowedValidators",
                   "FirstEmissionBlockNumber", "WeightsSetRateLimit", "CommitRevealWeightsEnabled", "TargetRegistrationsPerInterval",
                   "MaxRegistrationsPerBlock", "NetworkRegistrationAllowed", "ActivityCutoff", "MinAllowedWeights"):
            print(f"netuid {n} {it}", le(u16_key(it, n)))
