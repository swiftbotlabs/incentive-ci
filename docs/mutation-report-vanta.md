# Mutation report: examples/vanta

| entry | rule changed | where (subnet source) | result | tests that failed |
|---|---|---|---|---|
| `vanta:no_hwm_gate` | every cumulative gain is paid, not only a new high | debt_based_scoring.py L261-270 | caught | test_fees_come_off_before_the_mark, test_only_a_new_high_is_paid |
| `vanta:no_fee_netting` | the high-water mark is read on realized PnL before fees | debt_based_scoring.py L265-266 | caught | test_fees_come_off_before_the_mark |
| `vanta:penalise_losses_too` | a penalty scales a realized loss as well as a gain | debt_based_scoring.py L357-358 | caught | test_a_penalty_scales_a_gain_and_not_a_loss |
| `vanta:penalise_the_open_loss` | the settlement path multiplies the open loss by the penalty, as the checkpoint path does | debt_based_scoring.py L383-390 vs L272-275 | caught | test_an_open_loss_is_not_scaled_by_the_penalty |
| `vanta:no_week_clamp` | an entity's week may be negative, carrying a bad week into the next one | weight_calculator_manager.py L623-625 | caught | test_an_entity_week_is_never_negative |
| `vanta:subaccount_mark_resets` | a subaccount's high-water mark starts again at every checkpoint | debt_ledger_manager.py L1216-1219 | caught | test_a_subaccount_keeps_its_own_mark, test_variance_with_no_edge_is_paid |
| `vanta:carry_credits_overpayment` | the underpayment carry may go negative, so an overpayment is credited back | weight_calculator_manager.py L586, L634 | caught | test_the_carry_only_ever_adds |
| `vanta:prop_unpenalised_open_loss` | the checkpoint path stops multiplying the open loss by the penalty, as the newer settlement path already does | debt_based_scoring.py L272-275 <- L383-390 | PROPOSAL | fixes: none; breaks: none |
| `vanta:prop_net_subaccounts` | an entity's high-water mark is read once, on the net of all its subaccounts | debt_ledger_manager.py L1210-1245 | PROPOSAL | fixes: none; breaks: test_a_hedged_pair_outweighs_an_honest_earner |
| `vanta:prop_reconcile_paid` | what a hotkey has already been paid is subtracted from what it is owed | debt_based_scoring.py L737-744, today only in the test-only path | PROPOSAL | fixes: none; breaks: test_the_carry_only_ever_adds |

7 of 7 mutations caught.
