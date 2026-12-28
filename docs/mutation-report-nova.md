# Mutation report: examples/nova

| entry | rule changed | where (subnet source) | result | tests that failed |
|---|---|---|---|---|
| `nova:block_not_in_the_tiebreak` | the commitment block is dropped from the order, leaving the claimed commit date | ranking.py L205-211 | caught | test_a_missing_block_loses_the_tie, test_a_tie_on_score_is_broken_by_the_commitment_block |
| `nova:a_missing_block_wins` | a missing commitment block sorts first instead of last | ranking.py L95-102 | caught | test_a_missing_block_loses_the_tie |
| `nova:a_missing_category_wins` | a missing nanobody category sorts first instead of last | ranking.py L124-131 | caught | test_a_missing_category_loses_gracefully |
| `nova:an_unparseable_date_wins` | an unparseable commit date sorts first instead of last | ranking.py L87-93 | caught | test_an_unparseable_date_loses_rather_than_crashes |
| `nova:a_missing_score_is_skipped_not_lost` | an item with a missing score is averaged over the targets that have one | ranking.py L61-64 | caught | test_a_missing_score_loses_the_whole_item |
| `nova:a_short_submission_is_ranked` | a submission with fewer scores than items is ranked on what it has | ranking.py L49-55 | caught | test_a_short_submission_is_not_ranked_at_all |
| `nova:the_loser_is_paid_too` | the runner-up of each category is paid as well as the winner | weights.py L13-129 | caught | test_the_winner_of_each_category_takes_it_all |
| `nova:prop_block_then_uid` | the tie-break stops at the commitment block and the uid | ranking.py L210 | PROPOSAL | fixes: none; breaks: test_a_tie_on_score_and_block_is_broken_by_the_submission_time, test_an_unparseable_date_loses_rather_than_crashes |

7 of 7 mutations caught.
