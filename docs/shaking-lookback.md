# Would the Shaking Chances Have Helped?

[A Weekly Chance of Shaking Everywhere](weekly-shaking.md) gives each place a chance of light
shaking for the coming week. If people had acted on it from 2010 to 2025, how much shaking
would they have been ready for, and how often would they have prepared for nothing? Code:
`src/elfquake/models/shaking_lookback.py`.

This is a retrospective research test. It does not predict main shocks and is not a
warning service. INGV and the Civil Protection Department are the official sources in Italy.

## Result

**The chances help once a sequence is under way. They give almost no notice of its first
shock.** The method and marks were committed before running (`5f2842e`).

* **Only the 1% level can be stated to people,** and only just: since 2017 shaking followed
  2.3% of those flags, against a mean chance of 4.6%.
* **The model did not clearly beat the plain rule.** With 3,325 flags each, it caught 36% of
  the shaking and the rule 28%. The difference is 7 points (-11 to 21).

Chances given at the stations that then recorded 10 cm/s² or more, chosen after the run:

| Earthquake | Median chance for the week | M4+ within 50 km in the 30 days before the week |
| --- | ---: | :---: |
| Emilia M5.8, 20 May 2012 | 0.1% | M4.0, 3 hours before |
| Lunigiana M5.1, 21 June 2013 | 0.3% | no |
| Amatrice M6.0, 24 August 2016 | 0.2% | no |
| Molise M5.1, 16 August 2018 | 0.1% | no, but an M4.6 came 2 days before, within the week |
| Marche offshore M5.5, 9 November 2022 | 0.1% | no |
| Emilia M5.6, 29 May 2012 | 13% | yes |
| Visso M5.9, 26 October 2016 | 2% | yes |
| Norcia M6.5, 30 October 2016 | 11% | yes |

The first five came at the start of a sequence, the last three within one.

## Method

Each chance comes from earlier years only, with the
[correction for deep earthquakes](weekly-shaking.md#correction-for-deep-earthquakes). Only
strong-motion stations can be checked, so they stand in for towns. A place is flagged for a
week when its chance is at or above a level. Shaking means 10 cm/s² or more from an M4+.

The rule to beat needs no model: be ready for a week after an M4+ within 50 km.

The marks were fixed before running, but after seeing the results of the weekly test.

* **A. A level can be stated to people** if, in 2010 to 2016 and in 2017 to 2025, shaking
  followed at least half as often as the mean chance given, and the cases come from at least
  5 half-years. The levels are 1%, 3%, 10% and 30%.
* **B. The model beats the plain rule** if, with the same number of flags, it catches more of
  the shaking, with a 95% interval above zero and more in both periods.

## Flags and what followed

517,670 station-weeks, 1,218 with shaking.

| Flagged at | Flags | Followed by shaking | Share of all shaking caught | Half-years with a case | Can be stated |
| --- | ---: | ---: | ---: | ---: | :---: |
| 1% or more | 10,430 | 5.8% | 50% | 11 | yes |
| 3% or more | 4,460 | 10.7% | 39% | 6 | no |
| 10% or more | 1,783 | 19.8% | 29% | 4 | no |
| 30% or more | 432 | 37.7% | 13% | 2 | no |

At 1%, 94 of 100 flags were followed by nothing. Flags covered 2% of all station-weeks, or
about one week a year for an average place, but most fall in a few active areas.

With an equal number of flags, the simple `recent` forecast caught as much as the model (36%).

## Value of acting

Someone who can prepare at a small cost gains if they act when the chance exceeds the cost
divided by the loss avoided. 1 means perfect knowledge. 0 means no better than always or never
preparing.

| Cost over loss | Model | `recent` | After an M4+ |
| --- | ---: | ---: | ---: |
| 0.3% | 0.53 | 0.42 | 0.28 |
| 1% | 0.41 | 0.34 | 0.26 |
| 3% | 0.29 | 0.29 | 0.21 |
| 10% | 0.16 | 0.14 | 0.01 |
| 30% | 0.04 | 0.07 | below 0 |

So the chances suit cheap precautions, such as checking an emergency kit or moving a bed away
from a heavy shelf. They do not support costly ones.

## Checks made after the run

* **Each week counted once.** Shaking came in 99 weeks. The typical chance was 0.2%, and it
  was 1% or more in 22 of them. For shaking of 100 cm/s² or more it was 1% or more in 19 of 38.
* **Without the second half of 2016,** which holds 41% of the cases, flags at 1% caught 35% of
  the shaking and were followed by shaking 3.1% of the time.
* **No M4+ nearby.** In 72% of the cases, no M4+ had come within 50 km in the 7 days before the
  earthquake. A forecast that waits for an M4+ nearby cannot cover those.

## Limits

* Light shaking rarely does harm. The value table treats every case as an equal loss.
* Chances are issued once a week. The [forecast after an M4+](shaking-chance.md#live-series)
  comes within hours and covers some of what a weekly chance misses.
* Stations are denser where sequences have occurred, so shares are not those of the population.
* All years had been seen in earlier tests.

## Reproduce

Needs the inputs of the [weekly test](weekly-shaking.md#reproduce).

```sh
PYTHONPATH=src .venv/bin/python -m elfquake.models.shaking_lookback \
  --inputs data/derived/reports/weekly_shaking/y*.npz \
  --events data/derived/ingv/long/events_m2_1985_2026.csv \
  --records data/derived/ingv/strong_motion/records.csv \
  --out data/derived/reports/shaking_lookback/2026-12-31.json
```
