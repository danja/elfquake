# The Chance of Another M4+ After an M4+

After an earthquake of M4 or larger in Italy, how likely is at least one more M4+
nearby in the next 1 or 7 days? The forecast is issued 3 hours after the first one.
Code: `src/elfquake/models/etas_shock_chance.py`.

This is a retrospective research test of aftershock chances. It does not predict main
shocks and is not a warning service. For official information in Italy use INGV and the
Civil Protection Department.

## Result

**ETAS passed the test set for it, for 1 and 7 days.** The method, the baselines and the
pass mark were committed before any score was seen (`099cf10`).

When ETAS gave a chance above 60% of another M4+ within 7 days, one followed 89% of the
time. When it gave less than 10%, one followed 4.5% of the time.

| ETAS chance, 7 days | Windows | Sequences | Mean chance | Observed |
| --- | ---: | ---: | ---: | ---: |
| 0 to 5% | 91 | 86 | 4% | 4% |
| 5 to 10% | 109 | 84 | 7% | 5% |
| 10 to 20% | 59 | 49 | 14% | 5% |
| 20 to 40% | 45 | 23 | 29% | 44% |
| 40 to 60% | 41 | 19 | 52% | 49% |
| 60 to 100% | 152 | 10 | 91% | 89% |

A simpler forecast does as well at the start of a sequence. ETAS adds value inside large
ones. See [Limits](#limits).

## Method

Every M4+ in a scored cell opens a window. "Nearby" is its 0.5 degree cell and the cells
touching it. A national target would mostly measure background activity. Each forecast
learns only from windows that had closed when it was issued, and starts after 40 of
them, in March 1997.

| Forecast | What it uses |
| --- | --- |
| `rate` | Share of earlier windows with another M4+ |
| `size` | Magnitude of the earthquake that opened the window |
| `activity` | That magnitude, the largest nearby magnitude and the number of nearby M2.5+ events in 7 days |
| `etas` | Local count expected by the corrected model of [ETAS in Large Sequences](etas-sequences.md), turned into a chance |

## Scores

Gain in log score per window. Intervals are 95%, resampling whole sequences. A sequence
joins windows within 90 days and 100 km.

| | 1 day | 7 days |
| --- | ---: | ---: |
| Windows, with another M4+ | 504, 127 | 497, 187 |
| Sequences, with another M4+ | 207, 16 | 203, 26 |
| ETAS over `size` | +0.335 (0.158 to 0.495) | +0.430 (0.262 to 0.573) |
| ETAS over `activity` | +0.080 (0.023 to 0.126) | +0.102 (0.004 to 0.270) |
| over `activity`, 1997 to 2008 | +0.077 | +0.271 |
| over `activity`, 2009 to 2026 | +0.081 | +0.024 |
| Expected over observed, 1997 to 2008 | 1.05 | 0.88 |
| Expected over observed, 2009 to 2026 | 1.09 | 1.09 |

The pass mark, for each window length: the interval over `size` above zero, a gain over
`activity` in both eras, and expected over observed between 0.75 and 1.33 in both eras.

## Deep earthquakes

Three of the largest earthquakes were 220 to 410 km deep under the Tyrrhenian side: an
M5.8 in October 2006, an M5.9 in March 2026 and an M6.1 in June 2026. No M4+ followed
within 7 days. ETAS gave 14%, 8% and 7%, against 47%, 67% and 69% from magnitude alone.
It has no depth input. It saw few small events in the first 3 hours.

## Limits

These checks were chosen after the test was scored.

| ETAS gain over `activity` | 1 day | 7 days |
| --- | ---: | ---: |
| Each sequence counted once | +0.002 (-0.009 to 0.014) | -0.004 (-0.021 to 0.017) |
| Without the three largest sequences | +0.041 (-0.002 to 0.091) | +0.033 (0.004 to 0.058) |
| First window of a sequence | +0.005 (-0.017 to 0.035) | +0.001 (-0.021 to 0.025) |
| Later windows | +0.132 (0.048 to 0.200) | +0.172 (0.006 to 0.468) |

* **At the first M4+ of a sequence, ETAS is no better than `activity`.** Both beat the
  plain rate. Only 17 of 203 first windows had another M4+ within 7 days. The first 3
  hours [do not help](sequence-start.md) to tell which sequences grow.
* **High chances come from few sequences.** The 152 windows above 60% belong to 10, and
  65 of them to central Italy from 2016.
* **M5+ is not tested.** Only 5 sequences had another M5+ within 1 day and 7 within 7
  days. ETAS expected 1.5 to 1.6 times too many since 2009. Of 42 windows given above 60%
  for 7 days, 4 had one. Do not use these M5+ chances.
* **The catalog is a later revision.** A live catalog has fewer events in the first
  hours. The settings of the ETAS model were chosen on years from 2009, so only the
  earlier era is independent of them.
* Most M4 earthquakes do little damage. A chance of another M4+ is a measure of a
  sequence staying active, not of damage.

Deleting every event after one 2016 issue time and refitting gave the same forecast, so
no later event leaks in.

## Live series

From 2026-12-31 the chance is issued after every M4+, by the 30-minute check of
[Forecasts After an M5+](etas-after-shock.md). Code:
`src/elfquake/models/etas_shock_chance_live.py`.

1. One small request asks INGV for M4+ earthquakes of the last 10 days.
2. For one that is 3 to 6 hours old, it pulls the last 385 days of `M≥2` events and
   writes a 1-day and a 7-day forecast before their window opens, 2 to 3 minutes later.
   In a busy sequence these pulls are at least 55 minutes apart.
3. An M4+ found later than 6 hours is listed as missed. No forecast is made.
4. Each window is scored once, at least 12 hours after it closes, from the M4+ list.

Each file holds the chances from `etas`, `activity` and `rate`. Their settings were
learned from all windows of 1990 to 2026 and frozen. The ETAS model is the frozen one of
the daily series. Replaying 89 windows of 2025 and 2026 gave ETAS chances within 0.017 of
the test above.

| Window | Past windows | With another M4+ | `rate` |
| --- | ---: | ---: | ---: |
| 1 day | 544 | 128 | 0.236 |
| 7 days | 537 | 188 | 0.350 |

**Reading it.** Draw no conclusion before 30 windows from 15 sequences are scored, for
each window length. Then compare the mean log score of `etas` and `activity`, and the
number of windows expected and observed with another M4+. Do not change the settings
before that. A year without a large sequence says little about `etas` over `activity`.

Files are under `data/derived/reports/etas_shock_chance_live/`: `forecasts/`, `scores/`
and `summary.json`. The folder appears with the first M4+.

Each 7-day forecast also gets a
[chance of light shaking](shaking-chance.md#live-series) at stations and towns nearby.

## Reproduce

```sh
events=data/derived/ingv/long/events_m2_1985_2026.csv
root=data/derived/reports/etas_shock_chance
for years in "1990 1999" "2000 2008" "2009 2017" "2018 2026"; do
  PYTHONPATH=src .venv/bin/python -m elfquake.models.etas_shock_chance run \
    --years $years --events $events --store $root/y${years% *}.npz
done
PYTHONPATH=src .venv/bin/python -m elfquake.models.etas_shock_chance score \
  --events $events --stores $root/y*.npz --out $root/2026-12-30.json
```

Years can run in parallel. A fit of recent years needs up to 1.8 GB of GPU memory, and
runs on CPU with `--device cpu`. To recompute the frozen settings:

```sh
PYTHONPATH=src .venv/bin/python -m elfquake.models.etas_shock_chance_live freeze \
  --events $events --stores $root/y*.npz --out <settings.json>
```
