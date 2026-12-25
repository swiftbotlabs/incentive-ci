# Does a burn cost a subnet its share of the emission?

**Not since 15 December 2026.** Until then it did, and a subnet that withheld all its miner pay got nothing. The public documentation still says both things:
one site that the share falls, another that it depends on the price alone. Each was right for its time, and since 18 December neither is complete.

A subnet withholds miner pay when its validators vote for the owner's own hotkey. That pay is burned or recycled. We compared three rules with what the
chain did at twelve blocks, for every subnet. The number is the part of the emission that a rule gives to the wrong subnet; bold is the rule of that version:

| block | runtime | less the withheld pay | price alone | price x matured money | subnets that withhold all miner pay | their share of the emission |
|---|---|---:|---:|---:|---:|---:|
| 9640000 | 498 | **0.00%** | 7.38% | not there yet | 22 | 0.00% |
| 9700000 | 502 | **0.00%** | 4.12% | not there yet | 17 | 0.00% |
| 9729420 | 502 | **0.00%** | 4.21% | not there yet | 22 | 0.00% |
| 9729430 | 506 | 4.21% | **0.00%** | not there yet | 22 | 3.64% |
| 9730000 | 506 | 4.33% | **0.00%** | not there yet | 22 | 3.74% |
| 9735000 | 507 | 3.97% | **0.00%** | not there yet | 24 | 2.43% |
| 9745000 | 508 | 3.85% | **0.00%** | not there yet | 20 | 2.42% |
| 9751000 | 509 | 6.94% | **0.00%** | not there yet | 20 | 3.81% |
| 9753000 | 600 | 6.62% | 1.92% | **0.00%** | 20 | 3.44% |
| 9760000 | 600 | 6.24% | 1.96% | **0.00%** | 21 | 3.22% |
| 9790000 | 602 | 13.06% | 2.79% | **0.00%** | 26 | 5.88% |
| 9800205 | 602 | 12.07% | 3.11% | **0.00%** | 27 | 5.60% |

| from | active since (UTC) | what a subnet's price is multiplied by | in the source |
|---|---|---|---|
| runtime 502 and before | | 1 - (part of the miner pay that was withheld) | `scale_price_shares_by_miner_burn` |
| runtime 506 | block 9,729,425, 15 Dec 2026, 17:57 | nothing: price alone | that function is gone |
| runtime 600 | block 9,751,811, 18 Dec 2026, 20:36 | 1 - (part of the TAO in its pool that is still fresh) | `FlowPriceMaturityLambda`, set to 1 |

All in `pallets/subtensor/src/coinbase/subnet_emissions.rs`. After that, every version sends the shares through the same gate, which favours the larger ones.

- **The change for burns came with runtime 506.** Ten blocks apart, 22 subnets that withhold everything went from 0.00% to 3.64% of the emission together.
- **What counts now besides the price is time.** TAO that was just paid into a subnet counts as fresh. That fades: about a third is left after 20 days. A new subnet, or one that a lot of money has just moved
  into, gets less than its price suggests.
- **Every rule is exact in its own time:** at most 0.0003% off, at all twelve blocks, for every subnet.

**Correction, 25 December 2026.** The first version of this page said that price alone is off by 0.5% to 1.4% since the change, cause not found, and that the chain ramps up young subnets. Two causes:
we had left subnets with switched-off emission out of the sum of the prices, where the chain keeps them, and we had not seen that runtime 600 added a third rule. Both are in the table now.

**What this does not say.** It is about the TAO that goes into a subnet's pool, as measured at these twelve blocks. What a burn does to the price is another question, and we did not look at it.
The rule changed twice within four days, so check a newer block before you rely on it.

`python3 examples/mainnet/emission/compare.py` computes the table again from the stored data. `read.py BLOCK` reads another block from the chain (needs an archive node, no key).
