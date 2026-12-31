# Ideas Tested on ETAS

Each idea was tested against the corrected [ETAS model](etas-baseline.md), called `both`.
**None gives a gain for M4+ earthquakes that is worth adopting.** Tuning on catalog data has
stopped. The first test of another measurement, [ground movement](#ground-movement), also found nothing.

| Idea | Result | Finding |
| --- | --- | ---: |
| [Simulate aftershocks of aftershocks](#simulated-aftershocks-and-count-ranges) | No better than a simple wider forecast | 143 |
| [A wider 7-day M4+ range after an M5+](#simulated-aftershocks-and-count-ranges) | Valid, but too wide to use | 147 |
| [A neural correction](#neural-correction) | Finds nothing that ETAS misses | 144 |
| [Small events as triggers](#small-events-as-triggers) | Small gain for 1-day M2.5+. Running live | 145 |
| [Earthquake depth](#earthquake-depth) | Real effect, gain too small | 149 |
| [The first 3 hours of a sequence](#the-first-3-hours-of-a-sequence) | No help | 151 |
| [Old earthquakes and mapped faults](#old-earthquakes-and-mapped-faults) | No help | 152 |
| [Catalog years 1985 to 2004](#older-catalog-years) | No help | 153 |
| [Ground movement from GPS](#ground-movement) | No sign before M4+. Blind to slip below about M6 | 158 |

All tests are retrospective, on a revised catalog. Forecasts learn only from earlier years. Gains are
in log score (nats), with 95% intervals. From depth onward, the method and pass mark were committed
before scoring. The commit is given for each.

## Simulated aftershocks and count ranges

Each window from 2009 to 2026 was simulated 1,000 times. The average forecast changed by -0.01 to
+0.02 per event. Against the control, a simple negative binomial spread, simulation gained 0.03
(-0.01 to 0.06) for 1-day M2.5+ and lost 0.33 (0.07 to 0.50) for 7-day M4+.

Ranges learned from earlier sequences did better, and are used
[after an M5+](etas-live.md#after-an-m5). The exception is 7-day M4+, where 7 of 30 counts fell
outside. A second method put 28 of 30 inside, but its ranges say little: 0 to 28 when 5 are
expected. On unseen windows it did no better than the first, so it was not adopted.

## Neural correction

A small network adjusted the ETAS mean and spread for 1-day M2.5+ counts, 2013 to 2026. It saw 27
extra catalog inputs, such as counts and largest magnitudes over 1 to 365 days. The control was the
same network without them.

The extra inputs gained 0.013 (-0.009 to 0.044) over the control. Inputs from the wrong dates gained
0.011. The control itself gained 0.094 (0.067 to 0.113), but a two-number formula for the spread gives
the same: `log(shape) = a + b log(mean)`. No version improved M4+.

## Small events as triggers

INGV's M2.0 to 2.4 events were given part of the triggering.

| Forecast, 2010 to 2026 | Events | Gain, all years | Gain, 15 unseen years | Placebo, unseen years |
| --- | ---: | ---: | ---: | ---: |
| 1 day, M2.5+ | 14,358 | 0.024 (0.014 to 0.038) | **0.029 (0.018 to 0.042)** | 0.005 (0.002 to 0.009) |
| 1 day, M4+ | 309 | 0.007 (-0.028 to 0.051) | -0.009 (-0.041 to 0.046) | -0.012 (-0.023 to 0.006) |
| 7 days, M2.5+ | 14,304 | 0.004 (-0.004 to 0.011) | 0.003 (-0.007 to 0.012) | 0.002 (0.000 to 0.004) |
| 7 days, M4+ | 309 | -0.035 (-0.089 to 0.010) | -0.057 (-0.106 to -0.001) | -0.004 (-0.015 to 0.008) |

The 1-day M2.5+ gain appears in 15 of 17 years and now has a
[live companion](etas-live.md#small-events-companion). Do not use it for M4+ or 7 days.

Dense catalogs of the 2009 and 2016 sequences, with up to 900,050 events, did no better than INGV's
small events. So our own waveform processing is not worth starting for this purpose.

Data, both CC BY 4.0: [L'Aquila 2009](https://doi.org/10.5281/zenodo.4036248), Valoroso et al. (2013);
[central Italy 2016 to 2017](https://doi.org/10.5281/zenodo.4736089), Tan et al. (2021).

## Earthquake depth

Deep earthquakes under the Tyrrhenian Sea have almost no aftershocks. After 56 isolated M4+ events at
150 km or deeper, activity nearby did not rise (0.3 events in 10 days, 0.4 before). After those up to
10 km deep it rose from 1.4 to 68.6.

The model was refitted with no triggering from 70 km or deeper (`aa65169`).

| Condition | Result | Met |
| --- | --- | --- |
| Daily M2.5+ gain above zero | +0.0036 (0.0023 to 0.0052) | Yes |
| Better in at least 12 of 18 years | 17 | Yes |
| Weekly M4+ not worse | +0.012 (0.002 to 0.024) | Yes |
| Chance of another M4+ not worse | 1 day: -0.0060 (-0.015 to 0.001). 7 days: +0.0022 | **No** |

The failure rests on one window of August 2015 and the May 2012 sequence, but the rule was fixed first and stands. Consider depth again only
if the live model is refitted for a new series.

## The first 3 hours of a sequence

When an M3+ opens a sequence, will something as large or larger follow within 7 days? It did for 219 of
2,049 starts (11%). Five numbers from the first 3 hours were tested, such as the count of small events
and whether activity was growing (`7405097`).

They made the forecast worse: -0.0054 per start (-0.0084 to -0.0028) against the same model without
them, and -0.0093 (-0.0166 to -0.0024) against ETAS. In 85% of starts the catalog held no M2.0 to 2.4
event nearby in those hours. This says nothing about signals in the waveforms themselves.

ETAS was the best forecast, but it rarely says much more than "about 1 in 10".

## Old earthquakes and mapped faults

Can the historical catalog or a fault map show where the next M4+ sequence will start? Each was added
to a smoothed map of modern earthquakes (`d0a9953`).

| Added | Starts | Gain per start |
| --- | ---: | ---: |
| Historical earthquakes before 1985 | 295 | -0.0030 (-0.0088 to 0.0029) |
| Mapped faults | 189 | +0.0016 (-0.0050 to 0.0088) |

Old earthquakes do show where sequences start, but the modern catalog shows it better. The fault map
lists sources of M5.5 or larger, so it is not made for M4. The test could miss a small real effect. It
cannot say anything about M5+, with only 29 starts. Ground strain was not tested, for lack of an open
map older than the test years.

Data, both CC BY 4.0: CPTI15 v4.0, Rovida et al. (2022), INGV, <https://doi.org/10.13127/cpti/cpti15.4>;
DISS 3.0.4, DISS Working Group (2007), INGV, <https://doi.org/10.6092/ingv.it-diss3.0.4>.

## Older catalog years

The model uses events from May 2005. Part of its background was moved to M3+ sequence starts since 1985
(`80f7065`). The weekly M4+ gain was -0.0007 (-0.0058 to 0.0045), so the mark was not met. From 2011 on,
the rule that chose the share set it to zero. With the share held fixed, the older years still added
nothing.

## Ground movement

Faults can slip slowly without shaking, and that can move GPS stations by millimetres. This test asks
whether an M4+ is more likely than ETAS expects in the week after unusual movement nearby. It uses
daily positions at 892 stations, 2009 to 2026.

A 0.5 degree cell is flagged when the last four weeks of movement at stations within 40 km are larger
than in 95% of earlier weeks. Drift, seasons, jumps and movement shared by the region are removed
first. Weeks after equipment changes and large earthquakes, volcanic areas, and cells with an M4+
nearby in the past 91 days are left out. That leaves 60 earthquakes.

| | M4+ in flagged weeks | Expected if unrelated | Ratio to unflagged weeks | Share of time shifts as high |
| --- | ---: | ---: | ---: | ---: |
| 2009 to 2026 | 1 of 60 | 3.3 | 0.29 | 81% |
| 2009 to 2016 | 0 of 27 | 1.0 | 0 | 100% |
| 2017 to 2026 | 1 of 33 | 2.2 | 0.45 | 56% |

Both pass marks were missed. They were a share of 5% or less, and a ratio above 1 in both halves.

**What this rules out.** Artificial slow slip was added before made-up earthquakes. If slip equal to
an M6 came before 20% of M4+ earthquakes, the test would pass 84% of the time. Slip equal to an M5.5,
the size reported at Pollino in 2012, would almost always be missed. Stations are too far apart and
too noisy for that. So slip of about M6 is not a common warning sign, and smaller slip is untested.

**This is a corrected run.** The first (`dc351c1`) also failed, with a ratio of 1.62 and 12% of shifts as
high. Two stations that had been moved by metres, with no entry in the published list, caused 3 of its
5 flagged earthquakes. The correction (`524e177`) kept the settings and pass marks.

Data: Nevada Geodetic Laboratory, CC BY 4.0, [Blewitt et al. (2018)](https://doi.org/10.1029/2018EO104623).

## Commands and full detail

<details markdown="1"><summary>Ground movement</summary>

```sh
export PYTHONPATH=src OMP_NUM_THREADS=1
root=data/derived/reports/ground_movement
counts=$(ls data/derived/reports/etas_sequences/[abcd].npz)
.venv/bin/python scripts/list-gnss-stations.py \
  --cells data/derived/reports/etas_live/forecasts/2027-01-01_1d.json > data/raw/gnss/ngl/stations.txt
./scripts/fetch-gnss.sh < data/raw/gnss/ngl/stations.txt        # 640 MB, about an hour, can be resumed
.venv/bin/python -m elfquake.models.ground_movement movement --counts $counts --out $root/movement_fixed.npz
.venv/bin/python -m elfquake.models.ground_movement power --movement $root/movement_fixed.npz --counts $counts --out $root/power_fixed.json
.venv/bin/python -m elfquake.models.ground_movement score --movement $root/movement_fixed.npz --counts $counts --out $root/score_fixed.json
```

The method also needs NGL's `NGLStationPages/steps.txt` in the station folder.

</details>

After-shock range code: `src/elfquake/models/etas_shock_range.py`. The other modules are named below.

<details markdown="1"><summary>Simulation and neural correction</summary>

```sh
export PYTHONPATH=src OMP_NUM_THREADS=1
root=data/derived/reports/etas_simulation
.venv/bin/python -m elfquake.models.etas_simulation run --workers 12 \
  --events data/derived/ingv/long/events_m2_1985_2026.csv \
  --store data/derived/reports/etas_sequences/a.npz data/derived/reports/etas_sequences/b.npz \
  --out $root/sim.npz
.venv/bin/python -m elfquake.models.etas_simulation score --simulated $root/sim.npz --out $root/report.json
```

```sh
export PYTHONPATH=src
root=data/derived/reports/etas_neural
simulated=data/derived/reports/etas_simulation/sim.npz
.venv/bin/python -m elfquake.models.etas_neural run --simulated $simulated \
  --events data/derived/ingv/long/events_m2_1985_2026.csv --out $root/years
.venv/bin/python -m elfquake.models.etas_neural score --simulated $simulated \
  --store $root/years/*.npz --out $root/report.json
```

</details>

<details markdown="1"><summary>Small events</summary>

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

</details>

<details markdown="1"><summary>Depth, first 3 hours, places and older years</summary>

`starts.json` maps each year to the stored parameters of `both`. Each fit needs up to 1.9 GB of GPU
memory. Run them in the order shown, because later ones use earlier output.

```sh
events=data/derived/ingv/long/events_m2_1985_2026.csv
root=data/derived/reports/etas_depth
export PYTHONPATH=src
.venv/bin/python -m elfquake.models.etas_depth factor --events $events --out $root/factor.json
seq 1990 2026 | xargs -P 4 -I{} .venv/bin/python -m elfquake.models.etas_depth run --years {} {} \
  --events $events --factor $root/factor.json --starts $root/starts.json --store $root/y{}.npz
.venv/bin/python -m elfquake.models.etas_depth score --events $events --stores $root/y*.npz \
  --counts data/derived/reports/etas_sequences/[abcd].npz \
  --chances data/derived/reports/etas_shock_chance/y*.npz --out $root/2026-12-31.json
```

```sh
events=data/derived/ingv/long/events_m2_1985_2026.csv
root=data/derived/reports/sequence_start
export PYTHONPATH=src
seq 1990 2026 | xargs -P 4 -I{} .venv/bin/python -m elfquake.models.sequence_start run --years {} {} \
  --events $events --starts data/derived/reports/etas_depth/starts.json --store $root/y{}.npz
.venv/bin/python -m elfquake.models.sequence_start score --events $events \
  --stores $root/y*.npz --out $root/2026-12-31.json
```

```sh
./scripts/fetch-history-and-faults.sh
PYTHONPATH=src .venv/bin/python -m elfquake.models.start_places score \
  --events data/derived/ingv/long/events_m2_1985_2026.csv \
  --history data/raw/ingv/history/cpti15_v4.0.csv --faults data/raw/ingv/history/diss_3.0.4.kml.zip \
  --stores data/derived/reports/sequence_start/y*.npz \
  --out data/derived/reports/start_places/2026-12-31.json
```

```sh
PYTHONPATH=src .venv/bin/python -m elfquake.models.etas_places \
  --events data/derived/ingv/long/events_m2_1985_2026.csv \
  --counts data/derived/reports/etas_sequences/[abcd].npz \
  --chances data/derived/reports/etas_shock_chance/y*.npz \
  --out data/derived/reports/etas_places/2026-12-31.json
```

</details>

Earlier versions with every table and check:
[simulation](https://github.com/danja/elfquake/blob/b45c8f7/docs/etas-simulation.md),
[7-day range](https://github.com/danja/elfquake/blob/b45c8f7/docs/etas-after-shock.md#the-7-day-m4-range),
[neural](https://github.com/danja/elfquake/blob/b45c8f7/docs/etas-neural.md),
[small events](https://github.com/danja/elfquake/blob/b45c8f7/docs/etas-small-events.md),
[depth](https://github.com/danja/elfquake/blob/b45c8f7/docs/etas-depth.md),
[first 3 hours](https://github.com/danja/elfquake/blob/b45c8f7/docs/sequence-start.md),
[old earthquakes and faults](https://github.com/danja/elfquake/blob/b45c8f7/docs/start-places.md),
[older years](https://github.com/danja/elfquake/blob/b45c8f7/docs/etas-places.md).
