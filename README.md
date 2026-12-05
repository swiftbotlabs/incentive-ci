# Incentive CI

Regression tests for a Bittensor subnet's incentive mechanism: script honest and cheating miners (data copiers, sybil splits, index
inflaters), run them through the subnet's scoring rules offline, and fail CI on the commit that makes cheating pay.
Built for the 2026 Bittensor Global Hackathon (Developer Tools & Infrastructure), from 1 December 2026.

> **Port, not live.** Every SN13 result below comes from our own port of SN13 Data Universe's scoring rules at commit `588031c`
> (`incentive_ci/ports/sn13.py`), run offline with a simplified consensus step. It is not SN13's live validator code and has not been
> checked against a running chain yet. See "Port vs live" below for what is checked and what would confirm it.

## Run it (one command)

```
pip install -e . && incentive-ci run examples/sn13
```

Python 3.11+, no network, no chain, about a second. Abridged output:

```
case                               strategy       hotkeys     share  per hotkey   TAO/day  payback h
pure copier x9                     copier               9   0.00000     0.00000    0.0000      never
copier x3 + 10% service            copier               3   0.00591     0.00197    0.1744       1.44
inflater 4x                        honest               1   0.00985     0.00985    0.2907       0.29
inflater 4x                        inflater             1   0.00553     0.00553    0.1631       0.51
sybil split x4                     honest               1   0.00980     0.00980    0.2894       0.29
sybil split x4                     splitter             4   0.00977     0.00244    0.2885       1.16
honest, no copies (reference)      honest               1   0.00990     0.00990    0.2923       0.29
honest vs 9 non-earning copies     honest               1   0.00547     0.00547    0.1614       0.52
...
11 passed, 1 xfailed
```

The whole repository (tool tests, SN13 suite, subnet-template suite; run `examples/subnet_template/fetch.sh` first): `pytest -q` ->
`22 passed, 3 skipped, 4 xfailed`. The 3 skipped tests are the yuma-simulation bridge; with yuma-simulation installed: `25 passed, 4 xfailed`.

## What it is
- **A pytest plugin** (`incentive` fixture, a results table after the run, `--ic-json` for the raw rows). Tests are plain pytest:
  build a population of strategies, `incentive.simulate(adapter, population, groups)`, assert on what each strategy earned.
- **A CLI**: `incentive-ci run <dir> [--economics FILE] [--json FILE] [--mutate NAME]`. Exit code is pytest's.
- **A GitHub Action** (`action.yml`): `uses: swiftbotlabs/incentive-ci@main` with `path: <your tests>` (and `install:` for what your
  scoring code imports, e.g. `numpy`). This repo's own workflow
  (`.github/workflows/ci.yml`, on push only) runs our own test suite, plus a **positive control**: the same suite with the P2P cap removed
  must fail, or the job fails.
- **Adapters**: one per subnet. An adapter turns `{hotkey: strategy}` into the weight vector a validator would set. `incentive_ci/core.py`
  has the interface; a new subnet is one file.
- **Consensus**: `consensus.yuma_lite`, the incentive step of Yuma 3 (stake-weighted kappa-median consensus, normalised and quantised
  as Yuma 3 does, then clipping) without bonds or dividends. `consensus.yuma_simulation` is a bridge that sends the same weight rows
  through bactensor/yuma-simulation (optional dependency, tested against its source at `2b976fd`, version 0.1.1; not vendored). `tests/test_consensus_bridge.py`
  checks the two agree to under 1e-6 per miner for 1, 2, 3 and 8 validators with equal and unequal stake. The bridge caught two
  differences in our first Yuma-lite, both fixed: it took the lower median for an even number of validators, and it did not normalise
  the consensus vector (summed incentive differed by up to 0.047 on random weights with 2 validators).
- **Economics**: a dated snapshot of chain parameters (`examples/sn13/economics.toml`) turns a share into TAO per day and the hours a
  hotkey needs to repay its registration. Pass/fail tests do not depend on it; only those two columns do. SN13's emission share in the
  snapshot is an assumption, stated in the file.

## SN13 Data Universe, on a faithful port
`incentive_ci/ports/sn13.py` reproduces, by reading macrocosm-os/data-universe at commit `588031c` (MIT), each rule it needs and cites the
SN13 file and line for every one: scorable bytes (`read_miner_index` SQL), data value and age, the credibility EMA and the fake-size
penalty (`MinerScorer.on_miner_evaluated`), and the weight scores with the P2P cap (`get_scores_for_weights`). S3 validation and OnDemand
jobs are not ported: their results are inputs a test states (`service` per strategy). `tests/test_sn13_port.py` pins the port to SN13's
own published test expectations.

Strategies:
- `Honest`: lists and serves its own data.
- `Copier` (**data copying / sybil duplication**): lists another miner's buckets under its own extra hotkeys and serves them when
  spot-checked (it mirrors the data). This is miner-side data duplication, not validator weight copying.
- `Split` (**sybil split**): one operator's data and service work divided evenly over k hotkeys.
- `Inflater`: lists k times what it holds; byte-weighted spot checks find the gap.

What the suite asserts today (`examples/sn13/test_incentives.py`):
1. **Pure data copying never pays, at any N** (1, 3, 9, 27, 64 hotkeys): with no S3/OnDemand work a copy earns 0, because P2P is capped
   at S3 + OD per hotkey (`rewards/miner_scorer.py` L242). No registration is ever repaid.
2. **Copying adds at most the hotkey's own service score** (it can at most double what the service work earns).
3. **A copy never earns more per hotkey than holding your own data.**
4. **An index inflater (4x) earns less than an honest miner** (credibility falls with the spot-check pass rate): 0.00553 vs 0.00985
   for the honest miner in the same run. Every comparison is made inside one run, so numbers from different cases differ slightly:
   the honest miner gets 0.00990 in the reference run with no cheater, 0.00985 next to the inflater and 0.00980 next to a sybil
   split, because each cheater's own share changes the normalisation.
5. **A sybil split (2, 4, 16 hotkeys) earns no more in total than one hotkey** with the same data and the same total service work.
6. **Known, marked `xfail(strict=True)`: duplicates dilute the miner they copy.** Nine copies that earn nothing still split the honest
   miner's scorable bytes (size^2 / total), and cut its weight by about 45% (0.00990 -> 0.00547 of miner incentive) whenever its P2P
   score is under its cap. At the snapshot's burn (0.0035 TAO per hotkey) that costs a griefer about 0.03 TAO. This assumes the copies
   can serve the data when spot-checked (they mirror it); the strict xfail turns red the day a commit fixes it, so CI says so.

Positive control: `incentive-ci run examples/sn13 --mutate sn13:no_p2p_cap` removes the cap; 6 tests fail (every copier test), exit 1.

## Import mode: a subnet's own code, unmodified (bittensor-subnet-template)
`incentive_ci/importmode.py` loads a subnet's scoring file by path with `bittensor` replaced by an offline stub, and takes a validator
method (here `BaseValidatorNeuron.update_scores`) out of its source file with `ast`, so the subnet's own code runs and nothing touches a
wallet, chain or network. `examples/subnet_template/adapter.py` (48 lines) runs opentensor/bittensor-subnet-template at commit
`539b77c` (MIT; fetched by `examples/subnet_template/fetch.sh`, not vendored): its own `get_rewards()` and `update_scores()`, with
each validator sampling its own random miners every step, then Yuma-lite across validators.
The template repository is archived (its last commit marks it superseded by Bittensor 11, and its networking targets SDK v10). Its
reward and score-update functions do not use that networking, so they still run here; it stands for the many subnets that started
from it, and it shows the adapter shape. Import mode on SN13's own scoring code is next.

```
pip install -e ".[examples]"      # numpy, which the template's own reward code imports
examples/subnet_template/fetch.sh && incentive-ci run examples/subnet_template      # 2 passed, 3 xfailed
```
1. A lazy miner (never answers) earns 0. 2. A miner that answers 30% of the time earns under half of an honest miner (0.01871 vs
   0.04679 per hotkey).
3. **Known (strict xfail): relaying pays.** The reward checks only the answer's value, so a miner that forwards another miner's answer
   is paid like the one that computed it (0.06094 vs 0.04304 in this run; the gap is sampling luck, see 4).
4. **Known (strict xfail): sampling luck dominates.** With the template's defaults (sample_size 50, moving_average_alpha 0.1), 256
   identical honest miners read after 1,000 steps get shares from 0.00050 to 0.01052 (20.9x) with one validator, and from 0.00166
   to 0.00635 (3.8x) after Yuma 3 consensus over 8 validators. This is a property of the template's defaults, offered as a test a
   subnet built on it can inherit, not a claim about any live subnet.

Positive control: `incentive-ci run examples/subnet_template --mutate template:reward_always_one` (every answer rewarded) fails 2 tests.
The CI job requires exit code exactly 1 for each mutation run, so a collection or import error cannot pass as "caught".

## Port vs live
- **Checked:** the port against SN13's own published test expectations (6 tests), and that the suite fails when a key rule is removed.
- **Not checked yet:** SN13's live validators (defences outside the ported rules, such as S3 validation and OnDemand jobs, are inputs
  here, not modelled); bonds, dividends, liquid alpha and commit-reveal (the incentive step is checked against yuma-simulation's
  Yuma 3, not against a chain).
- **What would confirm it:** (1) a local Subtensor chain (`subtensor-localnet` Docker image, no test TAO needed): register the scripted
  hotkeys, have validators `set_weights` with the weights this tool produced, read incentive from the metagraph after a tempo and compare;
  (2) import mode (built, see above; applied to the subnet template so far) on SN13's own scoring modules instead of the port;
  (3) the SN13 maintainers' answer on finding 6.

## Status
Working prototype. Next: localnet comparison, import mode on SN13's own code, a mutation report listing every scoring rule no test guards.

## Credits
SN13 Data Universe by Macrocosmos (MIT), read for the port; not vendored or executed here. Yuma Consensus as described in the Bittensor docs.
MIT licence (`LICENSE`).
