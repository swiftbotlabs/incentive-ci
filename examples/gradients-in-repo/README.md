# The kit a Gradients-style subnet drops into its own repository

Two files, copied into the subnet's checkout:

```
incentive_tests/test_incentives.py          the tests, which import validator/scoring/tournaments.py unmodified
.github/workflows/incentive-ci.yml          the job that runs them on every pull request
```

Nothing else changes, and nothing is stubbed: on this path the scoring module needs pydantic and the standard library. The tests
pin the numbers the repository's own tests already name (0.85 / 0.10 / 0.05 as the base shares) and the rules around them: a pool
always adds up, second place's bonus stays under its cap, the Affine prizes never make first negative, a place outside the paid
ranks earns nothing, a hotkey holding two positions is paid both, and winning still pays more than coming second.

Run it locally the same way CI does:

```bash
pip install "incentive-ci @ git+https://github.com/swiftbotlabs/incentive-ci@v0.4.9" pydantic
incentive-ci run incentive_tests
```

To see it fail on purpose, change one line of the ladder in a branch: raising `TOURNAMENT_SECOND_PLACE_MAX_SHARE` above the share
1st keeps, or paying a position past `TOURNAMENT_PAID_RANKS`, turns the job red with the test that caught it named.
