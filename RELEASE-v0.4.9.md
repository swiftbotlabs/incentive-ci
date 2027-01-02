# incentive-ci 0.4.9

`pip install incentive-ci==0.4.9` ([PyPI](https://pypi.org/project/incentive-ci/0.4.9/)), or `uses: swiftbotlabs/incentive-ci@v0.4.9` in a workflow.

Three live subnets added, and one new input for the Action, which the third of them needed.

## Added

- **Three more ports, each pinned to what that subnet publishes about itself.** Vanta (SN8), whose two payout
  functions disagree with each other, pinned to the numbers Vanta's own tests name; Gradients (SN56), pinned to the
  base shares its `test_tournament_pools.py` asserts; and NOVA (SN68), winner-takes-all, which ships no tests of its
  own, so its suite pins what `rank_uids` documents about itself. Mutation reports: 7 of 7, 8 of 8, 7 of 7.
- **A drop-in kit for Gradients** (`examples/gradients-in-repo/`): two files, running the subnet's own
  `validator/scoring/tournaments.py` unmodified. Checked green against that code before it is offered to anyone.
- **`args` on the Action.** Extra arguments for pytest, for a repository whose own `addopts` need plugins the Action
  does not install. Gradients' own options use `pytest-random-order`, so its kit passes `-o addopts=`.

## Fixed

- The Gradients adapter stubs `minio`, which the subnet's import chain pulls in for an object store client the
  scoring path never calls. The stub constructs and refuses every call made on it, because that client is built at
  import time: a stub that raised in its constructor broke the import before any scoring ran.

## Checked

`pytest tests` 154 passed, 2 skipped. Example suites: SN13 21 passed 2 xfailed, Synth 6 passed 2 xfailed, Vanta 19
passed, Gradients 18 passed, NOVA 13 passed. The Gradients kit against the subnet's own code: 7 passed.
Our consensus step against the chain for the two subnets ported that day: subnet 8 at block 9820539 and subnet 56 at
block 9820491 both match, largest difference 1.44e-05 of the total against a limit of 4.6e-05.
