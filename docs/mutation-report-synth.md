# Mutation report: examples/synth

| entry | rule changed | where (subnet source) | result | tests that failed |
|---|---|---|---|---|
| `synth:softmax_sign` | the softmax pays the HIGHEST smoothed score (beta sign flipped) | synth/validator/reward.py L481 | caught | test_calibrated_beats_over_and_underconfident, test_good_model_gains_nothing_by_skipping_hard_days, test_idle_hotkey_earns_nothing, test_late_joiner_cannot_skip_the_window_start |
| `synth:miss_fill_lowest` | a missed prompt is filled with the best answer's score instead of the p95 | synth/validator/reward.py L470 | caught | test_good_model_gains_nothing_by_skipping_hard_days, test_idle_hotkey_earns_nothing |
| `synth:no_outlier_cap` | no cap at 10x the median CRPS | synth/validator/reward.py L444 | caught | test_a_miss_is_scored_like_the_field_not_like_garbage |
| `synth:p95_over_capped` | the p95 that fills misses is taken over capped answers too | synth/validator/reward.py L464 | caught | test_a_miss_is_scored_like_the_field_not_like_garbage |
| `synth:no_new_miner_backfill` | miners first seen after the window start are not backfilled with the worst score | synth/validator/moving_average.py L68 | caught | test_late_joiner_cannot_skip_the_window_start |
| `synth:miss_fill_p75` | a missed prompt is filled with the 75th percentile instead of the 95th | synth/validator/reward.py L465-467 | caught | test_idle_hotkey_earns_nothing |
| `synth:outlier_cap_50x` | the outlier cap raised from 10x to 50x the median CRPS | synth/validator/reward.py L418 | caught | test_a_miss_is_scored_like_the_field_not_like_garbage |
| `synth:proposal_miss_scored_as_worst` | fill a missed prompt with the WORST uncapped answer instead of the p95 | synth/validator/reward.py L464-470 | PROPOSAL | fixes: test_weak_model_gains_nothing_by_skipping_hard_days; breaks: none |

7 of 7 mutations caught.
