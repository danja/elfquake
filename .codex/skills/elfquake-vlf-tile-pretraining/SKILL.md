---
name: elfquake-vlf-tile-pretraining
description: Use when building VLF spectrogram tiles from Cumiana captures or ISEE Japan CDF files, or pretraining and checking the label-free tile encoder on the GPU.
---

# ELFQuake VLF Tile Pretraining

Run from the repository root with the venv. No earthquake labels are used, and
no result from this workflow is evidence about earthquakes.

## Usual Order

1. Confirm the era. Tiles from different Cumiana palettes must not be pooled:

```sh
./scripts/diagnose-vlf-palette-shift.sh
```

2. Pretrain on Cumiana for the current era (five seeds, GPU if present):

```sh
./scripts/run-vlf-tile-pretraining.sh
```

3. Add the Japan corpus. The first build reads every CDF file and takes tens of
minutes; later runs reuse `data/derived/vlf_tiles/isee_mos.npz`:

```sh
SOURCES="cumiana japan" ./scripts/run-vlf-tile-pretraining.sh
```

4. RoPE is the default. To compare against learned positions on identical tiles and seeds:

```sh
POSITION=learned ./scripts/run-vlf-tile-pretraining.sh
```

## Reading the report

`data/derived/models/vlf_tile_mae/<name>.report.json`, `summary` block:

* `skill_vs_best_cheap_by_source.cumiana` must be above zero across seeds (look at
  the interval). Otherwise the encoder does no better than interpolating its
  neighbours. The pooled figure is mostly Japan; do not quote it for Cumiana.
* `diurnal_probe_by_source.<station>`: `freq_row_embedding_r2` should beat
  `tile_spectrum_r2`, or the encoder is losing information the raw spectrum has.
  Ignore the pooled probe; UTC hour differs in meaning between stations.
* Quote means with the interval, never one seed.

Embeddings go to `<name>.embeddings.csv`, with `split` marking held-out tiles.
They feed a small downstream model only after `era_4` reaches held-out label
transitions in the low hundreds (`docs/next-actions.md`).
