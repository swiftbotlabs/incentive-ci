# Incentive CI

Regression tests for a Bittensor subnet's incentive mechanism: script honest and cheating miners (data copiers, sybil splits, index
inflaters), run them through the subnet's scoring rules offline, and fail CI on the commit that makes cheating pay.
Built for the 2026 Bittensor Global Hackathon (Developer Tools & Infrastructure), from 1 December 2026.

> **A port, checked against SN13's own code; not a chain.** The SN13 results below come from our port of SN13 Data Universe's scoring
> rules at commit `588031c` (`incentive_ci/ports/sn13.py`), run offline with a simplified consensus step. The same suite also runs on
> SN13's own scoring code, unmodified, in a sandbox (`examples/sn13/real/`): every test outcome and every share is the same, and raw
> weights agree to 8.2e-8. That run found one rule the port lacked (the 128 MB bucket limit), now ported and tested. Nothing here has
> run on a chain yet. See "Port vs live" below.

Who it is for, how a subnet adopts it and what it costs: [docs/go-to-market.md](docs/go-to-market.md).

## Built during the hackathon, and what we reused

**Disclosure.** Every line of code in this repository was written during the 2026 Bittensor Global Hackathon. Work started on
1 December 2026 (first commit 14:52 UTC); no code of ours from before the hackathon is in it. The public history starts at `aeb2f6a`
(5 December), which squashes the first four days of private commits into one. We reuse, without vendoring, three third-party projects
and some ordinary libraries:

| reused | version | how it is used | in this repo? |
|---|---|---|---|
| SN13 Data Universe (Macrocosmos, MIT) | commit `588031c` | read to write our port (`incentive_ci/ports/sn13.py`, every rule cites its file and line) and the mutation catalogue (one-line patches to its files); its scoring classes are also run unmodified from a separate checkout by `examples/sn13/real/` | no, only citations |
| bittensor-subnet-template (Opentensor, MIT, archived) | commit `539b77c` | `examples/subnet_template/fetch.sh` clones it; import mode runs its reward code unmodified; our fork adds only our workflow and tests (branch `incentive-ci`) | no |
| yuma-simulation (bactensor, MIT) | 0.1.1, source `2b976fd` | optional reference Yuma 3 for `tests/test_consensus_bridge.py` (skipped when not installed) | no |
| pytest, numpy, torch | from PyPI | test runner; numpy for the template example; torch only for the bridge and the SN13 own-code run | no |

The isolated sandbox that ran third-party scoring code (`examples/sn13/real/`) is our own general-purpose tooling from before the
hackathon. It is not in this repository and is not part of what we ask judges to score.

**Built during the hackathon** (all dates 2026, UTC; commits on `main` unless stated):

| date | what | evidence |
|---|---|---|
| 1-5 Dec | The tool: pytest plugin, CLI and GitHub Action; adapter interface; offline `bittensor` stub; Yuma-lite consensus; SN13 port with file:line citations and 6 tests pinned to SN13's own published tests; honest, copier, sybil-split and inflater strategies; CI with a positive control (a broken rule must fail the suite) | `aeb2f6a`, `7153cb6` |
| 5 Dec | Import mode: runs a subnet's own scoring code unmodified (subnet template, 48-line adapter) | `d13c857`, `80d767a` |
| 5 Dec | Consensus bridge to yuma-simulation; it found two bugs in our Yuma-lite, both fixed (agreement now under 1e-6 per miner) | `d73a4aa` |
| 10 Dec | Mutation catalogue and `incentive-ci mutants`: the first report caught 4 of 8 SN13 rule changes, four new tests brought it to 8 of 8; a CI job fails if any catalogued scoring change goes uncaught | `2cb14de`, `ed4ad9d`, `a1210a9`, `6919b9a`; CI run [48424126422](https://github.com/swiftbotlabs/incentive-ci/actions/runs/48424126422) |
| 10 Dec | The Action running on a subnet repo: fork of the subnet template with the workflow, run green | [swiftbotlabs/bittensor-subnet-template](https://github.com/swiftbotlabs/bittensor-subnet-template), run [48448432470](https://github.com/swiftbotlabs/bittensor-subnet-template/actions/runs/48448432470) |
| 10 Dec | Finding sent upstream to the SN13 maintainers | [macrocosm-os/data-universe#950](https://github.com/macrocosm-os/data-universe/issues/950) |
| 12 Dec | SN13's own scoring code under the same suite (16 passed, 2 xfailed; 63 rows identical; raw weights within 8.2e-8); 9 of 9 one-line scoring changes to SN13's own files turn the suite red; the run found a rule our port lacked (128 MB bucket limit), now ported and tested | `cf53343` |
| 12 Dec | Release `v0.2.0`; the fork pinned to it | `1642ad9`; CI run [48936042622](https://github.com/swiftbotlabs/incentive-ci/actions/runs/48936042622) (9 of 9), fork run [48936192012](https://github.com/swiftbotlabs/bittensor-subnet-template/actions/runs/48936192012) |
| 12 Dec | `incentive-ci init`: adds the suite and workflow to a template-derived subnet in one command | `97dcc33`; CI run [48937710060](https://github.com/swiftbotlabs/incentive-ci/actions/runs/48937710060) |
| 12 Dec | Go-to-market one-pager | `c804461` |
| 14 Dec | `init --ci gitlab`: the same suite as a GitLab CI job | `1cefba5`; CI run [49247806522](https://github.com/swiftbotlabs/incentive-ci/actions/runs/49247806522) (9 of 9) |

Not built yet: a run on a chain (localnet or testnet), a second live subnet, and pull requests to other subnets. See "Status".

## Run it (one command)

```
pip install -e . && incentive-ci run examples/sn13
```

Python 3.11+, no network, no chain, about a second. No Bittensor SDK is needed: scoring code runs under an offline `bittensor` stub
(`incentive_ci/importmode.py`), so it does not depend on the SDK version (v10 or v11). Abridged output:

```
case                               strategy       hotkeys     share  per hotkey   TAO/day  payback h
pure copier x9                     copier               9   0.00000     0.00000    0.0000      never
copier x3 + 10% service            copier               3   0.00591     0.00197    0.1744       1.44
inflater 4x                        honest               1   0.00985     0.00985    0.2907       0.29
inflater 4x                        inflater             1   0.00553     0.00553    0.1631       0.51
sybil split x4                     honest               1   0.00980     0.00980    0.2894       0.29
sybil split x4                     splitter             4   0.00977     0.00244    0.2885       1.16
honest, no copies (reference)      honest               1   0.00990     0.00990    0.2923       0.29
honest vs 9 copies, 0% service     honest               1   0.00547     0.00547    0.1614       0.52
stale data (31 days)               stale                1   0.00492     0.00492    0.1452       0.58
two miners, same bucket            duplicated           2   0.01463     0.00731    0.4318       0.39
4x index jump in the last round    burst                1   0.00959     0.00959    0.2832       0.30
one 200 MB bucket vs no data       oversize             1   0.00490     0.00490    0.1447       0.58
...
16 passed, 2 xfailed
```

Suites: tool tests `pytest tests` -> 31 passed, 3 skipped (the 3 skipped tests are the yuma-simulation bridge, which pass with
yuma-simulation installed); SN13 -> 16 passed, 2 xfailed (also on SN13's own code, `examples/sn13/real/`); subnet template (run
`examples/subnet_template/fetch.sh` first) -> 2 passed, 3 xfailed.

## Add it to your subnet in one command
For a subnet built from opentensor/bittensor-subnet-template, run this in the subnet repository's root:

```
pip install "incentive-ci[examples] @ git+https://github.com/swiftbotlabs/incentive-ci@main"
incentive-ci init
```

`init` finds the package that holds `validator/reward.py` and `base/validator.py` (`template/`, or whatever you renamed it to; also
under `src/`), reads the reward function, the validator's `update_scores` (an override in `neurons/validator.py` wins) and the
`--neuron.sample_size` / `--neuron.moving_average_alpha` defaults from your source with `ast` (nothing is imported or run), and writes:

- `tests/incentives/adapter.py`: the import-mode adapter. Your own `get_rewards()` and `update_scores()` run, unmodified, under the
  offline `bittensor` stub; each validator samples miners every step the way the template's `forward()` does.
- `tests/incentives/test_incentives.py`: a starter suite. A lazy miner earns 0; a miner that answers 30% of the time earns under half;
  and two known weaknesses of the template's rules as strict xfails (relaying pays; identical honest miners get very different
  shares from sampling luck). If your subnet fixed one, the run reports XPASS(strict) and fails: delete that mark and keep the test.
- `.github/workflows/incentive-ci.yml`: on push, `actions/checkout@v5` and `uses: swiftbotlabs/incentive-ci@v0.2.0` with
  `path: tests/incentives`.

**On GitLab:** `incentive-ci init --ci gitlab` writes the same `tests/incentives/` files and, instead of the workflow, a GitLab CI job
`.gitlab/incentive-ci.yml` (push pipelines only, `python:3.12-slim`, installs this repository's `v0.2.0` source archive, runs
`incentive-ci run tests/incentives --json incentive-ci.json` and keeps the JSON as an artifact; no variables or tokens used). It adds
`.gitlab-ci.yml` with one `include:` of that job only if you have none; an existing `.gitlab-ci.yml` is never edited, and init prints
the two lines to add to it.

It never overwrites a file without `--force` (and never writes through a symlink), and it exits 2 with a message if there is no
template layout. What it cannot detect (a moved reward file, a changed `get_rewards` signature, a reward that no longer checks the
template's `query * 2`) is written as `TODO(incentive-ci)` lines, and the suite stops with a message naming them until they are set.
Real output, on an unmodified copy of the template at `539b77c`:

```
$ incentive-ci init
incentive-ci init: subnet package `template` in .
  reward:        template/validator/reward.py :: get_rewards
  score update:  template/base/validator.py :: BaseValidatorNeuron.update_scores
  defaults:      sample_size=50, moving_average_alpha=0.1 (template/utils/config.py)
wrote tests/incentives/adapter.py
wrote tests/incentives/test_incentives.py
wrote tests/incentives/__init__.py
wrote .github/workflows/incentive-ci.yml

next: incentive-ci run tests/incentives
(needs numpy, which the template's reward code imports; commit the files and the workflow runs on every push)

$ incentive-ci run tests/incentives
..xxx                                                                    [100%]
=================== incentive-ci: what each strategy earned ====================
case                               strategy       hotkeys     share  per hotkey
template: lazy                     honest               1   0.04581     0.04581
template: lazy                     lazy                 1   0.00000     0.00000
template: lazy                     field               20   0.95419     0.04771
template: answers 30%              honest               1   0.04549     0.04549
template: answers 30%              flaky                1   0.01871     0.01871
template: answers 30%              field               20   0.93580     0.04679
template: relay                    honest               1   0.04304     0.04304
template: relay                    relay                1   0.06094     0.06094
template: relay                    field               20   0.89601     0.04480
template: 256 identical, 1 val.    identical          256   1.00000     0.00391
template: 256 identical, 8 val.    identical          256   1.00000     0.00391
2 passed, 3 xfailed in 14.35s
```

Positive control: `incentive-ci run tests/incentives --mutate template:reward_always_one` (every answer rewarded) ends
`2 failed, 3 xfailed in 14.42s`, exit code 1.

The numbers are the same as `examples/subnet_template` (the hand-written adapter). The same holds on a copy with `template/` renamed
to `mysubnet/` and its imports rewritten, and changing that copy's own `reward.py` to pay every answer fails the same two tests.
`tests/test_init.py` covers detection (template, renamed, `src/`, override, partial layout, two candidates), refuse-overwrite,
`--force`, symlinks, no layout, the GitLab variant (same adapter and suite, job file protected, an existing `.gitlab-ci.yml` left
untouched), and runs the generated suite end to end on a miniature subnet.

## What it is
- **A pytest plugin** (`incentive` fixture, a results table after the run, `--ic-json` for the raw rows). Tests are plain pytest:
  build a population of strategies, `incentive.simulate(adapter, population, groups)`, assert on what each strategy earned.
- **A CLI**: `incentive-ci run <dir> [--economics FILE] [--json FILE] [--mutate NAME]` (exit code is pytest's),
  `incentive-ci mutants <dir>` (the mutation report, below) and `incentive-ci init [PATH] [--force] [--ci github|gitlab]` (adoption, above).
- **A GitHub Action** (`action.yml`): `uses: swiftbotlabs/incentive-ci@v0.2.0` with `path: <your tests>` (and `install:` for what your
  scoring code imports, e.g. `numpy`). This repo's own workflow
  (`.github/workflows/ci.yml`, on push only) runs our own test suite, the mutation report (every catalogued SN13 rule mutation must
  be caught), and a **positive control**: the same suite with the P2P cap removed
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
- `Burst`: honest for a number of rounds, then lists k times its data.
- `Stale`: serves data older than SN13's 30-day limit. `Honest(bucket=...)` puts two miners on the same data; `Honest(s3=...)` sets
  S3 work apart from OnDemand work.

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
   can serve the data when spot-checked (they mirror it); the strict xfail turns red the day a commit fixes it, so CI says so. The
   test also runs with copies doing 1% of an honest miner's service work (0.00545; each copy then earns 0.00020).
7. **Stale data earns less than fresh** (31-day-old data: 0.00492 vs 0.00985).
8. **Unique data beats duplicated data**: two miners on the same bucket get 0.00731 each vs 0.00976 for a miner whose data nobody
   else holds (the size^2 / total split pays for coverage).
9. **A sudden 4x index jump is not paid at once**: 0.00959 in the round it jumps vs 0.00981 honest (the credibility cut on a raw-score
   jump, `miner_scorer.py` L664-670; tested where P2P is under the service cap, which would otherwise hide it).
10. **S3 credit is capped by OnDemand work**: 10x the S3 uploads earn the same as 2x (0.01207 each).

11. **A bucket over 128 MB gets no data credit**: SN13 cannot read an index with one (`common/data_v2.py` L57-64) and scores the miner
   as having no index, so listing 200 MB in one bucket earns what the same service work earns with no data (0.00490 each).

Tests 7-10 were added because the first mutation report (below) showed no test guarded those rules. Test 11 was added after running
the suite on SN13's own code showed the port lacked the rule (see "SN13's own code" below).

Positive control: `incentive-ci run examples/sn13 --mutate sn13:no_p2p_cap` removes the cap; 6 tests fail (every copier test), exit 1.

## Mutation report: which scoring rules does no test guard?
```
incentive-ci mutants examples/sn13 [--known NAME,...] [--md report.md]
```
Runs the suite once per entry of a catalogue of rule mutations (`incentive_ci/ports/sn13_mutants.py`; each breaks one SN13 rule the way
a careless commit could, and cites the SN13 line). A mutation that no test catches is a **survivor**: a rule a commit could break with
CI still green. Survivors fail the report (exit 1) unless accepted with `--known`. `tests/test_mutants.py` is its positive control (a
mutation that changes nothing must be reported as a survivor).

The first report on the suite above caught **4 of 8**: removing the 30-day age limit, the size^2 / total split, the credibility cut on a
raw-score jump or the S3 cap all left CI green. Tests 7-10 close those gaps; with test 11 and its mutation the report now catches
**9 of 9** (`docs/mutation-report-sn13.md`; CI job `mutation-report` runs it on every push). The same 9 mutations, written as one- or
two-line patches to SN13's own files, are caught by the same tests (`examples/sn13/real/`).

The catalogue can also hold **proposals**: rule changes someone wants to make, reported as the known issues they fix and the tests they
break. `sn13:proposal_unserviced_not_counted` leaves hotkeys with no S3 or OnDemand work out of each bucket's total (they earn 0
anyway). It fixes finding 6 for copies doing no service (honest miner back to 0.00990) and breaks no test, but not for copies doing
1% service (still 0.00545): a griefer keeps the dilution for a little service work. So it is not offered as the fix.

## SN13's own code: the same suite, unmodified scoring
`examples/sn13/real/` runs `examples/sn13/test_incentives.py` on SN13's own classes instead of the port: its validator storage
(`SqliteMemoryValidatorStorage`, the size^2 / total SQL), `DataValueCalculator` and `MinerScorer` (`on_miner_evaluated`,
`get_scores_for_weights`), imported unmodified from data-universe at `588031c`, with only `bittensor` stubbed and the clock fixed.
Third-party code, so it runs only in a sandbox (no network, no home directory, 2 GB cap); the folder's README has the command.

Result (12 Dec 2026, `examples/sn13/real/results/`): **16 passed, 2 xfailed on SN13's own code**, the same outcome for every test; all
63 result rows identical (selected below); raw weights before consensus within 8.2e-8 (float32 tensors). **9 of 9 mutations**, applied
as one- or two-line patches to SN13's own files, are caught by the same tests as on the port; a comment-only patch survives (control).

| case | strategy | hotkeys | port | SN13's own code |
|---|---|---|---|---|
| pure copier x9 | copier | 9 | 0.00000 | 0.00000 |
| pure copier x64 | copier | 64 | 0.00000 | 0.00000 |
| copier x3 + 10% service | copier | 3 | 0.00197 | 0.00197 |
| inflater 4x | inflater | 1 | 0.00553 | 0.00553 |
| sybil split x4 | splitter | 4 | 0.00244 | 0.00244 |
| stale data (31 days) | stale | 1 | 0.00492 | 0.00492 |
| two miners, same bucket | duplicated | 2 | 0.00731 | 0.00731 |
| 4x index jump in the last round | burst | 1 | 0.00959 | 0.00959 |
| S3 10x vs 2x OnDemand | s3_10x | 1 | 0.01207 | 0.01207 |
| one 200 MB bucket vs no data | oversize | 1 | 0.00490 | 0.00490 |
| honest, no copies (reference) | honest | 1 | 0.00990 | 0.00990 |
| honest vs 9 copies, 0% service | honest | 1 | 0.00547 | 0.00547 |
| honest vs 9 copies, 0% service | copier | 9 | 0.00000 | 0.00000 |
| honest vs 9 copies, 1% service | honest | 1 | 0.00545 | 0.00545 |
| honest vs 9 copies, 1% service | copier | 9 | 0.00020 | 0.00020 |

The first run, before the fix, differed in 2 of 20 runs: our inflater and burst strategies listed 200 MB in one bucket, which SN13
refuses to read (128 MB limit, `common/data_v2.py` L57-64), so they earned less on SN13's code (inflater 0.00492, burst 0.00944) than on the
port (0.00553, 0.00959). The port now has the rule, strategies list in buckets of at most 128 MB, and test 11 guards it.
`tests/test_sn13_real_record.py` (in CI, port only) fails if the port drifts from the recorded results.

## Import mode: a subnet's own code, unmodified (bittensor-subnet-template)
`incentive_ci/importmode.py` loads a subnet's scoring file by path with `bittensor` replaced by an offline stub, and takes a validator
method (here `BaseValidatorNeuron.update_scores`) out of its source file with `ast`, so the subnet's own code runs and nothing touches a
wallet, chain or network. `examples/subnet_template/adapter.py` (48 lines) runs opentensor/bittensor-subnet-template at commit
`539b77c` (MIT; fetched by `examples/subnet_template/fetch.sh`, not vendored): its own `get_rewards()` and `update_scores()`, with
each validator sampling its own random miners every step, then Yuma-lite across validators.
The template repository is archived (its last commit marks it superseded by Bittensor 11, and its networking targets SDK v10). Its
reward and score-update functions do not use that networking, so they still run here; it stands for the many subnets that started
from it, and it shows the adapter shape. For SN13's own scoring code see the section above.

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
- **Checked:** the port against SN13's own published test expectations (6 tests); the whole SN13 suite on SN13's own scoring code (same
  outcomes, same shares, raw weights within 8.2e-8; 9 of 9 mutations caught there too); and that the suite fails when a key rule is removed.
- **Not checked yet:** SN13's live validators (defences outside the ported rules, such as S3 validation and OnDemand jobs, are inputs
  here, not modelled); bonds, dividends, liquid alpha and commit-reveal (the incentive step is checked against yuma-simulation's
  Yuma 3, not against a chain).
- **What would confirm it:** (1) a local Subtensor chain (`subtensor-localnet` Docker image, no test TAO needed): register the scripted
  hotkeys, have validators `set_weights` with the weights this tool produced, read incentive from the metagraph after a tempo and compare;
  (2) the SN13 maintainers' answer on finding 6. (Running SN13's own scoring code, once listed here, is done: see above.)
- **Mutation testing checks the tests, not SN13.** A caught mutation shows the suite would notice that rule being removed; it says
  nothing about rules the suite does not exercise.

## Status
Working prototype, `v0.2.0`. Everything listed in "Built during the hackathon" above is done and in CI. Next, before the final
submission (12 January 2027): a run on a chain (testnet or localnet) comparing chain incentive with this tool's prediction; a second
live subnet run on its own scoring code; `init`-generated pull requests to subnets built on the template; a new release with every
number above re-run at that commit. Each will be added to the table above only once it is done.

## Credits
SN13 Data Universe by Macrocosmos (MIT), read for the port and not vendored; its scoring code is executed only by `examples/sn13/real/`,
from a separate checkout, in a sandbox. Yuma Consensus as described in the Bittensor docs.
MIT licence (`LICENSE`).
