# SN13 over a week: 54 of 61 epochs match

One epoch about every three hours, blocks 9744574 to 9798574 (17 to 25 December 2026), same check and same limit as [RESULTS.md](RESULTS.md).
- The 7 that miss are off by 6.0e-05 to 2.9e-04 of the total, always most at the subnet owner's own share. Cause not found.
- We first missed one more (53 of 61). The reason: with hidden weights the chain also drops a vote for a miner who registered at or after the
  voter's oldest vote still waiting to be opened. We added that rule after we had seen misses, and then measured everything again.
- Make it again: `python3 over_time.py 13 9744868 9798868 900 && python3 over_time_table.py`

| epoch block | chain version | largest difference | result |
|---|---|---|---|
| 9744574 | 508 | 1.8e-05 | match |
| 9745654 | 508 | 3.0e-05 | match |
| 9746374 | 508 | 1.6e-05 | match |
| 9747454 | 508 | 1.5e-05 | match |
| 9748174 | 508 | 7.0e-05 | miss |
| 9749254 | 508 | 1.5e-05 | match |
| 9749974 | 508 | 1.5e-05 | match |
| 9751054 | 509 | 1.6e-05 | match |
| 9751774 | 509 | 1.5e-05 | match |
| 9752854 | 600 | 1.6e-05 | match |
| 9753574 | 600 | 1.5e-05 | match |
| 9754654 | 600 | 1.7e-05 | match |
| 9755374 | 600 | 1.9e-05 | match |
| 9756454 | 600 | 1.7e-05 | match |
| 9757174 | 600 | 1.6e-05 | match |
| 9758254 | 600 | 1.9e-05 | match |
| 9758974 | 600 | 1.5e-05 | match |
| 9760054 | 600 | 2.0e-05 | match |
| 9760774 | 600 | 1.5e-05 | match |
| 9761854 | 600 | 1.5e-05 | match |
| 9762574 | 600 | 1.5e-05 | match |
| 9763654 | 600 | 1.7e-05 | match |
| 9764374 | 600 | 1.7e-05 | match |
| 9765454 | 600 | 7.0e-05 | miss |
| 9766174 | 600 | 1.8e-04 | miss |
| 9767254 | 600 | 1.1e-04 | miss |
| 9767974 | 600 | 6.0e-05 | miss |
| 9769054 | 600 | 4.0e-05 | match |
| 9769774 | 600 | 4.2e-05 | match |
| 9770854 | 600 | 4.2e-05 | match |
| 9771574 | 600 | 3.7e-05 | match |
| 9772654 | 600 | 1.4e-04 | miss |
| 9773374 | 600 | 4.6e-05 | match |
| 9774454 | 601 | 2.8e-05 | match |
| 9775174 | 601 | 1.7e-05 | match |
| 9776254 | 601 | 1.6e-05 | match |
| 9776974 | 601 | 2.9e-05 | match |
| 9778054 | 601 | 1.6e-05 | match |
| 9778774 | 601 | 2.1e-05 | match |
| 9779854 | 601 | 1.8e-05 | match |
| 9780574 | 601 | 1.6e-05 | match |
| 9781654 | 602 | 2.4e-05 | match |
| 9782374 | 602 | 1.6e-05 | match |
| 9783454 | 602 | 1.7e-05 | match |
| 9784174 | 602 | 1.6e-05 | match |
| 9785254 | 602 | 1.5e-05 | match |
| 9785974 | 602 | 1.5e-05 | match |
| 9787054 | 602 | 1.5e-05 | match |
| 9787774 | 602 | 1.5e-05 | match |
| 9788854 | 602 | 1.5e-05 | match |
| 9789574 | 602 | 1.7e-05 | match |
| 9790654 | 602 | 1.5e-05 | match |
| 9791374 | 602 | 1.5e-05 | match |
| 9792454 | 602 | 1.5e-05 | match |
| 9793174 | 602 | 1.6e-05 | match |
| 9794254 | 602 | 2.2e-05 | match |
| 9794974 | 602 | 2.9e-04 | miss |
| 9796054 | 602 | 3.1e-05 | match |
| 9796774 | 602 | 1.6e-05 | match |
| 9797854 | 602 | 1.6e-05 | match |
| 9798574 | 602 | 1.5e-05 | match |
