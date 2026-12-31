# The Chance of Shaking

People feel shaking, not magnitude. Can [ETAS](etas-baseline.md) say how likely light shaking is at a
place in the next 7 days? "Light" here means a peak horizontal acceleration of 10 cm/s² or more, about
1% of gravity, from an M4+ earthquake.

These are retrospective research tests. They do not predict main shocks and this is not a warning
service. INGV and the Civil Protection Department are the official sources in Italy. INGV already runs
an operational forecast system that covers shaking.

## Results

| Test | Result | Finding |
| --- | --- | ---: |
| [After an M4+](#after-an-m4), within 50 km | Passed | 150 |
| [Every week, everywhere](#every-week-everywhere) | Passed, with weak evidence in quiet periods | 154 |
| [Correction for deep earthquakes](#correction-for-deep-earthquakes) | Helps, now used in the weekly series | 155 |
| [Acting on the weekly chance](#would-it-have-helped) | Helps within a sequence, almost no notice of a first shock | 156 |

**State a weekly chance to people only as "below 1%" or "1% or more".** It suits cheap precautions, such
as moving a bed away from a heavy shelf. It does not support costly ones.

## Method

1. ETAS gives the expected rate of M4+ on a 2 km map.
2. The ITA18 formula gives the chance that an earthquake of each size and distance reaches the level at
   a station, for its ground stiffness.
3. The two are multiplied and added over the map. The sum becomes a chance with settings learned only
   from earlier windows.

Results are checked at strong-motion stations. Methods and pass marks were committed before scoring:
`827b3b9` (after an M4+), `2211997` (weekly), `9258b19` (deep earthquakes) and `5f2842e` (look back).
Gains are in log score, with 95% intervals. "Too high" compares expected with observed.

## After an M4+

The test covers 2009 to 2025: 259 windows in 100 sequences, each opening 3 hours after an M4+. In 8
sequences a station reached the level.

| Chance given | Station forecasts | Sequences | Mean chance | Observed |
| --- | ---: | ---: | ---: | ---: |
| 0 to 2% | 1,398 | 94 | 1.0% | 1.1% |
| 2 to 5% | 854 | 78 | 3% | 2% |
| 5 to 10% | 457 | 45 | 7% | 0.1% |
| 10 to 20% | 443 | 33 | 14% | 4% |
| 20 to 40% | 651 | 13 | 30% | 27% |
| 40 to 60% | 795 | 7 | 51% | 50% |
| 60 to 100% | 3,334 | 3 | 88% | 81% |

The main baseline, `activity`, uses the first magnitude, distance, ground stiffness and recent nearby
events. The gain over it was +0.041 per window (0.018 to 0.061). For the first window of a sequence it
was +0.015 (-0.007 to 0.035), so it is not proven there. Chances from 5% to 20% are too high.

At 50 cm/s² the model was level with `activity` and twice too high since 2017. Do not issue a chance of
strong shaking.

## Every week, everywhere

Every station gets a chance for every week, from 2010 to 2025. There are 517,670 station-weeks, and
1,218 reached the level. `history` knows a station's past rate and ground. `recent` also knows the
events of the last 90 days within 50 km.

| Chance given for the week | Station-weeks | Level reached | Half-years with it | Mean chance | Observed |
| --- | ---: | ---: | ---: | ---: | ---: |
| Under 0.1% | 273,100 | 150 | 24 or more | 0.05% | 0.05% |
| 0.1 to 0.3% | 186,656 | 291 | 25 | 0.16% | 0.16% |
| 0.3 to 1% | 47,941 | 184 | 23 | 0.48% | 0.38% |
| 1 to 3% | 5,829 | 131 | 9 | 1.6% | 2.2% |
| 3 to 10% | 2,565 | 126 | 6 | 5.5% | 4.9% |
| 10 to 30% | 1,206 | 190 | 4 | 17% | 16% |
| Over 30% | 373 | 146 | 2 | 47% | 39% |

| Gain per case, over | All weeks | Quiet weeks | Quiet weeks, fairer comparison |
| --- | ---: | ---: | ---: |
| `history` | +1.75 (1.29 to 2.46) | +1.39 (0.76 to 2.79) | +0.51 (0.02 to 0.84) |
| `recent` | +0.45 (0.11 to 0.63) | +0.52 (0.07 to 0.80) | +0.58 (0.05 to 0.92) |

A week is quiet at a station when no M4+ came within 50 km in the 90 days before. The first comparison
was too easy in quiet weeks, because the simple forecasts had learned their level from years with large
sequences. The fairer one was added after scoring. Two weeks supply 70% of the quiet gain over a steady
background, and one of them is the edge of the 2016 sequence. Farther than 100 km from recent M4+
earthquakes, most intervals include zero.

The model expected 0.80 times the observed shaking in 2010 to 2016 and 1.51 times in 2017 to 2025.

### Correction for deep earthquakes

The tested model counted deep earthquakes as if they were shallow. Where over half are deeper than 30 km,
mostly around the southern Tyrrhenian Sea, it expected 77 cases and 28 occurred. Multiplying the rate in
each cell by its share of shallow earthquakes gives 41. The gain is +0.036 (-0.003 to 0.074) in all weeks
and +0.080 (0.042 to 0.106) in quiet ones.

## Would it have helped?

Suppose that people had prepared whenever the weekly chance reached a level, from 2010 to 2025. A level
can be stated if, in both halves of the period, shaking followed at least half as often as the mean
chance given, with cases in at least 5 half-years.

| Flagged at | Flags | Followed by shaking | Share of all shaking caught | Can be stated |
| --- | ---: | ---: | ---: | :---: |
| 1% or more | 10,430 | 5.8% | 50% | yes, only just |
| 3% or more | 4,460 | 10.7% | 39% | no |
| 10% or more | 1,783 | 19.8% | 29% | no |
| 30% or more | 432 | 37.7% | 13% | no |

**It did not clearly beat a plain rule:** be ready for a week after an M4+ within 50 km. With 3,325 flags
each, the model caught 36% of the shaking and the rule 28%. The difference is 7 points (-11 to 21). The
simple `recent` forecast also caught 36%.

**It gave almost no notice of first shocks.** Median weekly chance at the stations that then shook:

| Earthquake | Chance | Place in the sequence |
| --- | ---: | --- |
| Emilia M5.8, 20 May 2012 | 0.1% | Start (an M4.0 came 3 hours before) |
| Lunigiana M5.1, 21 June 2013 | 0.3% | Start |
| Amatrice M6.0, 24 August 2016 | 0.2% | Start |
| Molise M5.1, 16 August 2018 | 0.1% | Start (an M4.6 came 2 days before, within the week) |
| Marche offshore M5.5, 9 November 2022 | 0.1% | Start |
| Emilia M5.6, 29 May 2012 | 13% | Within |
| Visso M5.9, 26 October 2016 | 2% | Within |
| Norcia M6.5, 30 October 2016 | 11% | Within |

A few long sequences dominate these totals. Counting each of the 99 weeks with shaking once, the typical
chance was 0.2%, and it was 1% or more in 22 of them. In 72% of cases no M4+ had come within 50 km in the
7 days before.

## Limits

* **Few sequences.** Chances above 60% after an M4+ come from 3 sequences. Weekly chances above 30% come
  from 2 half-years.
* **Quiet places.** Their weekly chances are unproven, and 99% are below 0.9%.
* **Volcanic areas.** ITA18 leaves them out, so chances near Campi Flegrei, Etna and Vesuvius are less
  certain. Distances are to the epicentre, which is too far for the largest earthquakes.
* **Missing records.** A station with no record of an M4+ is left out if the formula gave it more than a
  2% chance of the level. Stations need records before and after a window.
* **Reused years.** The catalog is a later revision. All years of the look back had been seen before.
* Light shaking rarely does harm.

## Live series

| | After an M4+ | Weekly |
| --- | --- | --- |
| Starts | 2026-12-31 | Week of 4 to 10 January 2027 |
| Issued | With the [M4+ forecast](etas-live.md#after-an-m4) | Sunday 14:00 UTC, for the week from Monday |
| Places | Within 50 km: from 1,244 stations and 6,657 towns | 1,050 stations and 6,655 towns |
| Deep earthquakes | **Not corrected.** Too high around the Aeolian Islands | Corrected |
| Baselines | `activity` | `history` and `recent`, fitted apart for quiet and other weeks |
| No conclusion before | 30 windows from 15 sequences, 5 with the level reached | 15 weeks with shaking (about 2.5 years), or 30 for quiet places (about 6) |
| Code | `shaking_live.py` | `weekly_shaking_live.py` |

Both have frozen settings learned from 2009 to 2025. They are scored once, 30 days after the window
closes, at stations only, with records from the [ESM web service](https://esm-db.eu/esmws/shakemap/1/).
The missing-record rule is the same as above. Then compare log scores, and expected with observed. Towns
use one ground stiffness (Vs30 600 m/s). A missed week is not filled in later. Files are local and not
published ([folders](etas-live.md#the-series)).

## Data

All CC BY 4.0 except where noted.

* ESM25, station records: Cianetti et al. (2026), INGV, <https://doi.org/10.13127/ai/esm25>.
* ESM service, live scoring: Mascandola et al. (2026), INGV, <https://doi.org/10.13127/esm.3>.
* ITA18 table, used to check the formula: Lanzano et al. (2022), INGV,
  <https://doi.org/10.13127/ita18/sa_flatfile>.
* ITA18 formula, a published paper: Lanzano et al. (2019), <https://doi.org/10.1785/0120180210>.
* Towns: [GeoNames](https://www.geonames.org/).

## Commands and full detail

<details markdown="1"><summary>After an M4+</summary>

```sh
./scripts/fetch-strong-motion.sh          # 149 MB, capped at 200 kB/s
export PYTHONPATH=src
raw=data/raw/ingv/strong_motion
records=data/derived/ingv/strong_motion/records.csv
.venv/bin/python -m elfquake.models.ground_motion $raw/ITA18_SA_flatfile.zip
.venv/bin/python -m elfquake.normalize.strong_motion --raw $raw/metadata_good.csv.gz --out $records
.venv/bin/python -m elfquake.models.shaking_chance score \
  --events data/derived/ingv/long/events_m2_1985_2026.csv --records $records \
  --stores data/derived/reports/etas_shock_chance/y*.npz \
  --fits data/derived/reports/etas_sequences/[abcd].npz \
  --out data/derived/reports/shaking_chance/2026-12-31.json
```

The live settings are frozen with `scripts/fetch-geonames-italy.sh` and then
`elfquake.models.shaking_live freeze`, which takes the same inputs and `--towns`.

</details>

<details markdown="1"><summary>Weekly test, live settings and look back</summary>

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

```sh
.venv/bin/python -m elfquake.models.weekly_shaking_live freeze \
  --model data/derived/models/etas_live/2026-12-30.json --inputs $out/y*.npz \
  --events data/derived/ingv/long/events_m2_1985_2026.csv \
  --records data/derived/ingv/strong_motion/records.csv --towns data/raw/geonames/IT.zip \
  --out data/derived/models/weekly_shaking/2026-12-31.json
```

```sh
PYTHONPATH=src .venv/bin/python -m elfquake.models.shaking_lookback \
  --inputs data/derived/reports/weekly_shaking/y*.npz \
  --events data/derived/ingv/long/events_m2_1985_2026.csv \
  --records data/derived/ingv/strong_motion/records.csv \
  --out data/derived/reports/shaking_lookback/2026-12-31.json
```

</details>

Earlier versions with every table and check:
[after an M4+](https://github.com/danja/elfquake/blob/b45c8f7/docs/shaking-chance.md),
[weekly](https://github.com/danja/elfquake/blob/b45c8f7/docs/weekly-shaking.md),
[look back](https://github.com/danja/elfquake/blob/b45c8f7/docs/shaking-lookback.md).
