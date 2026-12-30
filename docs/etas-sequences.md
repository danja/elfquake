# ETAS in Large Sequences

Follows [ETAS on the Long Catalog](etas-long-catalog.md), which found ETAS
weakest in the L'Aquila and central Italy years. Code:
`src/elfquake/models/etas_sequences.py` (retrospective test) and
`src/elfquake/models/etas_live.py` (prospective series).

The test below is retrospective, on a revised catalog. It is not evidence of
earthquake prediction capability.

## What went wrong

* **Surprise days.** Much of the loss falls on the main-shock days themselves
  (2009-04-06, 2016-08-24, 2016-10-30). A forecast issued at midnight could not
  have caught them.
* **The days after.** For April 7 to 14, 2009, ETAS expected 6 to 15 events a day
  and 20 to 65 occurred.
* **Unrecorded small events.** In the half hour after an M5+, 35% of recorded
  M2.5+ events are M3.5+, against about 7% after a day. The fitted curve puts
  50% detection of M2.5 at about 2 hours after an M6 and 7 hours after an M6.5.

## Two corrections

* **Missing events.** A detection curve is fitted to earlier sequences. The worst
  hours leave the likelihood. Each recorded event also triggers on behalf of the
  events it hides.
* **Adaptive productivity.** Triggering in a cell is scaled by
  `(a + observed) / (a + expected)` over the previous seven days in that cell and
  its neighbours. `a` is chosen each year on earlier test years. It came out as 1
  every year after the first, the smallest value offered.

The corrections, forecast sets and scores were fixed before any score was seen.
The diagnosis that prompted them used the same years, so this is not a clean
test. The live series is.

## Result

Test years 2009 to 2026, 231 cells of 0.5°, parameters fitted only on earlier
events. Gain in nats per event over plain ETAS with the cascade correction. 95%
intervals resample years.

| Forecast | Events | Missing events | Adaptive | Both |
| --- | ---: | ---: | ---: | ---: |
| 1 day, M2.5+ | 15,781 | 0.04 [0.00, 0.07] | 0.11 [0.00, 0.19] | **0.11 [0.02, 0.18]** |
| 1 day, M4+ | 344 | 0.01 [-0.03, 0.06] | 0.09 [-0.02, 0.17] | **0.09 [0.00, 0.16]** |
| 7 days, M2.5+ | 15,724 | 0.04 [-0.01, 0.09] | 0.14 [0.01, 0.24] | **0.15 [0.03, 0.23]** |
| 7 days, M4+ | 344 | 0.03 [-0.03, 0.09] | 0.13 [-0.01, 0.21] | **0.13 [0.02, 0.21]** |

Nearly all of the gain is in 2009, 2012, 2016 and 2017. In other years the change
is close to zero. Under a score that allows for clustering, the M2.5+ gain falls to
0.02 ([correction](etas-simulation.md#finding-142-under-this-score)). Part of it is a higher forecast just before a surprise, such as
October 30, 2016, where Poisson scoring rewards any increase heavily.

### Three hours after an M5+

This is when a forecast is wanted. 36 forecasts, from few independent sequences:

| Next | Events | Expected / observed, plain | Expected / observed, both | Gain of both over plain |
| --- | ---: | ---: | ---: | ---: |
| 1 day, M4+ | 65 | 0.36 | 0.83 | 0.53 [0.26, 0.79] |
| 7 days, M4+ | 158 | 0.36 | 0.76 | 0.64 [-0.01, 0.88] |
| 1 day, M2.5+ | 3,445 | 0.28 | 0.64 | 0.59 [0.28, 0.86] |

Forecasts still run low, and counts are far more variable than Poisson.
[Simulated cascades](etas-simulation.md) did not fix this. Ranges learned from
earlier sequences did better.

## Prospective series

`scripts/etas-live-cycle.sh` runs at the end of the daily 14:00 UTC
[seismic cycle](etas-baseline.md#seismic-only-daily-cycle). It is separate from
the 19-cell series, which is unchanged. Each run:

1. pulls `M≥2` for the last 385 days in parts of at most 60 days, and refuses
   capped, stale or gapped pulls;
2. scores windows that closed at least 12 hours before the end of the pull;
3. issues forecasts for the next UTC day and the seven days from the same
   midnight, for `recent_smoothed`, `base` (plain ETAS) and `both`.

Files are under `data/derived/reports/etas_live/`: `forecasts/`, `scores/` and
`summary.json`. Forecasts and scores are written once. The summary uses every
1-day window and only the 7-day windows that start on a Monday.

Each window has two scores: Poisson, and a negative binomial that allows for
clustering (`wide_gain_per_event_vs_recent`). **Read the second first.** Its shapes
were frozen before any window was scored: 0.03 for `recent_smoothed` at 1 day and
0.1 for everything else.

[Forecasts after an M5+](etas-after-shock.md) are a further, separate series.

**Frozen model.** `data/derived/models/etas_live/2026-12-30.json`, fitted on
events to 2026-12-30, SHA-256 `ad13393594dc3787f559ec8be67380a24771c61e8482450e9c648be177b26cd5`.
Do not refit it during a comparison. A new model needs a new file and series.

**Reading it.** The first question is whether `both` beats `recent_smoothed` and
`base` on M2.5+. Quiet days say little: the retrospective gain came almost
entirely from large sequences, so the answer may need one. M4+ events arrive at
about 20 a year.

## Reproduce

```sh
export PYTHONPATH=src OMP_NUM_THREADS=4
root=data/derived/reports/etas_sequences
events=data/derived/ingv/long/events_m2_1985_2026.csv
.venv/bin/python -m elfquake.models.etas_sequences run --events $events --years 2009 2017 --store $root/a.npz
.venv/bin/python -m elfquake.models.etas_sequences run --events $events --years 2018 2026 \
  --start-from $root/a.npz --store $root/b.npz
.venv/bin/python -m elfquake.models.etas_sequences score --store $root/a.npz $root/b.npz --out $root/report.json
```

Later years can run as separate parts at the same time.
