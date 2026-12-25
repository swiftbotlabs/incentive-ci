# Mainnet epochs against our consensus step

LIST.json was fixed and committed before any epoch on it was run, by a rule and not by hand: every subnet that had at least two paid miners
and two validator permits at that block. One exception to "before": subnet 13's epoch 9798574 was looked at first, while we worked out at
which block hidden weights have to be read. All results are published, misses included.
Limits: one epoch per subnet, incentive only (no bonds, no dividends), first mechanism only.

- [RESULTS.md](RESULTS.md): the table, 72 of 73 match, and the one that does not.
- One epoch yourself: `incentive-ci epoch --netuid 13 --block 9798868` (about 10 seconds, no key; exit code 0 = match, 1 = miss, 2 = could not be compared).
- The whole table again from the chain: `python3 examples/mainnet/run_table.py && python3 examples/mainnet/table.py`. Offline from the stored
  inputs: `pytest tests/test_mainnet_epochs.py`.
