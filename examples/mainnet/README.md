# Mainnet epochs against our consensus step

The list was not picked by hand. LIST.json is a rule applied at one block: every subnet that had at least two paid miners and two validator
permits. `python3 examples/mainnet/check_list.py` applies the rule to the chain again and must give the same 78. The list was made before the
epochs were compared, except subnet 13's epoch 9798574: we had looked at that one first, to work out at which block hidden weights have to be
read, and except subnets 131, 132, 137, 140 and 141: our first list stopped at 129 by mistake, and these were added after the first run. All results are published, misses included.
Limits: one epoch per subnet, incentive only (no bonds, no dividends), first mechanism only.

- [RESULTS.md](RESULTS.md): the table, 77 of 78 match, and the one that does not. In 31 of them a match says little; of the 47 in which validators disagree, 46 match.
- [OVER_TIME.md](OVER_TIME.md): one subnet (SN13) over a week, 54 of 61 epochs match, and the seven that do not.
- One epoch yourself: `incentive-ci epoch --netuid 13 --block 9798868` (some seconds, no key; exit code 0 = match, 1 = miss, 2 = could not be compared).
- The whole table again from the chain: `python3 examples/mainnet/run_table.py && python3 examples/mainnet/table.py`. Offline from the stored
  inputs: `pytest tests/test_mainnet_epochs.py`.
