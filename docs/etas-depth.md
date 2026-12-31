# Earthquake Depth in ETAS

Deep earthquakes under the Tyrrhenian Sea have few or no aftershocks. The ETAS model of
[ETAS in Large Sequences](etas-sequences.md) treats every earthquake as an equal trigger
for its magnitude. Does telling it the depth improve its forecasts?
Code: `src/elfquake/models/etas_depth.py`.

## Result

**Not adopted. Depth matters physically, but the gain is small and one of four
conditions failed.** The method and pass mark were committed before fitting (`aa65169`).

| Condition | Result | Met |
| --- | --- | --- |
| Daily M2.5+ gain has a 95% interval above zero | +0.0036 nats per event (0.0023 to 0.0052) | Yes |
| Better in at least 12 of 18 years | 17 of 18 | Yes |
| Weekly M4+ not worse | +0.012 (0.002 to 0.024) | Yes |
| Chance of another M4+ not worse, 1 and 7 days | 1 day: -0.0060 per window (-0.015 to 0.001). 7 days: +0.0022 | **No** |

For scale, adding small events gained 0.0235 on the daily M2.5+ count
([Small Events as Triggers](etas-small-events.md)).

## What the catalog shows

Counts of M2.5+ events within 30 km and 10 days after an M4+ that no equal or larger one
preceded, 1986 to 2026. "Before" is a 10-day period 100 days earlier at the same place.

| Depth | M4+ | Mean events after | Mean events before |
| --- | ---: | ---: | ---: |
| Up to 10 km | 198 | 68.6 | 1.4 |
| 10 to 20 km | 60 | 11.2 | 0.4 |
| 20 to 40 km | 53 | 6.6 | 0.1 |
| 150 km and deeper | 56 | 0.3 | 0.4 |

There are only 12 between 40 and 150 km. Many shallow depths are set to 5 or 10 km by the
network, so differences among shallow events are not reliable.

## Method

The triggering of an earthquake at 70 km or deeper is multiplied by one factor, and the
model is refitted each year. 70 km is the usual upper limit of intermediate-depth
earthquakes, not a tuned value. The factor was chosen on events before 2009 and held for
2009 to 2026.

| Factor | Log-likelihood before 2009, against factor 1 |
| ---: | ---: |
| 1 | 0 |
| 0.3 | +33.2 |
| 0.1 | +41.9 |
| 0.03 | +44.3 |
| 0 | +44.7 |

So deep earthquakes trigger nothing in the tested model.

## Where the gain and the loss come from

These checks were made after scoring.

* Six cells where most events are deep give 43 of the 58 nats gained on daily M2.5+
  counts. They hold 1,248 of 15,781 events.
* The 1-day chance loses 3.0 nats over 504 windows. Half is one window: a shallow M4.0
  followed a deep M4.0 (247 km) by 24.5 hours in August 2015. The depths make a link
  unlikely. Half is the May 2012 Emilia sequence, where the model gave 1 to 2 points more
  to windows without another M4+.
* After deep M4+ earthquakes the 7-day chance expected 2.1 where the current model
  expected 3.5, and 1 occurred, in 52 windows.

The failure rests on little, but the rule was fixed first and stands. The current model
already lowers the chance after deep earthquakes, because it sees few small events in the
first hours.

## Use

No live change. If the live model is ever refitted for a new series, include depth as a
candidate and test it there.

## Reproduce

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

`starts.json` maps each year to the stored parameters of `both`, so that the search starts
close. Each year needs up to 1.9 GB of GPU memory and about 15 seconds.
