# Astronomy and Geomagnetic Features

These features describe the Moon, tides, the Sun and the Earth's magnetic field at each VLF capture.
**They add nothing to earthquake forecasts so far.** With 19 held-out label changes, earthquake history
alone scored 0.553 and history with astronomy 0.500, which is chance (finding 107).

## Features

**Calculated from the date.** These are never missing. Code: `src/elfquake/features/ephemeris.py`.

| Feature | Meaning |
| --- | --- |
| `astro_moon_phase_angle_deg`, `_sin`, `_cos` | Moon phase: 0 is new, 180 is full |
| `astro_moon_illuminated_fraction` | Lit part of the disc |
| `astro_moon_distance_km` | Distance to the Moon |
| `astro_tidal_potential`, `_min`, `_max`, `_range` | Tidal effect of the Moon and Sun at the centre of Italy |

**Measured.** Each has an age in hours and a flag for missing data.

| Feature | Source | Updated | Terms |
| --- | --- | --- | --- |
| `astro_kp`, `astro_ap`, `_max` | GFZ, from 1932 | Every 3 hours | CC BY 4.0 |
| `astro_dst_nt`, `astro_dst_min_nt` | Kyoto WDC | Hourly | Non-commercial |
| `astro_f107` | Spaceweather Canada | 3 times a day | See [source inventory](source-inventory.md) |

Kyoto's recent values are provisional and are revised later.

## Rules

1. **Use only readings that were complete at the capture time.** A Kp value for 09:00 to 12:00 cannot
   be used at 09:57. Never interpolate, because that uses a later reading.
2. **Record the age of each value.**
3. **Drop old values.** Kp and Dst expire after 6 hours, F10.7 after 72 hours.
4. **`quality_missing_astro` is set only when Kp, Dst and F10.7 are all missing.** Calculated features
   do not count.

The fixture builder stops if a feature never changes, is always empty, or is blank without a missing
flag (`src/elfquake/models/channel_gate.py`). An intended constant must be named with
`--allow-constant-channel`.

## These features can act as a date

Over the first 52 days some features rose or fell almost steadily:

| Feature | Correlation with time |
| --- | ---: |
| `astro_f107` | -0.880 |
| `astro_moon_phase_cos` | +0.838 |
| `astro_moon_illuminated_fraction` | -0.838 |
| `astro_moon_distance_km` | -0.730 |
| `astro_tidal_potential_min` | -0.604 |

A model can use these to tell early rows from late ones, and so learn the earthquake rate of each
period. The Moon features stop doing this in a longer record. F10.7 changes over months and will
continue. Check any positive result with the [circular shift](target-design.md#the-null-test).

## Accuracy

The Moon and Sun positions follow Meeus, *Astronomical Algorithms*. Against the worked examples the
largest error is 1.6 arcminutes, for the Moon's longitude. The tide is worked out at one point, 41.4° N,
12.5° E. Elsewhere in Italy its phase differs by less than an hour.

## Results

| Test | Result |
| --- | --- |
| Earthquake history alone, `era_3`, inside cells | 0.553 |
| History with astronomy, same test | 0.500 (always predicts "no") |
| Transformer with all sources, five seeds | 0.507 |
| Same, astronomy removed | 0.529 |

The transformer differences are smaller than the spread between seeds (finding 112).

## Update the features

```sh
./scripts/refresh-space-weather.sh                      # fetch and normalize
./scripts/refresh-prospective-labels.sh                 # window and target tables
./scripts/build-common-transformer-fixture.sh           # model table
./scripts/materialize-common-transformer-sequences.sh   # model sequences
```

Do not skip the last step. The transformer reads the sequences, and nothing else rebuilds them. Space
weather has its own daily timer, because the sources are large files that change at most once a day.

[Earlier version](https://github.com/danja/elfquake/blob/2ad4307/docs/astronomy-alignment.md) with every table and the tide formula. Findings 99,
100, 102, 106, 107 and 112.
