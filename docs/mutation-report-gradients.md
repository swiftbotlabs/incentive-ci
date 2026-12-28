# Mutation report: examples/gradients

| entry | rule changed | where (subnet source) | result | tests that failed |
|---|---|---|---|---|
| `gradients:no_prize_cap` | the Affine task prizes are paid in full even when they take more than 1st has left | tournaments.py L374-390 | caught | test_the_prizes_are_capped_so_first_is_never_negative |
| `gradients:no_second_place_cap` | 2nd place's bonus is not capped at its maximum | tournaments.py L353-358 | caught | test_second_places_bonus_is_capped |
| `gradients:affine_wins_earn_a_bonus_too` | a win on an Affine task earns the ordinary bonus as well as the prize | tournaments.py L357 | caught | test_a_win_on_an_affine_task_earns_the_prize_and_not_the_ordinary_bonus |
| `gradients:prizes_come_out_of_second` | the Affine prizes are taken from 2nd place instead of 1st | tournaments.py L425-426 | caught | test_a_miner_that_wins_no_round_can_take_a_large_share, test_a_miner_that_won_no_round_is_paid_for_an_affine_task, test_a_win_on_an_affine_task_earns_the_prize_and_not_the_ordinary_bonus, test_the_prizes_are_capped_so_first_is_never_negative, test_the_prizes_come_out_of_first_and_not_second, test_the_weights_always_add_up |
| `gradients:positions_past_the_paid_ranks_are_paid` | a position outside the paid places is paid the last place's share | tournaments.py L672-673 | caught | test_a_hotkey_in_two_positions_is_paid_the_sum_of_them, test_a_place_outside_the_paid_ranks_is_paid_nothing |
| `gradients:dedup_then_reindex` | a hotkey holding two positions is paid once and the later ranks move up | tournaments.py L659-665, the comment that records this exact bug | caught | test_a_place_outside_the_paid_ranks_is_paid_nothing |
| `gradients:undistributed_to_the_miners` | what the paid places do not take is shared out instead of burned | weights.py L318-330 | caught | test_what_the_places_do_not_take_is_burned |
| `gradients:no_participation_scaling` | the pools are not scaled down for the participation weights | weights.py L256-262 | caught | test_a_champion_forfeits_the_prizes_it_won, test_a_miner_that_wins_no_round_can_take_a_large_share, test_an_unregistered_participant_is_paid_nothing_and_the_weight_is_burned, test_beating_the_boss_is_worth_up_to_a_quarter_of_a_pool, test_entering_and_placing_nowhere_is_paid_the_participation_weight, test_the_champion_takes_most_of_every_pool, test_the_pools_are_scaled_down_for_the_participation_weights, test_the_weights_always_add_up |
| `gradients:prop_winning_always_pays_most` | the Affine prizes are capped so that 1st is never paid less than 2nd | tournaments.py L374-390 | PROPOSAL | fixes: none; breaks: test_the_prizes_are_capped_so_first_is_never_negative |

8 of 8 mutations caught.
