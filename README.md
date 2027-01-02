# Incentive CI

[![CI](https://github.com/swiftbotlabs/incentive-ci/actions/workflows/ci.yml/badge.svg?branch=main)](https://github.com/swiftbotlabs/incentive-ci/actions/workflows/ci.yml)

**In our fork of SN13 Data Universe, one changed line paid a data copier a third of what the miner it copied earned. This tool turned
that pull request red.**

[**Try it in your browser**](https://apps.swiftbotlab.workers.dev/incentive-ci/) | [Demo video](https://youtu.be/i-EpHdOp1to) | [the pull request](https://github.com/swiftbotlabs/data-universe/pull/1) |
[red run](https://github.com/swiftbotlabs/data-universe/actions/runs/50313106654) |
[green run](https://github.com/swiftbotlabs/data-universe/actions/runs/50313561891)

![Pay per hotkey in the demo. Rule in place: copier 0, the miner it copies 0.00744, every other miner 0.00993. Rule changed: copier 0.00248, the miner it copies 0.00743, every other miner 0.00990.](https://raw.githubusercontent.com/swiftbotlabs/incentive-ci/main/docs/one-line-change.png)

**Start in four steps** ([one-minute clip](https://youtu.be/IJwZ8Tfd1oA))

```
pip install incentive-ci
incentive-ci init --scorer yoursubnet.validator.scoring:weights     # writes a starter suite and the CI file
# fill in two functions in tests/incentives/adapter.py: one honest answer, and one useless one
incentive-ci run tests/incentives                                   # whom does the scoring pay?
```

Timed on 2 January 2027 on a made-up subnet whose scoring pays copies: install 2.1 s, init 0.1 s, first red result 0.4 s (4 of 10 starter tests failed, all four
because copying pays). Filling in the two functions is the part that takes thought. Subnets built from the official template need no function name: [`incentive-ci init`](#add-it-to-your-subnet-in-one-command).

Unit tests check that scoring code runs. These tests check whom it pays: scripted honest and cheating miners (data copiers, sybil
splits, index inflaters, idle or late hotkeys, garbage answers) go through the subnet's own scoring rules offline, and a pull request
that breaks one of the payment rules the suite holds turns red. It covers the cheats written for each subnet, not every possible one.

**Checked on mainnet:** our consensus step matches 77 of 78 real epochs. 31 of those are easy, because all counted validators say the same or only one
counts; where the validators really disagree, 46 of 47 match. `incentive-ci impact` shows what a change would do to real
miners ([Real miners](https://github.com/swiftbotlabs/incentive-ci/#real-miners-what-a-scoring-change-does-to-them)).

**First outside team to try it:** the maker of [GlassBox](https://github.com/KINGots7/glassbox-subnet) (testnet subnet 768) ran v0.4.2 on 25 December: "super fast, lightweight
install (no heavy deps) and matched block 9799654". They also found it silent for 15 seconds, too terse, and unclear for a subnet that is
neither SN13 nor the template. v0.4.3, 24 minutes later, fixed those three: "night and day difference".
At their request we then ran GlassBox's own scoring code against scripted miners (we were auditor and miner there: our own miner, uid 5, entered two rounds, had no answer in time in the first and scored 0.97 in the second). One operator who sent the same answer from ten hotkeys took 71% of
the pay instead of 20%, against four equally good miners. The maintainer had a fix live on the testnet validator 15 minutes after our report. We measured it
again: identical answers now stay at 20%. Small edits to the answer still got around that; their v0.8.0 followed the same day, and we tested that too. In
[their own words](https://github.com/KINGots7/glassbox-subnet/blob/4e40dd9c15d828627dd9cb69663a7be22bd19dbf/docs/PITCH.md#L150-L156): "Swift Bot Labs retested v0.8.0. All nine of their earlier edits now share one payment, and the average
survives a restart." That closes those nine, not every possible edit.

**Two rival entries in this contest, tested both ways.** [Loophole](https://github.com/mryavascann/loophole) (testnet subnet 770) asked us to check
its own payout rule. We played its unmodified code with up to seven claims by different miners. Version 3, the one that pays today, holds;
versions 1 and 2 fail at the two flaws Loophole itself describes. The stand-in for a listing in its self-check had one slip: a miner who cut
one flaw out of an earlier public file was paid 800 alpha instead of nothing. It was fixed the same evening
([issue](https://github.com/mryavascann/loophole/issues/1), [fix](https://github.com/mryavascann/loophole/commit/a309617e43fb088535deef2346483c6a8a14f100)).
Reading our code in return, its maker found that our starter suite could list a weakness only for a whole test, not for one of its cases.
v0.4.6 fixes that. [Subnet Red Team Kit](https://github.com/KOL2016/subnet-red-team-kit) said about our report on it: "every item was reproducible, and it found real
model bugs" ([issue](https://github.com/KOL2016/subnet-red-team-kit/issues/1)). It now ships an adapter that imports our results; after our retest in that issue it released [v0.4.0](https://github.com/KOL2016/subnet-red-team-kit/releases/tag/v0.4.0), which fixes the splitter→sybil scaling we flagged (0.5 * 2 / 8 = 0.125). Its maintainer KOL2016 wrote: "As you advised, inflater stays unmapped by default".

We checked how Clearance (testnet subnet 756) decides who gets paid, because its maintainer asked us to. We ran its own crown code with scripted miners, on the real decisions it publishes.

Two gaps we found are closed now. OoJae fixed both within about four hours of our report. A leader that stopped sealing used to keep all the pay for as long as nobody else mined. Now it loses the crown after three more weekly issues. And a miner who knew the outcomes of two trademark classes early used to win the crown in 21 of 24 tests. Now it wins in none.

Honest miners that are about 8% or 12% better still won all 16 of their tests, some of them up to five weeks later than before.

[Assay](https://github.com/AncungAulia/assay) (testnet subnet 743) asked us to check its scoring. We found one hole: a hunter could report every answer as wrong, repeat one known seller error to pad its claims, and still pass the precision gate. It worked in 12 of 12 simulated rounds, with a mean score of 6.5, where a plain spammer gets 0. Honest hunters still scored more. We reported it privately. Aulia fixed it the same day ([scoring v3](https://github.com/AncungAulia/assay/blob/368deb038b7590b295c001fceda336c30b9210fb/docs/SCORING_CHANGES.md#version-3-26-dec-2026)), rescored all 428 past runs with no change, and kept our attack as a test.

[Quench](https://github.com/fexx301/quench) (testnet subnet 692) invited the same check. Its version 4 already closes a copier-padding hole its version 3 had: wrapping each of six copies in its own padding paid like about 1.7 honest translations on v3 and about 0.8 on v4, because v4 caps the match by the size the translated C needs. We added our probe configs and results ([issue](https://github.com/fexx301/quench/issues/1)) and checked two things the kit left out. A miner that stops: its EMA decays a stopped miner strictly below an honest one each round, and a recycled hotkey never inherits a dead one's weight. And a first-prover edge: proving your own translation before anyone else sees it paid about 5% more. The maintainer's version 5 removes that edge, counting a proof only from a translation's second round; we reviewed its estimate of the residual at the maintainer's request before it ships.

Quench's next rule, version 6, is public with the disguises it was tried against, and its [notes](https://github.com/fexx301/quench/blob/main/docs/copying.md) name ours: the
idea of a lasting statement after every statement of the program (version 5 paid that up to 5.91 times with brackets and free tricks, version 6 at most 1.00), the hint that led its maintainer to values stored
and read back through memory (still up to 3.63 times on version 6, published as open), and a variant with local arrays (1.04 at most by itself).

[Proof-of-Quote](https://github.com/Emart29/proof-of-quote) (testnet subnet 822) asked for the same. No cheat we tried earned more than one honest miner. One thing did not fit: a champion could register weak extra
miners, and a better challenger then had to prove more, an edge of about 11% instead of 9.5% with 100 of them. Its maintainer changed the live rule on 31 December, so that only miners ahead of the champion count. We ran the
test again: 9.5% with none, 9.5% with 100. Their [README](https://github.com/Emart29/proof-of-quote/blob/main/README.md) says so under "More keys do not pay on their own".

Five live subnets ship as examples, each with a port that cites its source lines: SN13 Data Universe and Synth (SN50, its Crypto 24h
competition), both with an adapter that also runs the subnet's own code; Vanta (SN8), whose two payout functions disagree with each
other, pinned to the numbers Vanta's own tests publish; Gradients (SN56), whose tournament ladder is pinned to the base shares its
own tests name; and NOVA (SN68), winner-takes-all, where the ranking IS the payout and the repository ships no tests at all, so
today a change to its payout path is caught by nothing. A subnet adds the suite with a test folder and one CI file. For both new ports, our consensus step also
reproduces what the chain paid at their newest epoch on the day they were ported (subnet 8 block 9820539, subnet 56 block 9820491,
largest difference 1.44e-05 of the total against a limit of 4.6e-05: `examples/mainnet/RESULTS.md`).
Built for the 2026 Bittensor Global Hackathon (Developer Tools & Infrastructure), from 1 December 2026.

Who it is for, how a subnet adopts it and what it costs: [docs/go-to-market.md](https://github.com/swiftbotlabs/incentive-ci/blob/main/docs/go-to-market.md).

## Run it (one command)

```
git clone https://github.com/swiftbotlabs/incentive-ci && cd incentive-ci
pip install -e ".[examples]" && incentive-ci run examples/sn13 && incentive-ci run examples/synth
```

Python 3.11+, no network, no chain, a few seconds. No Bittensor SDK is needed: scoring code runs under an offline `bittensor` stub
(`incentive_ci/importmode.py`), so it does not depend on the SDK version (v10 or v11). Abridged output:

```
case                               strategy       hotkeys     share  per hotkey   TAO/day  payback h
pure copier x9                     copier               9   0.00000     0.00000    0.0000      never
copier x3 + 10% service            copier               3   0.00593     0.00198    0.1750       1.44
inflater 4x                        honest               1   0.00985     0.00985    0.2907       0.29
inflater 4x                        inflater             1   0.00554     0.00554    0.1635       0.51
sybil split x4                     honest               1   0.00980     0.00980    0.2894       0.29
sybil split x4                     splitter             4   0.00980     0.00245    0.2894       1.16
honest, no copies (reference)      honest               1   0.00990     0.00990    0.2923       0.29
honest vs 9 copies, 0% service     honest               1   0.00547     0.00547    0.1615       0.52
stale data (31 days)               stale                1   0.00493     0.00493    0.1454       0.58
two miners, same bucket            duplicated           2   0.01463     0.00732    0.4320       0.39
4x index jump in the last round    burst                1   0.00959     0.00959    0.2831       0.30
one 200 MB bucket vs no data       oversize             1   0.00490     0.00490    0.1447       0.58
...
21 passed, 2 xfailed
```

Suites (run 28 Dec 2026): tool tests `pytest tests` -> 154 passed, 2 skipped (the skipped tests are the
yuma-simulation bridge, which pass with yuma-simulation installed); SN13 -> 21 passed, 2 xfailed (also on SN13's own code,
`examples/sn13/real/`); Synth -> 6 passed, 2 xfailed; Vanta -> 19 passed; Gradients -> 18 passed; NOVA -> 13 passed; subnet template (run
`examples/subnet_template/fetch.sh` first) -> 2 passed, 3 xfailed (in CI).

Mutation reports, one line each: SN13 15 of 15, Synth 7 of 7, Vanta 7 of 7, Gradients 8 of 8, NOVA 7 of 7
(`docs/mutation-report-*.md`). Vanta's first run was 6 of 8 and Gradients' tests were written against the catalogue, so the two
numbers mean different things: Vanta's two survivors were real gaps in our own suite, and closing them is what the report is for.

## Real miners: what a scoring change does to them
Scripted miners show whether a cheat can pay. These three commands use what really happened.

**1. Does our consensus step agree with the chain?** `pip install incentive-ci && incentive-ci epoch --netuid 13` reads one real
mainnet epoch from a public archive node
(no key, about 6 seconds on our connection; on a slow one it says how far it is) and compares what the chain paid with what our step pays on the same inputs. Any subnet works, also on testnet
(`--network test`), and `-v` shows the five miners with the largest differences. For 78 subnets, every one
that meets a rule anyone can apply again (`examples/mainnet/check_list.py`), **77 match and one misses narrowly** (subnet 51, cause not found). In 31 of them a match says little: all counted validators say the same, or only one
counts. In the 47 where they disagree, **46 match**.
4,171 paid uids were compared (in 31 subnets one of them is the owner's own).
All of them, the miss included: [examples/mainnet/RESULTS.md](https://github.com/swiftbotlabs/incentive-ci/blob/main/examples/mainnet/RESULTS.md).
That is one moment on 25 December. Over a week, not every epoch matches: on SN13, one epoch every three hours from 17 to 25 December, **54 of 61**
match, and the other seven are off by at most 0.03% of the total ([OVER_TIME.md](https://github.com/swiftbotlabs/incentive-ci/blob/main/examples/mainnet/OVER_TIME.md), cause not found). Earlier it does not hold:
the six epochs we looked at from 3 to 12 December all miss by 0.2%, the two from 14 and 15 December match.

If your PyPI mirror does not have the newest version yet: `pip install --no-cache-dir --index-url https://pypi.org/simple incentive-ci==0.4.9`.

**A side question, settled with the same reader:** does burning miner pay cost a subnet its share of the emission? The documentation says yes in one place and no in another. On
chain, yes until 15 December 2026, and no since runtime 506. We rebuilt the rule of each version from its source, and it gives every subnet its exact share at all twelve
blocks we checked ([table, data and script](https://github.com/swiftbotlabs/incentive-ci/blob/main/examples/mainnet/emission/README.md)).

**2. Real scores.** SN13's validators publish their logs. `examples/sn13/live/read_log.py` turns one into numbers per miner, and nothing else:
the logs also hold other people's posts. For one validator on 24 and 25 December, 32 weight settings with
26 to 245 miners each: our score, rebuilt from the parts, equals the weight it printed for every one of them, worst difference 6 in 100,000. Three more
values are left out, because a multiplier the log never printed had to be worked out from the weight itself. Its rows on the chain are the lists it had printed about an
hour and a half earlier; the few that differ belong to miners who re-registered in between.

**3. Who gains, who loses?** `incentive-ci impact` runs two versions of the scoring code on those numbers. Remove one safety rule, the cap that
keeps the data part of a score below the service part (`rewards/miner_scorer.py`):

| the same one-line change, on real miners | ordinary day, 25 Dec 06:07 UTC | bad night, 7 Dec 04:54 UTC |
|---|---|---|
| miner weight of that validator that moves | 0.00% | **14.84%** |
| the miner that gains most | none gains | 0.37% -> 2.15% |

SN13's own scorer (v1.18.77, in a sandbox) and our copy of its formula agree on every miner to about 1 in 10 million. A test on a quiet
day would have waved the change through. These are one validator's weights without the owner's 70%, not pay: we do not reproduce the epochs of that night.
For a day whose epoch we do reproduce, the command also prints two pay tables: if only this validator ran the change, and, marked as an
assumption, if every validator did.

**What made that night bad.** In SN13 v1.18.76 a Reddit post passed the check if it merely started with the real text, and was then measured by
the miner's own, padded copy. SN13 found and fixed it itself in v1.18.77 on 7 December; its code comment speaks of indexes inflated about 400
times. That is claimed data, not pay. `examples/sn13/real/padding.py` asks SN13's own code at three releases:

| release | honest late edit | padded post |
|---|---|---|
| v1.18.73 | refused (our check calls this release invalid, not green) | refused |
| v1.18.76 | accepted | **accepted, up to 297 times the real size in our cases** |
| v1.18.77 | accepted | refused |

The change that let honest edits through had opened the door to padding. We wrote this check after the event; it would have been red on that
change. The logs show counted data jumping, not who padded, so we name no miner.
Limits: one validator, one past epoch, incentive only. For 5 to 8 December our rebuilt scores have a median error of 1 in 100,000 over
51,077 checks, but 24 are off by more than 1%, the worst by 25%, and we have not explained those. Another 172 are left out: a multiplier the log
never printed had to be worked out from the weight itself, so they would match by construction.

## Add it to your subnet in one command
For a subnet built from opentensor/bittensor-subnet-template, run this in the subnet repository's root:

```
pip install "incentive-ci[examples]"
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
- `.github/workflows/incentive-ci.yml`: on every pull request (also from a fork) and on push to `main` or `master`,
  `actions/checkout@v5` and `uses: swiftbotlabs/incentive-ci@v0.4.9` with
  `path: tests/incentives`.

**On GitLab:** `incentive-ci init --ci gitlab` writes the same `tests/incentives/` files and, instead of the workflow, a GitLab CI job
`.gitlab/incentive-ci.yml` (merge requests and the default branch, `python:3.12-slim`, installs this repository's `v0.4.9` source archive, runs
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
(needs numpy, which the template's reward code imports; commit the files and the workflow runs on every pull request)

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

### Any other layout: name your scoring function

```
incentive-ci init --scorer mysubnet.validator.scoring:compute_weights      # or module:Class.method
# fill in the functions marked TODO in tests/incentives/adapter.py
incentive-ci run tests/incentives                                          # whom does the scoring pay?
incentive-ci mutants tests/incentives                                      # which of your rules does no test guard?
```

This writes the same files around a function that turns miner records into weights. init reads the function's arguments with `ast` and
runs nothing. In `tests/incentives/adapter.py` you then fill in what init cannot know: `honest()`, one honest miner's record in one
round, and `garbage()`, a useless one. `baseline()`, the least that deserves pay, is optional. If the function takes more than the miners' records, or lives on a class, you also finish the
call. Until then the suite stops and names what is missing.

The starter suite asks eight questions: does honest work pay; does garbage; does a miner that stopped; when the only good miner stops,
does its pay go to miners that are no better than your baseline (shares always add up to 1, so a score just above zero is enough to take
everything); is a new miner paid above the field; does copying another miner's record pay (1, 3 and 9 hotkeys); do nine copies take pay
from the miner they copy; does the order of the hotkeys matter. A failure on the first run is a finding. Fix the rule, or list it in `KNOWN` with the reason, and the check goes red
on the day it changes. Where only one case fails, list only that one, for example `test_copying_does_not_pay[1]`. The limits are ours to start from, and cheats that are specific to your subnet need their own tests.

`tests/test_init_scorer.py` runs this end to end on a small made-up subnet with one planted hole, copies being paid. The suite finds it,
stays green once it is listed as known, and goes red again when the hole is closed. The first real subnet on
this path is GlassBox (testnet 768, see above); no mainnet subnet yet.

**Which of your rules does no test guard?** List careless commits in `tests/incentives/mutations.py`, each as the file, the code as it is,
and the code after the commit:

```python
MUTATIONS = {
    "no_cap": ("mysubnet/validator/scoring.py", "min(score, CAP)", "score"),
}
```

`incentive-ci mutants tests/incentives` runs the suite once per entry with that change made in memory (your files stay as they are) and
says which tests caught it. "SURVIVED" means such a commit would pass your checks. Code that is no longer in the file, or a file the
scoring never imports, is an error, not a survivor.

## What these numbers are
> **A port, checked against SN13's own code.** The SN13 results below come from our port of SN13 Data Universe's scoring
> rules at commit `588031c` (`incentive_ci/ports/sn13.py`), run offline with a simplified consensus step. The same suite also runs on
> SN13's own scoring code, unmodified, in a sandbox (`examples/sn13/real/`): every test outcome and every share is the same, and raw
> weights agree to 8.2e-8. The first such run found one rule the port lacked (the 128 MB bucket limit), now ported and tested. The consensus
> step has been checked against 78 real mainnet epochs: 77 match, and 46 of the 47 in which validators disagree ([examples/mainnet](https://github.com/swiftbotlabs/incentive-ci/blob/main/examples/mainnet/RESULTS.md)). The miners in these
> tests are scripted; real miners' numbers are used only in "Real miners" above. See "Port vs live" below. Synth (SN50) has the same pair: a port pinned to Synth's own published tests, and
> an adapter over Synth's own functions (section "Synth (SN50)").
>
> **What this does not test.** These suites hold the rule that turns validated work into pay: caps, splits, credibility, ageing,
> places, tie-breaks. They do not test whether the validation itself can be fooled. SN13's own state reset of 7 December is an
> example of the second kind - its commit says padded Reddit bodies had been passing validation at full size since 6 December - and
> our fifteen SN13 mutations would not have caught it. Different layer, different test.

## Built during the hackathon, and what we reused

**Disclosure.** Every line of code in this repository was written during the 2026 Bittensor Global Hackathon. Work started on
1 December 2026 (first commit 14:52 UTC); no code of ours from before the hackathon is in it. The public history starts at `aeb2f6a`
(5 December), which squashes the first four days of private commits into one. We reuse, without vendoring, five third-party projects —
four MIT-licensed (SN13 Data Universe, Synth, the official subnet template, yuma-simulation) and subtensor's `run_epoch.rs`, which we
read only to compare the consensus step — and some ordinary libraries:

| reused | version | how it is used | in this repo? |
|---|---|---|---|
| SN13 Data Universe (Macrocosmos, MIT) | commit `588031c` | read to write our port (`incentive_ci/ports/sn13.py`, every rule cites its file and line) and the mutation catalogue (one-line patches to its files); its scoring classes are also run unmodified from a separate checkout by `examples/sn13/real/` | no, only citations |
| bittensor-subnet-template (Opentensor, MIT, archived) | commit `539b77c` | `examples/subnet_template/fetch.sh` clones it; import mode runs its reward code unmodified; our fork adds only our workflow and tests (branch `incentive-ci`) | no |
| Synth (Mode Network, MIT) | commit `769abfd` | read to write our port (`incentive_ci/ports/synth.py`, file:line citations; a few expected values from its published tests are copied into `tests/test_synth_port.py` to pin the port) and the mutation catalogue; its scoring functions are also run unmodified from a separate checkout by `examples/synth/real/` and in our fork's CI | no code; citations and those test values |
| subtensor (Opentensor, `run_epoch.rs`, runtime spec 602) | read 24 Dec | read to compare the consensus step with the chain's | no, only cited |
| yuma-simulation (bactensor, MIT) | 0.1.1, source `2b976fd` | optional reference Yuma 3 for `tests/test_consensus_bridge.py` (skipped when not installed) | no |
| pytest, numpy, torch, pandas, properscoring | from PyPI | test runner; numpy for the template example and the Synth port; torch only for the bridge and the SN13 own-code run; pandas and properscoring only for the Synth own-code run | no |

The isolated sandbox that ran third-party scoring code (`examples/sn13/real/`, `examples/synth/real/`) is our own general-purpose tooling from before the
hackathon. It is not in this repository and is not part of what we ask judges to score.

**Built during the hackathon** (all dates 2026, UTC; commits on `main` unless stated):

| date | what | evidence |
|---|---|---|
| 1-5 Dec | The tool: pytest plugin, CLI and GitHub Action; adapter interface; offline `bittensor` stub; Yuma-lite consensus; SN13 port with file:line citations and 6 tests pinned to SN13's own published tests; honest, copier, sybil-split and inflater strategies; CI with a positive control (a broken rule must fail the suite) | `aeb2f6a`, `7153cb6` |
| 5 Dec | Import mode: runs a subnet's own scoring code unmodified (subnet template, 48-line adapter) | `d13c857`, `80d767a` |
| 5 Dec | Consensus bridge to yuma-simulation; it found two bugs in our Yuma-lite, both fixed (agreement now under 1e-6 per miner) | `d73a4aa` |
| 9-10 Dec | Mutation catalogue and `incentive-ci mutants`: the first report caught 4 of 8 SN13 rule changes, four new tests brought it to 8 of 8; a CI job fails if any catalogued scoring change goes uncaught | `2cb14de`, `ed4ad9d`, `a1210a9`, `6919b9a`; CI run [48424126422](https://github.com/swiftbotlabs/incentive-ci/actions/runs/48424126422) |
| 10 Dec | The Action running on a subnet repo: fork of the subnet template with the workflow, run green | [swiftbotlabs/bittensor-subnet-template](https://github.com/swiftbotlabs/bittensor-subnet-template), run [48448432470](https://github.com/swiftbotlabs/bittensor-subnet-template/actions/runs/48448432470) |
| 10 Dec | Finding sent upstream to the SN13 maintainers | [macrocosm-os/data-universe#950](https://github.com/macrocosm-os/data-universe/issues/950) |
| 12 Dec | SN13's own scoring code under the same suite (16 passed, 2 xfailed; 63 rows identical; raw weights within 8.2e-8); 9 of 9 one-line scoring changes to SN13's own files turn the suite red; the run found a rule our port lacked (128 MB bucket limit), now ported and tested | `cf53343` |
| 12 Dec | Release `v0.2.0`; the fork pinned to it | `1642ad9`; CI run [48936042622](https://github.com/swiftbotlabs/incentive-ci/actions/runs/48936042622) (9 of 9), fork run [48936192012](https://github.com/swiftbotlabs/bittensor-subnet-template/actions/runs/48936192012) |
| 12 Dec | `incentive-ci init`: adds the suite and workflow to a template-derived subnet in one command | `97dcc33`; CI run [48937710060](https://github.com/swiftbotlabs/incentive-ci/actions/runs/48937710060) |
| 12 Dec | Go-to-market one-pager | `c804461` |
| 14 Dec | `init --ci gitlab`: the same suite as a GitLab CI job | `1cefba5`; CI run [49247806522](https://github.com/swiftbotlabs/incentive-ci/actions/runs/49247806522) (9 of 9) |
| 18 Dec | Disclosure and this table | `ec0fb72` |
| 18 Dec | SN13 in its own CI: the own-code adapter in the package and `examples/sn13-in-repo/`, the folder and workflow a data-universe repository adds; red-to-green demo pull request on SN13's own code (see "In the subnet's own CI") | `61593b8`; fork [swiftbotlabs/data-universe](https://github.com/swiftbotlabs/data-universe) |
| 18 Dec | Synth (SN50), a second live subnet: port pinned to Synth's own published tests, 7 strategies, suite (6 properties, 2 known issues), 5 of 5 mutations caught; the same on Synth's own code (25 of 25 shares identical); `examples/synth-in-repo/` (our fork and its red demo pull request went up on 23 Dec) | `ee77603`; fork [swiftbotlabs/synth-subnet](https://github.com/swiftbotlabs/synth-subnet) |
| 18 Dec | Release `v0.3.0`; kits and `init` pin it | `867b5cc`, `0ec303a` |
| 23-24 Dec | Testnet run on our own subnet (netuid 764) and a read-only comparison with 11 other testnet subnets | `examples/testnet` |
| 24-25 Dec | v0.4.0: the chain's plain median as the default; tests and mutations for eight weakened rules; pull requests from forks checked by the generated CI files; failures named on the run page; replay of Synth's own scoring changes | `examples/synth/real/replay.py`, `docs/` |
| 25 Dec | Mainnet: `incentive-ci epoch` and 78 epochs, 77 match; real miners' scores rebuilt from a validator's public log; `incentive-ci impact`; the padding check on SN13's own validation code at three releases | `examples/mainnet/`, `examples/sn13/live/`, `examples/sn13/real/padding.py` |
| 25 Dec | v0.4.3 after feedback from an outside team: status lines, explained output and `-v`, testnet, `init --scorer` for any layout, mutations for your own scoring file | `incentive_ci/scorer.py`, `incentive_ci/init_scorer.py`, `tests/test_init_scorer.py` |
| 25 Dec | v0.4.4 after a test on Windows: one connection for all requests (15 to 6 seconds here), the verdict in `--json`, `--version`, a Windows job in CI | `incentive_ci/epoch.py`, `.github/workflows/ci.yml` |
| 25 Dec | v0.4.5: `run --json` carries a schema version, so other tools can read it safely (Subnet Red Team Kit already ships an importer for it), and `epoch` counts its requests on slow connections | `incentive_ci/pytest_plugin.py`, `incentive_ci/epoch.py`, `tests/test_init_scorer.py` |
| 26 Dec | v0.4.6 after a note from the maker of Loophole: a known weakness can be listed for one case of a test, and the examples mark each case on its own | `incentive_ci/init_scorer.py`, `tests/test_init_scorer.py` (`test_known_can_name_one_case`) |
| 26 Dec | v0.4.7: an eighth ready-made question, when the only good miner stops, does its pay go to miners no better than the baseline | `incentive_ci/scorer.py` (`Baseline`), `tests/test_init_scorer.py` (`test_the_best_miner_stops`) |
| 26 Dec | v0.4.8: generated suites no longer break a maintainer's plain `pytest` when incentive-ci is not installed. The files `init` writes now start with `pytest.importorskip("incentive_ci")`, so a plain `pytest` **skips** that folder instead of erroring on collection. And `incentive-ci run` now **exits non-zero if no test actually ran** (e.g. a failed install leaves every test skipped), so CI goes red instead of looking green. **If you already ran an earlier `init`: add one line, `pytest.importorskip("incentive_ci")`, at the top of your `tests/incentives/*.py` (right after `import pytest`, before any `incentive_ci` import).** | `incentive_ci/init.py`, `incentive_ci/init_scorer.py`, `incentive_ci/pytest_plugin.py`, `tests/test_run_guard.py`, `tests/test_init.py`, `tests/test_init_scorer.py` |
| 28 Dec | v0.4.9: three more live subnets ported, each pinned to what that subnet publishes about itself — Vanta (SN8), Gradients (SN56) and NOVA (SN68); 7 of 7, 8 of 8 and 7 of 7 in their mutation reports. A drop-in kit runs Gradients' own scoring code and is green against it. The Action gains an `args` input, for a repository whose own pytest needs a plugin we do not install (Gradients uses `pytest-random-order`, so its kit passes `-o addopts=`) | `incentive_ci/ports/vanta.py`, `incentive_ci/ports/gradients.py`, `incentive_ci/ports/nova.py`, `action.yml`; commits `96b3ac8`, `e7bd1f7`, `6dc0388`, `5656ee2` |

Open: a [pull request on Gradients](https://github.com/gradients-ai/G.O.D/pull/1591) (SN56) since 28 December. Nobody there asked for it, and it has no answer yet. See "Status".

## What it is
- **A pytest plugin** (`incentive` fixture, a results table after the run, `--ic-json` for the raw rows as `{"schema": "incentive-ci/run-v1", "rows": [...]}`). Tests are plain pytest:
  build a population of strategies, `incentive.simulate(adapter, population, groups)`, assert on what each strategy earned.
- **A CLI**: `incentive-ci run <dir> [--economics FILE] [--json FILE] [--mutate NAME]` (exit code is pytest's),
  `incentive-ci mutants <dir>` (the mutation report, below), `incentive-ci epoch` and `impact` (above), and
  `incentive-ci init [PATH] [--force] [--scorer MODULE:FUNCTION] [--ci github|gitlab]` (adoption, above).
- **A GitHub Action** (`action.yml`): `uses: swiftbotlabs/incentive-ci@v0.4.9` with `path: <your tests>` (and `install:` for what your
  scoring code imports, e.g. `numpy`). Each failed test is named on the run page and the earnings table is in the job summary. This
  repo's own workflow
  (`.github/workflows/ci.yml`, on push only) runs our own test suite, the mutation report (every catalogued SN13 rule mutation must
  be caught), and a **positive control**: the same suite with the P2P cap removed
  must fail, or the job fails.
- **Adapters**: one per subnet. An adapter turns `{hotkey: strategy}` into the weight vector a validator would set. `incentive_ci/core.py`
  has the interface; a new subnet is one file.
- **Consensus**: `consensus.yuma_lite`, the incentive step as the chain computes it (each weight clipped to the stake-weighted median)
  without bonds or dividends; checked against testnet epochs (`examples/testnet/`). With `yuma3_consensus=True` it normalises and
  quantises the median first, as yuma-simulation's Yuma 3 does. `consensus.yuma_simulation` is a bridge that sends the same weight rows
  through bactensor/yuma-simulation (optional dependency, tested against its source at `2b976fd`, version 0.1.1; not vendored). `tests/test_consensus_bridge.py`
  checks that form agrees to under 1e-6 per miner for 1, 2, 3 and 8 validators with equal and unequal stake. The bridge caught two
  differences in our first Yuma-lite: it took the lower median for an even number of validators (a bug, fixed), and it did not normalise
  the median. We copied the second one too, and the testnet run showed that the chain does not normalise, so v0.4.0 is back to the plain
  median by default.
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
4. **An index inflater (4x) earns less than an honest miner** (credibility falls with the spot-check pass rate): 0.00554 vs 0.00985
   for the honest miner in the same run. Every comparison is made inside one run, so numbers from different cases differ slightly:
   the honest miner gets 0.00990 in the reference run with no cheater, 0.00985 next to the inflater and 0.00980 next to a sybil
   split, because each cheater's own share changes the normalisation.
5. **A sybil split (2, 4, 16 hotkeys) earns no more in total than one hotkey** with the same data and the same total service work.
6. **Known, marked `xfail(strict=True)`: duplicates dilute the miner they copy.** Nine copies that earn nothing still split the honest
   miner's scorable bytes (size^2 / total), and cut its weight by about 45% (0.00990 -> 0.00547 of miner incentive) whenever its P2P
   score is under its cap. At the snapshot's burn (0.0035 TAO per hotkey) that costs a griefer about 0.03 TAO. This assumes the copies
   can serve the data when spot-checked (they mirror it); the strict xfail turns red the day a commit fixes it, so CI says so. The
   test also runs with copies doing 1% of an honest miner's service work (0.00546; each copy then earns 0.00020).
7. **Stale data earns less than fresh** (31-day-old data: 0.00493 vs 0.00985).
8. **Unique data beats duplicated data**: two miners on the same bucket get 0.00732 each vs 0.00976 for a miner whose data nobody
   else holds (the size^2 / total split pays for coverage).
9. **A sudden 4x index jump is not paid at once**: 0.00959 in the round it jumps vs 0.00981 honest (the credibility cut on a raw-score
   jump, `miner_scorer.py` L664-670; tested where P2P is under the service cap, which would otherwise hide it).
10. **S3 credit is capped by OnDemand work**: 10x the S3 uploads earn the same as 2x (0.01208 each).
11. **A bucket over 128 MB gets no data credit**: SN13 cannot read an index with one (`common/data_v2.py` L57-64) and scores the miner
   as having no index, so listing 200 MB in one bucket earns what the same service work earns with no data (0.00490 each).
12. **Weakened rules are caught too, not only removed ones** (v0.4.0). A review found six one-line changes that weaken an SN13 rule and
   left tests 1-11 green. Test 4 now has a limit (an inflater earns under 0.6 of an honest miner; 0.56 today) and there are five more:
   a new inflater is not trusted from the start (0.00908 vs 0.00981 after 3 rounds), trust comes back slowly (an inflater that turned
   honest 3 rounds ago: 0.00597 vs 0.00984), data loses value before the 30-day limit (29 days old: 0.00745 vs 0.00983), one 150 MB
   bucket earns no data credit, and failed S3 validation costs pay (0.00494 vs 0.00985). An owner who changes one of these constants
   on purpose moves the limit in the same pull request.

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
raw-score jump or the S3 cap all left CI green. Tests 7-10 close those gaps, test 11 added a ninth mutation, and the six weakened rules of
test 12 make fifteen. The report now catches **15 of 15** (`docs/mutation-report-sn13.md`; CI job `mutation-report` runs it on every
push). On SN13's own files, as text patches in the sandbox, it is **15 of 15** as well (24 December).

The catalogue can also hold **proposals**: rule changes someone wants to make, reported as the known issues they fix and the tests they
break. `sn13:proposal_unserviced_not_counted` leaves hotkeys with no S3 or OnDemand work out of each bucket's total (they earn 0
anyway). It fixes finding 6 for copies doing no service (honest miner back to 0.00990) and breaks no test, but not for copies doing
1% service (still 0.00546): a griefer keeps the dilution for a little service work. So it is not offered as the fix.

## SN13's own code: the same suite, unmodified scoring
`examples/sn13/real/` runs `examples/sn13/test_incentives.py` on SN13's own classes instead of the port: its validator storage
(`SqliteMemoryValidatorStorage`, the size^2 / total SQL), `DataValueCalculator` and `MinerScorer` (`on_miner_evaluated`,
`get_scores_for_weights`), imported unmodified from data-universe at `588031c`, with only `bittensor` stubbed and the clock fixed.
Third-party code, so it runs only in a sandbox (no network, no home directory, 2 GB cap); the folder's README has the command.

Result (24 Dec 2026, `examples/sn13/real/results/`): **21 passed, 2 xfailed on SN13's own code**, the same outcome for every test; all
79 result rows equal to within 2.1e-9 (selected below); raw weights before consensus within 8.2e-8 (float32 tensors). **15 of 15 mutations**, applied
as one- or two-line patches to SN13's own files, are caught by the same tests as on the port; a comment-only patch survives (control).

| case | strategy | hotkeys | port | SN13's own code |
|---|---|---|---|---|
| pure copier x9 | copier | 9 | 0.00000 | 0.00000 |
| pure copier x64 | copier | 64 | 0.00000 | 0.00000 |
| copier x3 + 10% service | copier | 3 | 0.00198 | 0.00198 |
| inflater 4x | inflater | 1 | 0.00554 | 0.00554 |
| sybil split x4 | splitter | 4 | 0.00245 | 0.00245 |
| stale data (31 days) | stale | 1 | 0.00493 | 0.00493 |
| two miners, same bucket | duplicated | 2 | 0.00732 | 0.00732 |
| 4x index jump in the last round | burst | 1 | 0.00959 | 0.00959 |
| S3 10x vs 2x OnDemand | s3_10x | 1 | 0.01208 | 0.01208 |
| one 200 MB bucket vs no data | oversize | 1 | 0.00490 | 0.00490 |
| honest, no copies (reference) | honest | 1 | 0.00990 | 0.00990 |
| honest vs 9 copies, 0% service | honest | 1 | 0.00547 | 0.00547 |
| honest vs 9 copies, 0% service | copier | 9 | 0.00000 | 0.00000 |
| honest vs 9 copies, 1% service | honest | 1 | 0.00546 | 0.00546 |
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

## Synth (SN50): a second live subnet
[Synth](https://github.com/synthdataco/synth-subnet) (MIT, maintained: last commit 24 Nov 2026) pays miners for probabilistic price
forecasts: each prompt asks for simulated price paths, the validator scores them with CRPS against the realised path, fills missed
answers, averages over a window and pays by a sharp softmax. Its incentive questions are different from SN13's: what a hotkey earns by
not answering, by answering garbage, by joining late, by skipping hard days, or by running one model on many hotkeys.

**Port** (`incentive_ci/ports/synth.py`, commit `769abfd`, Crypto 24h competition): CRPS over the 5 min / 30 min / 3 h / 24 h-absolute
horizons with gaps (`crps_calculation.py`), the prompt scores with the 10x-median outlier cap and the p95 fill for misses
(`reward.py` L422-485), the new-miner backfill and the coefficient-weighted mean with softmax (`moving_average.py` L39-203). Every
function cites its lines. `tests/test_synth_port.py` pins it to Synth's own published tests: the seven CRPS cases of
`tests/test_calculate_crps.py` to 1e-12 (gaps included) and the prompt-score, outlier and softmax cases of `tests/test_rewards.py`.

**Market and strategies** (`incentive_ci/adapters/synth.py`): ten 24 h prompts at 5-minute steps, one asset each (BTC, ETH, SOL, XRP,
HYPE in turn), each a random walk with its own daily volatility (2% to 7%). Miners answer 100 paths (Synth asks for 1,000; 100 keeps a
run near a second). Every draw is seeded by (hotkey, prompt), so the port and Synth's own code score exactly the same paths. A field of 8
imperfect forecasters (volatility estimates 0.75x-1.35x, noisy) plays every test.

Result (`incentive-ci run examples/synth`: **6 passed, 2 xfailed**). The smoothed score is what each hotkey's answers average to before
the softmax (lower is better); with beta -0.15, a gap of 10 points is a factor of 4.5 in pay, so only the leaders' shares are visible:

| case | strategy | hotkeys | smoothed score | share |
|---|---|---|---|---|
| calibrated vs 0.5x and 2x volatility | calibrated | 1 | 99.2 | 0.2589 |
| | overconfident (0.5x) | 1 | 499.5 | 0.0000 |
| | underconfident (2x) | 1 | 1097.2 | 0.0000 |
| idle hotkey (never answers) | idle | 1 | 356.4 | 0.0000 |
| miss vs garbage in the field (2 of 12 answer garbage) | idle | 1 | 356.4 | 0.0000 |
| | garbage | 2 | 54876.9 each | 0.0000 |
| answer with one zero price vs no answer | zero price | 1 | 356.4 (same as idle) | 0.0000 |
| calibrated model skips the 3 most volatile days | skipper | 1 | 167.2 | 0.0000 |
| calibrated model registered from prompt 4 | late joiner | 1 | 173.4 | 0.0000 |
| overconfident model, answers all vs skips the 3 most volatile | always answers | 1 | 511.1 | 0.0000 |
| | skips hard days | 1 | **479.6** | 0.0000 |
| calibrated model on 1 hotkey vs on 3 | 1 hotkey | 1 | 99.2 | 0.2589 |
| | 3 hotkeys | 3 | 99.2 each | **0.5118** |

What the suite holds Synth to: CRPS ranks the calibrated model first; an idle hotkey is scored like the field's 95th percentile and earns
nothing; garbage is capped at 10x the median and kept out of the p95, so a miss is still scored from honest answers (the incident
Synth's own comments describe); a rejected answer counts as a miss, never better; a good model loses by skipping hard days; a late
joiner is backfilled with the worst score and cannot skip the start of the window.

**Two known issues** (strict xfail, so a fix turns them into failures CI asks to remove):
- *A weak model gains by skipping hard days.* A miss is filled with the p95 of the answers, so a model that would score worse than that
  on volatile days does better by not answering them (511.1 -> 479.6 here). This is a trade-off Synth chose on purpose (a timeout must
  not be fatal); the catalogue's proposal `synth:proposal_miss_scored_as_worst` (fill a miss with the worst uncapped answer) fixes this
  test and breaks none of the others.
- *Duplicates multiply earnings.* Scoring has no duplicate check: the same model on 3 hotkeys takes 0.5118 instead of 0.2589. The
  registration burn is the only cost.

**Mutation report** (`incentive-ci mutants examples/synth`, [docs/mutation-report-synth.md](https://github.com/swiftbotlabs/incentive-ci/blob/main/docs/mutation-report-synth.md)): **7 of 7
caught** (softmax sign, miss filled with the best score or with the 75th percentile, no outlier cap, an outlier cap five times higher,
p95 over capped answers, no new-miner backfill), plus the proposal above.

**Synth's own code** (`incentive_ci/adapters/synth_real.py`, `examples/synth/real/`): the same market and paths scored by Synth's own
`calculate_total_score_for_miner`, `compute_prompt_scores`, `prepare_df_for_moving_average` and `compute_smoothed_score` with Synth's
`CRYPTO_24H` config, imported unmodified. Replaced, and only that: `bittensor` (offline stub) and four modules the scoring files import
for infrastructure (a timing decorator, database models, the data handler, the price feed). Run in a sandbox with no network on 18 Dec (Python 3.14, numpy 2.3.5,
pandas 3.0.3, properscoring 0.1): **6 passed, 2 xfailed**, the same outcome for every test as on the port; all 25 share rows are
identical, and the 95 smoothed scores across the 9 runs agree to 3.7e-15. The 7 mutations, applied as one-line patches to Synth's own
files, are **7 of 7 caught** (24 Dec) by the same tests as on the port, the proposal fixes the same known issue, and a comment-only patch
survives, as the control requires.

## In the subnet's own CI: every pull request checked on the subnet's own code
`examples/sn13-in-repo/` and `examples/synth-in-repo/` are what a subnet adds to its repository: `incentive_tests/` (the suite with one
line changed, so it runs the repository's own scoring code instead of the port) and `.github/workflows/incentive-ci.yml` (this Action,
pinned to a release, read-only permissions, no secrets, the scoring code's own dependency pins). `tests/test_*_in_repo.py` fail if a kit
drifts from its example suite. 

**The demo: one plausible scoring change, caught in the subnet's own CI.** Our forks
[swiftbotlabs/data-universe](https://github.com/swiftbotlabs/data-universe) and
[swiftbotlabs/synth-subnet](https://github.com/swiftbotlabs/synth-subnet) carry the kit on branch `incentive-ci` (the upstream commit
plus one commit that adds only the test folder and the CI file). Each has a demo pull request that changes one line of the subnet's own scoring code, the
way a maintainer might, with a reasonable commit message:

| subnet | the change in the pull request | CI on the subnet's own code |
|---|---|---|
| SN13 | `rewards/miner_scorer.py` L242: "miners with no S3/OnDemand results yet keep their P2P score, so new miners can ramp up" (`else 0.0` -> `else p2p_component`) | **red**: 5 failed, 11 passed, 2 xfailed. Pure data copiers now earn at every N (9 copies: 0.00440 of emissions, paid back in 5.8 h; 64 copies: 0.00392), against 0 before |
| SN13, [a second pull request](https://github.com/swiftbotlabs/data-universe/pull/2) | the cap on the data credit removed: "pay the full P2P score, so miners that index more data are not held back" | **red**: 2 failed, 19 passed, 2 xfailed ([run](https://github.com/swiftbotlabs/data-universe/actions/runs/51784203663)). Copied data adds more than the copier's own work, and failed uploads cost too little. Its second job shows the effect on real miners: 0.00% on an ordinary day, 14.84% of one validator's miner weight on a bad night |
| SN13 | the fix commit on the first pull request (the line restored, with a comment saying why) | **green**: 16 passed, 2 xfailed |
| Synth | `synth/validator/reward.py` L464: the p95 that fills missed answers is taken over every answer, capped ones included | **red**: 1 failed, 5 passed, 2 xfailed (`test_a_miss_is_scored_like_the_field_not_like_garbage`: garbage answers in the field now set the score a miss is filled with) |

Why the SN13 counts differ: the first pull request ran the suite as it was on 18 December, with 18 tests (16 passed, 2 xfailed when green). On 24 December we added five tests for weakened rules,
so the second one, and the suite today, have 23 (21 passed, 2 xfailed when green).

The same three runs were made first on 18 Dec in our sandbox (Python 3.14, the scoring code's own dependency pins), with the same
outcomes; the base branch is green there too (SN13 16 passed, 2 xfailed; Synth 6 passed, 2 xfailed). The forks are ours. One
outside team runs the kit in its own CI: [Assay](https://github.com/AncungAulia/assay) (testnet subnet 743) merged it on 27 December ([first run](https://github.com/AncungAulia/assay/actions/runs/52038070795)).
No mainnet subnet does yet.

## Port vs live
- **Checked:** the port against SN13's own published test expectations (6 tests); the whole SN13 suite on SN13's own scoring code (same
  outcomes, same shares, raw weights within 8.2e-8; 15 of 15 mutations caught there too); and that the suite fails when a key rule is removed.
  Synth the same way: the port against Synth's own published tests (19 tests), and the whole suite on Synth's own scoring functions
  (same outcomes, 25 of 25 shares identical, 7 of 7 mutations caught).
- **Not checked yet:** SN13's live validators (defences outside the ported rules, such as S3 validation and OnDemand jobs, are inputs
  here, not modelled); bonds, dividends, liquid alpha and commit-reveal (the incentive step is checked against yuma-simulation's
  Yuma 3 and testnet epochs; the consensus step also matches 77 of 78 mainnet epochs, 46 of the 47 in which validators disagree).
- **Checked on testnet, 23-24 Dec 2026** ([examples/testnet](https://github.com/swiftbotlabs/incentive-ci/blob/main/examples/testnet/README.md)): validators on our own subnet set the weights
  SN13's scorer produced, one of them colluding. In two
  epochs the chain paid the 8 miners the split this tool computes (largest difference 1.5e-5): each copier 0.102, the honest miner they
  copied 0.094, because the colluding validator's stake no longer backs the honest miner in full. In the five before that it paid nobody, and so does this tool on the same inputs. Eleven other testnet subnets also match, one epoch each.
- **Fixed because of it (v0.4.0):** our default consensus step used to normalise the median before clipping, as yuma-simulation does. The
  chain does not, and on one of the 11 subnets that default was off by 1.3e-4. The plain median is now the default and matches the chain
  on all of them (largest difference 1.6e-5 per miner).
- **What would confirm more:** the SN13 maintainers' answer on finding 6.
- **Mutation testing checks the tests, not SN13.** A caught mutation shows the suite would notice that rule being removed; it says
  nothing about rules the suite does not exercise.

## Status
Working prototype, `v0.4.9`. Everything listed in "Built during the hackathon" above is done and in CI. One outside
team, [Assay](https://github.com/AncungAulia/assay) (testnet subnet 743), runs the check in its own repository's CI since 27 December 2026. Next: a first mainnet subnet. The
[pull request on Gradients](https://github.com/gradients-ai/G.O.D/pull/1591) (SN56) is open and has no answer yet. A mainnet subnet will be added here only once the check runs there.

## Credits
SN13 Data Universe by Macrocosmos (MIT), read for the port and not vendored; its scoring code is executed only by `examples/sn13/real/`,
from a separate checkout, in a sandbox. Synth by Mode Network (MIT), read for the port and not vendored; its scoring functions are
executed only by `examples/synth/real/` (in a sandbox) and in our fork's CI. Yuma Consensus as described in the Bittensor docs.
MIT licence (`LICENSE`).
