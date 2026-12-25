# Does a burn cost a subnet its share of the emission?

**Not since 15 December 2026.** Until then it did, and a subnet that withheld all its miner pay got nothing. The public documentation still says both things:
one site that the share falls, another that it depends on the price alone. Each was right for its time.

A subnet withholds miner pay when its validators vote for the owner's own hotkey. That pay is burned or recycled. We compared two rules with what the
chain did at twelve blocks, for every subnet:

| block | runtime | older rule off by | price alone off by | subnets that withhold all miner pay | their share of the emission |
|---|---|---:|---:|---:|---:|
| 9640000 | 498 | 0.00% | 7.38% | 22 | 0.00% |
| 9700000 | 502 | 0.00% | 4.12% | 17 | 0.00% |
| 9729420 | 502 | 0.00% | 4.21% | 22 | 0.00% |
| 9729430 | 506 | 4.21% | 0.00% | 22 | 3.64% |
| 9730000 | 506 | 4.33% | 0.00% | 22 | 3.74% |
| 9735000 | 507 | 3.97% | 0.00% | 24 | 2.43% |
| 9745000 | 508 | 3.85% | 0.00% | 20 | 2.42% |
| 9751000 | 509 | 6.94% | 0.00% | 20 | 3.81% |
| 9753000 | 600 | 6.62% | 1.92% | 20 | 3.44% |
| 9760000 | 600 | 6.24% | 1.96% | 21 | 3.22% |
| 9790000 | 602 | 13.06% | 2.79% | 26 | 5.88% |
| 9800205 | 602 | 12.07% | 3.11% | 27 | 5.60% |

- **The change came with runtime 506**, active from block 9,729,425 (15 December 2026, 17:57 UTC). Ten blocks apart, 22 subnets that withhold everything went from
  0.00% to 3.64% of the emission together.
- **Confirmed in the source.** In `pallets/subtensor/src/coinbase/subnet_emissions.rs`, runtime 502 multiplies each price share by (1 - MinerBurned)
  (`scale_price_shares_by_miner_burn`). In runtime 506 that function is gone.
- **From runtime 498 to 509 the rule of the time gives every subnet its exact share** (0.00% off at all eight blocks).
- **From runtime 600 on, "price alone" is close but no longer exact** (1.9% to 3.1% off). Subnets that withhold everything still get their part, so the answer above stays the same.
  Something else was added there. We are reading that version now.

**Correction, 25 December 2026.** The first version of this page said that price alone is off by 0.5% to 1.4% at all blocks since the change, cause not found, and that the chain ramps up young subnets. Up to
runtime 509 that was our mistake: we had left subnets with switched-off emission out of the sum of the prices, where the chain keeps them. With that put right, young subnets fit too,
and none are left out of the table any more.

This is about the TAO that goes into a subnet's pool. What a burn does to its price is another question, and we did not look at it.

`python3 examples/mainnet/emission/compare.py` computes the table again from the stored data. `read.py BLOCK` reads another block from the chain (needs an archive node, no key).
