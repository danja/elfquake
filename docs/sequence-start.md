# The Start of a Sequence

When an earthquake of M3 or larger opens a sequence, will something as large or larger
follow within 7 days? Do the first 3 hours help to tell? Code:
`src/elfquake/models/sequence_start.py`.

This is a retrospective research test. It does not predict main shocks and is not a
warning service. For official information in Italy use INGV and the Civil Protection
Department.

## Why

The [chance of another M4+](etas-shock-chance.md) is useful inside large sequences. At the
first M4+ it is no better than a simple summary of recent activity. Only 17 of 203 first
windows had another M4+, too few to learn from, so this test starts at M3.

## Method

* **Start:** an M3+ in a scored 0.5 degree cell, with no M3+ in that cell or a cell
  touching it in the 30 days before. There are about 2,200 since 1990.
* **Forecast:** issued 3 hours later, for 7 days.
* **Outcome:** at least one earthquake nearby as large as the largest one so far.
* Every forecast learns only from starts whose window had closed. The first needs 100.

| Forecast | What it uses |
| --- | --- |
| `rate` | Share of earlier starts with a yes |
| `activity` | Largest magnitude so far, number of M2.5+ events in 7 days |
| `etas` | Count expected by the corrected [ETAS model](etas-sequences.md), turned into a chance |
| `context` | Both of the above, M2+ events in the 30 days before, how often earlier starts within 75 km grew, and whether the start is 70 km deep or more |
| `early` | `context` plus five numbers from the first 3 hours |

The five numbers are: M2.0 to 2.4 events, M2+ events in the second half against the
first, the magnitude gap between the two largest, hours since the latest event, and
whether something larger than the opening earthquake has already occurred.

## Pass marks

Fixed before scoring, after seeing only the number of starts and outcomes. Intervals are
95%, resampling whole sequences (within 90 days and 100 km).

* **A. The first hours add information** if the gain in log score of `early` over
  `context` has an interval above zero, and is above zero in 1990 to 2008 and in 2009 to
  2026.
* **B. `early` is a better forecast** if its gains over `activity` and over `etas` both have
  an interval above zero, and expected over observed is 0.75 to 1.33 in both eras.

## Reproduce

```sh
events=data/derived/ingv/long/events_m2_1985_2026.csv
root=data/derived/reports/sequence_start
export PYTHONPATH=src
seq 1990 2026 | xargs -P 4 -I{} .venv/bin/python -m elfquake.models.sequence_start run --years {} {} \
  --events $events --starts data/derived/reports/etas_depth/starts.json --store $root/y{}.npz
.venv/bin/python -m elfquake.models.sequence_start score --events $events \
  --stores $root/y*.npz --out $root/2026-12-31.json
```

`starts.json` holds the stored yearly ETAS parameters, as in [depth](etas-depth.md).
