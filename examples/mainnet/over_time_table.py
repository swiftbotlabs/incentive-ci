"""python3 over_time_table.py > OVER_TIME.md : every epoch in over_time/, nothing left out"""
import glob, json, os
H = os.path.dirname(os.path.abspath(__file__)); R = sorted((json.load(open(f)) for f in glob.glob(os.path.join(H, "over_time", "13-*.json"))), key=lambda r: r["asked"]); T = 3 / 65535
m = [r for r in R if r["verdict"] == "match"]; bad = [r for r in R if r["verdict"] != "match"]; old = sum(r["without_waiting_rule"] <= T for r in R)
print(f"""# SN13 over a week: {len(m)} of {len(R)} epochs match

One epoch about every three hours, blocks {R[0]['block']} to {R[-1]['block']} (17 to 25 December 2026), same check and same limit as [RESULTS.md](RESULTS.md).
- The {len(bad)} that miss are off by {min(r['max_diff'] for r in bad):.1e} to {max(r['max_diff'] for r in bad):.1e} of the total, always most at the subnet owner's own share. Cause not found.
- We first missed one more ({old} of {len(R)}). The reason: with hidden weights the chain also drops a vote for a miner who registered at or after the
  voter's oldest vote still waiting to be opened. We added that rule after we had seen misses, and then measured everything again.
- Make it again: `python3 over_time.py 13 {R[0]['asked']} {R[-1]['asked']} 900 && python3 over_time_table.py`

| epoch block | chain version | largest difference | result |
|---|---|---|---|""")
for r in R: print(f"| {r['block']} | {r['runtime']} | {r['max_diff']:.1e} | {r['verdict']} |")
