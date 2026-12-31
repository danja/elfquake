# ETAS Forecast Model

ETAS is the standard statistical model of earthquake clustering. Each earthquake raises the
rate of others nearby for a time. A steady background rate covers the rest. ELFQuake uses it
as the baseline that any other signal must beat.

The tests here are retrospective, on a revised INGV catalog. They do not show that main shocks
can be predicted.

* [Live Forecasts](etas-live.md): the series now running, with their frozen settings.
* [Ideas Tested on ETAS](etas-ideas.md): changes to the model, most of them not adopted.
* [The Chance of Shaking](shaking-chance.md): the same model, for shaking at a place.

## Results

* **ETAS beats simple forecasts over 18 test years.** For M4+ in a cell and week the gain is
  0.33 nats per event (0.19 to 0.54).
* **Its chance of another M4+ is reliable.** For 7 days, above 60%, one followed 89% of the time. Below 10%,
  one followed 4.5% of the time.
* **It gives little notice of isolated earthquakes.** Of M4+ events with no equal or larger one
  nearby in 90 days, 9% fall in the 1% of cells and weeks ranked highest.

Gains are in log score. Ranges in brackets are 95% intervals.

## Model

* **Background:** a 15 km Gaussian map of past earthquakes, weighted by each one's chance of
  not being an aftershock.
* **Triggering:** grows with magnitude, decays with time (Omori) over 365 days, and decays with
  distance as a power law.
* **Fit:** maximum likelihood, on the GPU when present. Parameters are bounded, and the decay is
  normalized over 365 days, because the unbounded fit diverged.

There are two versions:

| | First model | Long-catalog model |
| --- | --- | --- |
| Code | `etas.py` | `etas_long.py`, `etas_sequences.py` |
| Used by | [Count target](count-target.md), [registered VLF test](pre-registration-v2.md), 19-cell series | All other forecasts |
| Catalog | M1.5+ from mid-2026 | M2.5+ from May 2005 |
| Cells | 19 of 1.5° | 231 of 0.5° that touch Italian land |

Do not change `etas.py`. The registered test uses it. The long catalog starts in 2005 because
INGV's magnitude type changed then. Quarry blasts and explosions are removed.

The long-catalog model has three corrections. Together they are called `both` in the code.

1. **Cascade:** a constant factor for aftershocks of aftershocks inside the forecast window.
   Without it ETAS expects only 51% to 70% of the events.
2. **Missing events:** small events go unrecorded just after a large shock. A detection curve
   allows for them. After an M6.5 it takes about 7 hours to detect half of the M2.5 events.
3. **Adaptive productivity:** triggering in a cell is scaled by the events observed over those
   expected in the previous 7 days, there and in neighbouring cells.

## Test on 2009 to 2026

Each year is forecast with parameters fitted on earlier events. The simple baseline is half a
smoothed long-term rate and half the previous week's count. Scores use a negative binomial,
because Poisson exaggerates gains made inside a burst.

| Forecast | Events | Gain over simple baseline | Gain over ETAS with cascade only |
| --- | ---: | ---: | ---: |
| 1 day, M2.5+ | 15,781 | 0.16 (0.08 to 0.23) | 0.02 (0.00 to 0.04) |
| 1 day, M4+ | 344 | 0.42 (0.18 to 0.70) | 0.08 (0.00 to 0.16) |
| 7 days, M2.5+ | 15,724 | 0.10 (0.07 to 0.15) | 0.02 (0.01 to 0.03) |
| 7 days, M4+ | 344 | 0.33 (0.19 to 0.54) | 0.08 (0.00 to 0.17) |

The missing-event and adaptive corrections help almost only in 2009, 2012, 2016 and 2017.
They were prompted by those same years, so only the live series can confirm them.

**Three hours after an M5+** the corrected model expects 83% of the M4+ events of the next day,
against 36% without the two corrections. It still runs low.

**Share of M4+ caught** when the highest-ranked cells and weeks are flagged. This is for ETAS
with the cascade correction only:

| Flagged | All M4+ (344) | Isolated M4+ (182) | Isolated, long-term rate only |
| --- | ---: | ---: | ---: |
| 1% | 38% | 9% | 2% |
| 5% | 55% | 28% | 17% |

Fitting on the long catalog instead of the last 180 days gained 0.01 to 0.06 per event, with
intervals that include zero.

## The chance of another M4+

Three hours after each M4+, how likely is another one within 1 or 7 days, in the same 0.5° cell
or one touching it? The method and pass mark were committed before scoring (`099cf10`), and
**ETAS passed for both windows**. Forecasts run from 1997 to 2026 and learn only from earlier
windows.

| ETAS chance, 7 days | Windows | Sequences | Mean chance | Observed |
| --- | ---: | ---: | ---: | ---: |
| 0 to 5% | 91 | 86 | 4% | 4% |
| 5 to 10% | 109 | 84 | 7% | 5% |
| 10 to 20% | 59 | 49 | 14% | 5% |
| 20 to 40% | 45 | 23 | 29% | 44% |
| 40 to 60% | 41 | 19 | 52% | 49% |
| 60 to 100% | 152 | 10 | 91% | 89% |

`size` uses only the magnitude of the first earthquake. `activity` adds the largest magnitude
and number of events nearby in 7 days.

| Gain of ETAS per window | 1 day | 7 days |
| --- | ---: | ---: |
| Over `size` | +0.335 (0.158 to 0.495) | +0.430 (0.262 to 0.573) |
| Over `activity` | +0.080 (0.023 to 0.126) | +0.102 (0.004 to 0.270) |
| Over `activity`, first window of a sequence | +0.005 (-0.017 to 0.035) | +0.001 (-0.021 to 0.025) |
| Over `activity`, later windows | +0.132 (0.048 to 0.200) | +0.172 (0.006 to 0.468) |

Limits:

* At the first M4+ of a sequence, ETAS is no better than `activity`.
* Chances above 60% come from 10 sequences. Of those 152 windows, 65 are central Italy from 2016.
* The chance of another **M5+** came out 1.5 to 1.6 times too high since 2009. Do not use it.
* A live catalog has fewer events in the first hours than the revised one used here.

## Checks on the first model

* **Validity.** Over 80 days from October 2026, mean Poisson deviance per cell-day was 1.059,
  against 1.152 for the cell rate. The gain was 0.093 (0.031 to 0.150). Forecasts run about 20%
  low because this version has no cascade correction.
* **Use in the count target.** The `--baseline` option takes `clustering`, `etas` or
  `clustering_etas` (the default). Count comparisons made before finding 125 used a background
  contaminated by later events, so rebuild them before use.

### Coverage

The 19 cells miss parts of Calabria and northern Sicily (finding 128). Adding 23 cells covers
all 796 on-land events, up from 640. Most of the gain in the added cells comes from one square
near 38.75° N, 13.75° E. Without it the gain falls from 0.621 to 0.010. The larger grid is
exploratory. The registered test and the 19-cell series keep their cells.

### Land and sea

Scored on matched land and sea areas, ETAS does not reliably beat the 50/50 recent baseline
(finding 129). Gains lie between -0.027 and 0.011, and all four intervals include zero.

## Commands and full detail

<details markdown="1"><summary>Long-catalog tests</summary>

Build the event file by running `normalize-ingv-events` on each raw file, then
`combine_normalized_events`.

```sh
export PYTHONPATH=src OMP_NUM_THREADS=6
.venv/bin/python -m elfquake.models.etas_rolling \
  --events data/derived/ingv/long/events_m2_1985_2026.csv \
  --out data/derived/reports/etas_rolling/<name>.json
```

```sh
export PYTHONPATH=src OMP_NUM_THREADS=4
root=data/derived/reports/etas_sequences
events=data/derived/ingv/long/events_m2_1985_2026.csv
.venv/bin/python -m elfquake.models.etas_sequences run --events $events --years 2009 2017 --store $root/a.npz
.venv/bin/python -m elfquake.models.etas_sequences run --events $events --years 2018 2026 \
  --start-from $root/a.npz --store $root/b.npz
.venv/bin/python -m elfquake.models.etas_sequences score --store $root/a.npz $root/b.npz --out $root/report.json
```

</details>

<details markdown="1"><summary>Chance of another M4+</summary>

A fit of recent years needs up to 1.8 GB of GPU memory. Use `--device cpu` without a GPU.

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

</details>

<details markdown="1"><summary>First model: catalog check, coverage, land and sea</summary>

```sh
python -m elfquake.cli check-etas-catalog --events <M1.5+ catalog> --fit-end <utc> --test-end <utc> --out <json>
```

```sh
root=data/derived/reports/seismic_cycle
PYTHONPATH=src OMP_NUM_THREADS=4 .venv/bin/python -m elfquake.models.seismic_coverage \
  "$root/2026-12-28T14-09-32Z.csv" "$root/coverage-check.json" \
  --map data/derived/maps/coverage-check.png
```

```sh
root=data/derived/reports/seismic_cycle
for month in 10 11; do
  PYTHONPATH=src OMP_NUM_THREADS=4 OPENBLAS_NUM_THREADS=1 \
    .venv/bin/python -m elfquake.models.seismic_domains \
    "$root/2026-12-28T14-09-32Z.csv" "$root/land-sea-$month.json" \
    --fit-end "2026-$month-01T00:00:00Z" --test-end 2026-12-20T00:00:00Z
done
```

</details>

Earlier versions with every table and check:
[first model](https://github.com/danja/elfquake/blob/b45c8f7/docs/etas-baseline.md),
[long catalog](https://github.com/danja/elfquake/blob/b45c8f7/docs/etas-long-catalog.md),
[large sequences](https://github.com/danja/elfquake/blob/b45c8f7/docs/etas-sequences.md),
[chance of another M4+](https://github.com/danja/elfquake/blob/b45c8f7/docs/etas-shock-chance.md).
Findings 119, 125, 128, 129, 141, 142, 143 and 148 in the [log](findings-log.md).
