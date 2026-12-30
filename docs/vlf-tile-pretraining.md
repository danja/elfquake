# VLF Tile Pretraining

Label-free encoder pretraining on VLF spectrograms (option C4 in
[Next Actions](next-actions.md)). It uses the GPU when one is present. **Nothing
here uses earthquake labels, and no result from it is evidence about
earthquakes.** Its purpose is an encoder that, once `era_4` has enough label
transitions, can replace the 16 summary statistics as input to a small,
interpretable downstream model.

## Source credit

Weekly training uses Cumiana and Moshiri together. Credit [Shiokawa and Otsuka
(2022), ERG Science Center, ISEE, Nagoya University](vlf-japan-isee.md#training-credit).
The CDF requests contact with Kazuo Shiokawa before publication or presentation.
Joint reports and checkpoints carry `data_credits`. Every embedding row carries
`encoder_data_credit`, including rows retained by an Italy-only filter.
Only `vlf_tile_emb_*` columns supply embedding values to the downstream model.

## Tiles

`src/elfquake/features/vlf_tiles.py` resamples both receivers onto one grid:

| Axis | Grid |
| --- | --- |
| Frequency | 64 linear bins, 1–14 kHz (the band both receivers resolve) |
| Time | 64 columns of 41.2 s (one Cumiana panel column: 8 h over 699 px), about 44 min |
| Value | dB; NaN where the source has no reading |

* **Cumiana:** one tile per capture, taken from the newest 64 panel columns and
  decoded to dB through that capture's own colourbar
  ([Cumiana Colour-Scale Change](vlf-palette-shift.md)). Censored pixels are
  NaN. Consecutive tiles overlap by about 14 minutes.
* **ISEE Japan (Moshiri):** total horizontal power `ch1 + ch2` (V²/Hz), averaged
  into epoch-aligned 41.2 s columns, as `10·log10`. Zero values (a quarter of the
  time steps are all-zero gaps) are missing, not quiet. Tiles do not overlap.
  Research-use terms apply.

The two dB scales are not comparable in absolute terms. The trainer z-scores
each source per frequency bin, using that source's training tiles only.

## Model

`src/elfquake/models/vlf_tile_mae.py`: a small transformer over 8×8 patches.
60% of patches are masked and reconstructed, and the loss counts only masked,
valid pixels. Values and the validity mask are both inputs, so missing data
never looks like a quiet signal.

Two position encodings are available through `--position` (`POSITION=` in the
run script):

* `learned`: one learned embedding per patch slot.
* `rope` (run-script default since [log item 116](findings-log.md)): 2-D axial rotary embeddings. Half of each attention head rotates with
  the patch's frequency index and half with its time index (base 100 for the
  8×8 grid), so attention depends on relative offsets along each axis rather
  than on absolute slots. It is tested as a variant, not adopted. Compare both on
  the same tiles and seeds. It counts as better only if it improves
  `skill_vs_row_mean` or the probe beyond the seed interval.

The split is by time within each source: the latest 20% is held out, with no
temporal overlap with training tiles.

## Reading a result

Each seed reports, on identical held-out masks:

| Field | Meaning |
| --- | --- |
| `model_mse` | Masked reconstruction error of the encoder |
| `row_mean_mse` | Fill each frequency row with its visible-pixel mean in the same tile |
| `zero_mse` | Fill with the training per-frequency mean |
| `time_interp_mse`, `freq_interp_mse`, `time_freq_interp_mse` | Linear interpolation from visible pixels along time, along frequency, and their average |
| `skill_vs_best_cheap` | `1 - model/min(all cheap fills)`; must be above zero across seeds. Read the per-source value (`skill_vs_best_cheap_by_source`), not the pooled one |
| `embedding_r2` / `freq_row_embedding_r2` / `tile_spectrum_r2` | Held-out ridge R² for the UTC hour (sin, cos): mean-pooled embeddings, time-pooled embeddings with one block per frequency row, and per-frequency tile means |
| `diurnal_probe_by_source` | The same probe fitted and scored within each station. **Read this one**: UTC hour is a different local time at each station, so the pooled probe is confounded |

Frequency interpolation matters: broadband sferics light whole time columns, so
a model with relative-position bias gets much of its skill from patches above
and below. Without that baseline, the first result was overstated by a factor of four.

Ionospheric VLF is strongly diurnal. An encoder that cannot recover the hour
as well as the raw spectrum is not representing the signal. Passing both
checks makes the encoder usable; it does not make it predictive.

Exported embeddings (`<name>.embeddings.csv`) are frequency-row pooled, 1,024
columns ([log item 117](findings-log.md)). Reduce them on training data before
any small downstream model.

Run with `./scripts/run-vlf-tile-pretraining.sh`; see the
`elfquake-vlf-tile-pretraining` skill for the order and options.

## Comparing training sources

Freeze the tile prefixes before training. Adding Moshiri changes the number
of batches per epoch. Compare both equal epochs and equal optimizer updates.
For the December 29 snapshot there were 631 Cumiana training tiles and
1,655 Moshiri training tiles. With batch size 64 the joint run took 36
updates per epoch and Cumiana alone took 10. Thus 40 joint epochs matched
144 Cumiana epochs in updates. Recalculate for other snapshots.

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

Compare Cumiana scores within each seed. The report checks control losses
for identical masks and records the current input hashes. Its 95% Student
intervals describe variation across seeds on a single split. They do not
measure uncertainty across new observation periods. See finding 135.

## Later Cumiana captures

For a fresh comparison, use a new output directory. Inspect the palette report
before building. Stop if the display scale changed within the evaluation window.
The December 30 snapshot ends at 08:15 UTC. Reuse its saved tile prefix to
reproduce finding 137. For a subsequent independent period pass
`--after 2026-12-30T08:15:00Z` to the final command.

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

The replay checks that previous Cumiana tiles are unchanged, retains the
original training split and drops new tiles overlapping the old record.
Check each seed's `replay_mse_delta` in `followup.json` against zero.
For each representation and seed, the UTC-hour regression selects the ridge
penalty by mean validation R² over three expanding folds within the original
Cumiana training data. Training ends at 55%, 70% and 85%, and each validation
window uses the next 15% after removing overlap. The encoder has seen these
inner folds during unsupervised training. Only the later captures test the
whole pipeline. The report includes the original fixed penalties for comparison.
