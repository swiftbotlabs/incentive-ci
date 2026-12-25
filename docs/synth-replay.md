# Synth's own scoring history under our suite (examples/synth/real/replay.py, sandbox run of 24 December 2026)

| commit | date | change | result | tests that failed |
|---|---|---|---|---|
| `9d61b7b` | 2026-07-17 | Validator: optional Pub/Sub notification for stored prediction cohorts (#303) | red | `test_a_miss_is_scored_like_the_field_not_like_garbage` |
| `4fd1518` | 2026-07-20 | feat: migrate price feeds from Pyth to Binance + Hyperliquid, replace SPYX with SP500 (#304) | red | `test_a_miss_is_scored_like_the_field_not_like_garbage` |
| `6bbb152` | 2026-07-28 | fix: reject prices outside float32 range, drop non-finite CRPS detail (#311) | red | `test_a_miss_is_scored_like_the_field_not_like_garbage` |
| `988d902` | 2026-07-29 | chore: remove Pyth + SPYX (retirement tail ended) (#312) | red | `test_a_miss_is_scored_like_the_field_not_like_garbage` |
| `fbb82e2` | 2026-08-31 | feat(validator): blend VHFT (Synth Ultra) as a 4th competition (#320) | green | none |
| `2cfb24b` | 2026-09-14 | feat(validator): add a volatility CRPS term to the crypto-1h score (#323) | green | none |
| `55ca11d` | 2026-10-05 | fix(validator): keep zero-weight miners in miner rewards (#326) | green | none |
| `685667e` | 2026-10-21 | feat(validator): one VHFT competition per rewarded asset (#340) | green | none |
| `769abfd` | 2026-11-24 | chore(deps): bump pyasn1 from 0.6.4 to 0.6.5 (#362) | green | none |
