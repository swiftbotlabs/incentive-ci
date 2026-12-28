# The kit a Gradients-style subnet drops into its own repository

Two files, copied into the subnet's checkout:

```
incentive_tests/test_incentives.py          the tests, which import validator/scoring/tournaments.py unmodified
.github/workflows/incentive-ci.yml          the job that runs them on every pull request
```

Nothing else changes. One module is stubbed, `minio`, which the import chain pulls in for an object store client the scoring path
never calls; everything else the path needs is pydantic and the standard library. The tests
pin the numbers the repository's own tests already name (0.85 / 0.10 / 0.05 as the base shares) and the rules around them: a pool
always adds up, second place's bonus stays under its cap, the Affine prizes never make first negative, a place outside the paid
ranks earns nothing, a hotkey holding two positions is paid both, and winning still pays more than coming second.

Run it locally the same way CI does:

```bash
pip install "incentive-ci @ git+https://github.com/swiftbotlabs/incentive-ci@v0.4.9" pydantic
incentive-ci run incentive_tests -o addopts=
```

The `-o addopts=` is only because this repository's own pytest options include `--random-order`, which needs a plugin the kit
does not install; the workflow passes the same.

To see it fail on purpose, change one line of the ladder in a branch: raising `TOURNAMENT_SECOND_PLACE_MAX_SHARE` above the share
1st keeps, or paying a position past `TOURNAMENT_PAID_RANKS`, turns the job red with the test that caught it named.
