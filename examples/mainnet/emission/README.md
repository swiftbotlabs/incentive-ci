# Does a burn cost a subnet its share of the emission?

**Not since 15 December 2026.** Until then it did, and a subnet that withheld all its miner pay got nothing. The public documentation still says both things:
one site that the share falls, another that it depends on the price alone. Each was right for its time.

A subnet withholds miner pay when its validators vote for the owner's own hotkey. That pay is burned or recycled. We compared two rules with what the
chain did at twelve blocks:

| block | runtime | older rule off by | price alone off by | subnets that withhold all miner pay | their share of the emission |
|---|---|---:|---:|---:|---:|
| 9640000 | 498 | 0.27% | 6.89% | 22 | 0.00% |
| 9700000 | 502 | 0.00% | 4.05% | 17 | 0.00% |
| 9729420 | 502 | 0.45% | 4.48% | 22 | 0.00% |
| 9729430 | 506 | 4.32% | 0.53% | 22 | 3.64% |
| 9730000 | 506 | 4.43% | 0.52% | 22 | 3.74% |
| 9735000 | 507 | 3.87% | 0.72% | 23 | 2.43% |
| 9745000 | 508 | 3.52% | 0.64% | 19 | 2.42% |
| 9751000 | 509 | 5.47% | 0.63% | 19 | 3.81% |
| 9753000 | 600 | 5.70% | 0.57% | 19 | 3.44% |
| 9760000 | 600 | 5.37% | 0.82% | 20 | 3.22% |
| 9790000 | 602 | 8.93% | 1.30% | 25 | 5.88% |
| 9800205 | 602 | 8.18% | 1.43% | 26 | 5.60% |

- **The change came with runtime 506**, active from block 9,729,425 (15 December 2026, 17:57 UTC). Ten blocks apart, 22 subnets that withhold everything went from
  0.00% to 3.64% of the emission together.
- The running code says so too. The description of `MinerBurned` in the metadata of runtime 602: "It does **not** scale the subnet's share of chain emission."
- At block 9,700,000 the older rule gives every subnet its share exactly.

**What we do not know.** "Price alone" still puts 0.5% to 1.4% of the emission in the wrong place; we have not found out why. The exponent of the gate (3) is our fit.
Subnets younger than 400,000 blocks are left out of the comparison, because the chain ramps them up. This is about the TAO that goes into a subnet's pool. What a burn does to
its price is another question, and we did not look at it.

`python3 examples/mainnet/emission/compare.py` computes the table again from the stored data. `read.py BLOCK` reads another block from the chain (needs an archive node, no key).
