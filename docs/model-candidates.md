# Earlier Model Experiments

From June to September 2026 the project trained models on simulated earthquakes, then on real Italian data.
**None of them forecasts real earthquakes better than simple baselines.** Synthetic work has stopped (findings
55 to 62). Current work uses [ETAS](etas-baseline.md) and the [count target](count-target.md).

Scores are balanced accuracy, where 0.5 is chance.

## Real Italy data

| Experiment | Result |
| --- | --- |
| Weekly M2.5+ by cell, history only, three seeds, synthetic pretraining | 0.686 |
| Same, with every input, but no real VLF | 0.690 |
| Same, with only a constant VLF flag and the cell | 0.601 |
| All sources, transformer, next-day M1.5+, five seeds | 0.507 (0.477 to 0.538) |
| Generated earthquake locations | Worse than random past locations |

* The third row shows that part of these scores comes from where a cell is, not from when. The VLF input was only
  a "missing" flag, so the test says nothing about VLF. Pretraining on synthetic data added at most 0.019.
* The transformer result does not differ from chance (finding 112). Removing astronomy or earthquake history
  raised the score, which is a sign of noise.
* For locations, 58% to 93% of random draws from past earthquakes were at least as close as the model's, over
  three test weeks (findings 109, 110 and 112).

## Simulated earthquakes

A [sandpile simulation](sandpile-simulation.md) produced avalanches as earthquakes, and a piezoelectric signal
in place of VLF. The pass mark was a mean of 0.60 on whole simulations that the model had not seen, with both
classes found at least 40% of the time in 80% of tests.

| Experiment | Result | Passed |
| --- | --- | --- |
| Signal only, within a simulation | 0.619 | Not the real test |
| Same, pretrained on synthetic data | 0.534 | No |
| Same, on unseen simulations | 0.579, 14 of 27 tests found both classes | No |
| Three models averaged, unseen simulations | 0.633, 6 of 9 | No |
| Simulations with varied settings | 0.510 | No |
| Added rock damage as an early sign | 0.587, against 0.600 without | No |

Scores depended strongly on how the data was split, and ran from 0.276 to 0.759 on unseen simulations. Pretraining,
more history, sensor summaries, a shorter target and a small transformer in place of a GRU did not help.

## Simulation against real data

* **Timing is wrong.** Avalanches occur on 99.96% of steps, with no clear quiet periods. After extraction, a
  simulation has 12 to 17 bursts, against 461 in the Japanese catalog.
* **Rate and size can be matched.** After calibration on real data, three simulations gave 0.85 times the central
  Italy rate, with similar magnitudes. That is a fitted match, not a prediction.
* **The signal differs from real VLF.** Changes that brought the shape closer made reconstruction worse.

Match the statistics of the catalogs, never single events. Fit any calibration on training dates only.

## Before training a larger model

Run `./scripts/estimate-model-scale.sh`. Minimum data:

| Model | Labeled rows | Rows per class | Also |
| --- | ---: | ---: | --- |
| Table model or small GRU | 500 | 50 | |
| Larger GRU, tiny synthetic transformer | 1,000 | 100 | 3 separate groups |
| Small synthetic transformer | 5,000 | 500 | 5 separate groups |
| Transformer on real data | 5,000 | 500 | |

Rows are not enough. Count [label changes](target-design.md#the-sample-size-is-the-number-of-label-changes)
first, and never quote a single seed.

## Input rules

* Two kinds of input table: fixed windows (`window_adapter`) and regular sequences (`sequence_materializer`), both
  in `src/elfquake/models/`.
* Every value has a mask. A missing source is marked as missing, never filled with zeros alone.
* Keep these groups separate, so that each can be removed: earthquakes, VLF, astronomy, simulated signal and
  simulated avalanches.
* Do not join captures across long gaps, or join sources that cover different periods, as one series.
* Japanese data is for research and label-free training only. No Japanese labels enter an Italian test.
* Simulated time (60 seconds per step) is a convention, not a measurement.

## Ideas without a result

Frequency-based transformers and graphs of stations or regions were listed, and no result is recorded. Do not start one without a reason to expect new information. A
[neural correction to ETAS](etas-ideas.md#neural-correction) found none in the catalog.

## Commands and full detail

`list-model-candidates` writes the model registry. `./scripts/run-matched-italy-ablation-suite.sh` runs the weekly
Italy test, and `./scripts/run-cross-region-generative-smoke.sh` the transformer with all sources. Others are in
[Steps](steps.md).

<details markdown="1"><summary>Check the shape of input tables</summary>

```sh
PYTHONPATH=src python -m elfquake.cli audit-model-interfaces \
  --input data/derived/ingv/events_italy_2026-06-01_2026-06-29.normalized.csv \
  --input data/derived/multimodal/cumiana_last_E_VLF.image_features.csv \
  --input data/derived/sim/mountain_256x256_seed42_10000.piezo.csv \
  --input data/derived/sim/mountain_256x256_seed42_10000.avalanche_signal.csv \
  --input data/derived/sim/mountain_256x256_seed42_10000.avalanche_events.csv \
  --input data/derived/sim/mountain_256x256_seed42_10000.summary.csv \
  --out data/derived/models/interface_shape_audit.json
```

</details>

Earlier versions with every table and file name:
[models](https://github.com/danja/elfquake/blob/2ad4307/docs/model-candidates.md),
[comparison](https://github.com/danja/elfquake/blob/2ad4307/docs/model-comparison.md),
[scaling](https://github.com/danja/elfquake/blob/2ad4307/docs/model-scaling-requirements.md),
[input shapes](https://github.com/danja/elfquake/blob/2ad4307/docs/model-interface-shape.md),
[fixture](https://github.com/danja/elfquake/blob/2ad4307/docs/model-fixture.md),
[feature options](https://github.com/danja/elfquake/blob/2ad4307/docs/feature-training-options.md),
[event alignment](https://github.com/danja/elfquake/blob/2ad4307/docs/event-alignment-strategies.md),
[Japan and synthetic shapes](https://github.com/danja/elfquake/blob/2ad4307/docs/japan-synthetic-shape-comparison.md),
[cross-region test](https://github.com/danja/elfquake/blob/2ad4307/docs/cross-region-generative-smoke.md),
[weekly Italy test](https://github.com/danja/elfquake/blob/2ad4307/docs/italy-baseline-comparison.md).
