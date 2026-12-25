"""python3 table.py > RESULTS.md : the table from results/*.json, every subnet on LIST.json, in list order"""
import json, os
H = os.path.dirname(os.path.abspath(__file__)); L = json.load(open(os.path.join(H, "LIST.json"))); U = 65535
R = [json.load(open(os.path.join(H, "results", f"{n}.json"))) for n in L["netuids"]]; m = [r for r in R if r["verdict"] == "match"]; bad = [r for r in R if r["verdict"] != "match"]
real = [r for r in R if r.get("distinct_rows", 0) >= 2]; rm = [r for r in real if r["verdict"] == "match"]; old = [r for r in R if r.get("max_diff_old_default", 0) > 3 / U]
print(f"""# {len(m)} of {len(R)} mainnet epochs match

Epochs at or just before block {L['block']} (25 December 2026). {L['rule'][0].upper() + L['rule'][1:]}. The chain has {L['subnets_on_chain']} subnets without the root
subnet; {L['under_two_paid']} pay fewer than two miners, {L['under_two_permits']} more have fewer than two validators with a permit, and were not run. A match: for every miner, our share and the paid share differ by at
most 3/65535 (4.6e-5 of the total). The chain cuts shares to steps of 1/65535, so about one step is expected even when both agree exactly.

- {sum(r.get('paid', 0) for r in R)} paid miners compared.
- The harder part: in {len(real)} subnets the validators disagree with each other (two or more different weight lists). There, {len(rm)} of {len(real)} match. In the other {len(R) - len(real)} all
  counted validators say the same or only one counts, so a match says little about the median.
- Not a match: {'; '.join(f"subnet {r['netuid']}, {r['max_diff']:.2e} (uid {r['uid']}), {r['max_diff'] * U:.1f} steps against a limit of 3. Cause not found" if r['verdict'] == 'miss' else f"subnet {r['netuid']}: {r['verdict']} {r.get('error', '')}" for r in bad) or 'none'}.
- Subnets {', '.join(map(str, L['added_later']))} were added after the first run: our first list stopped at subnet 129 by mistake.
- The default of our releases up to v0.3.0 (median normalised first) would have missed {len(old)} of {len(R)}, by up to {max(r['max_diff_old_default'] for r in R):.1e}. v0.4.0 uses the plain median.

| subnet | epoch block | validators | different lists | paid miners | largest difference | in steps | result | old default |
|---|---|---|---|---|---|---|---|---|""")
for r in R: print(f"| {r['netuid']}{' (first of ' + str(r['mechanisms']) + ' mechanisms)' if r['mechanisms'] > 1 else ''} | {r['block']} | {r['validators']} | {r['distinct_rows']} | {r['paid']} | {r['max_diff']:.1e} | {r['max_diff'] * U:.1f} | {r['verdict']} | {r['max_diff_old_default']:.1e} |")
