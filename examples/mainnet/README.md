# Mainnet epochs against our consensus step

LIST.json was fixed and committed before any epoch on it was run, by a rule and not by hand: every subnet that had at least two paid miners
and two validator permits at that block. One exception to "before": subnet 13's epoch 9798574 was looked at first, while we worked out at
which block hidden weights have to be read. All results are published, misses included.
Limits: one epoch per subnet, incentive only (no bonds, no dividends), first mechanism only.
