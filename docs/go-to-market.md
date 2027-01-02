# Incentive CI: go-to-market

**In one sentence.** A subnet team adds a test folder and one CI file to its repository, and from then on a pull request that lets a tested
cheat pay fails before it is merged, instead of being found by miners after it ships.

## The problem
A change to a subnet's scoring code moves money: emissions follow the rules as written. Unit tests check that the code runs. They do not check
whom it pays. A cheat that pays therefore shows up on mainnet, not as a red build.

One example from our demo, on SN13 Data Universe's own scoring code: a one-line change with a reasonable commit message ("let miners with no
S3/OnDemand results yet keep their P2P score") lets a miner who only copies data, and does no service work, earn a third of what the
miner it copies earns. The no-copying test turns red at every number of copies we try. The next commit restores the rule and the check turns green
([pull request in our fork](https://github.com/swiftbotlabs/data-universe/pull/1)).

## Who it is for
1. **Subnet teams that are changing their scoring code now.** This is the first user: they carry the risk of every change.
2. **Teams building a new subnet**, who need to show that their mechanism resists the standard cheats before miners arrive.
3. **Validators and miners who audit a subnet** before they commit stake or hardware.

## What a team does
| step | subnet built from the official template | any other subnet |
|---|---|---|
| set up | `incentive-ci init` (GitHub, or `--ci gitlab`); the template is archived, its layout is still common | `incentive-ci init --scorer module:function`, then describe an honest and a useless answer in the adapter; we help with the cheats that are specific to the subnet |
| review | a test folder and a CI file; no change to their code | the same |
| after that | every pull request is checked | the same |

It costs them one CI job, about a minute for SN13 on its own code, setup included. There is no chain, key,
testnet slot or hosted service, so nothing stops working if we do.

## Why they can trust it
- It runs the subnet's own scoring code. On SN13 and on Synth's Crypto 24h competition (SN50, one of four) the results also match our separate ports, row for row.
- It tests itself. We break each catalogued scoring rule on purpose: 15 of 15 on SN13 and 7 of 7 on Synth are caught, checked in CI on every push.
- It reports what it does not cover: see "Port vs live" in the README.

## How we reach them
1. **Builders in the hackathon's own community** who are writing incentive mechanisms right now. From 4 January 2027 we offer to run
   their scoring code against the scripted miners and send back the result, whatever it says.
2. **Teams whose mechanism we already cover.** SN13: a finding with a reproduction is open as
   [data-universe #950](https://github.com/macrocosm-os/data-universe/issues/950). Synth: two known issues are recorded in our suite.
3. **Teams that say yes.** We ask first, then open the pull request, as with Assay. One exception so far: on 28 December we opened a small one on Gradients (SN56)
   without being asked ([#1591](https://github.com/gradients-ai/G.O.D/pull/1591), a test folder and one workflow). It has no answer yet. No paid adoption.

We publish every answer, including refusals.

## How it stays alive
The library and the Action stay MIT-licensed and pinned by release. If teams want more, the paid work is specific to a subnet: writing and
maintaining its adapter and its list of rule mutations, and reviewing scoring changes before they ship.

## Where we are today
Five live subnets ship as examples. SN13 and Synth run on their own code in our forks, and a kit for Gradients ran green on its own code in our sandbox. One outside team runs it in its own CI since 27 December: Assay (testnet subnet 743). **No mainnet subnet does yet**: the demo repository is our own fork issue #950 has no reply, and the pull request on Gradients is open.
On the Bittensor testnet, the chain paid our own test subnet's miners the split the tool computes, and it matches one epoch on each of eleven other testnet subnets. The next milestone is a mainnet subnet running the check on its own repository.
