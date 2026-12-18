# Mutation report: examples/sn13

| entry | rule changed | where (subnet source) | result | tests that failed |
|---|---|---|---|---|
| `sn13:no_p2p_cap` | P2P credit no longer capped at the miner's S3 + OnDemand score | rewards/miner_scorer.py L242 | caught | test_copying_gain_is_capped_by_own_service, test_pure_copying_never_pays_at_any_n (5 cases) |
| `sn13:p2p_alone_counts` | P2P counts when a miner does no S3 or OnDemand work (cap applies only when service > 0) | rewards/miner_scorer.py L242 | caught | test_pure_copying_never_pays_at_any_n (5 cases) |
| `sn13:no_size_split` | a listing's scorable bytes = its full size (no size^2 / bucket total split) | storage/validator/sqlite_memory_validator_storage.py L257-282 | caught | test_unique_data_beats_duplicated_data; fixes known issue: test_copies_do_not_dilute_the_honest_miner[no-service], test_copies_do_not_dilute_the_honest_miner[1pct-service] |
| `sn13:no_spot_check_failures` | failed spot checks count as passed (credibility always rises to 1) | rewards/miner_scorer.py L715-743 | caught | test_index_inflater_loses, test_sudden_index_jump_is_not_paid_at_once |
| `sn13:linear_credibility` | credibility enters P2P linearly (exponent 2.5 -> 1) | rewards/miner_scorer.py L49 | caught | test_index_inflater_loses |
| `sn13:no_growth_penalty` | a jump in raw score no longer scales credibility down by (previous/new)^(1/2.5) | rewards/miner_scorer.py L664-670 | caught | test_sudden_index_jump_is_not_paid_at_once |
| `sn13:no_age_limit` | data older than 30 days keeps full value (age scalar always 1) | rewards/data_value_calculator.py L87-111 | caught | test_stale_data_earns_less_than_fresh |
| `sn13:s3_uncapped` | S3 boost no longer capped at 2x the OnDemand component | rewards/miner_scorer.py L202-213 | caught | test_s3_credit_is_capped_by_ondemand_work |
| `sn13:no_bucket_size_limit` | a listed bucket over 128 MB is read like any other (no size check) | common/data_v2.py L57-64 | caught | test_oversize_bucket_gets_no_data_credit |
| `sn13:proposal_unserviced_not_counted` | PROPOSAL: listings of hotkeys with no S3 or OnDemand work are left out of each bucket's total (they earn 0 anyway) | storage/validator/sqlite_memory_validator_storage.py L257-282 (the SUM over miners) | PROPOSAL | fixes: test_copies_do_not_dilute_the_honest_miner[no-service]; breaks: none |

9 of 9 mutations caught.
