# A Weekly Chance of Shaking Everywhere

[The Chance of Shaking at a Place](shaking-chance.md) gives an answer only in the week after
an M4+. Can the same method give every place a useful chance every week, in quiet periods
too? Code: `src/elfquake/models/weekly_shaking.py`.

This is a retrospective research test. It does not predict main shocks and is not a
warning service. INGV and the Civil Protection Department are the official sources in
Italy. INGV already runs an operational forecast system that covers shaking.

## Result

**Both parts of the test passed, but only the first is strong evidence.** The method and
the pass mark were committed before scoring (`2211997`).

* **Every week, everywhere: yes.** The model beats both simpler forecasts, and its chances
  are close to what happened.
* **In quiet periods: weak evidence.** Most of the measured gain came from a flaw in the
  comparison. A fair one leaves a smaller gain, most of it from two weeks.

| Chance given for the week | Station-weeks | Level reached | Half-years with it | Mean chance | Observed |
| --- | ---: | ---: | ---: | ---: | ---: |
| Under 0.1% | 273,100 | 150 | 24 or more | 0.05% | 0.05% |
| 0.1 to 0.3% | 186,656 | 291 | 25 | 0.16% | 0.16% |
| 0.3 to 1% | 47,941 | 184 | 23 | 0.48% | 0.38% |
| 1 to 3% | 5,829 | 131 | 9 | 1.6% | 2.2% |
| 3 to 10% | 2,565 | 126 | 6 | 5.5% | 4.9% |
| 10 to 30% | 1,206 | 190 | 4 | 17% | 16% |
| Over 30% | 373 | 146 | 2 | 47% | 39% |

The 1% of station-weeks with the highest chances held 41% of the shaking. In quiet weeks the
top 1% held 16%, and half of all chances were below 0.1%.

## Method

Every week of 2009 to 2025 and every strong-motion station in the scored cells gets a
chance, issued as the week opens. The outcome is a peak horizontal acceleration of
10 cm/s² or more, about 1% of gravity, from an M4+ earthquake shallower than 30 km.

`shaking` is the corrected ETAS rate of M4+ on a 2 km map, times the ITA18 chance of the
level at the station, added up within 120 km. It is compared with two simpler forecasts:

* `history`: the station's own past rate, the long-term rate implied by M4+ earthquakes
  since 1985, and ground stiffness. It knows nothing of recent events.
* `recent`: the same, plus the number, size and implied shaking of events within 50 km in
  the last 7 and 90 days.

Settings for each year come from earlier years only, so 2009 is used for learning alone.
A week is quiet for a station when no M4+ came within 50 km in the 90 days before it.

| 2009 to 2025 | Station-weeks | Level reached | In different weeks |
| --- | ---: | ---: | ---: |
| All | 533,382 | 1,314 | 107 |
| Quiet | 500,668 | 606 | 84 |

A further 1,178 station-weeks are unknown and left out: the station has no record of an M4+
that had more than a 2% chance of the level there.

## Pass mark

Fixed after counting outcomes and before scoring. Gains are in log score per station-week
with the level reached. Intervals resample whole half-years.

**A. Useful at all.** Over both `history` and `recent`, the gain of `shaking`:

1. has a 95% interval above zero;
2. is above zero in 2010 to 2016 and in 2017 to 2025;
3. is above zero without the three half-years that have the most shaking.

The expected number must also be 0.5 to 2 times the observed one in both periods. The range
is wide because a few main shocks decide the observed number.

**B. Useful in quiet weeks.** On quiet weeks alone, the gain over `history` has an interval
above zero, the gain over `recent` is not below zero, and the expected number is in the same
range. Chances for quiet periods will be issued only if B passes.

## Scores

2010 to 2025, 517,670 station-weeks. Gain of `shaking` per station-week with the level
reached, with 95% intervals.

| Over | Gain | 2010 to 2016 | 2017 to 2025 | Without three half-years |
| --- | ---: | ---: | ---: | ---: |
| `history`, all weeks | +1.75 (1.29 to 2.46) | +1.87 | +1.56 | +1.78 |
| `recent`, all weeks | +0.45 (0.11 to 0.63) | +0.54 | +0.31 | +0.30 |
| `history`, quiet weeks | +1.39 (0.76 to 2.79) | +0.77 | +2.21 | +2.40 |
| `recent`, quiet weeks | +0.52 (0.07 to 0.80) | +0.68 | +0.30 | +0.18 |

Expected over observed was 0.80 and 1.51 in the two periods for all weeks, and 0.80 and 1.66
for quiet weeks.

## Checks made after scoring

The simple forecasts learned their level from years with large sequences, so in quiet weeks
they expected far too much. `shaking` could win there by knowing only that a week is quiet.
In these checks each simple forecast learns from earlier weeks of the same kind. `steady` is
new: the ETAS background alone, which knows places but no recent events.

| Gain of `shaking` over | Quiet, as tested (50 km) | No M4+ within 100 km | No M4+ within 200 km |
| --- | ---: | ---: | ---: |
| One rate for all | +0.57 (0.13 to 0.85) | +0.32 (-0.02 to 0.67) | +0.50 (-0.29 to 1.15) |
| `history` | +0.51 (0.02 to 0.84) | +0.28 (-0.11 to 0.77) | +0.39 (-0.35 to 1.20) |
| `recent` | +0.58 (0.05 to 0.92) | +0.52 (0.03 to 1.09) | +0.81 (-0.15 to 1.75) |
| `steady` | +0.61 (0.10 to 1.01) | +0.35 (-0.08 to 0.96) | +0.55 (-0.37 to 1.58) |

* **Two weeks supply 70% of the quiet gain over `steady`:** the week of the M6.5 of 30
  October 2016, at stations about 77 km from the earlier shocks, and the week of the M4.8 of
  14 March 2025 in Gargano. The first is the edge of an active sequence, not a quiet area.
* The gain was positive in 33 of the 80 quiet weeks in which shaking occurred.
* Counting stations without a record as "not reached" changes no conclusion.

## Correction for deep earthquakes

Some places have many earthquakes too deep to shake the surface, mostly under the southern
Tyrrhenian Sea. The tested model counted them. Where over half of the earthquakes are deeper
than 30 km it expected 77 station-weeks with the level reached, and 28 occurred.

The correction multiplies the rate in each cell by the share of earlier earthquakes above
30 km there. The rule for using it was committed before it was scored (`9258b19`), but the
flaw was found after the main test.

| Gain of the correction | All years | 2010 to 2016 | 2017 to 2025 |
| --- | ---: | ---: | ---: |
| All weeks | +0.036 (-0.003 to 0.074) | +0.041 | +0.026 |
| Quiet weeks | +0.080 (0.042 to 0.106) | +0.092 | +0.064 |
| Where over half are deep | +0.970 (0.440 to 3.249) | +0.555 | +1.613 |

It now expects 41 where over half are deep. That is still too high, but closer. The results
above are for the model without it.

## Live series

The first week is 4 to 10 January 2027. Each Monday's 7-day
[ETAS forecast](etas-sequences.md#prospective-series) gets a shaking companion, issued the
day before from the same catalog pull. Code: `src/elfquake/models/weekly_shaking_live.py`.

* **What it gives:** the chance of 10 cm/s² or more from an M4+ in the week, for 1,050
  stations with a record since 2022 and 6,655 towns of 1,000 people or more. These are the
  places inside the scored area.
* **Marked quiet or not.** Chances of quiet places are unproven. They are issued so that
  they can be tested.
* **Frozen settings**, learned from all 533,382 station-weeks of 2009 to 2025, with the
  correction for deep earthquakes. In a replay of 5 past weeks the chances were within 0.0011
  of the tested code.
* **Fairer rivals:** `history` and `recent` are fitted apart for quiet and other weeks.
* **Scoring:** once, 30 days after the week closes, at stations only, with records from the
  [ESM web service](https://esm-db.eu/esmws/shakemap/1/) and the same 2% rule.
* **Reading it:** draw no conclusion before 15 weeks with shaking are scored, or 30 for quiet
  places. At the past rate that is about 2.5 and 6 years. Then compare the gains and expected
  with observed.
* A week is missed if the computer is off or the user is logged out that Sunday. It is not
  filled in later.

Files are under `data/derived/reports/etas_live/shaking/`. They are local research records
and are not published.

A [look back](shaking-lookback.md) shows what acting on these chances would have meant.

## Limits

* **Volcanic areas.** The ITA18 formula leaves them out, so chances near Campi Flegrei, Etna
  and Vesuvius are less certain than elsewhere.
* **Quiet-period chances are small.** 99% are below 0.9%. They do not say that a main shock
  is coming, and most shaking in quiet areas came when the chance was near its usual level.
* **High chances rest on few sequences.** Those above 30% come from 2 half-years.
* **Too high since 2017.** The model expected 1.5 times the shaking that occurred.
* Stations need records before and after a week. This uses later knowledge to choose places,
  not to forecast. The other limits of the [M4+ test](shaking-chance.md#limits) also apply.

## Reproduce

Needs the inputs of the [M4+ test](shaking-chance.md#reproduce). About a minute on a CPU.

```sh
export PYTHONPATH=src
out=data/derived/reports/weekly_shaking
for year in $(seq 2009 2025); do
  .venv/bin/python -m elfquake.models.weekly_shaking inputs --year $year \
    --events data/derived/ingv/long/events_m2_1985_2026.csv \
    --records data/derived/ingv/strong_motion/records.csv \
    --stores data/derived/reports/etas_sequences/[abcd].npz --out-dir $out
done
.venv/bin/python -m elfquake.models.weekly_shaking score --inputs $out/y*.npz --out $out/2026-12-31.json
```

The live settings are frozen with the same inputs:

```sh
.venv/bin/python -m elfquake.models.weekly_shaking_live freeze \
  --model data/derived/models/etas_live/2026-12-30.json --inputs $out/y*.npz \
  --events data/derived/ingv/long/events_m2_1985_2026.csv \
  --records data/derived/ingv/strong_motion/records.csv --towns data/raw/geonames/IT.zip \
  --out data/derived/models/weekly_shaking/2026-12-31.json
```

Sources and credits are those of the [M4+ test](shaking-chance.md#data).
