# Count Target (Option A3)

Reproduce with `./scripts/evaluate-italy-count-target.sh`. Code:
`src/elfquake/models/count_target.py`.

## Why counts

Under the binary fixed-cell target a row carries evidence only when its cell's
label flips ([Target Design](target-design.md)). A count target scores the
number of `M≥1.5` events in each cell's 1-day horizon, so the evidence unit
becomes the **count change**. On `era_4` at 2026-12-20, held out: 20 count
changes against 10 label flips, from 20 events in 8 cells. That doubles the
evidence, but it is still tiny.

## Models

Nested Poisson models, scored by mean Poisson deviance on held-out rows:

| Model | Terms |
| --- | --- |
| `cell_mean` | Each cell's training mean. The base-rate control |
| `clustering` | `cell_mean` offset + log counts in the cell over the past 1, 7 and 30 days + controls (hour of day by default) |
| `etas` | ETAS forecast as the offset, plus hour ([ETAS Baseline](etas-baseline.md)) |
| `clustering_etas` | `clustering` + log ETAS forecast as a covariate. **Default in the script** |
| `<baseline>_vlf` | the chosen baseline + VLF features (summary image features, or PCA of tile embeddings) |

A training row is kept only if its target window ends at or before the first
held-out anchor. Standardized features are clipped to ±5.

## Nulls

The **VLF increment** is `clustering` deviance minus `clustering_vlf` deviance.
It is compared against two nulls, both of which shift only the VLF series:

* **any offset:** circular shift by at least 10% of the record, 200 draws;
* **day-aligned:** shifts by whole days only, so each anchor keeps VLF from the
  same time of day. A diurnal artifact survives this null; a precursor does not.
  A record of D days allows D−1 shifts, so the smallest p-value is 1/D.
  **Below about 20 days this null cannot reject anything.**

## B1: VLF residuals after known drivers

`--residualize` replaces each VLF feature with its residual after a ridge fit,
on training anchors only, against known drivers. `--residual-drivers hour` uses
three hour-of-day harmonics; `all` (the default) adds `astro_kp`,
`astro_kp_max`, `astro_dst_nt`, `astro_dst_min_nt` and `astro_f107`. The report
gives each feature's driver R² on training and held-out anchors. The script runs
the embeddings both raw and residualized. **Quote the residualized run.**

On the first `era_4` run ([log item 120](findings-log.md)), the drivers explain
94% of the leading embedding component on training data. Removing them takes the
VLF increment from about `+0.011` to `+0.002`–`+0.007`, inside both nulls. Over
a short record, space-weather indices mostly drift, so this also removes any slow
VLF trend. A slow precursor and a space-weather effect cannot be separated until
the record is long enough for the indices to vary on their own.

## B2: ionosphere observables

`--vlf-source ionosphere --embeddings <daily.csv>` uses the per-day
natural-noise dawn/dusk shifts, night level and night fluctuation from
[VLF Ionosphere Observables](vlf-ionosphere-observables.md). A day becomes
available only once its dusk window has closed. With fewer than about 30 days,
the nulls tell you nothing about these features. See that page.

## Reading a result

1. Print the evidence block first.
2. The increment must clear **both** nulls, and do so for embeddings from
   several encoder seeds.
3. Hour of day belongs in the baseline. On the first run it accounted for
   two-thirds of the apparent VLF gain ([log item 118](findings-log.md)).
4. Do not add a linear trend control by default. Extrapolated into the held-out
   period, it degrades the baseline, and VLF then appears to rescue it.
