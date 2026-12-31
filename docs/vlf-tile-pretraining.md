# VLF Tile Pretraining

An encoder learns to describe VLF spectrograms without using any earthquake labels. Its output can then
replace 16 simple image statistics in the [count target](count-target.md). **Nothing here is evidence about
earthquakes.**

```sh
./scripts/run-vlf-tile-pretraining.sh
```

It uses a GPU when one is present. The `elfquake-vlf-tile-pretraining` skill gives the order of steps.

## Source credit

Weekly training uses Cumiana and Moshiri together. Credit [Shiokawa and Otsuka
(2022), ERG Science Center, ISEE, Nagoya University](vlf-japan-isee.md#training-credit).
The CDF requests contact with Kazuo Shiokawa before publication or presentation.
Joint reports and checkpoints carry `data_credits`. Every embedding row carries
`encoder_data_credit`, including rows retained by an Italy-only filter.
Only `vlf_tile_emb_*` columns supply embedding values to the downstream model.

## Tiles

Both receivers are put on one grid (`src/elfquake/features/vlf_tiles.py`): 64 frequency steps from 1 to 14
kHz, and 64 time steps of 41.2 seconds, about 44 minutes in all. Values are in decibels.

* **Cumiana:** one tile per capture, from the newest part of the image, decoded with
  [its own colour bar](vlf-palette-shift.md). Neighbouring tiles overlap by about 14 minutes.
* **Moshiri:** total horizontal power. Zero values are missing data, not quiet. Tiles do not overlap.
  Research use only.

The two decibel scales differ, so each source is scaled separately, using its training tiles only.

## Model

A small transformer (`src/elfquake/models/vlf_tile_mae.py`) sees each tile as 8 by 8 patches. 60% of them are
hidden, and it learns to fill them in. Missing data is marked, so it never looks like a quiet signal. The
latest 20% of each source is held out.

The run script uses `rope` positions, which describe the distance between patches (finding 116). The
alternative is `learned`.

## Reading a result

| Field | Meaning |
| --- | --- |
| `model_mse` | Error on hidden patches |
| `skill_vs_best_cheap_by_source` | Gain over the best simple fill. Must be above zero for every seed |
| `diurnal_probe_by_source` | How well the output gives the hour of day, within each station |
| `tile_spectrum_r2` | The same, from the raw spectrum |

The simple fills include averages and interpolation in time and frequency. Interpolation in frequency
matters. Without it the first result looked four times better than it was.

VLF follows the time of day strongly, so a useful encoder must recover the hour at least as well as the raw
spectrum. Read the values for each source, not the pooled ones. Passing both checks makes the encoder usable,
not predictive.

The output has 1,024 columns (finding 117). Reduce them on training data before use in a small model.

## Comparing training sources

Adding Moshiri also adds training steps, so compare at equal steps as well as equal epochs. In the December 29
snapshot, 40 joint epochs matched 144 Cumiana epochs. **At equal steps, joint training lost** (finding 135).
The intervals describe variation between seeds, not between periods.

<details markdown="1"><summary>Commands</summary>

```sh
export PYTHONPATH=src OMP_NUM_THREADS=4 OPENBLAS_NUM_THREADS=1
base=data/derived/models/vlf_tile_mae/credited_20261229
for epochs in 40 144; do
  .venv/bin/python -m elfquake.cli pretrain-vlf-tile-mae \
    --tiles "$base/tiles/cumiana_era_4" --position rope --epochs "$epochs" \
    --seed 1 --seed 2 --seed 3 --seed 4 --seed 5 \
    --out "$base/cumiana_only_$epochs.report.json"
done
.venv/bin/python -m elfquake.models.vlf_tile_comparison \
  "$base/cumiana_era_4_isee_mos_rope.report.json" \
  "$base/cumiana_only_40.report.json" "$base/cumiana_only_144.report.json" \
  "$base/comparison.json"
```

</details>

## Later Cumiana captures

The same models were then tested on captures made after training, and joint training lost again (finding 137).
It recovered the hour of day better than Cumiana alone, but not clearly better than the raw spectrum.
That snapshot ends on 2026-12-30 at 08:15 UTC. For a new independent period, pass
`--after 2026-12-30T08:15:00Z` to the last command. First check the colour scale, and stop if it changed.

<details markdown="1"><summary>Commands</summary>

```sh
export PYTHONPATH=src OMP_NUM_THREADS=4 OPENBLAS_NUM_THREADS=1
base=data/derived/models/vlf_tile_mae/credited_20261229
out=data/derived/models/vlf_tile_mae/followup_$(date -u +%Y%m%d_%H%M%S)
OUT_DIR="$out/palette" ./scripts/diagnose-vlf-palette-shift.sh
.venv/bin/python -m elfquake.cli build-vlf-tiles-cumiana \
  --image-root data/raw/vlf/cumiana/captures --era era_4 \
  --era-start 2026-12-12T17:45:00Z --out-prefix "$out/cumiana_era_4"
.venv/bin/python -m elfquake.models.vlf_tile_followup \
  "$base/cumiana_era_4_isee_mos_rope.report.json" \
  "$base/cumiana_only_144.report.json" "$out/cumiana_era_4" "$out"
```

</details>

In `followup.json`, `replay_mse_delta` must be zero for every seed. New tiles that overlap the old record are
dropped.

[Earlier version](https://github.com/danja/elfquake/blob/2ad4307/docs/vlf-tile-pretraining.md) with every field and the validation folds.
