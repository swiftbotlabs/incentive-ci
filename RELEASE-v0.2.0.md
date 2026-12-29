# incentive-ci v0.2.0 (12 December 2026)

First pinned release. A subnet's incentive mechanism is run on every pull request against honest and cheating miners; the check fails when a tested cheat starts to pay.

- SN13 Data Universe port, every rule citing its source file and line, with tests pinned to SN13's own published tests.
- Import mode: a subnet's own scoring code runs unmodified under the suite (48-line adapter).
- Mutation catalogue and `incentive-ci mutants`: 9 of 9 one-line scoring changes to SN13's own files turn the suite red.
- SN13's own scoring code under the suite: 16 passed, 2 xfailed, 63 rows identical, raw weights within 8.2e-8.
- `incentive-ci init`: adds the suite and workflow to a template-derived subnet in one command.
- CI with a positive control: a broken rule fails the suite.

The `bittensor-subnet-template` fork pins this release in its CI (run green). Commit `1642ad9`.
