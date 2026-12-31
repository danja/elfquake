# Where Sequences Start

Do old earthquakes and mapped faults show where the next sequence will start, beyond what
the modern catalog already shows? Code: `src/elfquake/models/start_places.py`.

This is a retrospective research test of long-term maps. It gives no times and is not a
warning service. For official information in Italy use INGV and the Civil Protection
Department.

## Why

The live [ETAS model](etas-sequences.md) places its background, the part not triggered by
earlier events, from M2.5+ earthquakes since 2005. Italy has a written record of
earthquakes for 1,000 years and a national fault database. Neither is used.

## Method

* **Start:** an earthquake with no equal or larger one within 50 km in the 90 days before.
* **Score:** each year has one map over the 231 scored 0.5 degree cells, made from data
  before that year. The score is the log of the map's share in the cell of each M4+ start.
* Every map is a weighted sum of layers. Weights are learned from M3.5+ starts of earlier
  years, from 1990.

| Map | Layers |
| --- | --- |
| `current` | Background of the corrected ETAS model |
| `modern` | `current`, M3+ starts since 1985 smoothed by 20 km and 50 km, an even map |
| `history` | `modern`, CPTI15 before 1985: Mw 4.5+ smoothed by 15 km and 40 km, Mw 5.5+ by 30 km |
| `faults` | `modern`, share of each cell covered by the seismogenic areas of DISS 3.0.4 |
| `all` | Every layer |

`modern` is the control. Mixing almost any smooth map into `current` could look like a
gain, so the new data must beat a map that may smooth and widen the modern catalog.

The historical layers hold no earthquake after 1984. DISS 3.0.4 was published in 2007, so
faults are scored from 2008 only. That is before L'Aquila, Emilia and Norcia.

## Pass marks

Fixed before scoring, after seeing only the number of starts (295 M4+ from 1995, 189 from
2008). Intervals are 95%, resampling whole sequences.

* **H. The historical catalog helps** if the gain of `history` over `modern` per start,
  1995 to 2026, has an interval above zero, and is above zero in 1995 to 2008 and in 2009
  to 2026.
* **F. The fault map helps** if the same holds for `faults` over `modern`, 2008 to 2026,
  and for 2008 to 2016 and 2017 to 2026.
* M5+ starts are too few to test (29) and are only described.

## Data

* CPTI15 v4.0: Rovida et al. (2022), INGV, <https://doi.org/10.13127/cpti/cpti15.4>, CC BY 4.0.
* DISS 3.0.4: DISS Working Group (2007), INGV, <https://doi.org/10.6092/ingv.it-diss3.0.4>,
  CC BY 4.0.
* Ground strain rates were left out. No strain grid with a clear open licence was found,
  and the recent maps are later than most of the test years.

## Reproduce

```sh
./scripts/fetch-history-and-faults.sh
PYTHONPATH=src .venv/bin/python -m elfquake.models.start_places score \
  --events data/derived/ingv/long/events_m2_1985_2026.csv \
  --history data/raw/ingv/history/cpti15_v4.0.csv --faults data/raw/ingv/history/diss_3.0.4.kml.zip \
  --stores data/derived/reports/sequence_start/y*.npz \
  --out data/derived/reports/start_places/2026-12-31.json
```

The yearly background maps come from the stores of [The Start of a Sequence](sequence-start.md).
