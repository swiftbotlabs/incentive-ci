# Incentive CI: go-to-market

**In one sentence.** A subnet team adds two files to its repository, and from then on a pull request that makes cheating pay fails before it is
merged, instead of being found by miners after it ships.

## The problem
A change to a subnet's scoring code moves money: emissions follow the rules as written. Unit tests check that the code runs. They do not check
whom it pays. A cheat that pays therefore shows up on mainnet, not as a red build.

One example from our demo, on SN13 Data Universe's own scoring code: a one-line change with a reasonable commit message ("let miners with no
S3/OnDemand results yet keep their P2P score") lets a miner who only copies data, and does no service work, earn a third of what an honest
miner earns. Five incentive tests turn red. The next commit restores the rule and the check turns green
([pull request in our fork](https://github.com/swiftbotlabs/data-universe/pull/1)).

## Who it is for
1. **Subnet teams that are changing their scoring code now.** This is the first user: they carry the risk of every change.
2. **Teams building a new subnet**, who need to show that their mechanism resists the standard cheats before miners arrive.
3. **Validators and miners who audit a subnet** before they commit stake or hardware.

## What a team does
| step | subnet built from the official template | any other subnet |
|---|---|---|
| set up | `incentive-ci init` (GitHub, or `--ci gitlab`) | we write the adapter with them: one file that calls their scoring function |
| review | a test folder and a CI file; no change to their code | the same |
| after that | every pull request is checked | the same |

It costs them one CI job, about a minute for SN13 on its own code, setup included. There is no chain, key,
testnet slot or hosted service, so nothing stops working if we do.

## Why they can trust it
- It runs the subnet's own scoring code. On SN13 and Synth (SN50) the results also match our independent ports, row for row.
- It tests itself. We break each catalogued scoring rule on purpose: 9 of 9 on SN13 and 5 of 5 on Synth are caught, checked in CI on every push.
- It reports what it does not cover: see "Port vs live" in the README.

## How we reach them
1. **Builders in the hackathon's own community** who are writing incentive mechanisms right now. We offer to run their scoring code against the
   scripted miners and send back the result, whatever it says.
2. **Teams whose mechanism we already cover.** SN13: a finding with a reproduction is open as
   [data-universe #950](https://github.com/macrocosm-os/data-universe/issues/950). Synth: two known issues are recorded in our suite.
3. **Teams that say yes.** We open a pull request only when a team has asked for it. No unsolicited pull requests, no paid adoption.

We publish every answer, including refusals.

## How it stays alive
The library and the Action stay MIT-licensed and pinned by release. If teams want more, the paid work is specific to a subnet: writing and
maintaining its adapter and its list of rule mutations, and reviewing scoring changes before they ship.

## Where we are today
Two live subnets are covered on their own code. **No outside team uses it yet**: the demo repository is our own fork and issue #950 has no reply.
On the Bittensor testnet, the chain paid our own test subnet's miners the split the tool computes. The next milestone is one outside team running the check on its own repository.
