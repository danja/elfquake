# Findings and Decisions Log

The numbered record of what has been tried in ELFQuake, what it found, and what
was decided as a result. It is a log, not a queue — for what to do next see
[Next Actions](next-actions.md).

**Item numbers are stable and must not be renumbered.** They are cited by
number throughout the documentation, the skills under `.codex/skills/`, and
`MISTAKES.md`. An item that turns out to be wrong is marked superseded or
retired in place, with a pointer to whatever replaced it, so a reference to it
still lands on something explaining why it should not be used. Items 1-88 are
the early standing-instruction list, kept for the references into it; items 89
onward are the detailed findings record.

## Numbered record

1. Run `./scripts/run-real-transfer-trial.sh` after each INGV refresh. **Correction (2026-08-09):** the identical `0.693435` / `0.315353` reported on 2026-07-29, 2026-08-04, and again today was a stale-input artifact, not stability. The trial reads `events_italy_all_available.combined.normalized.csv`, which only `backfill-ingv-history.sh` used to write, so it stayed frozen at 2026-07-07 through three "refreshed" runs. After rebuilding that catalog (5,007 events through 2026-08-08), the trial scores held-out balanced accuracy `0.667730` and precision `0.279167` against a historical spatial-rate baseline of `0.687589` (precision `0.322751`). **The transfer model is now below its own historical-rate control on both metrics.** VLF and astronomy remain missing-mask features, so this is a seismic-history baseline, not evidence of multimodal prediction. **Re-run 2026-08-22 on a live catalog (5,088 events, 2,071 train / 532 test samples): balanced accuracy `0.671167`, precision `0.28629`, against a historical spatial-rate control of `0.69222` / `0.331633`. Still below its own control on both metrics.** This is the first run of this trial since the collector was fixed (item 104) and the catalog began refreshing every 30 minutes, so the conclusion no longer rests on a manually refreshed input.
2. Use `./scripts/evaluate-piezo-group-holdout.sh` as the primary synthetic stability check. The latest 27-run evaluation averages `0.578712` balanced accuracy, with positive recall `0.166667`--`0.916667` and negative recall `0.148148`--`0.914286`; it fails the stability gate.
3. Keep random-init piezo/VLF-only as the leading controlled Transformer architecture. It averages `0.619033` within episodes, but has not passed unseen-episode stability; direct and summary branches remain disabled by default.
4. Keep label-free real VLF pretraining as the default real-data path while supervised VLF-aligned labels remain one-class or sparse; require reconstruction to beat both zero and last-patch baselines.
5. Continue periodic INGV refresh and prospective relabeling; the current catalog-coverage guard prevents false maturity. Region-level tables remain one-class, so use `./scripts/prepare-italy-spatial-model-inputs.sh` for the fixed-cell baseline until more temporal coverage arrives.
6. Repeat `./scripts/evaluate-italy-spatial-baseline.sh` after each refresh; its `--group-by-time` split keeps all cells from one VLF window in the same partition. **The 2026-08-04 score `0.666539` was computed on stale Aug-4 inputs** (see item 1 and 89). On genuinely refreshed data (11,020 rows, 7,258 labeled, 5,795 train / 1,463 test) the all-feature ablation scores calibrated balanced accuracy `0.415351`, precision `0.191011`, recall `0.420330` — **below the 0.5 majority/always-negative baseline**. The apparent skill in earlier runs did not survive fresh data. Keep this separate from the fixed-cell transfer trial, which uses a different contract. **Diagnosed 2026-08-10 (item 93): the sub-chance score is a cross-era artifact of a split boundary that coincides with a collector outage. Within one era the score is `0.655320`/`0.575000`, but a coordinate control shows all of it is per-cell base rate.**

    **Re-run 2026-08-22 after the first refresh that actually propagated.** The aligned dataset had been five days behind the labeled table — the existence-only rebuild guard in this script, now fixed under item 106(d) — so every run since 2026-08-17 scored the old record. Rebuilt: 15,979 rows, 13,775 labeled (was 7,258), 2,643 positive, 11,020 train / 2,755 test. Cell-stratified, `stratum_base_rate` control at exactly `0.500000` as required.

    **Held-out label transitions: 5.** That number governs everything below it. Stratified scores are `all_features` `0.625008`, `seismic_vlf` `0.623460`, `full_multimodal` `0.592414`, `vlf_only` `0.548896`, `seismic_only` `0.514868`, `seismic_astronomy` `0.404074`, across 5 of 19 scoreable strata. The apparent `0.51` -> `0.62` lift from adding VLF rests on five label changes and is not a result. Two further reasons not to read it: this table pools `era_0` and `era_3` raw pixel features, which item 96 forbids; and no shift control has been run on this pooled table. Cite the per-era item-104 numbers instead.
7. Do not promote the spatial model. Label coverage improved materially on the 2026-08-09 refresh (10 of 19 cells contain positives, up from 6; 1,290 positive / 5,968 negative / 3,762 pending), and the re-run leave-one-cell-out evaluation now has **10 two-class folds instead of 5**. Their mean calibrated balanced accuracy is `0.5031` (range `0.1558`--`0.8373`) — indistinguishable from chance, with the top fold (`0.8373`) resting on a single positive row out of 382. The 19-fold mean is `0.3712`. Better label coverage did not produce spatial transfer.
8. **Retired 2026-08-21 by item 105(d); do not cite this item.** The timestamp-shuffle control it rests on is not a null — it carried 94-342 held-out label transitions against the real runs' 1 and 19, so it was scored on up to a hundred times the evidence. Under the matched circular-shift control the "all five beat real order" pattern disappears. See [Within-Cell Null Control](shift-control.md). Original text follows. Treat the permutation result as a hard stop for interpretation. On the 2026-08-09 refreshed table the five timestamp-shuffled controls average `0.6413` (range `0.6008`--`0.7158`) against a real-order score of `0.4154`: **all five controls beat the real chronological ordering, by a wide margin.** Destroying temporal structure makes the task easier, which is the opposite of a predictive signal. The most likely mechanism is that shuffling leaks era information across the split — the real chronological test period is the recent dense-capture era with a different VLF feature distribution, and the shuffle mixes eras into training. Diagnose that distribution shift before any further modeling on this table; the permutation control is not a clean null while the shift exists. **Diagnosed 2026-08-10 (item 93): the era-leak mechanism is confirmed, and the controls were also run at 100 epochs against a 600-epoch real run. Rerun cleanly within a single era at matched epochs, three of five controls still beat real order in each era, so the no-temporal-signal conclusion survives.**
9. Follow [Synthetic Event Alignment Strategies](event-alignment-strategies.md): first compare real and synthetic event-process statistics, then calibrate time/rate, magnitude, and spatial density before another transfer-model sweep.
10. Review `data/derived/reports/italy_event_catalog_alignment.json`; the first comparison shows synthetic magnitudes are far too high and synthetic episodes occupy fewer cells, so do not use raw synthetic magnitudes for transfer without calibration.
11. Compare calibrated catalogs using `data/derived/reports/italy_event_catalog_alignment_calibrated.json`; rate and magnitude alignment improve, but spatial support remains incomplete. Use the new per-event spatial weights only in a weighted-training diagnostic until a source-observation model is validated.
12. Use the matching central-Italy catalog for central-Italy simulation profiles. The current raw seed-40 rate is about 16 times too high; do not select an extractor from a five-event sample. Generate and combine several independent episodes before judging temporal or spatial alignment.
13. Use the three-episode combined calibrated profile as the current alignment candidate: `data/derived/reports/central_italy_event_catalog_alignment_combined_spatial.json`. Its sample-matched nearest-neighbour distance is now `3.469` km; validate this improvement with more episodes and held-out spatial cells before promoting it.
14. Do not promote the 40,000-step seed-`4500` profile. Its tuned ten-event catalog is too small and has poor magnitude and clustering alignment; generate several independent long episodes and require a minimum event count before recalibrating.
15. Use explicit simulation coverage duration in future catalog comparisons. The corrected five-episode report is `data/derived/reports/central_italy_event_catalog_alignment_5episode_duration_final.json`; its rate ratio is `0.924`, but held-out episode and cell validation is still required.
16. Treat `./scripts/evaluate-italy-synthetic-episode-alignment.sh` as a regime-stability diagnostic only after all inputs share one simulator profile. The current `0.278`--`14.990` spread is configuration drift: regenerate seeds under the current source-localized refill profile before judging seed sensitivity.
17. Use the matched current-profile baseline at `data/derived/reports/central_italy_matched_3episode_q09996_w240_final.json` for the next alignment/model smoke tests. Keep the extractor settings (`q=0.9996`, window `240`, no event cap) explicit.
18. Use the per-episode reports under `data/derived/reports/central_italy_matched_q09996_episode_alignment/` as a seed-stability gate. Rate is stable, but raw sample-matched clustering spans `23.5`--`42.9 km`; do not tune spatial transport against the aggregate alone.
19. Treat `data/derived/models/central_italy_matched_3episode_transfer_suite.json` as a matched-model smoke baseline only. Its historical-rate control beats synthetic transfer and all thresholds are recall-driven; do not interpret the high balanced accuracy as skill.
20. Use `data/derived/models/central_italy_matched_3episode_target_calibration.json` for precision-aware comparisons. Report rate-matched precision and recall alongside balanced accuracy; do not select a threshold from the final holdout.
21. Use `data/derived/models/central_italy_matched_3episode_target_calibration_rolling_controls.json` as the current precision gate: transfer rate-matched precision `0.214` is below the historical-rate control at `0.228` across four rolling folds. Improve features or training before changing threshold policy again.
22. Follow [Feature And Training Options](feature-training-options.md): multiscale seismic/neighbour features are now implemented behind `FEATURE_MODE=multiscale`; the first MLP transfer check is negative, so retain compact features as the baseline and test the multiscale path only with more data and stronger calibration.
23. Use `data/derived/models/central_italy_transformer_sweep_long/summary.json` as the current five-seed fixed-split Transformer reference. The longer run still favours piezo/VLF-only, but do not select it until the episode-held-out range improves.
24. Use `data/derived/models/central_italy_transformer_episode_holdout/` as the current nine-fold multi-task diagnostic. Mean calibrated balanced accuracy is `0.5508`, with a `0.3788`--`0.7009` range; improve regime robustness before adding more capacity.
25. The identical occurrence-only control scores `0.5533`, slightly above multi-task `0.5508`; keep occurrence-only as default. Only run count/energy loss-weight sweeps if a representation diagnostic justifies the added objectives, with normalization and threshold selection training-only.
26. Test domain-robust features with `FEATURE_MODE=relative`: use causal local/neighbour activity and magnitude/energy relative to the preceding Italy-wide baseline. Require improvement over the compact model on rolling folds and at least five of nine episode folds before retaining it.
27. Expand synthetic domain randomization across source schedules, deposition rates, thresholds, erosion, and sensor corruption. Select settings using training episodes only; reserve complete episodes for final evaluation.
28. Require cross-regime consensus and calibrated uncertainty for any future event list. Abstain when ensemble disagreement or domain distance is high, and compare predicted rates with the historical INGV rate.
29. Keep synthetic pretraining and self-supervised representation learning separate from supervised evidence. Once real labels contain both classes, use chronological real validation with seismic-only, VLF-only, astronomy-only, full, and shuffled-modality controls.
30. Treat `data/derived/models/domain_randomized_transformer_episode_holdout/` as a failed but reusable stress-test baseline: mean calibrated balanced accuracy `0.5096`. Before adding more regimes, test target alignment and regime-relative normalization on these same 12 folds.
31. Treat `data/derived/models/domain_randomized_transformer_episode_holdout_per_window/` as the normalization control: mean `0.4909`, below global normalization. Do not add model capacity yet; inspect event extraction thresholds, horizon labels, and causal regime-relative targets on the same folds.
32. Add a train-only target audit for each held-out episode: event count, positive rate, event timing, and source/profile metadata. Require comparable target support before interpreting model scores across regimes.
33. Obtain one exact ISEE CDF file URL from the archive, record its station/date/units/use policy, and store the unchanged file under `data/raw/vlf/japan/`. Do not mark the source usable until the pull is reproducibly nonempty.
34. After installing `cdflib`, run `INPUT=data/raw/vlf/japan/<file>.cdf ./scripts/normalize-japan-vlf-cdf.sh`; inspect epoch variables and channel units before building features.
35. For the first ISEE sample, retain the CDF metadata JSON as the source contract. Confirm whether the archive variable is a scalar trace or a time-frequency array before adding a feature adapter; do not flatten a spectrum without preserving its time and frequency axes.
36. The native CDF spectrum adapter is implemented in `extract-japan-vlf-cdf-features.sh`. Validate its band definitions against additional Moshiri months, preserve `research_use_only`, and compare features with Cumiana only in explicitly declared scientific experiments.
37. Use `build-japan-vlf-cdf-window-features.sh` against Japan seismic windows after the Japan USGS history is populated; require nonempty overlap and retain Japan-only research reports before any cross-region representation experiment.
38. Completed the initial Japan temporal extension through 2025-07-15: 319 normalized events, 26 mature windows, and one overlapping window for each Moshiri sample. Keep this as an ingestion gate only; it is not sufficient model coverage.
39. Use `./scripts/process-japan-vlf-manifest.sh` as the standard Japan preprocessing entry point. Add more manifest rows only after station/date/permission metadata are recorded, then rerun the workflow and audit overlap before model training.
40. Install and monitor `elfquake-japan-vlf.timer` as a separate Japan research-data collector. Confirm the archive's publication delay and adjust `LOOKBACK_MONTHS` or `MAX_FILES` only after checking storage and overlap growth.
41. Run `./scripts/build-japan-vlf-cdf-dataset.sh` after each refresh to produce one combined Japan VLF row per seismic window; use this artifact as the input to the Japan design-matrix join.
42. The Japan refresh now rebuilds the combined CDF windows and model-input table automatically when `WINDOWS` is set. The current table has 78 target windows but 75 missing VLF rows; acquire matching CDF dates before training or cross-region comparison.
43. Use `data/derived/models/japan_vlf_model_input.m5.csv` as the current Japan smoke-training table only. Its comparable M5.0 target has `49/29` positive/negative windows; eight now contain observed VLF, including three negative and five later/test-era windows. The refreshed 80/20 tabular run scored `0.375` calibrated balanced accuracy and failed negative recall; do not tune on this sample.
44. Run `./scripts/probe-japan-target-thresholds.sh` after each Japan refresh. Select thresholds using class balance and VLF overlap; do not optimize the threshold against model scores while only three VLF windows are observed.
45. Run the Japan VLF sequence smoke test with the capture-specific manifests listed in `data/derived/models/japan_moshiri_sequences/manifests.txt`; treat it as an interface check only until the number of VLF-observed target windows grows substantially.
46. Require more than one observed Japan VLF capture in both chronological train and test periods before evaluating the Japan Transformer. The absolute coverage blocker is cleared, but seven windows remain insufficient for a reliable score and most target rows are still masked.
47. Use `data/derived/models/mixed_source_transformer_fixture.alignment.json` and [Transformer Fixture](model-fixture.md) as the current cross-source inventory. Implement the common window builder only after preserving domain-specific time scales and missing-modality masks.
48. Use `./scripts/build-common-transformer-fixture.sh` to refresh the 5,546-row mixed window fixture. Treat its `ready_for_smoke_training` status as a tabular/tensor interface gate only; build continuous per-dataset sequence inputs before patch-Transformer training.
49. Use `./scripts/materialize-common-transformer-sequences.sh` followed by a two-epoch `sequence_common_multimodal` CPU smoke run. The current run completes across 48 manifests but scores `0.489320` calibrated balanced accuracy, below the majority baseline; retain it as an interface/masking test only and do not tune against it.
50. Run `./scripts/audit-common-transformer-alignment.sh` before any mixed-source model comparison. The current audit finds 5,301 Italy seismic/VLF/astronomy rows, 8 Japan seismic/observed-VLF rows, and 167 fully co-observed synthetic sensor rows; acquire more temporally matched Japan VLF before evaluating Japan transfer.
51. Use `./scripts/compare-japan-synthetic-shapes.sh` and [Japan And Synthetic Shape Comparison](japan-synthetic-shape-comparison.md) as the current signal-shape gate. The first run finds Japan VLF low-band power `0.771` versus synthetic piezo `0.361`, and Japan seismic event energy is much sparser and heavier-tailed than the synthetic catalog. Tune rate/clustering and the causal piezo envelope before another transfer sweep.
52. Run `./scripts/evaluate-piezo-japan-shape-variants.sh`. Retain a slow-envelope setting only if it moves the piezo PSD and low-band ratio toward the Japan feature trace across multiple seeds without creating an artificial trend.
53. Run `./scripts/tune-japan-avalanche-events.sh` over multiple seeds and time-held-out episodes. Treat the current 25-event candidate as a rate-calibration control only; improve clustering without relying on a global event cap.
54. Use `data/derived/reports/japan-avalanche-policy-seeds/summary.csv` as the current multi-seed gate. The fixed policy is rate-stable enough for a control but fails clustering, so do not promote it as the simulator default.
55. Add a configurable clustered-loading/relaxation regime to the sandpile simulation, preserving localized source locations and deterministic seeds. The first per-source persistence smoke run was stable but did not improve clustering; do not promote it.
56. Retain `SOURCE_REGIME_DECAY=0.2`, `SOURCE_REGIME_BOOST=0.8`, and `TARGET_FILL_REGIME_FLOOR=0.25` only as a negative control. The 5,000-step probe remained stable but failed event-shape alignment.
57. Refactor the synthetic event aggregation boundary or add a longer-lived stress-release state. Compare event inter-arrival, burst-run, and PSD metrics without changing source coordinates or injecting independent events.
58. Use `data/derived/reports/avalanche-burst-extractor/summary.csv` as the current burst-extraction diagnostic. The `decay99_gap120` candidate improves rate, PSD slope, and tails without a global event cap, but remains a single-seed control.
59. Use `data/derived/reports/avalanche-burst-seeds/summary.csv` as the multi-seed diagnostic. Rate and tail behavior are promising, but burst clustering and PSD sign are not stable; do not use it for model fixtures yet.
60. Add train-only burst-threshold calibration: estimate the baseline-score threshold from training episodes, apply it unchanged to held-out seeds, and report event rate, burst runs, tails, and PSD without per-test-episode retuning.
61. Use `data/derived/reports/avalanche-burst-train-test/summary.csv` as the leakage-safe gate. The fixed threshold fails held-out rate transfer (`0.101–0.170` versus `0.084`), so the extractor is not ready for fixtures.
62. Retain the relative-baseline normalization as a negative control. It does not improve held-out rate transfer, so do not use it for fixtures.
63. Use the bounded source stress reservoir as the next simulator candidate. The 500-step probe is stable and produces localized releases, but it has not yet passed event-shape evaluation.
64. Retain the tested stress-reservoir parameters as a stable negative control. They produce releases without safety failure but only one extracted event over 5,000 steps.
65. Do not increase stress release mass blindly. The per-source cooldown control (`SOURCE_STRESS_RELEASE_COOLDOWN_STEPS=120`) is stable but still yields one extracted direct event over 5,000 steps. Redesign the stress-release coupling or event representation so localized releases create distinct, short-lived global activity episodes, then repeat the causal burst and safety gates.
66. Use the optional `*.source_stress.csv` output to compare source-local stress-release pulses with nearby avalanche activity using causal, per-regime normalization. The output is implemented and preserves source coordinates; evaluate it against the existing direct signal rather than replacing it silently.
67. Build the release-aware diagnostic and report lead/lag, local activity, and event-shape metrics. Promote only if it improves held-out multi-seed alignment without safety failures or independent event injection.
68. Run `scripts/analyze-source-stress-alignment.sh` over tagged episodes. The first 1,000-step cooldown result has 938 release rows, only `5.9%` with positive local excess activity, local/global excess-AUC ratio `0.037`, and median local peak lag `96` steps. This does not support a source-local precursor effect yet.
69. Repeat the release-aware diagnostic over multiple seeds and radii. Completed on seeds `40–43`: positive local excess was `2.2%` at radius 16, `6.8%` at radius 32, and `23.5%` at radius 64; local/global excess-AUC ratios were `0.010`, `0.043`, and `0.188`, with median lags near 90–102 steps. This is weak and spatially broad, so the stress reservoir remains a negative control.
70. Improve the spatial avalanche activity representation before further simulator tuning. Compact `*.avalanche_regions.csv` output is now available as a configurable regional grid, preserving locality without per-cell output. Use it to rerun the source-stress diagnostic and compare against the existing global signal.
71. Add a region-aware source-stress diagnostic using the regional table. Report activity in the release region versus matched non-release regions, with time-held-out seeds.
72. Track the Japan VLF archive until 28 July data are available. The first pre-event check covers 13 daily Moshiri CDFs from 15–27 July; July 26 is the highest robust-deviation day, but earlier elevated days prevent a precursor claim. Re-run with hourly event-day/post-event coverage and matched controls.
73. Keep the Italy transfer-trial artifact at `data/derived/models/real_transfer_trial/report.json` as the current chronological baseline. Compare future multimodal runs against its confusion matrix and historical-rate control, with missing-modality masks reported explicitly.
74. Compare the two Italy baselines using identical time ranges and target contracts before interpreting any apparent improvement. The mismatch is documented in [Italy Baseline Comparison](italy-baseline-comparison.md); do not attribute the transfer-trial difference to VLF or astronomy until the spatial feature and label definitions are matched.
75. Build a real-VLF holdout with observed variation before making a modality claim. A new Cumiana image was captured at `2026-07-29T08:45Z` and integrated; the descriptive association table now has four VLF-observed weeks, but the new target is pending. The separate M2.5 central-Italy table has 229/50 positive/negative rows, but its chronological test has only one negative and its `0.990909` score is majority-class driven. Keep it as a data-shape artifact, not model evidence.
76. Extend Cumiana capture coverage until at least three positive and three negative VLF-observed target weeks exist in the same threshold and horizon contract. Then run matched seismic-only, VLF-image-only, and full multimodal time-held-out baselines with training-only threshold calibration.
77. Completed the self-supervised VLF refresh: 280 rows, 257 causal windows, and 41 exploratory alerts at score `>=0.8`. Re-label the new `2026-07-29T08:51Z` window after its horizon matures, keeping the anomaly threshold and model checkpoint fixed for the audit.
78. Added the dated current-window audit `data/derived/reports/italy_data_coverage_20260729.json`: 280 INGV events, 284 VLF metadata records, 257 anomaly windows, and 4 VLF/seismic overlap weeks. Use this alongside the longer historical coverage report to avoid mixing time ranges.
79. Added capture continuity monitoring with `./scripts/report-vlf-capture-gaps.sh`. The current report finds 280 captures and 8 gaps over one hour, including a 308-hour gap before the July 29 capture; use it to verify the systemd collector is producing sustained VLF coverage before interpreting future anomaly/earthquake overlap.
80. Leave the collector running and rerun `./scripts/report-vlf-capture-gaps.sh` after several 30-minute intervals. Confirm that new captures are being added and that no multi-hour gaps recur before using future VLF anomaly windows in analysis.
81. The collector has since added a `2026-07-29T11:15Z` Cumiana capture. Current prospective summaries have 280 rows and one pending target each; continue monitoring the 30-minute cadence and rerun the gap report before the next matured-label refresh.
82. Ran the refreshed real-VLF versus synthetic-piezo embedding probe. The closest 25% synthetic windows improved centroid distance `3.045` -> `2.531` and nearest distance `2.186` -> `1.404`, but synthetic reconstruction MSE remained `11.604` versus real `0.562`. Treat inlier filtering as diagnostic only; next improve simulator signal-shape statistics before model training.
83. Ran the 20,000-step piezo shape sweep. `gain_burst` is the leading single-run candidate (`1.512` centroid, `1.028` nearest distance), with `fast_burst` close behind; validate both across multiple seeds and compare against the current profile before changing defaults.
84. Completed the multi-seed variant check with `./scripts/evaluate-piezo-vlf-variant-seeds.sh`. `gain_burst` led narrowly on the fixed alignment seed; the independent model-seed rerun gives means of `1.7488` centroid / `1.0537` nearest for `gain_burst`, `1.7558` / `1.0636` for `fast_burst`, and `1.7490` / `1.2575` for current. The preference is weak because per-run ranges are wide; do not promote a transform yet.
85. Repeat the cross-region smoke run with at least three seeds. Measure coordinate error, in-Italy rate, spatial dispersion, and duplicate-location rate; compare event count against the historical spatial-rate baseline before treating the output as more than an interface artifact.
86. Use `./scripts/trial-weekly-event-forecast.sh` as the current end-to-end event-list contract smoke test, not as a validated predictor.
87. Use `./scripts/balance-italy-synthetic-episode-rates.sh` only as an auditable training/observation-model diagnostic. It can thin overactive episodes, but it must not synthesize events for underactive episodes; the matched rerun is preferred.
88. Four pipeline defects were fixed and covered by regression tests (`tests/test_common_window_fixture.py`, `tests/test_cross_region_smoke_map.py`, `tests/test_japan_model_input.py`): the common-window fixture split now counts only labeled rows, so a growing pending-future tail can no longer empty the test partition; the cross-region smoke map now renders the most recently matured held-out week instead of the oldest; Japan `dataset_id` is hashed when a window is covered by many hourly CDFs, keeping sequence directory names within path limits while the full source list stays in its own column; and the burst extractor treats a zero quantile as "no quantile filtering" instead of silently dropping the weakest step. The regenerated `docs/images/cross-region-generative-smoke.png` now shows 4 generated coordinates against 0 actual events in the newest matured week, replacing the previous oldest-week view; the map remains an engineering visualization, not a forecast.

89. Two stale-input defects were found and fixed on 2026-08-09, both of which had been silently inflating apparent reproducibility:
    * `refresh-prospective-labels.sh` rewrote only the `COMBINE_START_DATE`-scoped combined catalogs and never touched `events_italy_all_available.combined.normalized.csv`, which is what the transfer trial, coverage report, VLF/event association, weekly forecast, catalog calibration, and cross-region smoke all read. That catalog was frozen at 2026-07-07 for a month. The refresh now rebuilds both `all_available` catalogs; verified purely additive against a full `backfill-ingv-history.sh` run (5,007 -> 5,013 rows, 0 removed).
    * `prepare-italy-spatial-model-inputs.sh` rebuilt its two upstream inputs only when missing, so a "refresh" reused Aug-4 spatial targets and reported an unchanged 478 anchors / 5,301 labeled rows. It now rebuilds by default (`REBUILD_INPUTS=0` restores the old behaviour). After the fix the table is 11,020 rows / 7,258 labeled across 580 anchors.
    * Treat any score that reproduces to six decimal places across a refresh as a staleness signal, not a stability result. Audit the remaining scripts in the `all_available` list for the same pattern.

90. Checked the Cumiana VLF record for precursors to the 2026-08-04 M4.3 near Pisa (event `46769822`, `2026-08-04T08:15:18Z`, 43.6925N 10.3263E, depth 8.2 km, 275 km from the Cumiana receiver). **No supportable precursor.** Details in [Pisa M4.3 VLF Check](pisa-2026-08-04-vlf-check.md). Two blocking facts: the collector has no captures at all between 2026-07-16 and 2026-07-29, so the first 8 of the 14 pre-event days have zero data; and the two highest-scoring days in the whole record (2026-07-29 max `0.9877`, 2026-07-30 max `0.9765`) are a capture-gap artifact, not a signal. With `lookback-steps=24`, every window straddling the 13-day gap mixes pre- and post-gap frames: those 21 windows average `0.9113` and the next 24 clean windows drop as a step function to `0.4074`. The clean pre-event stretch averages `0.4127`, *below* the pre-gap baseline `0.5429`, while the post-event period is the highest in the record at `0.7214`. The gap-aware guard this called for is now implemented; see item 91.

91. Implemented the gap-aware guard in `score-sequence-anomalies` (item 90 follow-up). Each window now carries `max_step_seconds` and `spans_capture_gap`; a window is flagged when any internal inter-frame interval exceeds `--max-capture-gap-seconds`, defaulting to `lookback_steps x median_step` (12 h for the current 24-step / 30-minute Cumiana record). Flagged windows can never raise an alert, and a flagged latest window sets the forecast status to `invalid_capture_gap`. Regression cover is in `tests/test_sequence_anomaly_capture_gap.py`, which pins the contiguous-block and step-recovery behaviour and confirms ordinary capture jitter is tolerated. **The rescored record shows 66 of 558 windows span gaps, and 43 of the 101 raw `>=0.8` alerts were gap artifacts — 43% of the historical alert record.** Gap-spanning windows average `0.7908` versus `0.5143` for clean windows. After filtering, 2026-07-29 and 2026-07-30 leave the top clean days entirely. Any earlier count of "exploratory alerts" from this scorer, including the 41 recorded in item 77, is inflated and should be recomputed before use.

92. **Resolved 2026-08-10; see item 93 and [Capture-Era Shift](capture-era-shift.md).** One confound plausibly explains three separate negative results from 2026-08-09 at once — the chronological spatial baseline scoring below chance (`0.4154`, item 6), all five shuffled controls beating real time order (item 8), and the self-supervised scorer treating the collector restart as the record's top anomaly (item 91). The Cumiana record splits into a sparse early era (2026-06-30 to 2026-07-16, with multi-day gaps and single-capture days) and a dense era from 2026-07-29 onward at a roughly 30-minute cadence. Chronological splits put the eras on opposite sides of the boundary; shuffling mixes them, which is why shuffling helps.

    Steps:

    * Compare VLF image-feature distributions between the two eras directly: per-feature mean, spread, and a two-sample distance for each of the 14 `vlf_image_*` and 7 `vlf_metadata_*` features. Report which features move most.
    * Check whether the shift is physical or instrumental. `vlf_capture_count`, `vlf_latest_age_seconds`, and `vlf_total_bytes` are aggregation artifacts of cadence, not signal, and will shift mechanically with capture density. Separate those from the intensity/band/streak features before drawing conclusions.
    * Re-run the grouped temporal baseline restricted to the dense era only. If the sub-chance score is a cross-era artifact it should move toward the majority baseline; if it persists within one era, the problem is the features or targets, not the split.
    * Re-run the permutation controls within the dense era only. A clean null requires controls that cannot leak era membership.
    * Do not "fix" this by dropping cadence-derived features or reweighting until the diagnostic says which mechanism is operating. Record the outcome here either way, including a negative one.

    Until this resolves, treat every Italy score in items 1, 6, 7, and 8 as uninterpretable rather than as evidence against multimodal value. They are currently confounded, not refuted.

93. **Completed the capture-era diagnostic (item 92). The confound is real, it explains the sub-chance score, and removing it does not rescue the model.** Full write-up in [Capture-Era Shift](capture-era-shift.md); reproduce with `./scripts/diagnose-vlf-capture-era-shift.sh`, then `./scripts/evaluate-italy-spatial-baseline.sh` and `./scripts/evaluate-italy-spatial-coordinate-control.sh` against the per-era CSVs it writes.

    * **Item 92's premise was wrong on one point.** The record is not a sparse era followed by a dense one. It is *two* dense eras at the same 30-minute cadence — `era_0` 2026-06-28 to 2026-07-05 (277 anchors, 5,263 labeled) and `era_3` 2026-07-28 to 2026-08-07 (301 anchors, 1,957 labeled) — separated by a collector outage with gaps of 104 h, 127 h, and 308 h and two isolated captures. The largest within-era gap is 15 h, an overnight stop.
    * **The chronological split boundary is the outage boundary.** Training runs to 2026-07-29T08:53Z and testing from 2026-07-29T09:23Z, so training is almost all `era_0` and the test partition is entirely inside `era_3`. That is why shuffling helped: it removed a shift the real split imposes.
    * **The shift lives in image content, not cadence.** Median absolute standardized mean difference by family: VLF signal `0.842` (max `1.325`), VLF cadence-derived `0.321` (max `0.474`), seismic `0.508`, astronomy `0.261`, quality `0.000`. All nine largest shifts are content features — bands 0-3, intensity, high-intensity ratio, and hot-colour ratio all fall, vertical streaks rise, bands 4-5 do not move (d `+0.03`), image size is unchanged. That pattern suggests a gain or colour-scale change across the outage, but derived features cannot establish it; compare raw spectrograms next.
    * **Targets shift too**, and this is genuine, not an artifact: positive rate `0.1543` -> `0.2427`, `seismic_max_magnitude` `2.65` -> `3.29`, `seismic_event_count` `4.94` -> `6.85`. Separately, `astro_capture_count` goes `0.823` -> `0.000`, so astronomy is absent from `era_3` entirely and every chronological astronomy ablation tests on a constant-zero feature.
    * **Restricted to one era, the sub-chance score disappears:** `0.655320` in `era_0` and `0.575000` in `era_3`, against `0.412604` on the full table. The `0.4154` in item 6 was a cross-era artifact. `era_0`'s `0.655320` is the same figure as the original grouped-time smoke baseline, because that 5,301-row table was essentially `era_0` alone.
    * **The within-era permutation null is clean, and the answer is unchanged.** Five controls per era at `EPOCHS=600` to match the real run — the earlier item 8 comparison ran controls at the script default of 100 epochs against a 600-epoch real run, which was not like-for-like. `era_0` controls mean `0.650519` (range `0.603404`--`0.667172`), `era_3` mean `0.592576` (range `0.572778`--`0.630354`); three of five beat real order in each era.
    * **The decisive control: dropping the cell coordinate columns collapses both eras to exactly `0.500000`.** `target_cell_latitude` and `target_cell_longitude` carry the largest weights in every fitted model. The fixed-cell spatial model is a static per-cell base-rate lookup with no temporal component, which is consistent with `seismic_only` and `vlf_only` already collapsing to `0.5`.
    * Do not reweight eras or drop cadence features on the strength of this. The blocking finding is the absence of temporal signal in *either* era, which no reweighting addresses.

94. Fixed a latent standardization defect found while reading item 93's fitted coefficients. All five copies of `scales.append(scale if scale else 1.0)` treated a near-constant column as varying: 4,199 copies of `125.69` accumulate a mean of `125.68999999999998`, giving variance `2.02e-28` and scale `1.42e-14`, which is nonzero and therefore used. The constant column then standardized to `1.0` instead of `0.0` and `astro_noaa_solar_cycle_f107_value` carried the largest weight (`-0.894`) in the `era_0` model. Here it was benign — same constant in train and test, so it acted as a second intercept, and the full-table score moved only `0.415351` -> `0.412604` — but a held-out partition carrying a *different* constant (next month's F10.7, a quality flag that flips after a collector change) would standardize to order `1e13` and saturate every prediction. Now guarded by a relative tolerance in `src/elfquake/models/scaling.py`, applied across `temporal_holdout`, `ablation_smoke`, `logistic_smoke`, `torch_tabular`, and `torch_sequence`, with regression cover in `tests/test_capture_era_shift.py`.

95. **Next up, in order — superseded by items 100–103.** (a) **Completed 2026-08-14; see item 96.** (b) **Now the binding constraint on every modality; promoted to item 103.** Re-examine whether the fixed-cell target design can express anything beyond per-cell base rate, given that removing coordinates zeroes the model — either the temporal features carry no information at this horizon, or the target contract needs per-cell rate residuals rather than raw occurrence. (c) **Completed 2026-08-17; see item 102.** `era_3` now runs `2026-07-28`–`2026-08-16`, 483 anchors and 6,802 labeled rows, and the within-era conclusions reproduce on 3.5x the test rows. (d) **Completed 2026-08-22; see item 106.** Audit the remaining scripts for the item-89 staleness pattern.

96. **Completed item 95(a). The Cumiana receiver's colour scale was changed during the outage, so `era_0` and `era_3` image features are not on a common scale and must not be pooled.** Full write-up in [Cumiana Colour-Scale Change](vlf-palette-shift.md); reproduce with `./scripts/diagnose-vlf-palette-shift.sh`. Every `last_E_VLF` capture embeds its own 96-step colourbar above a fixed `-100 dB … 0 dB` tick ruler. Across all 699 captures the ramp takes exactly two values with no intermediates: solid-red onset at step `59` for all 277 captures up to `2026-07-06T21:45Z`, and step `48` for all 422 captures from `2026-07-11T06:00Z` onward — a shift of 11 steps = **`11.58 dB`**, downward. The ruler, the right-hand frequency tick rows, and the `842x573` geometry are pixel-identical across both, so this is a colour-scale setting and not a re-plot. Three consequences. First, the pooling question is settled on its own terms: `vlf_intensity_*`, `vlf_hot_color_ratio`, `vlf_high_intensity_ratio`, and `vlf_band_*_mean` are all functions of pixel colour, and the same colour denotes a level `11.58 dB` lower after the change. Second, the change point sits **inside** the outage (`2026-07-06` → `2026-07-11`), so it is invisible to any diagnostic that compares only dense `era_0` against dense `era_3`. Third, the item-93 "bands 0-3 fell, bands 4-5 unchanged" split is not frequency-selective physics: bands 4-5 read the separate sub-1500 Hz zoom panel and sit deep in the palette's saturated region in both eras. Decoding pixels back to absolute dB through each image's own colourbar — hour-matched to `11:00`–`13:00` UTC against the diurnal cycle, over the rightmost 45 columns of the upper panel — leaves the late era `15.8`–`23.2 dB` lower across the four bands resolvable under both palettes (`-80.0 … -49.5 dB`, the overlap of the two displayed windows; the other four are censored by saturation and reported as such). **Not settled: whether that underlying level change is instrumental or atmospheric.** The evidence leans instrumental — broadband, roughly uniform over two decades of frequency, step-like, and coincident with an operator changing a display setting — but images alone cannot separate a front-end gain reduction from a quieter period, and this needs station metadata or operator contact. Regression cover is in `tests/test_vlf_palette_shift.py`.

97. **(a) completed 2026-08-21; see item 105(b). The features exist and a `17.9 dB` level step survives them, so (b) still applies and the eras stay separate. (d) is now the only open route.** (a) Add palette-inverted absolute-dB features to `src/elfquake/features/vlf_image.py`. Each image carries the colourbar it was drawn with, so dB features are era-invariant by construction and would remove the need to keep the eras apart — but they must record the censored fraction per capture, because the two palettes resolve different dB windows and a band below the shared floor is missing, not quiet. (b) Until then, do not pool `era_0` and `era_3` raw pixel features, and do not read any cross-era comparison built from them as physical. (c) Re-run `./scripts/diagnose-vlf-palette-shift.sh` after each capture refresh; a third palette variant would invalidate pooling again. (d) Ask the Cumiana operator whether receiver gain changed in the `2026-07-06`–`2026-07-11` window; that is the only route to settling the instrumental-versus-atmospheric question.

98. Raw capture coverage now runs to `2026-08-14`, well past the four-day `era_3` labeled window recorded in item 93. Dense days run `2026-07-29` to `2026-08-12` at the nominal 30-minute cadence (with `2026-08-06` and `2026-08-13` missing), against `2026-06-29`–`2026-07-06` for `era_0`. Rebuild the spatial model inputs so item 95(c) is evaluated against the coverage that exists rather than the coverage recorded a week ago — but note this is raw-capture coverage, and labeled rows still lag it by the seven-day target horizon.

99. **Superseded 2026-08-22 by item 107; the state described below no longer holds and should not be cited as current.** Status of astronomical data in transformer training, audited 2026-08-14: it was not incorporated in any meaningful sense, and the missing-modality mask that is supposed to say so was broken. Evidence, from `data/derived/models/common_transformer_fixture_sequences/italy_all_astronomy_sequence/` and `data/derived/multimodal/all_italy.spatial_vlf_image_windows.labeled.csv`:

    * **Acquisition is not running.** `data/raw/astronomy/captures/` holds 11 files across two days, `2026-06-29` and `2026-07-06`, against 699 Cumiana captures across 24 days. Nothing has been pulled in five weeks.
    * **Nothing writes to the astronomy root.** `deploy/systemd/elfquake-prospective.service` passes `ELFQUAKE_ASTRONOMY_METADATA_ROOT` into both `update-prospective-vlf-table` calls on every 30-minute run, but no `ExecStart` line fetches astronomy. The timer has re-read a frozen directory for five weeks. This is the item-89 staleness class in the service unit rather than in a script, and it should be counted against item 95(d).
    * **Exactly two channels reach the transformer**, per the fixture manifest `channel_fields`: `astro_capture_count` and `astro_noaa_solar_cycle_f107_value`. Neither is usable.
    * `astro_noaa_solar_cycle_f107_value` is **constant at `125.69` across all 11,020 table rows and all 9,082 sequence rows** — zero variance, no information. It is the *monthly* solar-cycle series and `astro_noaa_solar_cycle_f107_month` is stuck at `2026-05` while the table runs into August, so it is also stale. This is the exact column that produced the item-94 standardization defect.
    * `astro_capture_count` is **collector bookkeeping, not a measurement**: 10,051 of 11,020 rows are `0`, and the nonzero values (`1`x19, `2`x589, `7`x57, `9`x304) fall on 3 of the 17 fixture days — the days someone ran the fetch by hand. Feeding it to a model feeds it an indicator for collector activity, the same artifact class as the capture-gap and capture-era defects.
    * **The missing-modality mask never fires.** `quality_missing_astro` is `0` for all 11,020 rows and the sequence masks are `present=1` for all 9,082 rows, including the 10,051 rows with no astronomy capture at all. Cause: `src/elfquake/features/astronomy.py:60` sets the flag present if `captures or moon_phase or f107_value`, and `f107_value` is always non-empty because it comes from a once-pulled historical monthly series. `src/elfquake/models/real_transfer_trial.py:133` documents astronomy as "represented by an explicit missing-modality mask"; the mask exists but is unconditionally true, so the model is told astronomy is observed everywhere when it is observed almost nowhere.
    * **The connectors already exist and are unused.** `fetch-gfz-kp-ap`, `fetch-kyoto-dst`, `fetch-ncei-goes-xrs`, `fetch-f107-daily` and their four normalizers are wired into the CLI, and `src/elfquake/normalize/space_weather.py` defines the output schemas. There is no `data/derived/astronomy/` directory: they have never been run into the derived layer.
    * **Some history is already unrecoverable from the live endpoints.** `data/raw/astronomy/manifest.csv` marks `noaa_swpc_kp_3h`, `noaa_swpc_dst_1h`, `noaa_goes_xray_7d`, and `noaa_swpc_f107_30d` "confirmed not archival" — rolling windows. The June–August geomagnetic history must come from the archival mirrors (GFZ Kp/ap since 1932, Kyoto Dst, Spaceweather Canada daily F10.7, NCEI GOES XRS), not from these.

    Consequence for the modeling record: **no astronomy ablation to date is a negative result.** `seismic_astronomy` and `full_multimodal` cannot separate an astronomy contribution from a constant plus a collector counter, so astronomy's value is untested, not disproven. Do not describe it as tested.

100. **Priority queue for astronomy, ahead of items 95(b)–(d) and 97. (a)–(f) and (h) completed 2026-08-17; see item 101. (g) remains.**

    (a) Fix the mask contract in `src/elfquake/features/astronomy.py`. `quality_missing_astro` must reflect whether the window was actually observed, not whether a once-pulled monthly constant is on disk. A slowly varying historical series is background context, not an observation of that window. Add regression cover pinning that a window with no captures marks the modality missing.

    (b) Drop both current astronomy channels from the fixture. `astro_noaa_solar_cycle_f107_value` is zero-variance and stale; `astro_capture_count` is collector bookkeeping and must never be a model input. Keep them in the table as provenance if useful, but exclude them from `tensor_spec` channel selection.

    (c) Add a channel gate to the sequence/fixture builder that fails loudly on a channel that is constant across the whole axis or whose mask is `present=1` everywhere while its values are imputed. This generalises the item-94 fix from the standardizer to the builder, where it would have caught this five weeks earlier.

    (d) Backfill real geomagnetic history for the Cumiana window (`2026-06-28` onward) with the existing connectors: GFZ Kp/ap (3-hourly, CC BY 4.0), Kyoto Dst (hourly, non-commercial), Spaceweather Canada daily F10.7 (daily, from 2004-10-28). Normalize to UTC, preserve source identifiers, URIs, and provenance per the data rules, and write to `data/derived/astronomy/`.

    (e) Define the alignment from those cadences (3-hourly, hourly, daily) onto the 30-minute VLF anchors before building features. State the interpolation or hold rule explicitly and carry a per-anchor staleness field; do not let a daily value silently present as a 30-minute observation. This is the multimodal time-window alignment concern in the project priorities, and astronomy is the modality where the cadence mismatch is largest.

    (f) Replace `astro_usno_next_phase` with a continuous quantity. A next-event category is a sawtooth countdown, not a physical state; a lunar phase angle or tidal potential at the anchor time is both continuous and cheap to compute.

    (g) Only after (d)–(f) land, re-run the `seismic_astronomy` and `full_multimodal` ablations. Until then those runs measure a constant.

    (h) Add an astronomy fetch to `elfquake-prospective.service`, or a separate timer, so the collector stops reading a directory nothing writes to.

101. **Completed item 100(a)–(f) and (h) on 2026-08-17. Astronomy now reaches the model as observations with an explicit alignment rule; it is still untested.** Full write-up in [Astronomy Alignment](astronomy-alignment.md). What changed, against the item-99 audit:

    (a) `quality_missing_astro` now reports observation rather than computability. It is set only when Kp, Dst *and* F10.7 are all missing at the anchor, and ephemeris channels are excluded from the test by design — they are always computable, so letting them satisfy it would pin the flag to `0` forever, which is exactly what the old implementation did. Per-channel `quality_missing_kp`, `quality_missing_dst`, `quality_missing_f107` flags carry the detail. Regression cover in `tests/test_astro_features.py`.

    (b) `astro_capture_count`, `astro_sources`, `astro_latest_capture_utc`, `astro_usno_next_phase*`, and `astro_noaa_solar_cycle_f107_*` are gone from the prospective table. `src/elfquake/features/astronomy.py` is marked superseded and retained only for the older `build-multimodal-smoke` path.

    (c) `src/elfquake/models/channel_gate.py` runs inside `build_common_window_fixture` and raises on `constant_channel`, `unmasked_missing_channel`, and `empty_channel`. This is the item-94 standardizer fix generalized to the builder. A channel that is constant by design must be named with `--allow-constant-channel`, so the decision is recorded rather than inferred; `--no-strict-channels` downgrades to a report entry.

    (d) Real archives are normalized to `data/derived/astronomy/`: GFZ Kp/ap (276,496 rows, 1932 onward), Kyoto Dst (three months, hourly), Spaceweather Canada F10.7 (23,853 rows, 2004 onward). Kyoto's monthly pages are fixed-width, not whitespace-delimited — a missing hour is the sentinel `9999` and consecutive missing hours run together with no separating space, so a whitespace split silently merges hours. The parser slices by column. `dst_tier` is carried through normalization because recent months are realtime-only and **realtime values get revised**; the previous month is refetched on every run.

    (e) The alignment rule is zero-order hold, never interpolation: each channel takes the most recent reading whose observation interval has *closed* at or before the anchor, so a 09:00–12:00 Kp bin is not usable at 09:57. `astro_*_age_hours` carries the staleness, and the hold expires at 6 h (Kp, Dst) or 72 h (F10.7) rather than manufacturing a constant.

    (f) `astro_usno_next_phase` is replaced by continuous quantities from a new low-precision ephemeris (`src/elfquake/features/ephemeris.py`, Meeus truncated series, checked against the worked examples and 2026 lunation times to ~2 arcmin): lunar phase angle with a sin/cos encoding, illuminated fraction, lunar distance, and the degree-two lunar + solar tidal potential at the Italy box centre, with min/max/range over the lookback window.

    (h) `refresh-space-weather.sh` plus `elfquake-space-weather.{service,timer}` run daily. Deliberately not on the prospective job's 30-minute cadence: the Kp/ap and F10.7 sources are whole-history archives of roughly 16 MB and 2 MB and publish at most once a day. The prospective job now reads `--space-weather-root data/derived/astronomy` instead of a raw-capture directory nothing wrote to. **`--astronomy-metadata-root` is retained as a deprecated no-op** so the installed unit does not break before it is reinstalled; the units in `deploy/systemd/` need copying to `/etc/systemd/system/` and a `systemctl daemon-reload`.

    (g) **Done. Astronomy adds nothing measurable on held-out data.** See item 102 for the numbers. The features do reach the model — `build-tensor-spec` on the rebuilt fixture assigns **19** channels to the astronomy modality against the 2 the item-99 audit found, with `missing_cell_count` `5890`, so the mask fires for the first time — and the ablation still comes back null.

    Result over the 761 rebuilt anchors: `astro_kp` `0`–`7.333` (20 distinct), `astro_ap` `0`–`154`, `astro_dst_nt` `-150`–`+53` nT (101 distinct), `astro_f107` `94.8`–`258.1` (65 distinct), `astro_tidal_potential` `-0.804`–`+1.278` (761 distinct). The window contains a real geomagnetic storm, so there is something to test against. **This is not evidence that astronomy helps.** It makes item 100(g) askable for the first time; until those ablations run on held-out data, astronomy remains untested rather than disproven.

    The channel gate earned its place on its first real run, rejecting 24 defects in the existing fixture: 19 constant channels across the synthetic and Japan tables (`*_sample_count`, `relaxation_converged_*`, `unstable_cell_count_*`, `safety_released_mass_*`, `japan_ch*_valid_fraction_*`), now named in `scripts/build-common-transformer-fixture.sh` so the decision is recorded; and 5 unmasked-missing astronomy channels caused by a real defect in the fixture builder — a dataset that never carried a modality has no flag column for it, so the unioned row read blank, and blank is not "present". Blank `quality_missing_*` cells are now filled as `1`.

102. **Completed item 100(g) on 2026-08-17. Real astronomy and geomagnetic features do not improve held-out prediction. This is a negative result, and this time it is a real one.**

    An earlier draft of this item claimed a held-out ablation runner had to be written first. That was wrong: `evaluate_temporal_holdout` already evaluates every group in `ABLATIONS` on held-out rows with thresholds calibrated on training rows only. Only the in-sample `train-ablation-smoke` path lacks it.

    Run per era (item 96 requires it — the chronological split of the full table lands on the collector outage), grouped by time, 600 epochs, thresholds calibrated on training rows only. Calibrated held-out balanced accuracy, against a majority baseline of `0.5`:

    | Group | `era_0` | `era_0` no coords | `era_3` | `era_3` no coords |
    | --- | --- | --- | --- | --- |
    | `seismic_only` | `0.500000` | `0.500000` | `0.514024` | `0.514024` |
    | `seismic_astronomy` | `0.500000` | `0.500000` | `0.518123` | `0.518123` |
    | `seismic_vlf` | `0.500000` | `0.500000` | `0.507767` | `0.507767` |
    | `full_multimodal` | `0.500000` | `0.500000` | `0.494606` | `0.494606` |
    | `vlf_only` | `0.500000` | `0.500000` | `0.497627` | `0.497627` |
    | `all_features` | **`0.675409`** | `0.500000` | **`0.557356`** | `0.494606` |

    `era_0` is 4,199 train / 1,064 test rows; `era_3` is 5,434 / 1,368.

    Three readings.

    (a) **Astronomy contributes nothing.** `seismic_only` → `seismic_astronomy` moves `0.500000` → `0.500000` in `era_0` and `0.514024` → `0.518123` in `era_3`. That `+0.004` on 1,368 test rows is noise. Adding 19 real, varying, correctly aligned channels — Kp to `7.333`, Dst to `-150 nT`, a continuous tidal potential — changes nothing. The item-99 finding was that astronomy was untested; it is now tested, and it does not help at this horizon in this design.

    (b) **`full_multimodal` is worse than `seismic_only`** in `era_3` (`0.494606` vs `0.514024`), i.e. below chance. Adding modalities to this target design degrades it.

    (c) **The item-96 coordinate finding reproduces exactly, on 3.5x more `era_3` rows.** `all_features` is the only group above chance and the only one containing `target_cell_latitude`/`longitude`/`degrees`; removing them collapses it to `0.500000` and `0.494606`. Every other group is bit-identical with and without, because none of them ever contained the coordinates. The model remains a static per-cell base-rate lookup.

    **Do not read (a) as "astronomy is irrelevant to earthquakes."** It says these features, at a 7-day horizon, on 1.5-degree fixed cells, in a design whose only demonstrated signal is a per-cell base rate, add nothing. Item 95(b) — whether this target design can express anything beyond per-cell base rate — is now the binding constraint on every modality, not just astronomy. Testing more feature families against a target that only encodes a base rate will keep returning `0.5`.

103. **Completed on 2026-08-20. The fixed-cell target design carries seven independent label changes in its held-out partition. The row count was never the sample size.** Full write-up in [Target Design](target-design.md). Two new reproducible artifacts:

    * `./scripts/evaluate-italy-spatial-cell-stratified.sh` scores balanced accuracy *inside* each cell and averages over cells, so any cell-constant predictor scores exactly `0.5`. This is the third standing control, alongside the coordinate control and the permutation control, and it should be run on every fixed-cell result from now on. It also reports an explicit `stratum_base_rate` control — the per-cell training positive rate used directly as the score — so the quantity being neutralized is named and measured rather than inferred.
    * `./scripts/diagnose-spatial-target-design.sh` counts what a candidate design offers before any model is fitted: per cell, how many times the label changes between consecutive anchors, over the whole record and inside the same grouped-time held-out partition the evaluator forms.

    **Anchors are 30 minutes apart and the horizon is 7 days, so consecutive target windows overlap by `99.7%`.** A cell's label can change only when an event enters or leaves the horizon. Rows are not observations; label transitions are.

    * `era_0`: **zero of 19 cells** have a held-out label that varies at all. Its held-out window is 27.5 h against a 7-day horizon. The stratified metric is undefined, and the `0.675409` pooled `all_features` score from item 102 is entirely the per-cell rate.
    * `era_3`: 3 of 19 cells vary, each by **exactly one** transition across 72 anchors. `all_features` scores `0.604489` stratified against `0.557356` pooled and `seismic_astronomy` scores `0.625000`, but those come from three label changes and mean nothing. The `stratum_base_rate` control behaves exactly as designed: `0.677416` pooled, `0.500000` stratified.

    **The binding constraint is event supply.** The 802-anchor span holds 252 events at M≥2.0 and 68 at M≥2.5. The current 1.5° / M≥2.5 / 7-day design yields 27 full-record and 7 held-out transitions across a 11,989-row table. The sweep over cell size, magnitude threshold, and horizon gives full-record / held-out transitions:

    | Cells | M min | 1 day | 2 days | 3 days | 7 days |
    | --- | --- | --- | --- | --- | --- |
    | 0.75° | 2.0 | **111 / 32** | 88 / 23 | 83 / 18 | 61 / 10 |
    | 1.5° | 2.0 | **94 / 27** | 70 / 19 | 65 / 14 | 40 / 6 |
    | 1.5° | 2.5 | 31 / 10 | 31 / 8 | 29 / 6 | *27 / 7* |
    | 1.5° | 3.0 | 17 / 6 | 16 / 5 | 15 / 4 | 16 / 4 |
    | 3.0° | 2.0 | 51 / 14 | 20 / 7 | 9 / 2 | 2 / 0 |

    *Italic* is the design in use; the full nine-row table is in the write-up. Shortening the horizon helps at every cell size and threshold, lowering the magnitude threshold helps more than anything else (M≥2.0 is the catalog floor), and coarser cells saturate — 3.0° / M≥2.0 / 7 days reaches a positive rate of `0.879556` with **two** transitions in the whole record, which is the target saturation the fixed-cell decomposition was introduced to fix.

    **Recommended: 1.5° cells, M≥2.0, 1-day horizon** — held-out transitions `7` → `27`, two-class cells `10` → `15` of 19, positive rate `0.185170` → `0.100865`. The horizon is fixed when the prospective window table is built, not when targets are labeled, so this needs a separately scoped table; the exact commands are in the write-up. **Do not repoint the live 30-minute job.**

    **Every fixed-cell score reported so far — `0.415351`, `0.655320`, `0.575000`, `0.675409`, `0.557356` — was computed against single-digit held-out label transitions.** They are not refuted; they are uninformative, and the interval on any of them spans chance. This also reframes item 102: astronomy was not shown to add nothing, it was shown to add nothing *measurable against seven label changes*. That is a weaker claim than item 102 makes, and item 102 should be read with this correction.

104. **Completed on 2026-08-21. Two findings: the event catalog was four days stale and the live collector never refreshes it; and the shortened target design works but the era split still leaves twenty held-out label changes.** Full write-up in [Target Design](target-design.md). Reproduce with the `elfquake-fixed-cell-evaluation` skill; this run is pinned at `AS_OF=2026-08-21T11:22:36Z`, `CATALOG_END=2026-08-21T11:10:37Z`.

    **(i) The live 30-minute service does not fetch INGV events.** `elfquake-prospective.service` updates VLF image features and the prospective window table against whatever catalog is already on disk. Only `refresh-prospective-labels.sh`, run by hand, advances the catalog, and it had last run on 2026-08-17. Meanwhile `build-italy-spatial-vlf-targets.sh` defaulted `CATALOG_END` to wall-clock now, asserting coverage the catalog did not have, so **22 real events between 2026-08-17 and 2026-08-21 were labeled as non-events**, all inside the held-out partition. On the refreshed catalog `era_3` held-out transitions go 10 → **19**, scoreable cells 6 → **8**, and `seismic_only` stratified falls `0.652961` → `0.552836`. The largest apparent VLF-era result in the project was an artifact of missing events. `CATALOG_END` now defaults to the catalog's own `max(ingested_at_utc)`. **The collector defect itself is not fixed — see item 105(a).**

    **(ii) The design delivers and it is still not enough.** The scoped 1-day / M≥2.0 table gives 15,504 rows against 11,020, 98% labeled against 66%, positive rate `0.100718` against `0.185170`, full-record transitions 27 → **104**, whole-record held-out transitions 7 → **31**, cells ever two-class 10 → **15** of 19.

    **The 31 does not survive the item-96 era split.** `era_0` holds **1** held-out transition across 1,064 rows and one scoreable cell; `era_3` holds **19** across 1,976 rows and eight scoreable cells. Twenty in total. The split that makes VLF features comparable is the same split that removes the label variation needed to test them, and that conflict applies to every design in the item-103 sweep.

    `era_3` scores, all on the same 19 transitions: `seismic_only` `0.525464` pooled / `0.552836` stratified; `seismic_vlf` `0.515191` / `0.539445`; `stratum_base_rate` control `0.534581` / `0.500000`; `vlf_only` `0.506800` / `0.532717`; `full_multimodal` `0.489631` / `0.431988`; `all_features` `0.455515` / `0.404832`. Per cell the range is `0.300344`–`0.854430` on one to five transitions each. **Do not read any of these numbers.**

    (c) is now enforced in code: `_stratified_metrics` emits `label_transitions` per stratum and in the summary, and the CLI prints it beside every score.

    **New finding: the permutation control is not a null at all.** Shuffling target timestamps destroys the autocorrelation that makes consecutive rows near-copies, so it manufactures label variation. The shuffled controls carry **94–119** held-out transitions in `era_0` against the real run's **1**, and **315–342** in `era_3` against the real run's **19** — 17 to 100 times the evidence. They are a different, better-resourced task, not the same task made harder. **This retires the item-8 reading** ("all five controls beat real order, so destroying temporal structure makes the task easier") as uninterpretable; the item-93 era-leak mechanism and this evidence-count asymmetry are both present and cannot be separated at this record length. It does validate the metric: given 315–342 transitions the shuffled controls land on `0.500000`–`0.533923` stratified, a proper null converging on chance. A within-cell permutation preserving each cell's sequence length, positive count, and block structure would be a valid null; see item 105(d).

    (d) **The blocker is calendar time.** 419 Italian events at M≥2.0 across 81 days, through 19 cells, split by an unavoidable era boundary, yield twenty independent held-out label changes. Stop adding feature families. This is a data-volume statement and **not** evidence that VLF, astronomy, or seismic history lacks predictive value.

105. **(a) and (b) completed 2026-08-21. The collector is fixed; the era boundary is not removable.** The plan was to add evidence without waiting for calendar time, by making the catalog current and by putting both eras on one ruler. The first worked. The second did not: the ruler was fixable, the `17.9 dB` level step behind it was not, so the eras stay separate and the item-104(d) blocker stands. What remains is (c)-(f), none of which adds evidence to the current record.

    (a) **Completed 2026-08-21. The live collector now fetches INGV.** It previously ran every 30 minutes and never fetched events, so the target catalog was stale by however long it had been since someone ran `refresh-prospective-labels.sh` by hand. The fetch/normalize/combine steps are now in `scripts/refresh-ingv-events.sh`, called both by `refresh-prospective-labels.sh` and as the first `ExecStart` of `elfquake-prospective.service`. It fetches a rolling `LOOKBACK_DAYS=7` window — `combine-normalized-events` deduplicates by `event_id`, so chunks merge cleanly without re-pulling the whole record every half hour — tolerates a failed fetch so a network blip cannot stop VLF capture, and writes `data/derived/ingv/catalog_freshness.json`. `build-italy-spatial-vlf-targets.sh` and the `label-multimodal-targets` calls now take `CATALOG_END` from that report's `coverage_end_utc` rather than wall-clock now. Installed and verified on the 17:23 run: `fetch_status: ok`, 420 events, `coverage_end_utc` current. Check `catalog_freshness.json` before any evaluation, and confirm the deployed unit still matches the repo with `diff /etc/systemd/system/elfquake-prospective.service deploy/systemd/elfquake-prospective.service`.

    (b) **Completed 2026-08-21, and the premise was wrong. Palette-inverted absolute-dB features do not make the eras poolable.** Full write-up in [Cumiana Colour-Scale Change](vlf-palette-shift.md). Item 97(a) is implemented: `src/elfquake/features/vlf_image_db.py`, run by `./scripts/extract-vlf-image-db-features.sh`. All 824 captures decode through their own embedded colourbar, mean censored fraction `0.229`, `7.65` of 8 bands scoreable. Censoring is carried per band as item 97(a) required, and a band's level is **withheld rather than filled** once censoring passes 50%, because a band below the shared floor is missing, not quiet.

    **But a `17.9 dB` level step survives the inversion** (`./scripts/diagnose-vlf-db-era-step.sh`): median `-17.9`, range `-16.6` to `-21.6` across all eight bands from `200 Hz` to `15 kHz`, at `2.8` times the within-era day-to-day spread. Inversion removes the *display* change and cannot remove a gain change — decoding recovers dB as the receiver reported it, not dB at the antenna, so a front-end gain change alters the quantity plotted rather than the plot and passes through untouched. **Item 96 stands, the eras stay separate, and the transition budget does not improve.** The item-104(d) conclusion is unchanged: the blocker is calendar time.

    The evidence has moved further toward instrumental — the step is now on a common ruler, is broadband and roughly uniform rather than frequency-selective, and is about `1.5x` the size of the `11.58 dB` display change that accompanied it, which is what an operator cutting gain and then re-scaling the display to match would produce. That is circumstantial. Item 105(c) is still the only route to settling it.

    (c) Ask the Cumiana operator about receiver gain in the 2026-07-06 to 2026-07-11 window. A recorded gain change would let the correction be applied as a known constant rather than inferred.

    (d) **Completed 2026-08-21. A matched null exists, and the item-8 result does not survive it.** Full write-up in [Within-Cell Null Control](shift-control.md). `shift-spatial-targets` circularly shifts the whole labeled matrix in time: per cell the sequence length and positive count are preserved exactly and the run structure survives apart from the wrap seam, while the feature-label alignment is destroyed. Run it with `./scripts/evaluate-italy-spatial-shift-controls.sh`; the printed `transitions: N before, M after` is the check that it held (`74 → 76` on `era_3`, against the shuffle's `74 → 322`).

    **Held-out transitions, real against control:** `era_0` real 1, shift 3-6, shuffle 94-119. `era_3` real 19, shift 10-22, shuffle 315-342. The shift controls bracket the real run; the shuffle exceeded it by two orders of magnitude and was never a null.

    **The item-8 pattern is retired, not reversed.** Under the shuffle, 5 of 5 controls beat real order for every ablation in both eras. Under the shift the count is 0, 1, 2 or 3 of 5 depending on the ablation, with no systematic direction. The comparison items 8 and 93 drew cannot be made with that control and should not be cited again.

    **`era_3` stratified, real vs control mean:** `seismic_only` `0.552836` vs `0.461116` (0 of 5 controls beat it, but the margin over the best control is `0.0003` — real order ties its best control); `seismic_vlf` `0.539445` vs `0.483559` (1 of 5); `vlf_only` `0.532717` vs `0.532322` (2 of 5, level with its own null to four decimals); `all_features` `0.404832` vs `0.454386` (3 of 5). Every family added to seismic history lowers the score. **With a null finally matched on evidence, no modality separates from chance and nothing improves on seismic history alone** — consistent with items 102 and 104, and still not evidence of absence at 19 transitions.

    (e) Keep collecting. Re-run the item-104 evaluation via the `elfquake-fixed-cell-evaluation` skill when a single era reaches a held-out transition count in the low hundreds, not before.

    (f) Leave the per-cell rate residual and single-regional-target designs from item 103 untested until there is enough label variation to distinguish them.

    Item 95(d) is closed by item 106.

106. **Completed item 95(d). Audited every `all_available` consumer and the spatial evaluators for the item-89 staleness pattern; found six more instances, two of them live.** Write-up and the audit table in [Input Freshness](input-freshness.md). The shared guard is `scripts/lib/staleness.sh`: `require_fresh_inputs REFERENCE INPUT...` compares modification times, warns on stderr by default so a diagnostic run still produces its report, and exits `3` under `STALE_INPUTS=fail`. It never rebuilds anything — the artifacts it guards cost more than the reports reading them. Cover in `tests/test_staleness_guard.py`.

    (a) **The transformer was training on dead channels.** `common_transformer_fixture_sequences/` was 13 days behind `common_transformer_fixture.csv`, so the astronomy sequence still carried the two item-99 channels while the fixture had held item 100's 19 aligned channels since 2026-08-17. Rematerializing took the astronomy modality from `channel_count` 2 to 19, `row_count` 9,082 to 14,478, and gave it masks that actually fire (Kp/ap blank on 38 rows at the end of the record). `run-cross-region-generative-smoke.sh` now guards both hops. See item 107.

    (b) **Both weekly forecast scripts defaulted `AS_OF_UTC` to the literal `2026-07-08T00:00:00Z`.** A fresh catalog answering a frozen question — the same defect in the argument list rather than in a path, invisible to any timestamp check. Both now derive it from `catalog_coverage_end`, which reads `coverage_end_utc` from the freshness report; set `AS_OF_UTC` explicitly to reproduce an old run.

    (c) `analyze-italy-vlf-event-association.sh` and `report-italy-data-coverage.sh` read `real_vlf_anomaly_scores.csv`, 13 days behind the catalog; both weekly forecast scripts read `*.real_vlf_aligned_windows.csv` at 15 days and the aligned synthetic windows at 46. Nothing on the refresh path writes any of them — they come from `score-real-vlf-anomaly-forecast.sh` and `prepare-real-model-inputs.sh`. All four now warn before doing any work.

    (d) The five `evaluate-italy-spatial-*.sh` scripts each kept the existence-only rebuild guard that item 89 removed from `prepare-italy-spatial-model-inputs.sh` itself, so a refreshed labeled table stopped at the caller: the aligned dataset exists, the branch is skipped, the evaluation reports an old record under today's date. They now rebuild when the input is missing and warn when it is merely stale.

    (e) `catalog_coverage_end` is now shared rather than duplicated; `refresh-prospective-labels.sh` uses it in place of its inline copy.

    (f) The guard compares modification times and nothing else. It cannot see a file rewritten with identical content, or the frozen-argument case in (b). Those still need the item-89 tell: **a score that reproduces to six decimal places across a data refresh is a staleness signal, not a stability result.**

107. **Astronomy status as of 2026-08-22, superseding the item-99 audit: the modality is live, reaches both model paths, and does not help.** Item 99 described a frozen directory, two dead channels and a mask that never fired. All three are fixed — item 100 did the alignment, item 106(a) carried it into the transformer.

    * **Acquisition runs.** `elfquake-space-weather.timer` fetches GFZ Kp/ap, Spaceweather Canada F10.7 and Kyoto Dst daily; `data/derived/astronomy/` was rewritten `2026-08-22T07:53Z`. The 30-minute prospective timer reads those tables through `--space-weather-root`, so every anchor gets current values.
    * **The channels vary.** Over the 817 prospective anchors: `astro_kp` `0`–`7`, `astro_ap` `0`–`132`, `astro_dst_nt` `-146`–`+55` nT, `astro_f107` `94.8`–`258.1`, plus the ephemeris moon and tidal channels. The record covers a real geomagnetic storm, so the geomagnetic channels have something to be tested against.
    * **The masks fire.** `quality_missing_kp` takes both values; the per-channel sequence masks read `present=0` on the 38 rows where the GFZ 3-hour bin has not closed. `quality_missing_astro` is still constant `0` and correctly so — it is set only when Kp, Dst *and* F10.7 are all missing, which has not happened.
    * **The transformer gets 19 channels, and the run was verified end to end.** `italy_all_astronomy_sequence` after item 106(a): 19 channels, 15,960 rows, 840 time steps, Kp/ap masks reading `present=0` on 152 rows. The whole chain was then rebuilt from the live catalog on 2026-08-22 — labeled spatial table (15,960 rows, coverage end `2026-08-22T09:48:48Z`), fixture (16,260 rows, 12 datasets, channel gate clean), sequences, then `run-cross-region-generative-smoke.sh`. It completed on 11,004 train / 2,752 test rows: all three modalities `0.513960`, astronomy masked `0.511239`, seismic masked `0.511085`, Italy VLF masked `0.493117`, linear probe `0.498439`. Indistinguishable from `0.5` on one seed, and the masking test measures inference-time reliance rather than modality value. The run establishes that the interface works with 19 real channels and nothing more.
    * **The held-out answer is negative, and worse than negative.** On the item-104 design (`era_3`, 1-day horizon, `M>=2.0`, cell-stratified, 19 label transitions), `seismic_only` scores `0.552836` and `seismic_astronomy` scores exactly `0.500000` — the 21-feature model predicts the negative class on all 1,976 test rows after reaching `0.613508` balanced accuracy in training. `full_multimodal` is `0.431988`, `all_features` `0.404832`. Twenty-one features against nineteen transitions is the whole result; this measures the target design's evidence, not astronomy.
    * **Do not read a future positive result without a date-proxy check.** Over the 799 anchors of the labeled spatial table, `astro_f107` correlates `-0.880` with the anchor index, `astro_moon_phase_cos` `+0.838`, `astro_moon_illuminated_fraction` `-0.838`, `astro_moon_distance_km` `-0.730`, `astro_tidal_potential_min` `-0.604`. No future information enters any row, but under a time-based split those five approximate an indicator for which side of the split a row is on, and a model can use them to recover the era base rate rather than any physical state. The lunar ones will decorrelate as the record passes two lunations; `astro_f107` will not, while the record is short against the solar cycle. Gate any astronomy result against the item-105(d) shift control before treating it as physical.
    * **Next, and only when the evidence exists:** re-run the ablation through the `elfquake-fixed-cell-evaluation` skill when a single era reaches held-out transitions in the low hundreds (item 105(e)). Until then astronomy is in the same position as VLF — correctly wired, honestly measured, and untestable at this sample size.

108. **Routine checks, 2026-08-22.** (a) `./scripts/diagnose-vlf-palette-shift.sh` re-run over all 849 captures: **still exactly two palette variants and one change point**, so the item-96 era split is unchanged and the analyses built on it stand. `palette_0` holds 277 captures from `2026-06-29T09:45Z` to `2026-07-06T21:45Z` at `red_start_px` 59; `palette_1` now holds 572 from `2026-07-11T06:00Z` to `2026-08-22T14:00Z` at 48 — 150 more captures than at the item-96 check, all in the same variant. The single change point sits in the same outage with the same `-11.579 dB` display shift, and the common resolvable window is unchanged at `-80.0` to `-49.474 dB`. A "no change" result here is the point: a third variant would invalidate every cross-era comparison again.

    (b) **Measured the accrual rate of the blocking constraint.** `era_3` has produced 78 label transitions over 22.1 labeled days across 19 cells (`3.54` per day), of which the held-out final fifth sees about `0.71` per day — consistent with the 19 transitions currently observed. At that rate the held-out count reaches 100 around **2026-12-14** and 200 around **2027-05-04**, assuming `era_3` stays unbroken. This turns "wait for calendar time" into a date and sets the expectation for item 105(e): the next fixed-cell evaluation worth running is months away, not weeks.

109. **All-source Transformer run with the most recent matured week held out, 2026-08-22. The classifier collapsed to exactly `0.500000` and the coordinate head is beaten by climatology.** Rebuilt the whole chain first — labeled spatial table, fixture (16,279 rows, 12 datasets, channel gate clean), sequences — then ran `./scripts/run-cross-region-generative-smoke.sh`: synthetic masked pretraining, Japan self-supervised continuation, chronological Italy fine-tuning on seismic + VLF + astronomy, CPU, one seed.

    **The holdout is `2026-08-07T09:57Z` to `2026-08-14T09:57Z`.** It has to be the most recent week whose *outcomes are known*: labeled anchors end at `2026-08-14T09:57Z` and the 2,204 anchors after it are pending because the 7-day target horizon has not closed. Computing the split fraction that puts the boundary exactly seven days before the last labeled anchor returns `0.800000` — at the current labeled density the standard 80/20 split already is a one-week holdout. 11,020 train / 2,755 test rows, 677 test positives, 5 held-out label transitions.

    **Classification.** `italy_multimodal` fine-tune balanced accuracy `0.500000`; linear probe `0.499034`; masking astronomy `0.500000`, masking Italy VLF `0.500000`, masking seismic `0.496765`. Nothing moves. The same configuration on 16 fewer training rows scored `0.513960` earlier the same day (item 107), so that `0.514` was single-seed noise and should not be quoted as a result.

    **Coordinates, and the control that matters.** The coordinate head emitted its budgeted 5 continuous epicentres against 13 actual `M>=2.5` Italy events in the week. All five fall in the Alps and Po valley between `44.4N` and `46.7N`; eight of the thirteen actual events lie south of the southernmost prediction, and the week's largest event — the `M3.7` of the three-event Pisa cluster on 2026-08-12 — is missed entirely. One prediction did land `13.0 km` from the `M3.4` at `44.529N 7.247E`, which is what one close pair out of five looks like by chance.

    Median distance from a prediction to the nearest actual event is `152.3 km`. Two controls, both drawn without looking at the test week: uniform random points in the Italy bounding box give a median-of-medians of `198.3 km` (5th-95th `94`-`335`), so the model is inside that spread; **drawing five epicentres at random from the 1,686 historical `M>=2.5` events that occurred before the holdout opened gives `109.5 km` (5th-95th `32.7`-`178.7`), and `86.5%` of those draws are at least as close to the week's events as the model is.** The generative head is worse than climatology. Map at `docs/images/cross-region-generative-smoke.png`, inputs under `data/derived/models/cross_region_generative_smoke/map_inputs/`.

    **This is an interface check, not a forecast.** It confirms the all-source chain runs end to end on current data and emits continuous coordinates rather than grid cells. At 5 held-out label transitions it cannot do more, which is the item-103 constraint again.

110. **Tier-A evidence work, 2026-08-27. Held-out label transitions in `era_3` went from 2 to 31 with no additional calendar time, and a defect voided every VLF ablation in item 104. With 15.5 times the evidence the classifier still scores `0.502434`.**

    **(a) The item-104 tables were scored without VLF image features.** The 1-day / M≥2.0 design was built by writing `build-prospective-vlf-windows` output straight to a path named `all_italy.prospective_vlf_image_windows.h1m20.csv`, skipping the `join-vlf-image-features` step the live pipeline runs to reach that filename. The table had 47 columns against the live table's 63, missing all 16 `vlf_image_*` features. Because `vlf_only` resolves to `vlf_metadata + vlf_image + ...` (`src/elfquake/models/feature_groups.py:46`), item 104's `vlf_only` `0.506800`, `seismic_vlf` `0.515191`, `full_multimodal` `0.489631` and `all_features` `0.455515` were computed over capture counts, byte totals, JPEG dimensions and file entropy. **No spectrogram content entered any of them.** Those four numbers are withdrawn; `seismic_only` and `stratum_base_rate` in the same table are unaffected. Rebuilt through the join. See `MISTAKES.md`.

    **(b) `M≥2.0` was never the catalog floor.** Item 103 called it one and concluded the threshold could go no lower. It was the `min_magnitude` default of `src/elfquake/connectors/ingv.py:27`. The INGV FDSN service accepts `minmag=0`; what fails is `limit=50000`, which returns `HTTP 400` and looks like a rejected magnitude. The service caps `limit` at `10000`, so a long span must be chunked. Over `2025-08-01` to `2026-07-27` in 12 monthly chunks it returned **17,196 events down to `M0.0`**. Maximum-curvature completeness is **`Mc = 1.1`**, Aki MLE b-value `0.787` over the 9,390 events at or above it. `M≥1.5` yields `2.64` times the events of `M≥2.0`, matching the `10^(0.787x0.5) = 2.48` the b-value predicts. Working request shape and the frequency-magnitude table are in [Target Design](target-design.md). The `M≥1.5` catalog is stored under `data/raw/ingv/m15/` and `data/derived/ingv/m15/`; the subdirectory is deliberate, since `refresh-ingv-events.sh` globs at `-maxdepth 1` and would otherwise sweep a lower-threshold catalog into the `M≥2.0` combined tables.

    **(c) What the two changes bought.** Same anchors, same 1.5° cells, transitions counted as label changes between consecutive anchors, held out as the last 20% of anchor times. `era_3` only, since item 96 forbids pooling across the palette shift:

    | Design | Held-out transitions, `era_3` | Two-class cells | Held-out positive rate |
    | --- | --- | --- | --- |
    | 7-day / `M≥2.5` (previous default) | 2 | 2 of 19 | `0.2357` |
    | 1-day / `M≥2.0` | 21 | 9 of 19 | `0.1201` |
    | 1-day / `M≥1.5` | **31** | 14 of 19 | `0.2414` |

    A factor of **15.5** from target design and catalog threshold alone. The `M≥1.5` design also holds the positive rate at `0.2414`, close to the old `0.2357`, where the `M≥2.0` design degrades it to `0.1201`. `scripts/build-common-transformer-fixture.sh` now takes `ITALY_LABELED`, so the design a run trains on is one environment variable.

    **(d) The extra evidence did not produce a signal.** Full chain re-run on the 1-day / `M≥1.5` design — fixture 17,438 rows and 12 datasets, channel gate clean, 96 sequence manifests, then `run-cross-region-generative-smoke.sh`. Holdout `2026-08-16T07:30Z` to `2026-08-23T07:30Z`, which is nine days more recent than item 109's because a 1-day horizon matures a week faster. 13,376 train / 3,344 test rows. `italy_multimodal` fine-tune balanced accuracy **`0.502434`** against a training figure of `0.573554`; linear probe `0.499472`; masking astronomy `0.500000`, masking seismic `0.500736`, masking Italy VLF `0.489208`. Every ablation is within `0.011` of chance.

    This is the first `0.5` in the project that carries weight. At 2 transitions a chance score was uninformative; at 31 it is a considerably better-supported null. It is still not a demonstration of absence — 31 is well short of the low hundreds — but it is no longer *only* a statement about sample size.

    **(e) The coordinate head is again worse than climatology.** 6 generated epicentres against 8 actual `M≥1.5` events; median nearest-actual `255.4 km`. Drawing 6 epicentres from the 5,055 pre-holdout historical events gives a median-of-medians of `149.2 km` (5th-95th `69.6`-`269.4`), and **`93.1%` of those draws land at least as close to the week's events as the model does** — worse than item 109's `86.5%`. All six predictions cluster in the central Apennines and one Alpine point; five of the eight actual events are nowhere near them. Map at `docs/images/cross-region-generative-smoke-h1m15.png`.

    Nothing here is evidence that VLF, astronomy or seismic history predicts earthquakes.

111. **A5 archival backfill, 2026-08-27. The VLF route is closed at both ends; the astronomy route was already open and the doc saying otherwise was stale. Two collector services were found in `failed` state.**

    **(a) `abelian.org` no longer exists.** Every Abelian endpoint in the repo — `live-stream.php` (the `vlf15` raw Ogg stream) and `retrieve.php` (the archive form) — resolves to nothing. `getent` returns "Name or service not known" locally and `dig @1.1.1.1 abelian.org` returns **`SERVFAIL`** with no NS records, while `vlf.it` returns `NOERROR` from the same resolver. This is the domain's nameservers being gone, not a local block. Nine archive probes spanning 1 to 800 days back all failed at DNS before reaching HTTP. `src/elfquake/connectors/vlf_abelian_*.py`, the `fetch-vlf-abelian-cumiana-archive`, `probe-vlf-abelian-cumiana-archive` and `record-vlf-abelian-cumiana` commands, and the archived `docs/archive/vlf-abelian.md` notes are all dead code against a dead host; the row in [Source Inventory](source-inventory.md) is marked accordingly.

    This closes **two** options at once: A5's archive route and B3's "move from rendered JPGs to raw samples", which depended on the same `vlf15` stream. Raw VLF samples are not obtainable from any endpoint this project knows about.

    **(b) The live captures were never Abelian.** They come from `http://www.vlf.it/cumiana/last_E-VLF.jpg` (`data/raw/vlf/cumiana/manifest.csv`), which is alive and serving on schedule; `elfquake.service` is running normally. The two facts are unrelated and it was only luck that the dead host was not the capture host. `http://www.vlf.it/cumiana/` returns `403` (directory listing disabled) and no archive index is discoverable, so vlf.it serves *current* images only. **The sole remaining route to historical VLF is asking the operator**, which merges A5 into the item 105(c) email — that email is now the only path to both historical data and raw samples, not just to the receiver-gain question.

    **(c) The astronomy archives were already deep, and the "unconfirmed" note was wrong.** `data/derived/astronomy/gfz_kp_ap.csv` holds **276,576 rows from 1932-01-01**, and `f107_daily.csv` holds **23,883 rows from 2004-10-28**. Kyoto Dst is fetched per month. Astronomy needs no backfill work. It also cannot extend the modeling record on its own, because every anchor requires a VLF capture to exist.

    **(d) `elfquake-space-weather.service` had been failing since at least 2026-08-26, and the derived astronomy tables were four days stale.** Kyoto serves each month from exactly one tier and promotes months as they are revised. `refresh-space-weather.sh` pinned `DST_TIER=realtime` for both the current and previous month. Probed 2026-08-27: `202608` → `realtime` `200`, `202607` and `202606` → `realtime` `403`, `provisional` `200`. So the previous month 403s **every month, permanently, from the first rollover onward**. Under `set -euo pipefail` that 403 aborted the script *before* the normalize steps, so raw captures kept arriving while `data/derived/astronomy/*.csv` stopped advancing on 2026-08-23 — with no error visible to anything downstream. Every astronomy channel in the item-110 runs was four days stale. Fixed: tiers are now tried `final provisional realtime` and a month no tier serves is a counted warning rather than an abort. After the fix all three months normalized and August gained 4 days of rows.

    **(e) `elfquake-japan-vlf.service` is failing on a systemd start timeout**, killed mid-transfer after ~29 minutes of CPU having processed several files. Japan remains parked with 9 VLF-observed windows against 124 missing and nothing to train on, so this is recorded rather than fixed. Japan ISEE data remain research-use-only.

    **Lesson.** Two of three timer-driven collectors were in `failed` state and neither had surfaced anywhere in the documentation, the freshness guard, or any evaluation. `require_fresh_inputs` compares derived artifacts against the event catalog; it cannot see a collector that stopped, because the file it would check is the one that stopped being written. Check `systemctl list-units --all | grep elfquake` as part of the post-refresh routine.

112. **Eight days of accrued data, and the first seed ensemble, 2026-09-04. The ensemble shows the classifier is not distinguishable from chance and that three previously reported single-seed scores were all draws from one noise distribution.**

    **(a) What accrued.** 1,035 captures (was 849 at item 108), a 465-event `M≥2.0` prospective catalog and a 1,235-event `M≥1.5` catalog, and astronomy current to 2026-09-04. `era_3` held-out label transitions went **31 → 41** in eight days, an accrual of `1.25`/day against the `1.09`/day projected in item 110. The palette diagnostic still reports **exactly two variants and one change point**, so `era_3` remains unbroken across 758 captures from `2026-07-11` to `2026-09-04` and no cross-era comparison is invalidated.

    **(b) The Dst tier fix survived the case it was written for.** The space-weather collector failed for months on end whenever a month rolled over and Kyoto promoted the previous month off `realtime` (item 111(d)). September rolled over on 2026-09-01 with the fallback in place: `kyoto_dst_202609.csv` exists, the unit reports `Deactivated successfully`, and the derived astronomy tables are current. This is the first month boundary the collector has crossed without breaking.

    **(c) Five seeds, and the numbers stop supporting a point estimate.** The same configuration, same data, seeds `42`-`46`, on the 1-day / `M≥1.5` design with 15,701 train / 3,926 test rows and 806 test positives:

    | Ablation | Mean | SD | Min | Max |
    | --- | --- | --- | --- | --- |
    | `italy_multimodal` | `0.507415` | `0.024332` | `0.475160` | `0.541439` |
    | `without_astronomy` | `0.528825` | `0.029636` | `0.499995` | `0.572007` |
    | `without_seismic` | `0.525312` | `0.026032` | `0.500000` | `0.554203` |
    | `without_italy_vlf` | `0.482055` | `0.020724` | `0.448248` | `0.502616` |
    | `linear_probe` | `0.513098` | `0.018546` | `0.487159` | `0.538689` |

    The 95% confidence interval on `italy_multimodal` is **`0.4772` to `0.5376`**, which contains `0.5`; `t = 0.681` on 4 df against a `2.776` threshold. **The classifier is not distinguishable from chance.** Two ablations that *remove* a modality score higher than the full input, which is the signature of noise rather than of a modality being harmful.

    **(d) Three earlier "results" were the same distribution sampled once each.** The single-seed values reported in items 107, 109 and 110 — `0.513960`, `0.500000`, `0.502434` — all fall between the 40th and 60th percentile of this five-seed spread. None of them was informative about anything but which seed was drawn. Item 110's reading that `0.502434` was "the first `0.5` in this project that carries weight" was **overstated**: the weight came from the transition count, but the point estimate itself had a spread of `0.066` that went unmeasured. Report ensembles with an interval; a single-seed transformer score on this data is not a result.

    **(e) The coordinate head still loses to climatology, by less.** Holdout `2026-08-25T07:45Z` to `2026-09-01T07:45Z`, 7 generated epicentres against 10 actual `M≥1.5` events, model median nearest-actual `128.3 km`. Against a pool matched to the target (`M≥1.5` since 2026-06-01, 721 events) climatology gives `114.8 km` with **`57.8%`** of draws at least as close; against the deeper `M≥2.0` full-history pool (5,098 events, comparable to item 111) it gives `101.5 km` with **`73.7%`**. Both still favour drawing past epicentres at random over the model, though by much less than item 109's `86.5%` and item 110's `93.1%`. The two pools are not interchangeable and the shallower one is the matched control; quote the pool with the number.

    Nothing here is evidence that VLF, astronomy or seismic history predicts earthquakes.

113. **The spatial labeled table was never on the refresh path, 2026-09-04.** `refresh-prospective-labels.sh` built the prospective and `label-multimodal-targets` tables but **never** `all_italy.spatial_vlf_image_windows.labeled.csv`, which is the input every fixed-cell evaluation reads. On 2026-09-04 that table was 13 days old against a catalog current to the minute.

    This is the item-89 pattern with the guard pointed the wrong way. All five `evaluate-italy-spatial-*.sh` scripts call `require_fresh_inputs` on `SPATIAL_LABELS`, so the staleness would have been *reported* — but nothing anywhere wrote `SPATIAL_LABELS`, so the guard was watching a file that could only ever get older, and the fix for item 89 gave the appearance of coverage without it.

    Fixed: `refresh-prospective-labels.sh` now builds both designs — the 7-day / `M≥2.5` table for continuity with existing reports, and the 1-day / `M≥1.5` table used by current runs, including the `join-vlf-image-features` step whose omission voided item 104 (item 110(a)). The `M≥1.5` catalog is refreshed only when it already exists, so creating it stays a deliberate act. The refresh now ends by printing held-out transition counts for both designs, which is the "count before the score" rule of [Next Actions](next-actions.md) made automatic rather than remembered. First run after the fix, `era_3`: 7-day / `M≥2.5` gives **4** held-out transitions, 1-day / `M≥1.5` gives **41**.

    New helper `scripts/count-label-transitions.sh` prints anchors, labeled rows, held-out rows and positive rate, and full-record and held-out transition counts, with `ERA_START` to restrict to one capture era.

114. **Refresh after a 33-day gap, 2026-10-07.** Collection had continued (2,194 captures, 1,218-event `M≥1.5` catalog) but nothing had rebuilt the labeled tables since 2026-09-04, so the transition counts and the projection in `next-actions.md` were unchecked for a month. Collection timers do not run the refresh; it is a manual step.

    **(a) Palette.** `diagnose-vlf-palette-shift.sh` still reports exactly two palettes and one change point (2026-07-06 to 2026-07-11). `era_3` is unbroken: 1,917 captures from 2026-07-11 to 2026-10-07.

    **(b) Counts, `era_3` from `2026-07-28T08:51:25Z`.** 1-day / `M≥1.5`: full-record 407 transitions, **67 held out** (14 of 19 cells two-class), holdout opening 2026-09-26. 7-day / `M≥2.5`: full-record 49, 8 held out. **These are not comparable with the 41 and 4 of item 113**: the holdout is the most recent week with known outcomes, so it moved, and the full-record count is the steadier measure of accrual. The 100-transition projection for 2026-10-21 is therefore not confirmed or refuted by the held-out figure; re-check it against a fixed holdout definition.

    **(c) Collector failure.** `elfquake-japan-vlf.service` failed on 2026-10-07 with a start timeout during a slow ISEE download (34 min CPU). The timer remains armed. Japan is the research-only side track and does not affect the Italy counts.

115. **The June–December Cumiana record is lost, and the colour scale changed again, 2026-12-20.** The collector machine died during October–November. Its checkout and every capture lived on the `/chalet` disk (`WorkingDirectory=/chalet/github/elfquake` in the old units), and that disk is unreadable. The old system disk and an older desktop SSD hold the unit files but no captures or derived tables. Collection restarted on a new machine on 2026-12-12 (commit `3f47e11`).

    **(a) What is gone.** All Cumiana captures from 2026-06-28 to the failure date, including `era_3` and its 407 full-record transitions at item 114. Every labeled table, model artifact and count in items 96–114 that was derived from those captures can no longer be reproduced. The numbers stand as history; none can be re-run.

    **(b) Online sources checked.** The Wayback Machine holds only sparse snapshots of `last_E-VLF.jpg` in 2026 (13 May, 3 Oct, 10 Oct); that is not a series. `vlf.it` has no archive. `abelian.org` has not come back: Paul Nicholson, who ran it, died in August 2025 (HamSCI), and no successor host for its archive or for `vlf15` was found.

    **(c) Third palette.** `diagnose-vlf-palette-shift.sh` on 367 new captures reports red onset at step `56`, displayed window `-83.2 … -41.1 dB`. That is neither the `era_0` (`59`) nor the `era_3` (`48`) palette. The 3 and 10 Oct Wayback snapshots still read `48`, so the change happened between 2026-10-10 and 2026-12-12: `+8.42 dB` relative to `era_3`, inside an outage again, as in July. A new era, `era_4`, starts at `2026-12-12T17:45:00Z` with zero transitions. Like the earlier ones, it must not be pooled with other eras.

    **(d) Japan.** `elfquake-japan-vlf.service` now fails on every run because `ergsc.isee.nagoya-u.ac.jp` refuses TCP connections on ports 80 and 443, while `www.isee.nagoya-u.ac.jp` answers. The outage is at their end and no change was made. The 2,954 CDF files already pulled are intact.

    **(e) Hardware.** The machine now has an RTX 5070 (12 GB). The CPU-only rule is lifted; see the GPU section of [Next Actions](next-actions.md).

    **(f) First `era_4` count.** The `M≥1.5` catalog was rebuilt from 2026-06-29 (2,574 events), then `refresh-prospective-labels.sh` was run with as-of 2026-12-20T16:52Z. 1-day / `M≥1.5`, `ERA_START=2026-12-12T17:45:00Z`: 275 anchors; labels mature to 2026-12-18; **48 full-record transitions, 10 held out**, 8 of 19 cells two-class. The full-record rate, about 8 per day, is above the `era_3` average of about 5.8; the difference is within what one active week does. The refresh now defaults `ERA_START` to `era_4`.

116. **First GPU runs: label-free tile pretraining, learned vs RoPE position encoding, 2026-12-20.** CUDA PyTorch 2.14.1 on the RTX 5070. Tiles: 373 Cumiana `era_4` (298 train / 74 held out) and 2,007 ISEE Moshiri (1,605 / 402), 64×64, 1–14 kHz ([VLF Tile Pretraining](vlf-tile-pretraining.md)). Masked-patch transformer, 60% mask, 40 epochs, five seeds, time-ordered split per source. Each run took about 30 seconds. **No earthquake labels are involved, and none of this is evidence about earthquakes.**

    **(a) Interpolation explains the first result.** On Cumiana alone, RoPE scored `0.505` skill against the per-row mean, against `0.017` for learned positions. Linear interpolation along frequency, from the visible patches above and below, then reached held-out MSE `0.241` against RoPE's `0.214`: broadband sferics light whole time columns. Against the best of four cheap fills (zero, row mean, time interpolation, frequency interpolation, time+frequency average), RoPE's skill is **`+0.111 ± 0.036`** and learned is **`−0.767 ± 0.037`**. Without the interpolation baselines the first result would have been overstated by a factor of four.

    **(b) Correction, item 135. Equal epochs gave joint training more optimizer updates. The following comparison cannot establish transfer.** Pretrained on Cumiana and Japan together, the same 74 Cumiana held-out tiles (same masks, same per-source normalization) give RoPE skill against the best cheap fill of **`+0.273 ± 0.018`**, against `+0.111 ± 0.036` on Cumiana alone. On Japan held-out tiles it is `+0.492 ± 0.014`. With learned positions the joint model is still below the cheap fills on both sources (`−0.692`, `−0.111`).

    **(c) The diurnal probe does not pass.** Ridge R² for the UTC hour from embeddings: joint RoPE `0.446 ± 0.033`, joint learned `0.425 ± 0.011`, against `0.483` from per-frequency tile means. On Cumiana alone, embeddings score at or below zero against `0.095` for the spectrum (74 held-out tiles cover about 1.5 days, so that probe is weak). Mean-pooled embeddings so far carry less hour information than the raw spectrum.

    **Decision.** RoPE becomes the working default for tile pretraining, and Japan stays in the pretraining corpus. The encoder is not yet usable downstream: it must first match or beat the spectrum baseline on the diurnal probe. Candidates: pooling other than the mean, a longer mask schedule, a contrastive term across time.

117. **The diurnal probe passes once embeddings keep frequency rows and are scored per station, 2026-12-20.** This follows item 116(c), which had two faults. (1) Averaging the encoder output over all 64 patches discarded the frequency position that the spectrum baseline keeps. (2) The probe pooled both stations with UTC hour as the target, but Moshiri (UTC+9) and Cumiana (UTC+1) see the same UTC hour at different local times, so one linear fit across both is confounded by longitude.

    The fix: pool over time only (8 frequency rows × 128 = 1,024 dimensions, ridge α 10), then fit and score per source. Joint RoPE pretraining, five seeds, held-out R² for (sin, cos) of UTC hour:

    | Source | Mean-pooled | Frequency-row pooled | Tile spectrum |
    | --- | --- | --- | --- |
    | Cumiana `era_4` | `−0.015 ± 0.065` | **`0.220 ± 0.031`** | `0.095` |
    | ISEE Moshiri | `0.617 ± 0.027` | **`0.693 ± 0.018`** | `0.634` |

    Learned positions give almost the same probe values (`0.219 ± 0.077`, `0.692 ± 0.034`). The position encoding matters for reconstruction, not for this probe. The Cumiana figure rests on 74 held-out tiles covering about 1.5 days, so it is weak evidence and should be re-read as `era_4` grows.

    **Decision.** The exported embeddings are now frequency-row pooled (`vlf_tile_emb_0000`…`1023`). The encoder now passes both readiness checks (reconstruction against the best cheap fill, per-station probe against the spectrum). It is a candidate input for a small downstream model once `era_4` has held-out transitions in the low hundreds. With 1,024 dimensions against tens of transitions, that model needs strong reduction first (C3): PCA or band selection fitted on training data only.

118. **A3 count target, first run on `era_4`, 2026-12-20. No evidence. The machinery works, and the first apparent VLF gain was mostly hour of day.** New `evaluate-count-target` ([Count Target](count-target.md)): nested Poisson models (`cell_mean` → `clustering`, which adds recent cell counts and hour of day → `clustering_vlf`), with the VLF increment tested against an any-offset circular shift and a day-aligned shift. 1-day / `M≥1.5`, `ERA_START=2026-12-12T17:45:00Z`, 275 anchors, 19 cells.

    **(a) Evidence.** Held out: **20 count changes**, 10 label flips, 20 events in 8 cells. The count target doubles the evidence unit, as A3 predicted. Full record: 99 count changes against 48 flips.

    **(b) Clustering is real.** Recent cell counts plus hour of day cut held-out deviance from `0.711` (`cell_mean`) to `0.580`. Hour alone is worth part of that, which is unexpected for a 24-hour count window and is not yet explained.

    **(c) Summary image features fail.** Deviance rises to about 14, even with clipping. In the held-out days the sferic-driven features (vertical streaks, high-intensity ratios) sit 3–9 SD above their training values: a stormier stretch of weather, which a Poisson model extrapolates exponentially. `vlf_image_feature_count` (bookkeeping, item 110) is now excluded.

    **(d) Tile embeddings: small, consistent, not significant.** With 8 PCA components of the item-117 embeddings, the increment without the hour control was `+0.027`, above all 100 any-offset shifts. With hour in the baseline it falls to **`+0.0097`**: two-thirds of the apparent gain was diurnal. Across five encoder seeds the increment is `0.007`–`0.010`. The fraction of any-offset nulls at or above it is `0.000`–`0.055`. The day-aligned null has only 5 shifts in 8 days, so its smallest attainable p-value is `0.17`, and it cannot reject. **This is not evidence of VLF value.** It is a number to re-read once `era_4` passes about 20 days and the day-aligned null can say something.

    **Decision.** A3 is the scoring path for the fixed-cell design from now on, and binary flips remain a secondary report. The reading rule is in [Count Target](count-target.md): print the evidence first, clear both nulls, check several encoder seeds, and keep hour of day in the baseline.

119. **Correction (item 125).** ETAS-based count scores here are superseded. **C1: ETAS is a valid baseline on the catalog; on `era_4` it changes nothing yet, 2026-12-20.** New `etas.py` ([ETAS Baseline](etas-baseline.md)): space–time ETAS fitted by maximum likelihood with torch on the GPU (about 13 s for 1,400 events), forecasting 1-day cell counts as background plus first-generation triggering.

    **(a) Two fitting failures, both fixed.** With Omori normalized over infinite time, `p` ran to 1.000 and `K` to 1.7×10¹², because the two are not separately identifiable as `p → 1`. The fix is to normalize over 365 days. On a synthetic catalog with no clustering, the unbounded fit diverged to infinity; all parameters are now bounded by sigmoid transforms. The real fit sits inside the bounds and did not change.

    **(b) Catalog-only check: ETAS beats stationary cell rates.** Fitted to 2026-10-01 and forecasting 80 daily windows (703 events), deviance per cell-day is `1.037` against `1.152`, a gain of **`0.115` [0.041, 0.184]** (95% weekly block bootstrap). Fitted to 2026-11-01, over 49 days and 416 events: **`0.106` [0.042, 0.156]**. Branching ratio 0.50–0.55, background fraction about 0.58, `p ≈ 0.94`. Forecasts run about 20% low (no in-window cascades).

    **(c) On `era_4`, ETAS alone loses to the cell mean** (`0.792` against `0.711`). The cell mean is fitted on the same era's first six days, so it knows which cells are busy this week; ETAS underpredicts an active sequence in `cell_04` (observed 2.5 events a day, forecast 0.72). As a covariate on top of recent counts and hour (`clustering_etas`), it gives `0.588` against `0.580` without it: no gain on 20 held-out count changes.

    **(d) VLF on top of `clustering_etas`: `+0.0124`, not evidence.** The largest of 200 any-offset nulls reaches `+0.012411`, and the day-aligned null still has only 5 shifts. Same reading as item 118.

    **Decision.** `clustering_etas` is the default count-target baseline. The ETAS fit is re-run on each evaluation using events before the holdout only. Cascading the forecast (simulation or a 1/(1−n) correction) is a known improvement and not yet needed.

120. **Correction (item 125).** ETAS-based count scores here are superseded. **B1: after fitting out hour and space weather, the VLF embedding increment falls inside both nulls, 2026-12-20.** `evaluate-count-target --residualize` replaces each VLF feature with its residual after a ridge fit, on training anchors only, against hour harmonics (3) plus `astro_kp`, `astro_kp_max`, `astro_dst_nt`, `astro_dst_min_nt` and `astro_f107` ([Count Target](count-target.md)). Baseline `clustering_etas` (item 119), 8 embedding PCs, five encoder seeds, `era_4`:

    | VLF after removing | Increment | Any-offset null p | Day-aligned p |
    | --- | --- | --- | --- |
    | nothing | `+0.009`–`+0.013` | `0.000`–`0.085` | `0.00`–`0.20` |
    | hour harmonics | `+0.010`–`+0.015` | `0.000`–`0.025` | `0.00` |
    | hour + Kp, Dst, F10.7 | **`+0.002`–`+0.007`** | **`0.135`–`0.245`** | `0.20` |

    Removing hour changes little, because hour is already in the baseline. Adding the space-weather drivers removes most of the rest: the drivers explain 94% of the leading component on training anchors (46% held out). The held-out driver R² is negative for most other components: 11 drivers over 8 days overfit, and that limits how far the residuals can be trusted.

    **Reading.** The part of the embedding increment that survived the hour control (items 118–119) moves with the space-weather series over these 8 days. Over a short record those indices mostly drift, so this does not say whether the drift is ionospheric or something slower. It does mean nothing specific to VLF is left. Residualized embeddings are now the run to quote, and the script produces both.

    **Seed embeddings** for seeds 2–5 now live under `data/derived/models/vlf_tile_mae/seeds/`. Their earlier scratch copies were lost, which nearly reported one seed five times.

121. **Correction (item 125).** ETAS-based count scores here are superseded. **Weekly evaluation on a timer; the first run shows the embedding increment is unstable, 2026-12-20.** `scripts/weekly-evaluation.sh` (systemd `elfquake-weekly-evaluation.timer`, Mondays 04:30 UTC+1, after the backup) runs in order: label refresh, palette check, tile pretraining, then the count target with raw and residualized embeddings. It appends one line to `data/derived/reports/weekly/summary.tsv`. It takes 2.5 minutes.

    First line, 8 days into `era_4`, 281 anchors: 24 held-out count changes, 9 label flips, 20 events; palette unchanged in the era. Cumiana tile skill `0.252`; per-station probe `0.242` against spectrum `0.085`. Count deviance: cell mean `0.730`, `clustering_etas` `0.589`. **VLF increment: raw `+0.0023`, residualized `−0.0001`**, with any-offset p `0.21` and day-aligned p `0.33` on 6 shifts.

    Three hours earlier, on 6 fewer anchors and with the previous encoder, the raw increment was `+0.0124` (items 119–120). A fivefold change from one refresh to the next means the earlier figure was never stable. Read the weekly series, not any single line, and nothing before the day-aligned null has about 19 shifts (around 2026-12-31).

122. **Correction (item 125).** ETAS-based count scores here are superseded. **B2: the Cumiana record has no transmitter path; natural-noise proxies show nothing yet, 2026-12-20.** The published VLF-precursor observables need a named transmitter-to-receiver path. The Cumiana 1–15 kHz panel has none. MSK transmitters are above 15 kHz. Alpha 11.905 and 12.649 kHz show no excess over the local background, and 14.881 kHz is off the panel. The other vlf.it images are ELF, geophone and Schumann monitors. **Path-specific B2 cannot be done with data the project holds.**

    What was built instead is in [VLF Ionosphere Observables](vlf-ionosphere-observables.md) (`build-vlf-ionosphere-cumiana`, `--vlf-source ionosphere`). The same quantities are measured on the natural background in the 5.5–9 and 9–14 kHz bands: dawn and dusk shift against a template of reference days, night level, and night fluctuation. The panel time scale is 40.0 s per column, from tick lines 180 px apart. A half-level crossing was tried first and failed: the night level is not a plateau, and the crossings landed at the ±3 h window edges.

    Over 8 days of `era_4`, the shifts scatter by 25–46 min and the two bands agree at r ≈ 0.5. That scatter is as large as the published effects. Night fluctuation is noise (r = 0.12). Night level agrees across bands (r = 0.95) and fell about 10 dB in a week, tracking F10.7 (+0.67) and elapsed time (−0.65) about equally. Count-target increment over `clustering_etas`: `+0.0012`. The nulls are degenerate for a feature with about 7 distinct daily values: shifted copies wreck the fit (null means −0.34 and −0.77), so "beating" them means nothing. Residualizing overfits (held-out driver R² −6 to −24). The weekly job now records `vlf_incr_iono`. Read it after a month of one era.

    **Route to path-specific B2:** a receiver above 15 kHz with transmitter amplitude and phase logging, for example from a Cumiana or other Italian operator who logs ICV (20.27 kHz), GQD (19.6 kHz) or NSY (45.9 kHz), or a public narrowband archive.

123. **C5: the `era_4` VLF test is pre-registered, with an unseen test window, 2026-12-20.** [Pre-registration](pre-registration.md), tag `prereg-era4-v1`. The design:
    * **Split:** train on `era_4` to 2027-01-15, test 2027-01-15 to 2027-02-14, run on or after 2027-02-16.
    * **Feature and baseline:** residualized RoPE tile embeddings over `clustering_etas`.
    * **Nulls:** both, with 1,000 any-offset draws.
    * **Decision rule:** pass only if the increment is above 0, both null p values are at most 0.05, and at least 4 of 5 seeds are positive.
    * **Void** on a palette change, fewer than 50 held-out count changes, or fewer than 19 day-aligned shifts.

    The nine VLF configurations already scored on `era_4` are listed there. All of their held-out days fall inside the registered training period.

    `scripts/run-preregistered-test.sh` holds every setting, refuses to run early, and records any code diff since the tag. A dry run on 2026-12-18 to 12-20 returned VOID, as it should with 30 count changes. The weekly job now drops labelled anchors from 2027-01-15 on, so it cannot see the test window. To support this, `evaluate-count-target` gained `--holdout-start`/`--holdout-end`, and `pretrain-vlf-tile-mae` gained `--train-end`.

    **C3 is satisfied by construction:** the claim rests on a ridge Poisson GLM over at most 8 VLF features, and the transformer only supplies representations.

124. **A4: event-level scoring, VLF adds nothing on 15 held-out events, 2026-12-20.** [Point-Process Scoring](point-process.md), `evaluate-point-process`. The model:
    * frozen ETAS;
    * background modulated by `exp(theta . w(t))` on 30-minute bins;
    * baseline `w` = level plus two hour harmonics, so that diurnal detection is not credited to VLF;
    * fitted on training-era events, scored by held-out log-likelihood gain per event, with both circular-shift nulls refitting each time.

    On `era_4` (67 training events, 15 held out), residualized embeddings gave `−0.029` nats/event (any-offset p 0.51, day-aligned 0.57). Ionosphere observables gave `−0.298` (p 0.99). A planted modulation (`theta = 0.6`) is recovered within 0.06, and gives positive held-out gain (`tests/test_point_process.py`).

    The first run reported `+1.57` nats/event on **zero** held-out events. `--holdout-end` in the future put the 80% split past the data, and the gain was divided by `max(1, 0)`. The record now ends at the last labelled target window, and an empty side raises.

    Exploratory, the tenth variant beside the registered test. The weekly job records it (`pp_*` columns) with `--holdout-end 2027-01-15`.

125. **Seismic-only cycle and corrected ETAS checks, 2026-12-28.** The catalog and count-target paths included future locations in the background density. Only triggering now receives catalog updates. Retire the affected ETAS count results in items 119–122 and weekly runs through December 28. The separate point-process background already used fit events alone.

    Repeated the two [catalog checks](etas-baseline.md) with the December 28 03:36:47 UTC M≥1.5 snapshot, ending December 20 UTC. On 80 days (703 events) the deviance gain per cell-day was 0.093 [0.031, 0.150]. On the overlapping final 49 days (416 events) it was 0.080 [0.026, 0.118]. These are weekly block bootstrap 95% intervals. ETAS still undercounts.

    A separate pull covering through 13:54:30 UTC supplied 1,376 fit events after burn-in inside 19 cells. Issued the December 29 UTC count forecast at 13:56:45 UTC on December 28. The frozen report is `data/derived/reports/seismic_cycle/2026-12-29.json`. Score after the day closes. No prospective skill established.

126. **Two archived daily replays, 2026-12-28.** Using M≥1.5 INGV pulls captured December 20 at 19:50:31 UTC and December 21 at 07:52:45 UTC, refit independently for the following UTC day. Scoring used the December 28 13:54:30 UTC snapshot. On December 21 (6 events), mean deviance per cell was 1.057 uniform, 0.492 historical cell rate and 0.500 ETAS. On December 22 (12 events) it was 1.588, 0.722 and 0.778 respectively. The two issue leads differ. These retrospective checks cannot rank the models reliably.

    The [daily workflow](etas-baseline.md#seismic-only-daily-cycle) preserves the first forecast and first score per UTC day. A fresh pull at 14:04 UTC left December 29 pending with zero scored dates. Archived replays and manual rescoring stay separate.

127. **December 28 partial-day maps (retrospective).** From 00:00 to 15:09:32 CET the INGV M≥1.5 pull contained five events. Only two were inside the 19 fixed cells, where ETAS expected 4.30. Both workflows used pre-midnight event times from the later snapshot, which can include revisions. The trial generator (seed 42, seismic history only) sampled seven points before cutoff in the broader query box. The two maps in `data/derived/maps/2026-12-28/` use different spatial domains. Neither is a prospective score.

128. **The center rule leaves gaps in Calabria and northern Sicily, 2026-12-28.** The [coverage experiment](etas-baseline.md#coverage-experiment) used the December 28 14:09:32 UTC snapshot. Over October 1 through December 19 inclusive, 19 cells covered 640 of 796 M≥1.5 epicenters inside the Italian land outline. Including all 42 overlapping squares covered 796. The three missed events in item 127 also fall within the extra squares.

    On the same original 19 cells, expanding the fit changed ETAS deviance from 1.059 to 1.060. The added cells gained 0.621 over their historical rates, falling to 0.010 when the busiest added cell was omitted from scoring. Of 706 added events only 156 fell inside the land outline. Keep the current daily series unchanged and test the land domain separately before adopting a wider grid.

129. **ETAS does not reliably beat recent activity in the matched land and sea checks, 2026-12-28.** The [domain comparison](etas-baseline.md#matched-land-and-sea-scores) uses the same archived snapshot as item 128. Of 1,409 events in the expanded squares over 80 days, 796 were on Italian land, 564 at sea and 49 in neither mask. At zero lead ETAS gained 0.032 per land cell-day over stationary rates (95% weekly block interval −0.001 to 0.058). At sea the gain of 0.420 fell to 0.021 when the busiest sea cell was omitted. ETAS expected 573 land events and 321 sea events. The undercount remains substantial.

    At ten hours’ lead, the recent baseline, an equal blend of the historical rate and the previous week’s daily rate, scored better on land at both cutoffs. The sea comparison changed sign. All four paired gain intervals include zero. These are exploratory overlapping windows using revised event times.

    Froze a separate December 29 recent baseline for the original 19 cells at 14:56:28 UTC on December 28 using exactly the original training snapshot. Totals were 6.87 recent, 6.33 ETAS and 8.17 historical. The issued ETAS file is unchanged. No prospective scores yet.

130. **Daily seismic timer enabled, 2026-12-28.** The installed user service completed a manual check successfully and the timer is active. First scheduled run December 29 at 14:00 UTC. User lingering is off. After a reboot, the persistent timer resumes at login and catches up a missed activation. It cannot issue forecasts for elapsed days.

131. **December 29 reboot check.** The daily seismic timer resumed and is due at 14:00 UTC. An independent INGV pull through 08:54:14 UTC contained one M1.5 event on the Swiss side of the border outside the original cells. The scoring guard kept December 29 pending.

    The overnight backup failed at 03:36 CET. After reboot the 256 GB disk previously at USB 3-13.4 was absent, so the device timed out before the filesystem check. The mounted Intenso SSD at 3-13.3 is a different device. A duplicate /backup entry in /etc/fstab also produced a warning. No mount configuration was changed.

132. **Backup mount recovered with an ext4 warning, December 29.** The single fstab entry resolved to the ORICO third partition. Journal recovery delayed the manual mount for about 21 minutes. The concurrent systemd check aborted because the partition was busy. At 10:40 CET the kernel reported recovery complete and recommended e2fsck. Verified one read-write mount at /backup, 86 GiB available and the last backup marker still December 27 02:44:27 UTC. Repair and verification are recorded in item 133.

133. **ORICO backup restored and verified, December 29.** After the owner repaired and remounted the filesystem, the configured UUID matched /dev/sda3 at /backup and the ext4 error count was zero. The backup service completed at 10:10:36 UTC. After flushing writes, a checksum dry run found no differences for the 3,581 included regular files (513,574,893 bytes). The existing vlf/japan exclusion remained in effect. The nightly timer is active.

134. **Credited joint VLF training, December 29.** The weekly workflow already uses Cumiana and [Moshiri observations by Shiokawa and Otsuka (2022), ERG Science Center, ISEE, Nagoya University](vlf-japan-isee.md#training-credit). An isolated 40-epoch RoPE run on the RTX 5070 used seeds 1–5. Cumiana had 631 training and 157 held-out tiles with one gap tile. Moshiri had 1,655 training and 414 held-out tiles. Verified attribution in the report, checkpoint and all 2,858 embedding rows.

    Cumiana reconstruction skill over the best cheap baseline averaged 0.4972 (95% interval 0.4829 to 0.5115). The frequency-row UTC-hour probe underperformed the tile spectrum, with mean R² −0.1358 (−0.1944 to −0.0771) against −0.0133. No earthquake labels were used. This run alone cannot isolate any Japan contribution.

135. **The reconstruction gain reverses at equal optimizer updates, December 30.** Reused the frozen December 29 snapshot and the credited [Shiokawa and Otsuka (2022) Moshiri data, ERG Science Center, ISEE, Nagoya University](vlf-japan-isee.md#training-credit). All arms used seeds 1–5, 631 Cumiana training tiles and 157 held-out Cumiana tiles with matched masking and interpolation scores. Mean reconstruction skill and 95% Student intervals were 0.4972 [0.4769, 0.5174] joint, 0.3970 [0.3754, 0.4185] Cumiana alone at 40 epochs and 0.5186 [0.4935, 0.5436] Cumiana alone at 144 epochs. The paired joint advantage was 0.1002 [0.0795, 0.1209] at equal epochs and −0.0214 [−0.0367, −0.0061] at 1,440 updates each.

    Joint frequency-row UTC-hour R² was −0.1358 [−0.2188, −0.0527], better than the equal-update control at −0.6273 [−1.0348, −0.2198] but below the spectrum at −0.0133. These intervals describe seeds on one split. No earthquake labels were used. Keep the registered protocol fixed. [Reproduction commands](vlf-tile-pretraining.md#comparing-training-sources).

136. **First scheduled seismic cycle and post-repair nightly backup succeeded, December 30.** The December 29 14:00 UTC cycle froze the December 30 forecast. The backup marker advanced to 02:31:23 UTC December 30 with zero ext4 errors. A separate preliminary pull through 06:41:35 UTC on December 30 contained two December 29 events inside the 19 forecast cells. All three nonuniform estimates exceeded that count. Keep this preview out of the daily score series until the reporting buffer expires.

137. **Fresh Cumiana replay, December 30.** All ten runs reproduced the original masked MSE to six decimals. After excluding one overlap, 44 new tiles covered December 29 10:02:20 to December 30 08:15 UTC. At 1,440 updates, reconstruction skill against the best simple baseline was 0.5345 [0.5084, 0.5605] for Cumiana alone and 0.4833 [0.4505, 0.5161] with [Moshiri](vlf-japan-isee.md#training-credit) (Shiokawa and Otsuka, 2022, ERG Science Center, ISEE, Nagoya University). The paired difference was −0.0512 [−0.0640, −0.0384]. Training-period validation chose ridge penalty 1,000 for every frequency-row probe and 10 for the raw spectrum. Joint UTC-hour R² improved from −0.0630 [−0.1115, −0.0146] to 0.1817 [0.1084, 0.2549]. Cumiana alone reached −0.1132 [−0.1826, −0.0438]. The joint gain over the tuned spectrum (0.1669) was inconclusive at +0.0148 [−0.0585, +0.0880]. These 95% intervals cover seed variation on less than one day. No earthquake labels were used. See the [replay procedure](vlf-tile-pretraining.md#later-cumiana-captures) and local `data/derived/models/vlf_tile_mae/followup_20261230/followup.json`.

138. **The registered VLF baseline loses to ETAS alone, and post-registration changes were never logged, 2026-12-30.**

    **(a) Baseline.** With the corrected ETAS (finding 125), mean Poisson deviance per held-out cell-anchor on three consecutive splits, all inside the registered training period:

    | Held out (UTC) | Events | Cell mean | `clustering` | ETAS alone | ETAS + hour | `clustering_etas` (registered) |
    | --- | ---: | ---: | ---: | ---: | ---: | ---: |
    | Dec 18 to 21 | 30 | 0.967 | 0.773 | **0.713** | 0.743 | 0.786 |
    | Dec 21 to 24 | 20 | 0.980 | 0.977 | **0.714** | 0.767 | 1.024 |
    | Dec 24 to 27 | 21 | 1.350 | 1.547 | **0.813** | 0.848 | 1.614 |

    Lower is better. Few events, but the order of ETAS alone and the registered baseline is the same each time. VLF could pass by repairing an overfitted baseline. On the weekly split of December 28 (22 events), recomputed with the fix, the residualized embeddings scored `-0.056` over `clustering_etas`.

    **(b) Unlogged changes.** Commit `306da16` (2026-12-21) changed the scoring after registration and cited "log item 125", an entry never written. That number was later used for other work. The changes: each null shift now refits the PCA and residualization, because fitting once was reported to reject pure noise 16-18% of the time; p-values count the real alignment as one draw; a regional target scope was added; and the Cumiana panel span was corrected from 8 h to 7.77 h. The citations now point here. The 16-18% figure was not re-measured.

    **(c) Power and false positives.** `scripts/simulate-preregistration-power.py`, 200 repeats, real autumn counts, synthetic features, day-aligned null. With no signal, the per-cell design passes 6% of the time against either baseline. With a planted correlation of 0.4, 0.7 and 1.0 it passes 25%, 69% and 100% over ETAS. Regional scoring gives the same rates over ETAS. The code comment that a regional signal is invisible per cell is therefore not supported and was removed. The simulation omits residualization, the any-offset null and the seed rule.

    **Decision.** [Pre-registration v2](pre-registration-v2.md) is drafted with ETAS as the baseline. Version 1 stands until v2 is approved, tagged and pushed.

139. **Base rates for a useful forecast, and a possible VLF path source, 2026-12-30.** INGV FDSN pull, `M≥3`, latitude 35 to 48, longitude 6 to 19, 1985-01-04 to 2026-12-29: 13,219 events, including 875 M4+, 79 M5+ and 22 M5.5+. The box includes areas outside Italy.

    **(a) Warning.** "Not an aftershock" here means no equal or larger event within 50 km in the previous 90 days. Of 52 such M5+ events, 27% had an M3+ within 30 km in the previous 7 days, 35% within 30 days, and 17% had an M4+ within 7 days. Smaller foreshocks are not counted.

    **(b) False alarms.** Of 551 isolated events from M4 to below M5, 6 (1.1%) were followed by an M5+ within 30 km and 7 days. For M3 to below M4, 6 of 5,653 (0.11%). Deterministic alarms from recent seismicity would be nearly always wrong.

    **(c) VLF paths.** [INFREP](https://infrep.iwf.oeaw.ac.at/?p=5) lists 8 receivers, one at L'Aquila, and 10 transmitters including ICV at 20.27 kHz, at 60-second resolution. Access is on request. The pages do not state terms, station dates or which receivers record ICV. Status: candidate, no sample pulled.

    **(d) Waveforms.** INGV `dataselect` returned one hour of `IV.NRCA..HHZ` for 2026-12-28 (450,048 bytes) and HTTP 204 for 2016-10-30. Archive depth is unverified.

    **(e) Long catalog.** Pulled `M≥2` for 1985-01-01 to 2026-12-30 in 168 quarterly files under `data/raw/ingv/long_catalog`: 108,813 distinct events, no file at the 10,000-row limit. In the years sampled, duration magnitudes (Md) dominate to 2001 and local magnitudes (ML) from 2005. The most common magnitude is 2.3 to 2.4 before 2005 and at the 2.0 cutoff after, so early completeness is probably near 2.5 or worse. A fit across the change needs a magnitude check first.

    **Decision.** Add an M4+ 7-day forecast target and reorder the queue around the long catalog ([Next Actions](next-actions.md)).

140. **Pre-registration v2 registered, version 1 withdrawn, 2026-12-30.** [Version 2](pre-registration-v2.md) keeps the dates, target, feature, seeds and nulls. The baseline is now ETAS, and a pass also requires beating the cell mean, `clustering`, ETAS alone and `clustering_etas`. Registered 16 days before the test window opens, tag `prereg-era4-v2`.

    `scripts/run-preregistered-test-v2.sh` holds every setting. It refuses to run before 2027-02-16, and a dry run refuses dates past 2027-01-15. The decision rule is in `prereg_verdict.py`, with a test for each condition. A reduced dry run (2 seeds, 2 epochs, 5 shifts) on training dates completed and returned VOID on too few day-aligned shifts, as it should. Its other numbers are not results.

    The weekly job now uses the ETAS baseline. Its summary columns changed, so the next run starts a new `summary.tsv` and keeps the old one beside it.

141. **ETAS with a cascade correction beats every simple baseline over 18 test years, 2026-12-30.** [ETAS on the Long Catalog](etas-long-catalog.md). Sparse fit on INGV `M≥2.5` from 2005-05-01, equal to the dense fit to four decimals. Rolling yearly tests 2009 to 2026, 231 cells of 0.5 degrees. Retrospective, on a revised catalog.

    **(a) Gain.** Against the best simple baseline (half smoothed rate, half last week's count), in nats per event with 95% intervals over years: 0.442 [0.205, 0.723] for 1-day M4+, 0.270 [0.041, 0.595] for 7-day M4+, 0.196 [0.070, 0.365] for 1-day M2.5+. The 7-day M2.5+ gain of 0.119 is inconclusive. Finding 129 was inconclusive on 80 days without the correction.

    **(b) The undercount is explained.** First-generation forecasts expected 51% to 70% of events. Correcting for triggering inside the window gives 88% to 100%.

    **(c) Limits.** Flagging the top 5% of cell-weeks catches 55% of M4+ events but 28% of the 182 isolated ones (17% from long-term rates). At 1% it catches 9% of isolated events. On 7-day M4+ ETAS lost to the recent-activity baseline in 2009 (L'Aquila), 2016 (central Italy) and 2023.

    **(d) No clear value from a longer parameter fit.** Against a 180-day fit sharing the same background map, the gain is 0.01 to 0.06 and every interval includes zero.

    **Decision.** `etas_cascade` is the bar for M4+ forecasts. The next work is the early hours and days of large sequences.

142. **Correcting for unrecorded events and adapting to each sequence improves ETAS where it was weakest, 2026-12-30.** [ETAS in Large Sequences](etas-sequences.md). Retrospective, 2009 to 2026, on years already used for diagnosis.

    **(a) Missing events are real.** In the half hour after an M5+, 35% of recorded M2.5+ events are M3.5+, against about 7% a day later. Fitted 50% detection of M2.5 returns about 7 hours after an M6.5.

    **(b) Gain.** With both corrections, over plain ETAS with cascades, in nats per event: 0.11 [0.02, 0.18] for 1-day M2.5+, 0.09 [0.00, 0.16] for 1-day M4+, 0.15 [0.03, 0.23] and 0.13 [0.02, 0.21] for 7 days. The adaptive step gives most of it, and nearly all of it falls in 2009, 2012, 2016 and 2017.

    **(c) After a shock.** Issued 3 hours after an M5+, plain ETAS expected 36% of the next day's M4+ events and the corrected model 83% (36 forecasts, 65 events). Forecasts still run low.

    **(d) Prospective series.** Model frozen on data to 2026-12-30. The daily timer now also issues 1-day and 7-day forecasts for 231 cells. The live code reproduced the retrospective forecasts for six 2026 dates exactly.

    **Decision.** Judge the corrected model on the live series only. The existing 19-cell series is unchanged.

    **Corrected by item 143(d).** These gains use Poisson scoring, which exaggerates gains inside a burst.

143. **Simulating aftershock cascades adds nothing over a simple wider forecast; ranges learned from earlier sequences work better, 2026-12-30.** [Simulated Aftershock Cascades](etas-simulation.md). Retrospective, on seen years.

    **(a) Average.** Simulation changes the score by at most 0.02 nats per event. Applying the sequence scale to every generation runs away (9 times the observed weekly count).

    **(b) Spread.** Replacing Poisson with one negative binomial shape per cell gains 0.76 to 0.93 nats per event on daily and weekly forecasts. The best simulation ties with that on M2.5+ and loses on M4+.

    **(c) After an M5+.** A multiplier and shape learned from earlier closed post-shock windows put 31 of 33 one-day M2.5+ counts and 33 of 33 M4+ counts inside the 95% range. For 7 days it is 27 of 30 and 23 of 30, so the 7-day M4+ range is not usable. Few independent sequences.

    **(d) Correction to item 142.** Under the wider score the corrected model still beats the simple baseline, by 0.16, 0.42, 0.10 and 0.33 (1-day M2.5+ and M4+, then 7-day). Its gain over plain ETAS falls to 0.02 for M2.5+ and 0.08 for M4+.

    **Decision.** Do not run simulations in production. Score clustered counts with a negative binomial beside Poisson.

144. **A neural correction finds nothing in the catalog that ETAS misses, 2026-12-30.** [A Neural Correction to ETAS](etas-neural.md). 1-day M2.5+ counts, rolling test years 2013 to 2026, five seeds. Retrospective, on seen years.

    **(a) No new information.** With 27 extra catalog inputs the network gains 0.013 [-0.009, 0.044] nats per event over the same network without them. Inputs from the wrong dates gain 0.011.

    **(b) The spread was wrong, not the mean.** Recalibration gains 0.094 [0.067, 0.113], in all 14 years. A formula with two numbers, `log(shape) = a + b log(mean)`, gives all of it. This formula was added after the networks were scored.

    **(c) M4+ does not improve** in any variant (242 events).

    **Decision.** Do not try more networks on summaries of this catalog. Score any new source against a control without it and a placebo from the wrong dates.

    **Limited by item 145.** The network saw counts of M2.0 to 2.4 events and gained nothing. The same events do help when used as ETAS triggers.

145. **INGV's M2.0 to 2.4 events improve 1-day M2.5+ forecasts when used as triggers, 2026-12-30.** [Small Events as Triggers](etas-small-events.md). Retrospective, revised catalog.

    **(a) Dense catalogs are not needed.** In 2009 and 2016 to 2017, published dense catalogs gain 0.021 to 0.076 nats per event on M2.5+. INGV's own small events gain 0.022 to 0.079. Do not start waveform processing for this purpose.

    **(b) National test, rules fixed in advance.** On 15 years not used to find the effect, the 1-day M2.5+ gain is 0.029 [0.018, 0.042], and 0.005 for small events from 14 days earlier.

    **(c) Limits.** No gain for 1-day M4+ or 7-day M2.5+. A small loss for 7-day M4+.

    **(d) The 2009 dense catalog is incomplete at larger magnitudes**: 384 M2.5+ events against 963 in INGV. Compare any new catalog with INGV before use.

    **Decision.** Candidate for a new live 1-day M2.5+ variant beside the frozen ones. Do not change the frozen model.

146. **The solar flare control is inconclusive at Cumiana so far, 2026-12-30.** `src/elfquake/models/vlf_flare_control.py` tests whether VLF levels respond to flares in the GOES lists. No earthquake data used. From December 12 to 30 there were ten C-class flares with the sun above 5 degrees and nothing stronger. The response is 0.13 dB at 5.5 to 9 kHz (p 0.74) and -0.06 dB at 9 to 14 kHz (p 0.68). Ten flares can only reveal about 0.8 dB. Rerun after 2027-02-16 with M1+ flares and a higher sun. The Moshiri part is unpublished until the data provider agrees.

## Standing practice by area

Longer-running rules rather than immediate actions. These accumulated alongside
the numbered record and are kept here for the same reason: they are the
reasoning behind current defaults, and several are cited from elsewhere.

## Modeling

1. Run `./scripts/run-transfer-experiments.sh` after each real-data refresh. It compares historical rate, real-only random initialization, synthetic transfer, rolling-origin folds, and a train-only grid selection before one final holdout evaluation. The default synthetic corpus now includes four long episodes; add more 20,000-step episodes before treating transfer changes as stable.
1. Generate more independent warmed episodes and rerun leave-one-episode-out evaluation; nine episodes are not enough to estimate regime robustness tightly.
2. Combine at least five scope-matched long episodes, apply calibration using training dates only, and report rate, magnitude, inter-event, sample-matched clustering, and occupancy metrics together.
3. Keep the five-episode candidate as a diagnostic benchmark, not a training default, until its corrected rate and spatial metrics survive held-out episode and cell checks.
4. Add regime-conditioned reporting or a mixture-of-regimes simulation before another global calibration pass; the current episode rate spread is too large to treat one global thinning factor as a physical correction.
5. Investigate the remaining matched rate and clustering differences using the `4600`--`4800` source/loading trajectories; change simulation dynamics only if a stable cause is found.
6. Do not add the default piezo potential channel to model training yet. Its spatial average failed a nine-episode causal lead-time check; event-nearest diagnostics are positive but use future event locations and are not valid inputs.
7. Calibrate weekly event counts against historical INGV `>M2` rates before trusting any neural score scale.
8. Compare every weekly forecast run with `./scripts/compare-weekly-forecasts.sh` and track Stage 1/Stage 2 pass/fail status.
9. Keep direct avalanche-derived seismic features separate from piezo/VLF-like features; use ablations to test their contribution independently.

## Data

1. Keep accumulating Cumiana VLF image captures and refreshing image features.
2. Refresh prospective INGV labels as target windows mature; train supervised real models only after one table has both positive and negative labels.
3. Validate Abelian Cumiana live/archive audio only if a reproducible nonempty pull is found; current probes returned zero usable bytes.
4. Extend historical INGV backfill earlier than 2024 only if weekly baseline calibration needs longer seasonal coverage.
5. Repeat mixed real/synthetic VLF alignment after new Cumiana captures; require improvements over centroid and random controls before relying on inlier selection.
6. Keep event-count, energy, and spatial-occupancy targets alongside binary occurrence; do not make one thresholded event label carry all timing, magnitude, and location information.
7. Fit magnitude calibration on the real training period only, then compare calibrated and uncalibrated synthetic catalogs before adding temporal-rate or spatial-density transforms.
8. Treat rate thinning as an observation model, not a simulation fix; retain the raw event catalog and test whether spatial reweighting improves cell occupancy without moving localized source events.
9. Add a joint alignment score with minimum sample gates: rate ratio, magnitude distance, inter-event distance, nearest-neighbour distance, and spatial occupancy must be reported together.
10. Preserve the combined-episode time offsets and calibration metadata in every synthetic training artifact; do not collapse episodes back onto their shared demonstration clock.
11. Use sample-size-matched nearest-neighbour statistics for catalog clustering. Do not compare a 32-event synthetic catalog directly against all 594 real events.

## Simulation

1. Run `./scripts/run-longer-synthetic-transformer-batch.sh` when CPU time is available, validate drift, then rerun `./scripts/evaluate-piezo-group-holdout.sh` against the larger episode set.
2. Keep `damage_total` as a validated synthetic precursor diagnostic, not a default Transformer feature. A matched nine-fold screen regressed from `0.599648` without damage channels to `0.586848` with them.
3. Keep the duration-aligned `SOURCE_COUNT=64`, refill `470`, removal interval `20`, and `q=0.998/window=120` profile as a valid synthetic target baseline (`47.0%` positives, temporal drift `0.182`). It has no confirmed piezo lead and is not a precursor-training profile.
4. The first two-stage mature-weakness profile failed its nine-episode causal confirmation despite stable target drift. Do not tune its scalar parameters immediately or train a model. Document a stronger physical mechanism proposal, such as a spatially propagating rupture/nucleation state, before another synthetic dynamics run.
5. Compare future episode-batch h6 drift against the current scaled `WARMUP_STEPS=3000` delta `0.187025`.
6. Revisit structured initial fill only with delayed bottom-layer removal; the first fill probe drifted at `0.307937`.
7. Tune the piezo/VLF mapping only from `*.piezo.csv` and compare against Cumiana VLF shape reports.

## Maintenance

1. Keep docs concise: one current source doc, one simulation doc, one modeling doc, one operations/steps doc, and one report.
2. Split `tests/test_acquisition_scaffold.py` by subsystem if test maintenance starts slowing changes.
3. Add chunked sandpile snapshot storage only if larger pretraining runs outgrow current `.npy` sanity snapshots.
4. ~~Keep optional dependencies CPU-compatible on this system; do not add GPU-only paths.~~ Superseded 2026-12-20 by item 115(e): a CUDA GPU is available; keep a CPU fallback on every path.

## Japan parallel data path

* Run `./scripts/backfill-japan-history.sh` and verify nonempty USGS raw and normalized outputs.
* Identify one reproducible current passive broadband ELF/VLF Japan sample and add it to `data/raw/vlf/japan/manifest.csv`; prioritize ISEE Moshiri or Kagoshima over WALDO.
* Compare Japan and Italy source coverage before any cross-region model training.
* Use the confirmed ISEE permission to obtain one recent Moshiri or Kagoshima digital sample, then build the Japan VLF adapter for its native CDF format.
* Keep WALDO out of the main acquisition schedule; revisit it only for a defined historical case study or optional self-supervised pretraining corpus.

### Italy data refresh (2026-07-16)

* Refreshed Italy data through 2026-07-16: 67 new INGV events were pulled, one new Cumiana `last_E_VLF` image was captured, and the prospective tables now contain 279 rows with 277 mature rows. Both all-Italy (`277/0`) and central-Italy (`0/277`) remain class-blocked.
* Rebuilt the real VLF sequence and model inputs: 279 image rows and 256 anomaly windows now extend through 2026-07-16. The label-free smoke forecast remains a novelty artifact, not a seismic prediction.
* Audited the mirrored all-Italy/central-Italy label counts. Equal row counts are correct because both scopes use the same VLF anchors; the one-class labels are target saturation, not a region-filter bug. All-Italy is `277/0` at M3+ and central Italy is `0/277`; at M2.5+ central Italy is `228/49` but all-Italy remains `277/0`.
* Added `./scripts/report-italy-data-coverage.sh`. The latest report contains 4,836 INGV events, 283 Cumiana capture metadata records, 256 VLF anomaly windows, and only two weeks with both VLF and seismic observations. This is descriptive coverage evidence, not an association result.
* Added `./scripts/analyze-italy-vlf-event-association.sh`. The first refreshed permutation-controlled association remains `insufficient_controls`: three VLF-observed weeks provide only one M2.5+ event week and two controls.

## Italy coverage diagnostics

* Run `./scripts/report-italy-data-coverage.sh` after each refresh. It reports INGV event coverage, Cumiana capture coverage, label-free anomaly coverage, and descriptive weekly overlap.
* Treat anomaly/event overlap as exploratory only until enough mature windows contain both positive and negative targets.
* Replace binary all-Italy targets with fixed spatial-cell targets or count regression; use central-Italy M2.5+ only as a temporary exploratory control.

The fixed-cell implementation is available in `data/derived/multimodal/all_italy.spatial_vlf_image_windows.labeled.csv` and is prepared by `./scripts/prepare-italy-spatial-model-inputs.sh`. The current smoke artifact has 5,301 rows across 19 cells, with 812 positive, 4,451 negative, and 38 pending labels. This fixes target saturation but does not fix the short time coverage or establish predictive skill.

The first grouped-time logistic smoke baseline reached calibrated balanced accuracy `0.655320` for the all-feature ablation. The seismic-only and VLF-only ablations collapsed to balanced accuracy `0.5` under their calibrated thresholds. These figures are a single short-window diagnostic and are not evidence that either modality predicts earthquakes.

The first 19-cell leave-one-cell-out probe is stored under `data/derived/models/all_italy_spatial_cell_holdouts_v2`. Only 5 cells have positive test labels; the other 14 folds are one-class. The valid folds range from `0.146597` to `0.855263` calibrated balanced accuracy, with mean `0.333370` across all folds. This instability and class sparsity block meaningful spatial transfer evaluation.

The timestamp-permutation null control is stored under `data/derived/models/all_italy_spatial_permutation_controls`. It preserves each timestamp's complete spatial label pattern but shuffles those patterns across time. Five controls scored `0.643309`--`0.709108`, mean `0.679362`; all five matched or exceeded the real-order `0.655320`. The current multimodal score therefore has no demonstrated temporal signal.

## Japan event-window follow-up

* Checked the official ISEE/ERGSC archive on 2026-07-31. It lists 24 hourly Moshiri CDF files for 2026-07-28 and further files for 2026-07-29.
* Decoded and scored 2026-07-28 00:00--06:00 UTC. The extended floor-aware robust anomaly score ranged from `2.891` to `5.538`; 2026-07-27 18:00 scored `8.772`, so the available event-day elevation is not event-specific evidence.
* The next acquisition retry should process the remaining 2026-07-28 07:00--23:00 and 2026-07-29 files from `data/raw/vlf/japan/manifest.csv`. The previous transfer degraded to roughly 15 KB/s and was stopped; interrupted partial files are cleaned by the downloader.
* After acquisition, rebuild the Japan windows and rerun the anomaly report with a longer pre-event baseline, matched local-time controls, and separate pre-/post-event summaries. Japan data remains restricted to scientific research use.

* Re-ran the regular CPU controls on 2026-07-31: the real transfer trial remains `0.693435` balanced accuracy, the 27-run piezo holdout remains unstable at mean `0.578712` (`0.275641`--`0.758730`), and the grouped Italy spatial baseline completed on 5,301 rows with 1,064 held out. These remain control results, not evidence of multimodal predictive value.
* Re-ran `./scripts/evaluate-italy-synthetic-episode-alignment.sh` across the five configured profiles. Seeds `40`--`42` produce `14.324`--`14.990` times the real event rate, while seeds `4300` and `4500` produce `0.555` and `0.278`; sample-matched spatial distance ranges from `9.316` to `225.626` km. This confirms configuration drift, so these profiles remain diagnostics rather than a training corpus.
* Re-ran `./scripts/evaluate-avalanche-burst-seeds.sh` across seven seeds. The causal burst extractor produces `16`--`30` events per episode with broadly stable nonzero rates, but burst-run counts, lag-1 autocorrelation, and PSD slopes remain unlike the real reference. Keep `data/derived/reports/avalanche-burst-seeds/summary.csv` as a diagnostic and do not promote the extractor to the training default.
* Ran `./scripts/evaluate-avalanche-burst-train-test.sh` with a threshold learned only from seeds `40`--`4300`. The fixed threshold `0.221864346` produced `25`--`50` training events and `48`--`58` held-out events; held-out nonzero rates `0.145`--`0.176` exceed the real `0.082`, and autocorrelation/PSD remain mismatched. Threshold calibration alone does not resolve regime drift; retain `data/derived/reports/avalanche-burst-train-test/summary.csv` as a negative control.
* Re-ran the source-stress alignment on the 1,000-step stress episode: 938 release rows, `5.9%` with positive local excess activity, local/global excess-AUC ratio `0.037`, and median local peak lag `96` steps. The result does not support a localized causal precursor signal; retain `data/derived/reports/mountain_256x256_seed40_1000.stressdiag.source_stress_alignment.csv` as a negative control.
* Re-ran `./scripts/evaluate-piezo-japan-shape-variants.sh` with the available Japan CDF features. The slow-envelope variants leave synthetic PSD slope near `0.50` versus Japan `-0.23`, and low-band ratio near `0.17` versus Japan `0.76`; `slow_strong` raises kurtosis but does not improve spectral alignment. Retain `data/derived/reports/piezo-japan-shape-variants/summary.csv` as a negative shape-control result.
* Ran `./scripts/tune-japan-avalanche-events.sh` on the current 20,000-step profile. The nominal best is `q=0.975`, window `120`, capped at 25 events, with shape score `0.291279` and normalized distance `2.083974`; it still has 7 burst runs versus 595 in the real reference. Because the apparent improvement depends on a global event cap, retain `data/derived/reports/japan-avalanche-event-tuning-reduced.csv` as a calibration diagnostic only.
* Completed the Japan archive retry: all 24 hourly Moshiri files for 2026-07-28 and all 24 for 2026-07-29 are now decoded, with one 2026-07-30 file also available. The expanded anomaly report shows 28 July scores of `1.529`--`5.418`, with the maximum after the main event; 27 July reached `6.305` before it. This does not support an event-specific precursor claim. Keep Japan data restricted to scientific research use.
* Fixed the self-supervised Transformer evaluator so its default synthetic-only run skips the unavailable `synthetic_then_japan_then_italy` regime and records it as skipped; explicit requests still require both Japan and Italy manifests. The full CPU run completed with full-input balanced accuracy `0.413`--`0.443` and piezo-only `0.500`, so no representation-transfer utility is demonstrated. The targeted Transformer test passes.
* Rebuilt the Japan M5 CDF window dataset after the archive refresh. It now scans 129 feature files and produces 78 seismic windows, but only 8 windows contain VLF rows and the catalog currently ends on 2026-07-01; the new 28--29 July event-day files therefore do not yet enter the model table. Extend Japan seismic windows through the event before retraining or evaluating transfer.
* Extended the combined Japan seismic catalog through 2026-08-01: 1,353 normalized events and 133 complete weekly M5 windows. The rebuilt model input has 9 VLF-observed windows and 124 missing. The 2026-07-27 event week is not yet a complete seven-day target window because its end falls on 2026-08-03; keep it pending until the target horizon matures rather than treating the absence as a join bug.
