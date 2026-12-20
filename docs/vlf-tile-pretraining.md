# VLF Tile Pretraining

Label-free encoder pretraining on VLF spectrograms (option C4 in
[Next Actions](next-actions.md)). It uses the GPU when one is present. **Nothing
here uses earthquake labels, and no result from it is evidence about
earthquakes.** Its purpose is an encoder that, once `era_4` has enough label
transitions, can replace the 16 summary statistics as input to a small,
interpretable downstream model.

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
