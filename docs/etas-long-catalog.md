# ETAS on the Long Catalog

Experiment 1 of [Next Actions](next-actions.md). Code:
`src/elfquake/models/etas_long.py` (sparse fit, fine grid, cascade correction)
and `src/elfquake/models/etas_rolling.py` (rolling test). `etas.py` is unchanged
because the [registered VLF test](pre-registration-v2.md) uses it.

This is a retrospective test on a revised catalog. It is not evidence of
earthquake prediction capability.

## Data

INGV `M≥2`, 1985 to 2026-12-29, quarterly files in `data/raw/ingv/long_catalog`.
Quarry blasts, explosions and other non-earthquake types are dropped.

From mid-2005 the b-value is near 1 and nearly the same at thresholds from 2.0 to
3.0, so `M≥2.5` is comfortably complete outside the hours after large shocks.
Before 2005 magnitudes are mostly Md and b keeps rising with the threshold.
**Only events from 2005-05-01 are used**, with 365 days of burn-in.

## Sparse fit

The Omori kernel ends at 365 days, so only pairs within that lag matter. On the
current `M≥1.5` catalog the sparse and dense fits agree to four decimals in
log-likelihood and in every parameter. 18,649 events (22 million pairs) take a
few seconds and 1.7 GB of GPU memory.

## Rolling test

* Test years 2009 to 2026. Each is forecast by models fitted on earlier events.
  Parameters are frozen for the year. History is updated to each forecast time.
* 231 cells of 0.5° that touch Italian land. Windows of 1 and 7 days.
* Score: Poisson information gain per event, in nats, over the best simple
  baseline. That was `recent_smoothed` in every case: half a smoothed long-term
  rate, half the previous week's count.
* `etas_cascade` multiplies the forecast by a mean correction for events
  triggered inside the window. The factor comes from the fitted parameters.
* Intervals resample whole years. The design was fixed before any score was
  seen. The isolated-event, sequence-year and paired rows were added afterwards.

| Window, target | Events | ETAS | ETAS with cascade | Expected / observed |
| --- | ---: | ---: | ---: | ---: |
| 1 day, M2.5+ | 15,781 | 0.117 [-0.052, 0.344] | **0.196 [0.070, 0.365]** | 0.89 |
| 1 day, M4+ | 344 | 0.404 [0.160, 0.717] | **0.442 [0.205, 0.723]** | 1.00 |
| 7 days, M2.5+ | 15,724 | -0.026 [-0.262, 0.335] | 0.119 [-0.052, 0.384] | 0.88 |
| 7 days, M4+ | 344 | 0.179 [-0.096, 0.625] | **0.270 [0.041, 0.595]** | 0.99 |

Without the cascade correction ETAS expects only 51% to 70% of the events.

### What it would catch

Share of M4+ events inside the highest-ranked cells and 7-day windows. "Isolated"
means no equal or larger event within 50 km in the previous 90 days.

| Flagged share of space-time | All M4+ (344) | Isolated M4+ (182) | Isolated, long-term rate only |
| --- | ---: | ---: | ---: |
| 1% | 38% | 9% | 2% |
| 5% | 55% | 28% | 17% |

Most of the skill is aftershocks. For isolated events, the ones people most want
warned about, over 90% fall outside the top 1%.

### Where it fails

* **The big sequences.** For 7-day M4+ the gain was -0.60 in 2009 (L'Aquila) and
  -0.07 in 2016 (central Italy). It was also -0.08 in 2023, on 14 events, and
  positive in the other 15 years. Without 2009, 2012, 2016 and 2017 it is 0.64
  [0.48, 0.78]. ETAS is weakest when a forecast matters most. Possible causes:
  small events missing from the catalog just after a large shock, and one set of
  parameters for all sequences. Neither is tested yet.
* **Two decades of fitting data did not clearly help.** Against a fit to the last
  180 days, the long fit gains 0.01 to 0.06 per event, and every interval includes
  zero. That short fit still used the long background map, so only the parameters
  were compared. The clearer result than finding 129 comes from the cascade
  correction, the longer test and the finer grid.

## Reproduce

```sh
export PYTHONPATH=src OMP_NUM_THREADS=6
.venv/bin/python -m elfquake.models.etas_rolling \
  --events data/derived/ingv/long/events_m2_1985_2026.csv \
  --out data/derived/reports/etas_rolling/<name>.json
```

About 80 seconds on the RTX 5070. Build the event file by running
`normalize-ingv-events` on each raw file, then `combine_normalized_events`.
