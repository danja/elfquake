---
name: elfquake-fixed-cell-evaluation
description: Use when evaluating the Italy fixed-cell spatial target design, running the four standing controls per capture era, or reporting held-out balanced accuracy for VLF/astronomy ablations.
---

# ELFQuake Fixed-Cell Evaluation

Run from the repository root with the venv available. Every step below is
required; skipping one has produced a reportable-looking number that turned out
to be an artifact at least five times (see `MISTAKES.md` and
[Target Design](../../docs/target-design.md)).

## Refresh first, always

Historically `elfquake-prospective.service` fired every 30 minutes and looked
like a data collector, but only updated VLF image features and the window table
against whatever event catalog was already on disk. Between manual refreshes the
catalog fell behind while anchors kept accumulating, and anchors in the gap were
labeled negative because no event could be found in a catalog that had stopped.
The unit now runs `refresh-ingv-events.sh` first, but **verify that before
trusting it** -- a deployed unit can lag the repo:

```sh
diff /etc/systemd/system/elfquake-prospective.service \
     deploy/systemd/elfquake-prospective.service && echo "unit is current"
```

For a full-window refresh by hand:

```sh
./scripts/refresh-prospective-labels.sh
```

Then check the freshness report before anything downstream:

```sh
cat data/derived/ingv/catalog_freshness.json
```

`coverage_end_utc` is what the catalog was successfully asked for -- the only
honest coverage assertion. `staleness_hours` above a couple of hours, or a
`fetch_status` other than `ok`, means stop and refresh; do not evaluate.

Do not substitute `max(event_time_utc)` for coverage: a real quiet period is
data, a stale catalog is not, and only `coverage_end_utc` separates them. Do not
substitute `max(ingested_at_utc)` either -- `combine-normalized-events`
deduplicates by `event_id` keeping the first occurrence, so a fetch returning no
new events leaves every ingest stamp untouched.

## Pin the run

Results depend on wall-clock time, so pin both stamps and record them beside any
number you report. Without this the run is not reproducible.

```sh
export ELFQ_AS_OF=2026-08-21T11:22:36Z
export ELFQ_CATALOG_END=2026-08-21T11:10:37Z   # max ingested_at_utc
```

## Build the scoped table

The horizon is fixed when the prospective table is built, not when targets are
labeled, so a different horizon needs a separately scoped table. Never repoint
the live 7-day table or the systemd unit.

```sh
PYTHONPATH=src .venv/bin/python -m elfquake.cli build-prospective-vlf-windows \
  --events data/derived/ingv/events_italy_prospective.current.normalized.csv \
  --vlf-metadata-root data/raw/vlf/cumiana \
  --space-weather-root data/derived/astronomy \
  --region-id all_italy --lookback-hours 24 --horizon-days 1 \
  --target-magnitude-min 2.0 \
  --out data/derived/multimodal/all_italy.prospective_vlf_image_windows.h1m20.csv

INPUT=data/derived/multimodal/all_italy.prospective_vlf_image_windows.h1m20.csv \
OUT=data/derived/multimodal/all_italy.spatial_vlf_image_windows.h1m20.labeled.csv \
AS_OF="$ELFQ_AS_OF" CATALOG_END="$ELFQ_CATALOG_END" \
TARGET_MAGNITUDE_MIN=2.0 CELL_DEGREES=1.5 \
  ./scripts/build-italy-spatial-vlf-targets.sh

./scripts/materialize-real-vlf-sequence.sh

REBUILD_INPUTS=0 \
INPUT=data/derived/multimodal/all_italy.spatial_vlf_image_windows.h1m20.labeled.csv \
PREFIX=data/derived/models/all_italy_spatial_vlf_image_windows_h1m20 \
  ./scripts/prepare-italy-spatial-model-inputs.sh
```

`REBUILD_INPUTS=0` is correct here only because the two upstream rebuilds were
just run explicitly above. Do not set it to skip a refresh.

## Split by capture era

Item 96 forbids pooling across the collector outage: the palette/gain shift puts
the eras' VLF features on different scales. Every evaluation runs inside one
era.

```sh
INPUT=data/derived/models/all_italy_spatial_vlf_image_windows_h1m20_aligned_windows.csv \
OUT_DIR=data/derived/reports/italy_capture_era_shift_h1m20 \
  ./scripts/diagnose-vlf-capture-era-shift.sh
```

Per-era CSVs land in `.../eras/`. Only `kind: era` entries are usable; isolated
single-anchor eras are not.

## Run all four standing controls, per era

```sh
ERA_DIR=data/derived/reports/italy_capture_era_shift_h1m20/eras
OUT=data/derived/reports/italy_h1m20
mkdir -p "$OUT"

for ERA in era_0 era_3; do
  INPUT="$ERA_DIR/$ERA.csv" OUT="$OUT/$ERA.grouped_holdout.json" \
  STRATIFY_FIELD=target_cell_id ./scripts/evaluate-italy-spatial-baseline.sh

  INPUT="$ERA_DIR/$ERA.csv" OUT_DIR="$OUT" \
  STRIPPED="$OUT/$ERA.no_cell_coordinates.csv" \
  OUT="$OUT/$ERA.coordinate_control.json" \
  STRATIFY_FIELD=target_cell_id ./scripts/evaluate-italy-spatial-coordinate-control.sh

  INPUT="$ERA_DIR/$ERA.csv" OUT_DIR="$OUT/shift_$ERA" \
  EPOCHS=600 STRATIFY_FIELD=target_cell_id \
    ./scripts/evaluate-italy-spatial-shift-controls.sh
done
```

`STRATIFY_FIELD=target_cell_id` is what adds the cell-stratified metric and the
`stratum_base_rate` control, so it is not optional. Match `EPOCHS` between the
controls and the real run; item 93 was distorted by comparing 100 epochs against
600.

The controls are slow (roughly 5 minutes per seed on `era_3`). Run them in the
background rather than blocking.

### Use the shift control, not the timestamp shuffle

`evaluate-italy-spatial-permutation-controls.sh` shuffles whole time slices. It
is **not a null at this record length** and is kept only for continuity with
items 8 and 93. Because target windows overlap by more than 99%, most of what
the labels contain is autocorrelation, and shuffling converts a few long runs
into many short ones: on the item-104 tables it took held-out transitions from
1 to 94-119 in `era_0` and from 19 to 315-342 in `era_3`. The control was scored
on a task with up to a hundred times the evidence of the run it was meant to
null, so it could not null anything.

`evaluate-italy-spatial-shift-controls.sh` circularly shifts the whole labeled
matrix in time instead. Sequence length and positive count are preserved exactly
per cell, run structure survives apart from the wrap seam, and only the
feature-label alignment is destroyed. Check the printed line:

```
transitions: 74 before, 76 after
```

A difference of more than two or three means the shift is not preserving
structure and the control is not usable.

## Count target (A3), the primary score from 2026-12-20

```sh
./scripts/evaluate-italy-count-target.sh
```

It prints held-out count changes, label flips and events before any deviance.
It scores VLF as raw embeddings, residualized embeddings (B1; quote this one)
and B2 ionosphere observables. Build the B2 input first with
`build-vlf-ionosphere-cumiana`; `scripts/weekly-evaluation.sh` does all of it.
For daily B2 features, the nulls are degenerate before about 30 days of era.

**Event-level score (A4, exploratory).** `evaluate-point-process` gives the
held-out log-likelihood gain per event over ETAS with hour modulation. Always
pass `--holdout-end 2027-01-15T00:00:00Z` until the registered test has run.

**Pre-registered test (`docs/pre-registration-v2.md`).** Do not score labelled
`era_4` anchors from 2027-01-15 onward except through
`scripts/run-preregistered-test-v2.sh`, and not before 2027-02-16. Never edit that
script's settings. A dry run (`DRY_RUN=1`, moved dates) writes to
`preregistered_v2_dry_run/` and must never be quoted.
A VLF claim needs the `embeddings` increment to clear both
`vlf_null_any_offset` and `vlf_null_day_aligned`, for embeddings from several
encoder seeds, with hour of day in the baseline. The day-aligned null cannot
reject on fewer than about 20 days of era. See `docs/count-target.md`.

## Reading the output

```
stratum base-rate control: 0.533749 plain, 0.5 stratified
held-out label transitions: 19
seismic_only: 0.523786 plain, 0.550318 stratified (8/19 strata, 19 transitions)
```

* **Read the stratified number, not the pooled one.** Pooled balanced accuracy
  cannot separate "predicts when" from "knows which cells are seismically
  active". A cell-constant predictor scores exactly `0.5` stratified.
* **`stratum_base_rate` must come out at `0.500000` stratified.** If it does
  not, the metric is broken and nothing else in the report is readable.
* **Never quote a score without its transition count.** Target windows overlap
  by more than 99%, so rows are near-copies and the row count overstates the
  evidence by orders of magnitude. Transitions are the sample size.
* **Below roughly a hundred held-out transitions per era, report the count and
  stop.** Differences between ablations at that scale are coin flips; the
  per-cell spread on 19 transitions runs `0.30`–`0.85`.

## Design diagnostics

To measure what a candidate design could express before fitting anything:

```sh
INPUT=data/derived/multimodal/all_italy.prospective_vlf_image_windows.h1m20.csv \
HORIZON_DAYS="1 2 3 7" CELL_DEGREES="0.75 1.5 3.0" TARGET_MAGNITUDE_MIN="2.0 2.5" \
OUT=data/derived/reports/italy_target_design/sweep.json \
  ./scripts/diagnose-spatial-target-design.sh
```

Run it **per era**, not on the whole record. A whole-record transition count
answers a question no evaluation asks, because every evaluation is split by era
first. Quoting the whole-record figure for a per-era run overstated the
available evidence by roughly 2.5x on 2026-08-21.

## Do not

* Do not claim VLF or astronomy adds value without an ablation that separates
  from `stratum_base_rate` on the stratified metric, on held-out data, with the
  transition count reported.
* Do not pool eras. Palette-inverted absolute-dB features were built to remove
  the need for this and do not: a `17.9 dB` level step survives the inversion,
  because decoding recovers dB as the receiver reported it and a gain change
  alters the quantity plotted rather than the plot. See
  `docs/vlf-palette-shift.md`.
* Do not repoint the live prospective table or the systemd unit to a new
  horizon; use a scoped `*.h<days>m<mag>.*` path.
* Do not read the timestamp-shuffle permutation control as a null; use the
  circular-shift control instead, and check its before/after transition counts.
