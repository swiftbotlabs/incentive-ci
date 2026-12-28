# 77 of 78 mainnet epochs match

Epochs at or just before block 9798868 (25 December 2026). Every subnet with at least 2 paid miners and at least 2 validator permits at this block; its newest epoch at or before this block. The chain has 143 subnets without the root
subnet; 55 pay fewer than two miners, 10 more have fewer than two validators with a permit, and were not run. A match: for every miner, our share and the paid share differ by at
most 3/65535 (4.6e-5 of the total). The chain cuts shares to steps of 1/65535, so about one step is expected even when both agree exactly.

- 4171 paid miners compared.
- The harder part: in 47 subnets the validators disagree with each other (two or more different weight lists). There, 46 of 47 match. In the other 31 all
  counted validators say the same or only one counts, so a match says little about the median.
- Not a match: subnet 51, 5.03e-05 (uid 210), 3.3 steps against a limit of 3. Cause not found.
- Subnets 131, 132, 137, 140, 141 were added after the first run: our first list stopped at subnet 129 by mistake.
- The default of our releases up to v0.3.0 (median normalised first) would have missed 30 of 78, by up to 2.1e-03. v0.4.0 uses the plain median.

| subnet | epoch block | validators | different lists | paid miners | largest difference | in steps | result | old default |
|---|---|---|---|---|---|---|---|---|
| 1 | 9798848 | 8 | 6 | 4 | 1.4e-05 | 0.9 | match | 2.6e-05 |
| 2 | 9798585 | 4 | 3 | 5 | 1.1e-05 | 0.8 | match | 3.1e-05 |
| 4 | 9798583 | 9 | 1 | 4 | 1.3e-05 | 0.9 | match | 1.0e-05 |
| 5 | 9798582 | 8 | 6 | 247 | 1.5e-05 | 1.0 | match | 2.5e-05 |
| 6 | 9798581 | 9 | 1 | 56 | 1.5e-05 | 1.0 | match | 5.1e-05 |
| 8 | 9798579 | 11 | 5 | 19 | 1.4e-05 | 0.9 | match | 1.3e-03 |
| 9 | 9798578 | 11 | 3 | 2 | 3.5e-05 | 2.3 | match | 3.6e-05 |
| 11 | 9798576 | 6 | 1 | 26 | 1.5e-05 | 1.0 | match | 1.5e-05 |
| 12 (first of 2 mechanisms) | 9798575 | 6 | 1 | 7 | 7.2e-06 | 0.5 | match | 4.4e-05 |
| 13 | 9798574 | 7 | 6 | 241 | 1.5e-05 | 1.0 | match | 1.3e-03 |
| 18 | 9797613 | 5 | 3 | 35 | 1.5e-05 | 1.0 | match | 1.9e-04 |
| 19 | 9795329 | 8 | 1 | 26 | 1.4e-05 | 0.9 | match | 3.5e-05 |
| 21 | 9798566 | 7 | 2 | 20 | 1.5e-05 | 1.0 | match | 6.8e-05 |
| 25 | 9798562 | 10 | 4 | 31 | 1.5e-05 | 1.0 | match | 9.5e-05 |
| 26 | 9798671 | 3 | 1 | 2 | 1.5e-05 | 1.0 | match | 1.5e-05 |
| 28 | 9798559 | 8 | 2 | 136 | 1.5e-05 | 1.0 | match | 1.2e-04 |
| 30 | 9798557 | 11 | 6 | 44 | 1.5e-05 | 1.0 | match | 2.7e-04 |
| 31 | 9798556 | 5 | 1 | 251 | 1.5e-05 | 1.0 | match | 1.1e-05 |
| 32 | 9798555 | 2 | 1 | 246 | 1.5e-05 | 1.0 | match | 6.8e-04 |
| 34 | 9798553 | 5 | 1 | 3 | 1.1e-05 | 0.8 | match | 2.6e-05 |
| 35 | 9798686 | 3 | 1 | 9 | 1.1e-05 | 0.7 | match | 1.4e-05 |
| 36 | 9798523 | 4 | 1 | 6 | 1.5e-05 | 1.0 | match | 2.3e-05 |
| 39 | 9798548 | 10 | 2 | 9 | 1.4e-05 | 0.9 | match | 2.4e-05 |
| 41 | 9798546 | 7 | 6 | 158 | 1.5e-05 | 1.0 | match | 2.1e-04 |
| 45 | 9798542 | 9 | 3 | 225 | 1.5e-05 | 1.0 | match | 6.1e-04 |
| 47 | 9798673 | 2 | 1 | 109 | 1.5e-05 | 1.0 | match | 5.7e-04 |
| 48 | 9798539 | 10 | 3 | 5 | 1.3e-05 | 0.8 | match | 1.7e-05 |
| 49 | 9798538 | 9 | 2 | 3 | 1.3e-05 | 0.9 | match | 2.1e-05 |
| 50 | 9798537 | 6 | 2 | 222 | 1.5e-05 | 1.0 | match | 2.8e-04 |
| 51 | 9798536 | 8 | 3 | 64 | 5.0e-05 | 3.3 | miss | 5.8e-04 |
| 53 | 9798534 | 13 | 2 | 6 | 1.5e-05 | 1.0 | match | 1.5e-05 |
| 54 | 9798533 | 7 | 6 | 110 | 1.5e-05 | 1.0 | match | 5.8e-04 |
| 56 | 9798531 | 12 | 3 | 10 | 1.5e-05 | 1.0 | match | 4.1e-05 |
| 60 | 9798527 | 9 | 1 | 3 | 1.5e-05 | 1.0 | match | 2.1e-05 |
| 61 | 9798526 | 8 | 4 | 135 | 1.5e-05 | 1.0 | match | 6.6e-05 |
| 63 | 9798524 | 7 | 3 | 9 | 1.5e-05 | 1.0 | match | 1.4e-04 |
| 64 | 9798523 | 13 | 5 | 15 | 1.5e-05 | 1.0 | match | 2.0e-05 |
| 67 | 9798520 | 8 | 1 | 133 | 1.5e-05 | 1.0 | match | 2.1e-04 |
| 71 | 9798516 | 8 | 2 | 2 | 1.5e-05 | 1.0 | match | 1.3e-05 |
| 72 | 9798515 | 10 | 3 | 3 | 1.5e-05 | 1.0 | match | 3.9e-05 |
| 75 | 9798512 | 11 | 2 | 67 | 1.5e-05 | 1.0 | match | 2.1e-03 |
| 76 | 9798648 | 5 | 3 | 9 | 1.4e-05 | 0.9 | match | 3.3e-05 |
| 77 | 9798510 | 11 | 6 | 12 | 1.5e-05 | 1.0 | match | 3.1e-05 |
| 80 | 9798867 | 10 | 2 | 18 | 7.4e-06 | 0.5 | match | 3.1e-05 |
| 81 | 9798866 | 6 | 3 | 21 | 1.5e-05 | 1.0 | match | 1.2e-04 |
| 82 | 9798858 | 2 | 1 | 79 | 1.5e-05 | 1.0 | match | 1.9e-05 |
| 83 | 9798864 | 8 | 3 | 227 | 1.5e-05 | 1.0 | match | 2.8e-05 |
| 84 | 9798639 | 3 | 1 | 5 | 1.5e-05 | 1.0 | match | 4.9e-05 |
| 85 | 9798862 | 5 | 2 | 2 | 1.5e-05 | 1.0 | match | 7.6e-06 |
| 88 | 9798859 | 12 | 2 | 60 | 1.5e-05 | 1.0 | match | 5.8e-05 |
| 89 (first of 2 mechanisms) | 9798859 | 8 | 4 | 46 | 1.5e-05 | 1.0 | match | 2.3e-04 |
| 91 | 9798856 | 8 | 1 | 5 | 1.4e-05 | 0.9 | match | 1.2e-05 |
| 92 | 9798528 | 4 | 1 | 90 | 1.5e-05 | 1.0 | match | 3.9e-04 |
| 94 | 9798853 | 7 | 1 | 3 | 1.4e-05 | 0.9 | match | 1.4e-05 |
| 96 | 9798851 | 7 | 2 | 11 | 1.5e-05 | 1.0 | match | 9.7e-05 |
| 97 | 9798850 | 3 | 1 | 10 | 1.3e-05 | 0.8 | match | 2.6e-05 |
| 101 | 9798846 | 8 | 3 | 242 | 1.5e-05 | 1.0 | match | 1.8e-05 |
| 102 | 9798845 | 5 | 1 | 4 | 1.1e-05 | 0.7 | match | 1.1e-05 |
| 103 | 9798847 | 3 | 2 | 5 | 1.5e-05 | 1.0 | match | 1.3e-05 |
| 105 | 9798842 | 5 | 3 | 220 | 1.5e-05 | 1.0 | match | 4.3e-04 |
| 106 | 9798841 | 13 | 6 | 4 | 1.3e-05 | 0.9 | match | 2.0e-05 |
| 107 (first of 2 mechanisms) | 9798840 | 9 | 1 | 20 | 1.3e-05 | 0.8 | match | 8.5e-05 |
| 108 | 9798745 | 5 | 1 | 2 | 7.6e-06 | 0.5 | match | 7.6e-06 |
| 110 | 9798837 | 12 | 3 | 5 | 1.2e-05 | 0.8 | match | 2.3e-05 |
| 111 | 9798836 | 4 | 2 | 4 | 1.3e-05 | 0.8 | match | 2.7e-05 |
| 114 | 9798833 | 7 | 1 | 10 | 1.4e-05 | 0.9 | match | 4.1e-05 |
| 117 | 9798830 | 5 | 2 | 21 | 1.5e-05 | 1.0 | match | 1.3e-04 |
| 118 | 9798829 | 10 | 3 | 18 | 1.5e-05 | 1.0 | match | 2.3e-05 |
| 122 | 9798825 | 4 | 1 | 4 | 7.6e-06 | 0.5 | match | 9.2e-06 |
| 123 | 9798824 | 6 | 2 | 251 | 1.5e-05 | 1.0 | match | 1.0e-03 |
| 125 | 9798822 | 11 | 1 | 4 | 1.2e-05 | 0.8 | match | 3.0e-05 |
| 127 | 9798820 | 8 | 1 | 6 | 8.6e-06 | 0.6 | match | 1.3e-05 |
| 128 | 9798819 | 11 | 4 | 2 | 8.3e-06 | 0.5 | match | 1.0e-05 |
| 131 | 9798511 | 2 | 1 | 2 | 9.5e-06 | 0.6 | match | 1.5e-05 |
| 132 | 9798687 | 2 | 1 | 32 | 1.3e-05 | 0.8 | match | 8.2e-05 |
| 137 | 9798696 | 2 | 1 | 4 | 1.1e-05 | 0.7 | match | 1.1e-05 |
| 140 | 9798731 | 3 | 1 | 3 | 1.3e-05 | 0.8 | match | 8.7e-06 |
| 141 | 9798683 | 2 | 2 | 2 | 9.7e-06 | 0.6 | match | 1.1e-05 |

## 28 December 2026: the two subnets ported that day, checked again at their newest epoch

The table above is one fixed run of 25 December. These two lines are a separate check, made the day Vanta (SN8) and
Gradients (SN56) were ported, on whatever epoch was newest at the time, so that the ports stand beside a chain
reading of the same subnets rather than only beside their own code.

| netuid | block | validators | weight lists | paid miners | largest difference | limit | result |
|---|---|---|---|---|---|---|---|
| 8 | 9820539 | 11 | 5 | 19 | 1.44e-05 (uid 4) | 4.6e-05 | match |
| 56 | 9820491 | 12 | 3 | 16 | 1.44e-05 (uid 105) | 4.6e-05 | match |

Command: `incentive-ci epoch --netuid 8` and `--netuid 56`, against https://archive.chain.opentensor.ai, no key.
What it compares is the consensus step only: each miner's share of the pay, on the chain and calculated here from
the same weights and stakes. It says nothing about whether the subnet's own scoring is right, which is what the
ports and their suites are for.
