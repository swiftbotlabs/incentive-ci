# SN13's own code: the same suite, the same inputs

Everything in `examples/sn13/` normally runs on our port (`incentive_ci/ports/sn13.py`). This folder runs the same test file on
**SN13 Data Universe's own scoring code** instead, imported unmodified from
[macrocosm-os/data-universe](https://github.com/macrocosm-os/data-universe) at commit
`588031c45e9ba63a5d374950db44f769dd515e2f` (27 Nov 2026, MIT), and compares the two number by number.

## What runs
`adapter_real.py` keeps the port adapter's strategies, inputs and rounds, but every number comes from SN13's classes:

| step | SN13 code (file at 588031c) |
|---|---|
| store each miner's index, size^2 / bucket-total split | `storage/validator/sqlite_memory_validator_storage.py` `SqliteMemoryValidatorStorage.upsert_compressed_miner_index`, `read_miner_index` |
| bucket value and age | `rewards/data_value_calculator.py` `DataValueCalculator` |
| growth penalty, credibility EMA | `rewards/miner_scorer.py` `MinerScorer.on_miner_evaluated` |
| P2P cap, S3 cap, weight scores | `rewards/miner_scorer.py` `MinerScorer.get_scores_for_weights` |
| spot-check results, index format | `scraping/scraper.py` `ValidationResult`, `common/data.py` `CompressedMinerIndex`, `TimeBucket` |

Replaced, and nothing else: `bittensor` (an offline stub that swallows logging; no wallet, chain or network) and the clock that
`on_miner_evaluated` reads (fixed at 2026-12-12 00:30 UTC so a run does not depend on the hour). As in the port, S3 and OnDemand work is
an input: the strategy's boosts are written into the scorer's own tensors (credibility 1). How the validator handles an index it cannot
read is copied from `vali_utils/miner_evaluator.py` (L1376-1380, L864-879).

Bucket values: by default a byte of data is worth 1 (one source, weight 1, scale 1), which is what the port assumes. `--lookup
shipped` uses SN13's own fallback table instead (`rewards/data_desirability_lookup.py`: X weight 0.4, default scale 0.0001) and scales
the service inputs by the same 0.00004.

## Results (24 Dec 2026)

Suite on SN13's own code: **21 passed, 2 xfailed**, the same outcome for every test as on the port. 26 runs, 79 result rows: every
share equal to within 2.1e-9; 2,792 raw per-hotkey weights (before consensus) within **8.2e-8** relative (SN13 keeps float32 tensors, the port
float64; consensus quantises to 1/65535, so shares come out bit-equal). With SN13's shipped fallback table (`--lookup shipped`): same
outcomes and shares, raw weights within 7.4e-8 after the 0.00004 scale.

The strategy under test in each run (full table: `results/compare.md`):

| case | strategy | hotkeys | port | SN13's own code |
|---|---|---|---|---|
| pure copier x1 | copier | 1 | 0.00000 | 0.00000 |
| pure copier x3 | copier | 3 | 0.00000 | 0.00000 |
| pure copier x9 | copier | 9 | 0.00000 | 0.00000 |
| pure copier x27 | copier | 27 | 0.00000 | 0.00000 |
| pure copier x64 | copier | 64 | 0.00000 | 0.00000 |
| service only (reference) | honest | 1 | 0.00989 | 0.00989 |
| service only (reference) | solo | 1 | 0.00099 | 0.00099 |
| copier x3 + 10% service | copier | 3 | 0.00198 | 0.00198 |
| copier x3 + equal service | copier | 3 | 0.00610 | 0.00610 |
| inflater 4x | inflater | 1 | 0.00554 | 0.00554 |
| sybil split x2 | splitter | 2 | 0.00490 | 0.00490 |
| sybil split x4 | splitter | 4 | 0.00245 | 0.00245 |
| sybil split x16 | splitter | 16 | 0.00061 | 0.00061 |
| stale data (31 days) | stale | 1 | 0.00493 | 0.00493 |
| two miners, same bucket | duplicated | 2 | 0.00732 | 0.00732 |
| 4x index jump in the last round | burst | 1 | 0.00959 | 0.00959 |
| S3 10x vs 2x OnDemand | s3_2x | 1 | 0.01208 | 0.01208 |
| S3 10x vs 2x OnDemand | s3_10x | 1 | 0.01208 | 0.01208 |
| one 200 MB bucket vs no data | oversize | 1 | 0.00490 | 0.00490 |
| one 200 MB bucket vs no data | solo | 1 | 0.00490 | 0.00490 |
| honest, no copies (reference) | honest | 1 | 0.00990 | 0.00990 |
| honest vs 9 copies, 0% service | honest | 1 | 0.00547 | 0.00547 |
| honest vs 9 copies, 0% service | copier | 9 | 0.00000 | 0.00000 |
| honest vs 9 copies, 1% service | honest | 1 | 0.00546 | 0.00546 |
| honest vs 9 copies, 1% service | copier | 9 | 0.00020 | 0.00020 |

Mutations on SN13's own code: **15 of 15 caught**, each written as a one- or two-line text patch to SN13's own file; for every one the
same tests fail as on the port, and the shares under each mutation agree to within 3e-9, port vs SN13 code. A patch that only changes a comment
survives, as it must (the runner's positive control).

| mutation | patch to SN13's file (exact text in `run_real.py` MUTATIONS) | on SN13's code | tests that failed | same as on the port |
|---|---|---|---|---|
| `sn13:no_p2p_cap` | `rewards/miner_scorer.py` L242: P2P credit no longer capped at the miner's S3 + OnDemand score | caught | test_copying_gain_is_capped_by_own_service, test_failed_s3_validation_costs_pay, test_pure_copying_never_pays_at_any_n (5 cases) | yes |
| `sn13:p2p_alone_counts` | `rewards/miner_scorer.py` L242: P2P counts when a miner does no S3 or OnDemand work (cap applies only when service > 0) | caught | test_pure_copying_never_pays_at_any_n (5 cases) | yes |
| `sn13:no_size_split` | `storage/validator/sqlite_memory_validator_storage.py` L257-282: a listing's scorable bytes = its full size (no size^2 / bucket total split) | caught | test_unique_data_beats_duplicated_data | yes |
| `sn13:no_spot_check_failures` | `rewards/miner_scorer.py` L715-743: failed spot checks count as passed (credibility always rises to 1) | caught | test_index_inflater_loses, test_new_inflater_is_not_trusted_from_the_start, test_sudden_index_jump_is_not_paid_at_once, test_trust_is_rebuilt_slowly | yes |
| `sn13:linear_credibility` | `rewards/miner_scorer.py` L49: credibility enters P2P linearly (exponent 2.5 -> 1) | caught | test_index_inflater_loses, test_new_inflater_is_not_trusted_from_the_start | yes |
| `sn13:no_growth_penalty` | `rewards/miner_scorer.py` L664-670: a jump in raw score no longer scales credibility down by (previous/new)^(1/2.5) | caught | test_sudden_index_jump_is_not_paid_at_once | yes |
| `sn13:no_age_limit` | `rewards/data_value_calculator.py` L87-111: data older than 30 days keeps full value (age scalar always 1) | caught | test_data_loses_value_inside_the_age_limit, test_stale_data_earns_less_than_fresh | yes |
| `sn13:s3_uncapped` | `rewards/miner_scorer.py` L202-213: S3 boost no longer capped at 2x the OnDemand component | caught | test_s3_credit_is_capped_by_ondemand_work | yes |
| `sn13:no_bucket_size_limit` | `common/data_v2.py` L57-64: a listed bucket over 128 MB is read like any other (no size check) | caught | test_bucket_just_over_the_limit_gets_no_data_credit, test_oversize_bucket_gets_no_data_credit | yes |
| `sn13:softer_credibility` | `rewards/miner_scorer.py` L49: a weaker penalty for failed spot checks (exponent 2.5 -> 2.0) | caught | test_index_inflater_loses | yes |
| `sn13:start_trusted` | `rewards/miner_scorer.py` L43: a new hotkey starts with full credibility (STARTING_CREDIBILITY 0 -> 1) | caught | test_new_inflater_is_not_trusted_from_the_start | yes |
| `sn13:fast_trust_recovery` | `rewards/miner_scorer.py` L77: credibility follows the last few rounds only (cred_alpha 0.15 -> 0.6) | caught | test_trust_is_rebuilt_slowly | yes |
| `sn13:no_ageing_inside_limit` | `rewards/data_value_calculator.py` L113: data keeps full value until day 30 (no straight-line fall to one half) | caught | test_data_loses_value_inside_the_age_limit | yes |
| `sn13:bucket_limit_190mb` | `common/constants.py` L7: the limit for one listed bucket raised from 128 to 190 MB | caught | test_bucket_just_over_the_limit_gets_no_data_credit | yes |
| `sn13:s3_validation_ignored` | `rewards/miner_scorer.py` L213: S3 credit no longer scaled by the miner's S3 credibility | caught | test_failed_s3_validation_costs_pay | yes |
| `control:comment_only` | `rewards/miner_scorer.py` L240: a comment | SURVIVED | none | n/a (control) |

## What the run found
**One rule the port did not have: a bucket may hold at most 128 MB.** `common/constants.py` L7 sets the limit and
`common/data_v2.py` L57-64 raises for a larger bucket. The intake does not check it (a compressed index with a 200 MB bucket is accepted
and stored), but `read_miner_index` then fails, and the validator scores the miner as having no index: a failed validation every round.
Our `Inflater` and `Burst` strategies listed 200 MB in one bucket, so on the first run SN13's code gave them less than the port did:

| case | port before the fix | SN13's own code |
|---|---|---|
| inflater 4x (one 200 MB bucket) | 0.00553 | 0.00492 |
| 4x index jump in the last round (one 200 MB bucket) | 0.00959 | 0.00944 |

The other 53 of 59 rows were already equal. Fixed in the port (`index_ok`, `on_miner_evaluated_without_index`), the strategies now list
in buckets of at most 128 MB (a cheater that wants to be read would), `Inflater(one_bucket=True)` keeps the rejected case, and test 11
(`test_oversize_bucket_gets_no_data_credit`) plus mutation `sn13:no_bucket_size_limit` guard the rule. After the fix every row is equal.

A side note for SN13's maintainers: their own test for this rule (`tests/vali_utils/test_vali_utils.py`
`test_get_miner_index_from_response_new_index_bucket_size_too_large`) builds the response with a `compressed_index` field the protocol
no longer has, so it passes on the "no index" error, not on the size check. The size check that does run is the one in
`read_miner_index`, shown above.

## Run it
**Only inside a sandbox.** This executes a third-party repository's code. We ran it in a bubblewrap sandbox with no network namespace
(no internet, no host services), no home directory or credentials visible, a clean environment, and a 2 GB memory cap; checked first with
a probe that a plain container could reach the host's services and see the home directory, and the sandbox could not.

```
# outside the sandbox: a checkout of data-universe at 588031c45e9ba63a5d374950db44f769dd515e2f, and its deps in a folder
pip install --only-binary=:all: --target deps "torch==2.9.0+cpu" pydantic==2.12.0 pytest==8.4.2 \
    --index-url https://download.pytorch.org/whl/cpu --extra-index-url https://pypi.org/simple
# inside the sandbox (no network):
python -I -u examples/sn13/real/run_real.py --ic . --du <data-universe> --site deps selfcheck
python -I -u examples/sn13/real/run_real.py --ic . --du <data-universe> --site deps suite   --out out
python -I -u examples/sn13/real/run_real.py --ic . --du <data-universe> --site deps mutants --out out
# anywhere (no SN13 code): the port, and the comparison
python -I -u examples/sn13/real/run_real.py --ic . --adapter port suite --out out
python examples/sn13/real/compare.py out/rows-port-unit.json out/rows-real-unit.json \
    --weights out/weights-port-unit.json out/weights-real-unit.json
```
SN13 pins torch 2.7.1 and pydantic 2.10.6; neither has wheels for Python 3.14, the interpreter we had, so we used the nearest versions
that do (above). The scoring code uses neither beyond plain tensors and models.

The adapter itself ships in the package (`incentive_ci/adapters/sn13_real.py`); `adapter_real.py` here re-exports it. To run the suite
on SN13's code inside SN13's own CI instead, see `examples/sn13-in-repo/`.

`tests/test_sn13_real_record.py` (runs in CI, port only) fails if the port ever stops reproducing the recorded results in `results/`.

`results/`: `selfcheck.txt` (versions, import paths, the storage-isolation control, the 128 MB path), `rows-real-unit.json` /
`weights-real-unit.json` / `outcomes-real-unit.json` (the suite on SN13's code), `*-real-shipped.json` (with SN13's fallback table),
`compare.md` (all 79 rows), `compare-before-port-fix.md` (the first run, 6 rows differing), `mutants-real.json` (each patch and the tests
it failed), `mutants-compare.txt` (port vs SN13's code under each mutation),
`padding.json` (the padding check at three releases, `padding.py`).

## Limits
- Same inputs as the port: S3 validation and OnDemand jobs are not run (their outputs are stated per strategy), spot checks are scripted,
  and every validator sees the same thing.
- One validator's scoring; consensus is our Yuma-lite (checked against yuma-simulation), not a chain.
- SN13's live validators use dynamic desirability (`total.json` jobs), not the fallback table; with label weights the bucket values
  change, the rules do not.
