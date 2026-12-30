# ETAS Baseline (Option C1)

Code: `src/elfquake/models/etas.py`. Catalog check:
`python -m elfquake.cli check-etas-catalog --events <M≥1.5 catalog> --fit-end <utc> --test-end <utc> --out <json>`.

## Model

A space–time ETAS model in the Ogata (1998) form, fitted by maximum likelihood
with torch (GPU when present) on the `M≥1.5` catalog inside the 19 fixed cells:

* background `μ·u(x, y)`, where `u` is a Gaussian kernel density (15 km),
  re-weighted by each event's background probability (two declustering rounds);
* productivity `K·exp(α(m − m0))`;
* Omori–Utsu decay `(t + c)^−p`, **normalized over 365 days**. With the usual
  infinite-time normalization, `p` ran to 1 and `K` to 10¹² on the first fit,
  because the two are not separately identifiable as `p → 1`;
* power-law spatial kernel `(1 + r²/d(m))^−q`, `d(m) = D²·exp(γ(m − m0))`;
* all parameters bounded by sigmoid transforms. On a catalog with no clustering,
  the unbounded fit diverged.

Forecasts for `[T, T + 1 day)` are background plus first-generation triggering
from all events before `T`. Aftershocks of aftershocks inside the window are not
cascaded, so forecasts run about 20% low overall and lower during active
sequences.

## Is it a valid baseline? Catalog-only check

No VLF is involved, so the check can use months of catalog. Fit on 2026-07-13
(after 14 days of burn-in) to the fit end; forecast every day after that up to
2026-12-20; compare with each cell's stationary mean daily rate over the fit
period. Values are mean Poisson deviance per cell-day:

| Fit end | Test days / events | Cell rate | ETAS | ETAS gain, 95% weekly block bootstrap |
| --- | --- | --- | --- | --- |
| 2026-10-01 | 80 / 703 | 1.152 | 1.059 | **0.093** [0.031, 0.150] |
| 2026-11-01 | 49 / 416 | 1.106 | 1.025 | **0.080** [0.026, 0.118] |

Fitted on data to 2026-10-01: branching ratio 0.50, background fraction about
0.64, `p = 0.94`, `c ≈ 3 min`, `α = 0.92` per magnitude unit (natural log).

Corrected 2026-12-28 (finding 125). Both runs use the 03:36:47 UTC INGV
snapshot from that day. Only triggering updates during the holdout. The
periods overlap and the catalog can include later revisions. These are
retrospective checks. ETAS averaged 6.86 events per day against 8.79 observed
in the longer period.

## Seismic-only daily cycle

Run `./scripts/seismic-cycle.sh` from the repository root with the project
venv available. Each run archives a separate Italy M≥1.5 INGV pull from
2026-06-29 and normalizes it. Coverage must be within two hours. The fit
starts after 14 burn-in days and ends at the query cutoff. Tomorrow's UTC
day is forecast using only that snapshot. Events between cutoff and midnight
are unknown. Keep issue times consistent.

Under `data/derived/reports/seismic_cycle/` the workflow keeps:

* `YYYY-MM-DD.json` with the source, fit and expected counts in cell order
  for ETAS, historical cell rates (half-event floor) and a uniform allocation
  of the historical total. Repeat runs preserve the original forecast.
* `recent/YYYY-MM-DD.json` with an equal blend of the cell rate and the
  previous seven days of activity through the same query cutoff. It is
  timestamped separately before the day starts and bound to the forecast
  file by SHA-256. The summary compares only paired days in `paired_recent`.
* `scores/YYYY-MM-DD.json` with the first score once coverage extends at least
  12 hours beyond that UTC day. This delay allows for reporting lag. Revisions
  may still arrive later. Missed scoring days are picked up on the next run.
* `summary.json` with pending and scored dates, totals and mean Poisson
  deviance per cell-day. Lower is better. A few days check the workflow only.
  These research estimates cannot establish earthquake prediction capability.

For a separate revision check after a day closes, pass the frozen JSON as
the script's sole argument. The timestamped score stays outside the summary.

Render the frozen forecasts with a common color scale. Once a daily score
exists, the same command adds observed counts for the same cells.

```sh
PYTHONPATH=src .venv/bin/python -m elfquake.visualization.seismic_day \
  data/derived/reports/seismic_cycle/2026-12-29.json \
  data/derived/maps/2026-12-29/forecast.png
```

### Optional daily user timer

For a checkout at `~/github/elfquake`, these commands schedule a 14:00 UTC
run. The user manager must be active. A missed run starts on next login and
can only issue a forecast for the following day.

```sh
mkdir -p ~/.config/systemd/user
cp deploy/systemd/user/elfquake-seismic-cycle.{service,timer} ~/.config/systemd/user/
systemctl --user daemon-reload
systemctl --user enable --now elfquake-seismic-cycle.timer
systemctl --user list-timers elfquake-seismic-cycle.timer
```

### Archived snapshot replay

Use two single-pull normalized CSVs with their original raw files and metadata
available. Training capture must precede the target day. The later pull must
cover that full day. Replays are excluded from live aggregation.

```sh
PYTHONPATH=src OMP_NUM_THREADS=4 .venv/bin/python -m elfquake.models.seismic_cycle \
  "$TRAIN_CSV" data/derived/reports/seismic_cycle/replay/check.score.json \
  --replay "$LATER_CSV"
```

## Use in the count target

`evaluate-count-target --baseline` takes `clustering` (recent cell counts and
hour of day), `etas` (ETAS forecast as the offset, plus hour), or
`clustering_etas` (the clustering terms plus log ETAS forecast as a covariate,
on the cell-mean offset). `clustering_etas` is the default in
`scripts/evaluate-italy-count-target.sh`. Earlier count comparisons used a
background contaminated by later locations (finding 125). Rebuild these
before interpreting any VLF increments.

## Coverage experiment

The daily workflow and the registered VLF test retain their original cells.
This separate check appends 1.5° squares that intersect the Natural Earth
Italy outline even when their centers are offshore or across the border.
Reproduce the 80 complete UTC days from October 1 up to December 20 with
the December 28 snapshot. Use a new output name for each run.

```sh
root=data/derived/reports/seismic_cycle
PYTHONPATH=src OMP_NUM_THREADS=4 .venv/bin/python -m elfquake.models.seismic_coverage \
  "$root/2026-12-28T14-09-32Z.csv" "$root/coverage-check.json" \
  --map data/derived/maps/coverage-check.png
```

The map counts epicenters inside the Italian land outline. Scores include
every catalog event in each retained square within the INGV query box.
Coastal or border squares can include sea and neighboring land. The box
also clips the outer edges of some squares. Use the same cell set for
comparisons. The model parameters are refitted for each grid using only
pre-October events. The sensitivity check omits each added cell from the
score in turn while holding the fitted model fixed.

| Test domain | Events | Historical rate | ETAS |
| --- | ---: | ---: | ---: |
| Original 19, original fit | 703 | 1.152 | 1.059 |
| Original 19, expanded fit | 703 | 1.152 | 1.060 |
| Added 23, expanded fit | 706 | 1.679 | 1.059 |

Values are mean Poisson deviance per cell-day. The expanded grid covered
796 of 796 on-land events, up from 640. Only 156 of the 706 additional
events were on Italian land by this outline. Coverage and forecast skill
are separate questions.

One added square centered at 38.75° N, 13.75° E contained 398 events.
Omitting it from scoring left 308 events in the other 22 added cells.
Their historical rate scored 0.453 and ETAS 0.443. The gain dropped from
0.621 to 0.010. This descriptive check uses a cell identified after seeing
the test counts. Keep the expanded grid exploratory (finding 128).

## Matched land and sea scores

The follow-up to the coverage experiment fits the same expanded ETAS model
over the 42 squares. The history includes the whole catalog in those cells.
The scoring masks are [Italian land and ocean](https://www.naturalearthdata.com/downloads/10m-physical-vectors/10m-ocean/)
within the Italy query box. The sea mask is geographic and includes no
claim about maritime borders. Other land is outside both scoring masks.
Each active portion of a square contributes one count per UTC day. The
historical and recent baselines use counts from exactly those portions.

Integrate each Gaussian background and triggering kernel with 8,192
scrambled Sobol points per parent, seed 7. Discard out-of-domain mass.
The check with 2,048 points uses seed 31. Array columns are the 42 land
portions followed by the 42 sea portions, with seven empty sea portions
excluded via the active mask.

```sh
root=data/derived/reports/seismic_cycle
for month in 10 11; do
  PYTHONPATH=src OMP_NUM_THREADS=4 OPENBLAS_NUM_THREADS=1 \
    .venv/bin/python -m elfquake.models.seismic_domains \
    "$root/2026-12-28T14-09-32Z.csv" "$root/land-sea-$month.json" \
    --fit-end "2026-$month-01T00:00:00Z" --test-end 2026-12-20T00:00:00Z
done
```

For the 10-hour lead, freeze event history at 14:00 UTC on the preceding
day. Drop the first test day at both leads to keep the fit earlier than
the cutoff. These retrospective windows overlap. The December 28 catalog
can include revisions unavailable at issue time. The 50/50 recent baseline
was introduced after looking at the historical-rate comparison.

| Fit end | Domain | Days | Events | Historical | Recent | ETAS | ETAS gain over recent, 95% interval |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Oct 1 | Land | 79 | 794 | 0.637 | 0.606 | 0.624 | −0.018 [−0.048, 0.003] |
| Oct 1 | Sea | 79 | 560 | 1.042 | 0.634 | 0.660 | −0.027 [−0.080, 0.006] |
| Nov 1 | Land | 48 | 494 | 0.633 | 0.598 | 0.614 | −0.015 [−0.048, 0.004] |
| Nov 1 | Sea | 48 | 195 | 0.301 | 0.280 | 0.270 | 0.011 [−0.014, 0.022] |

Lower mean deviance per active cell-day is better. The paired intervals
use 2,000 resamples of contiguous seven-day blocks. All four include zero.
Keep the recent baseline in the separate 19-cell daily series. Check
calibration as well as deviance because ETAS undercounts events.
