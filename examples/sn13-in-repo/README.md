# SN13 in its own CI: the suite on the subnet's own code, on every pull request

`examples/sn13/` runs on our port of SN13's scoring rules, and `examples/sn13/real/` runs the same suite on SN13's own code in a
sandbox on our side. This folder is what a data-universe repository adds to run that suite **on its own code, in its own CI**, so a
pull request that changes the scoring rules is checked before it merges:

| file | goes to | what it is |
|---|---|---|
| `incentive_tests/test_incentives.py` | `incentive_tests/` at the repository root | the SN13 suite with one change: `SN = RealSN13(load_sn13(ROOT))`, i.e. the repository's own `rewards/`, `storage/` and `common/` code instead of the port (`tests/test_sn13_in_repo.py` here fails if the two files drift apart) |
| `incentive_tests/economics.toml` | `incentive_tests/` | the dated chain snapshot for the TAO/day and payback columns (pass/fail never depends on it) |
| `.github/workflows/incentive-ci.yml` | `.github/workflows/` | runs on every pull request: our Action pinned to a release, Python 3.12, the scoring code's own pins from `requirements.txt` (`torch==2.7.1` CPU build, `pydantic==2.10.6`); read-only permissions, no secrets |

`bittensor` is not installed: `incentive_ci.adapters.sn13_real.load_sn13` puts an offline stub in its place (no wallet, chain or
network), refuses to run if a real `bittensor` package is loaded, and refuses any scoring module that resolves outside the repository.
The validator clock is fixed so results do not depend on the hour.

Locally, from a data-universe checkout with these files: `pip install "incentive-ci @ git+https://github.com/swiftbotlabs/incentive-ci@v0.4.6" torch pydantic` and `incentive-ci run incentive_tests`.
Expected on data-universe `588031c`: 21 passed, 2 xfailed (the same as on the port; see `examples/sn13/real/`).

What turns it red: any scoring change that lets a strategy the tests forbid earn more, for example counting P2P validation for a miner
with no S3 or OnDemand work (`rewards/miner_scorer.py` L242): pure data copiers then earn at every number of copies, and
`test_pure_copying_never_pays_at_any_n` fails for all five.
