# The Chance of Shaking at a Place

[The Chance of Another M4+](etas-shock-chance.md) says how likely another earthquake is.
People feel shaking, not magnitude. Can the same model say how likely shaking is at a
given place in the week after an M4+? Code: `src/elfquake/models/shaking_chance.py`.

This is a retrospective research test. It does not predict main shocks and is not a
warning service. INGV and the Civil Protection Department are the official sources in
Italy. INGV already runs an operational forecast system that covers shaking.

## Result

**The 7-day forecast of light shaking passed its test.** The method, the baselines and
the pass mark were committed before scoring (`827b3b9`). The level is a peak horizontal
acceleration of 10 cm/s², about 1% of gravity, from another M4+ earthquake.

| Chance given for 7 days | Station forecasts | Sequences | Mean chance | Observed |
| --- | ---: | ---: | ---: | ---: |
| 0 to 2% | 1,398 | 94 | 1.0% | 1.1% |
| 2 to 5% | 854 | 78 | 3% | 2% |
| 5 to 10% | 457 | 45 | 7% | 0.1% |
| 10 to 20% | 443 | 33 | 14% | 4% |
| 20 to 40% | 651 | 13 | 30% | 27% |
| 40 to 60% | 795 | 7 | 51% | 50% |
| 60 to 100% | 3,334 | 3 | 88% | 81% |

Chances between 5% and 20% are too high. Shares count each window once, however many
stations it has.

## Method

Every M4+ in a scored cell opens a window 3 hours later, as in the earlier test. The
places are strong-motion stations within 50 km of it.

1. The corrected ETAS model gives the expected rate of M4+ on a 2 km map. Its totals
   match the tested model within 0.5%.
2. The ITA18 formula gives the chance that an earthquake of each size and distance
   reaches the level at the station, for its ground stiffness.
3. The two are multiplied and added over the map. The sum becomes a chance with settings
   learned only from earlier windows. The first 40 windows are used for learning alone.

The main baseline, `activity`, is learned from the same windows. It uses the opening
magnitude, the distance, the ground stiffness, recent nearby activity, and the strongest
shaking that recent events imply at the station.

## Scores

259 windows in 100 sequences, 8 of them with the level reached at a station. Gains are in
log score per window, with 95% intervals from resampling sequences.

| `shaking` over | Gain | 2009 to 2016 | 2017 to 2025 |
| --- | ---: | ---: | ---: |
| `activity` | +0.041 (0.018 to 0.061) | +0.048 | +0.030 |
| `distance`: size, distance and ground only | +0.376 (0.250 to 0.445) | +0.447 | +0.262 |
| `zone`: one ETAS rate for the whole area | +0.105 (0.020 to 0.162) | +0.153 | +0.028 |

Expected over observed is 1.10 in the first half and 1.20 in the second. The pass mark
was: the interval over `activity` above zero, a gain in both halves, and expected over
observed between 0.75 and 1.33 in both.

## Checks made after scoring

| Gain over `activity`, 7 days, 10 cm/s² | |
| --- | ---: |
| Each sequence counted once | +0.021 (0.009 to 0.034) |
| Without the three largest sequences | +0.025 (0.007 to 0.043) |
| First window of a sequence | +0.015 (-0.007 to 0.035) |
| Later windows | +0.058 (0.034 to 0.089) |
| Stations without a record counted as "not reached" | +0.019 (0.009 to 0.027) |

## Limits

* **Few sequences.** Only 8 reached the level, and the chances above 60% come from 3.
* **The start of a sequence is not proven.** The gain there could be zero.
* **Stronger shaking is not tested.** At 50 cm/s², reached in 6 sequences, `shaking` is
  level with `activity` (+0.008, -0.002 to 0.027) and expected twice too much since 2017.
  At 1 day only 3 sequences reached either level.
* **Missing records.** A station can be off or its record rejected. A station near an
  M4+ without a usable record is left out if the formula gives it more than a 2% chance
  of the level. Stations need records before and after the window, which uses later
  knowledge to choose places, not to forecast.
* **Only M4+ counts.** Shaking from smaller earthquakes is mostly not in the table.
* The ITA18 formula was fitted on records to 2018, including the large sequences of the
  first half. It covers earthquakes shallower than 30 km and leaves out volcanic areas.
  Distances are to the epicentre, which is too far for the largest earthquakes.
* The earthquake catalog is a later revision.

## Data

* ESM25: Cianetti et al. (2026), INGV, <https://doi.org/10.13127/ai/esm25>, CC BY 4.0.
  Only the measurements table is used, reduced to 26,557 station records in the Italian box.
* ITA18 table: Lanzano et al. (2022), INGV, <https://doi.org/10.13127/ita18/sa_flatfile>,
  CC BY 4.0. Used to check the formula: mean residual +0.035 and scatter 0.361 in log10
  units, against a published scatter of 0.336.
* Formula: Lanzano et al. (2019), <https://doi.org/10.1785/0120180210>.

## Reproduce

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
