# A run on the Bittensor testnet

Does the chain pay miners what this tool's consensus step says it should? Read on 23 and 24 December 2026, runtime spec 602.

## Our own subnet, netuid 764
Two honest validators set the weights SN13's own `MinerScorer` produced for the case "one honest miner, three hotkeys that copy its index and
serve as much, four ordinary miners". A third validator colludes with the copiers and triples their weights. Stake shares: 0.462, 0.308, 0.231.
All keys are ours and the miners are only registered hotkeys: they serve nothing. This checks the consensus step, not SN13's scoring on a live subnet.

| epoch block | owner counted as active | chain paid | this tool, same inputs |
|---|---|---|---|
| 8726199, 8726559, 8726919, 8727279, 8727639 | yes | nobody | nobody |
| 8727999, 8728359 | no | 8 miners | the same split both times, largest difference 1.5e-5 |

Shares at block 8727999:

| miner | chain | this tool |
|---|---|---|
| honest | 0.09366 | 0.09367 |
| each of 3 copiers | 0.10230 | 0.10230 |
| each of 4 ordinary miners | 0.14984 | 0.14986 |

**The copiers come out ahead of the honest miner they copy.** Consensus clips the colluder's extra weight, but its own stake no longer backs the
honest miner in full, so the honest share falls from 0.09615 to 0.09366 and each copier rises from 0.09615 to 0.10230.

**Why the first five epochs paid nobody.** Root validators delegate to a new subnet's owner by default (100 parents here), which gave the owner
85 to 90% of the stake that counts. The owner had set no weights, so the stake-weighted median was zero for every miner. After 5,000
blocks without an update the owner stopped counting, and the next epoch paid. We did not expect this when we planned the run.

## Eleven other testnet subnets
One epoch each, read only, on weights other people set: all 11 agree with the chain to within 3/65535 per miner. In 8 of them only one distinct
weight list counted, so only three (504, 611, 692) test validators that disagree.

**One of them showed a fault in our default.** Until v0.4.0 `yuma_lite` normalised the consensus vector before clipping, as yuma-simulation's
Yuma 3 does. The chain does not. On netuid 504 that form is off by 1.3e-4; the plain median is within 1.5e-5. The plain median is now the
default, and the tables above use it. Our own subnet cannot tell the two apart: there both are within tolerance.

## Reproduce
```bash
python examples/testnet/compare.py examples/testnet/netuid-764/dump-*.json      # offline; 3 = nobody paid in both, 0 = same split
python examples/testnet/compare.py examples/testnet/other-subnets/*.json
python examples/testnet/chain_dump.py 764 out.json --epoch 8727999              # read the chain yourself, no key or SDK, while the node keeps that block
```
Not covered: bonds, dividends, commit-reveal (switched off on 764), and mainnet.
