# Older Earthquakes in the ETAS Background

The live [ETAS model](etas-sequences.md) uses only events since May 2005. Would
earthquakes from 1985 to 2004 help it to place its background, the part not triggered by
earlier events? Code: `src/elfquake/models/etas_places.py`.

This is a retrospective research test. It does not predict main shocks and is not a
warning service. For official information in Italy use INGV and the Civil Protection
Department.

## Result

**No. The older years do not improve the live model, and the pass mark was not met.** The
method and the pass mark were committed before any score was seen (`80f7065`).

| `placed` over `both`, 2009 to 2026 | Events | Gain per event |
| --- | ---: | ---: |
| Weekly M4+ (the main mark) | 344 | -0.0007 (-0.0058 to 0.0045) |
| Weekly M2.5+ | 15,724 | -0.0011 (-0.0019 to -0.0005) |
| Daily M2.5+ | 15,781 | -0.0007 (-0.0016 to -0.0000) |

The chance of another M4+ changes by less than 0.0001 per window. `placed` over `recent` on
weekly M4+ is -0.0003 (-0.0060 to 0.0046).

The rule that sets the share moved it to zero from 2011 on, so `placed` and `both` are the
same model for most years. The rule learns from M2.5+ counts, which prefer the live map.

## Why

In [Where Sequences Start](start-places.md) a map with M3+ sequence starts since 1985 did
better than the live background for 2009 to 2026, by +0.039 per start (-0.004 to 0.088).
That was noticed after scoring and was not proven. The older years were left out because
INGV's [magnitude type changed](etas-long-catalog.md) in 2005. That matters for rates and
sizes, and less for places, so here they are used for places only.

## Method

| Model | Background map |
| --- | --- |
| `both` | The live model: events since May 2005 |
| `placed` | Part `both`, part M3+ starts from 1985, smoothed by 20 km, with 1% spread evenly |
| `recent` | The same, with starts from May 2005 only |

* A start is an earthquake with no equal or larger one within 50 km in the 90 days before.
* The total background rate, the triggering and all other settings stay as fitted.
* The part moved is 0, 25, 50 or 75%: the best on daily M2.5+ counts of earlier test years,
  and 50% in the first year. Each yearly map uses only earlier years.
* Scores are those of the live series. `recent` shows whether a gain comes from the older
  years or from giving larger earthquakes more weight.

## Pass mark

Fixed before scoring. Intervals are 95%, resampling 30-day blocks. Against `both`, 2009 to
2026, `placed` must have

1. a weekly M4+ gain per event with an interval above zero;
2. that gain above zero in 2009 to 2016 and in 2017 to 2026;
3. no loss for daily M2.5+ counts, or for the
   [chance of another M4+](etas-shock-chance.md) in 1 and 7 days.

The older years matter only if `placed` also beats `recent` on weekly M4+ with an interval
above zero. The idea comes from these same years, so a pass is not independent evidence.
It would justify a new live series, not a change to the present one.

## Checks after scoring

Because of that rule, the share was then held fixed in all years. This was chosen after the
scores were seen. Weekly gains over `both`:

| Share moved | All M4+, `placed` | All M4+, `recent` | M2.5+, `placed` |
| --- | ---: | ---: | ---: |
| 25% | +0.0015 (-0.0110 to 0.0123) | +0.0057 (-0.0055 to 0.0170) | -0.0042 |
| 50% | -0.0034 (-0.0287 to 0.0180) | +0.0059 (-0.0163 to 0.0273) | -0.0123 |
| 75% | -0.0146 (-0.0541 to 0.0177) | +0.0006 (-0.0332 to 0.0320) | -0.0236 |

* **The older years add nothing.** Starts since 2005 alone do as well or better.
* **The lead was mostly about size, not age.** For the places of the 182 M4+ sequence
  starts only, a 50% share gains +0.031 with `recent` (0.002 to 0.061) and +0.021 with
  `placed` (-0.011 to 0.052). So a map drawn from M3+ starts may place new sequences a little
  better. With several versions looked at, this is weak evidence, and it does not carry
  over to all M4+ earthquakes.
* Every version is worse for M2.5+.

## Reproduce

```sh
PYTHONPATH=src .venv/bin/python -m elfquake.models.etas_places \
  --events data/derived/ingv/long/events_m2_1985_2026.csv \
  --counts data/derived/reports/etas_sequences/[abcd].npz \
  --chances data/derived/reports/etas_shock_chance/y*.npz \
  --out data/derived/reports/etas_places/2026-12-31.json
```
