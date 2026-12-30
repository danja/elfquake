# Small Events as Triggers

Do events below the M2.5 threshold improve forecasts of larger ones? They do, by a
small amount, for 1-day M2.5+ forecasts. INGV's own M2.0 to 2.4 events do as well as
special dense catalogs. Code: `src/elfquake/models/etas_dense.py` (two sequences)
and `src/elfquake/models/etas_small.py` (national).

This is retrospective, on a revised catalog. It is not evidence of earthquake
prediction capability.

## The dense catalogs

Both are CC BY 4.0. `scripts/fetch-dense-catalogs.sh` fetches them (110 MB, capped
rate, resumable).

| | [L'Aquila 2009](https://doi.org/10.5281/zenodo.4036248) | [Central Italy 2016 to 2017](https://doi.org/10.5281/zenodo.4736089) |
| --- | --- | --- |
| Source | Valoroso et al. (2013) | Tan et al. (2021) |
| Events | 64,051 | 900,050 |
| M2.5+ in the box, against INGV | 384 against 963 | 4,792 against 3,881 (Mw) |
| Magnitude against INGV | 0.3 lower at M3+ | Mw within 0.1 |
| First hour after the main shock | 11 M2+ against 45 | Norcia: 200 M2.5+ against 73 (ML) |

The 2009 catalog cannot replace INGV's. So INGV M2.5+ events stay as they are, and
only smaller events are added.

## Two sequences

Windows of 1 day and 6 hours, cells of 0.1 degrees, target INGV M2.5+. A share of the
corrected model's triggering moves to small events, using the same kernels. The share
is refitted daily on closed windows. Gain in nats per event over the same model
without them, with 95% intervals over 14-day blocks:

| Sequence and window | Events | INGV M2.0 to 2.4 | Dense, about M1.5 to 2.4 |
| --- | ---: | ---: | ---: |
| 2009, 1 day | 801 | 0.022 [0.009, 0.079] | 0.021 [0.007, 0.084] |
| 2009, 6 hours | 801 | 0.022 [0.006, 0.078] | 0.024 [0.005, 0.103] |
| 2016, 1 day | 3,716 | 0.079 [0.039, 0.155] | 0.076 [0.025, 0.106] |
| 2016, 6 hours | 3,717 | 0.029 [0.010, 0.062] | 0.038 [0.023, 0.051] |

Two changes were made after the first scores. The first control refitted the size of
all triggering each day and expected four times too many events in 2016, so the
unrefitted model became the reference, and the shares above replaced free weights. A
placebo in the new form failed, because there was no sequence 14 days before its
start. The placebo in the first form gave no gain over the first control (-0.005 to
0.002).

## All of Italy, 2010 to 2026

The two sequences only suggested the effect, so it was tested on the national 0.5
degree grid with rules fixed in advance. Every setting comes from earlier years. 15
of the 17 scored years played no part above.

| Forecast | Events | Gain, all years | Gain, 15 unseen years | Placebo, unseen years |
| --- | ---: | ---: | ---: | ---: |
| 1 day, M2.5+ | 14,358 | 0.024 [0.014, 0.038] | **0.029 [0.018, 0.042]** | 0.005 [0.002, 0.009] |
| 1 day, M4+ | 309 | 0.007 [-0.028, 0.051] | -0.009 [-0.041, 0.046] | -0.012 [-0.023, 0.006] |
| 7 days, M2.5+ | 14,304 | 0.004 [-0.004, 0.011] | 0.003 [-0.007, 0.012] | 0.002 [0.000, 0.004] |
| 7 days, M4+ | 309 | -0.035 [-0.089, 0.010] | -0.057 [-0.106, -0.001] | -0.004 [-0.015, 0.008] |

* The 1-day M2.5+ gain appears in 15 of 17 years. The chosen share settles at 0.5 to
  0.6.
* The placebo gains a little too, since older small events still mark active places.
  Most of the gain needs the right dates.
* There is no gain for M4+, and a loss at 7 days that is just clear of zero. Do not
  use the correction for those.

## Live companion

The results above are retrospective, so a live comparison now runs. After the
daily [prospective series](etas-sequences.md#prospective-series) issues its 1-day
forecast, `src/elfquake/models/etas_live_small.py` writes a companion from the same
pull and model. It first checks that it can reproduce the original `both` forecast.
The original files, scores and settings are not changed.

| Frozen setting, fitted on 2009 to 2026 | Value |
| --- | ---: |
| Share of triggering moved to small events | 0.5 |
| Ratio that equalises the totals | 0.9605 |
| `log(shape) = a + b log(mean)`, for both models | -1.0586, 0.6226 |

Shares from 0.4 to 0.6 score within 0.001 of each other. The settings are recomputed by
`scripts/freeze-small-events.py`.

Files are under `data/derived/reports/etas_live/small/`: `forecasts/`, `scores/` and
`summary.json`. The first companion can be for 2027-01-01. The forecast for 2026-12-31
was issued before this existed and has none. M4+ and 7 days are left out.

**Reading it.** `gain_per_event_small_vs_both` compares the same days, counts and shape
formula. The retrospective value is about 0.02 to 0.03, so a year or more is needed,
and one large sequence can dominate it.

## What it means

* **Waveform processing is not worth starting for this purpose.** Catalogs with 70,000
  extra events did no better than the M2.0 to 2.4 events that the daily pull already
  holds. The dense catalogs also used extra stations, so they are an upper bound.
* The [network](etas-neural.md) saw counts of the same small events and gained nothing.
  The signal appears when they act as triggers that decay with time and distance.

## Reproduce

```sh
export PYTHONPATH=src
events=data/derived/ingv/long/events_m2_1985_2026.csv
stores=data/derived/reports/etas_sequences
./scripts/fetch-dense-catalogs.sh
.venv/bin/python -m elfquake.models.etas_dense --events $events --dense-root data/raw/dense_catalogs \
  --store $stores/a.npz --out data/derived/reports/etas_dense/report.json
.venv/bin/python -m elfquake.models.etas_small --events $events --store $stores/*.npz \
  --out data/derived/reports/etas_small/report.json
```
