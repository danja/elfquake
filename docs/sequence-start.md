# The Start of a Sequence

When an earthquake of M3 or larger opens a sequence, will something as large or larger
follow within 7 days? Do the first 3 hours help to tell? Code:
`src/elfquake/models/sequence_start.py`.

This is a retrospective research test. It does not predict main shocks and is not a
warning service. For official information in Italy use INGV and the Civil Protection
Department.

## Result

**No. The first 3 hours do not help, and neither pass mark was met.** The method and the
pass marks were committed before any score was seen (`7405097`).

Of 2,049 scored starts, 219 (11%) were followed by something as large or larger. ETAS gave
the best forecast. The first-hours numbers made theirs slightly worse.

| Forecast | Log score per start | Share of the yes cases in its highest tenth |
| --- | ---: | ---: |
| `rate` | -0.3409 | 6% |
| `activity` | -0.3313 | 19% |
| `etas` | **-0.3272** | 21% |
| `context` | -0.3311 | 20% |
| `early` | -0.3366 | 18% |

| Gain in log score per start | All | 1990 to 2008 | 2009 to 2026 |
| --- | ---: | ---: | ---: |
| `early` over `context` (A) | -0.0054 (-0.0084 to -0.0028) | -0.0070 | -0.0037 |
| `early` over `activity` (B) | -0.0053 (-0.0125 to 0.0021) | -0.0098 | -0.0003 |
| `early` over `etas` (B) | -0.0093 (-0.0166 to -0.0024) | -0.0135 | -0.0048 |

The chances of `early` added up correctly (expected over observed 1.00 in both eras), so
it failed on information and not on calibration.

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

## Checks after scoring

These were chosen after the scores were seen.

* **No hidden signal.** Fitted to all starts at once, the five numbers explain no more
  than the same numbers shuffled between starts (p = 0.94). The same holds for 2009 to
  2026 (p = 0.27) and for starts that reached M3.5 (p = 0.44).
* **One at a time** beside the ETAS count, no number gains. The best upper limit is
  +0.0011 per start. A planted signal, made from the outcome with noise, gained +0.043,
  so the method can find a strong one.
* **There is little to see.** 85% of starts had no M2.0 to 2.4 event nearby in the 3
  hours. In a sample of 24 starts since 2009, INGV's catalog held an event below M2
  within 30 km for only 8. Fetching the smaller events would not change this much.
* **ETAS over `rate`** is +0.0137 (0.0033 to 0.0242), but +0.0094 (-0.0086 to 0.0275) for
  2009 to 2026 alone.

| ETAS chance | Starts | Mean chance | Observed |
| --- | ---: | ---: | ---: |
| 0 to 3% | 196 | 2% | 4% |
| 3 to 6% | 392 | 5% | 5% |
| 6 to 10% | 544 | 8% | 9% |
| 10 to 20% | 722 | 14% | 14% |
| 20 to 40% | 187 | 25% | 21% |
| 40 to 100% | 8 | 47% | 25% |

## What it means

* At the start of a sequence, no forecast here says much more than "about 1 in 10". ETAS
  separates starts at 4% from starts at 21%, and rarely goes higher.
* The test covers events in INGV's catalog. It says nothing about signals in the
  waveforms themselves, or about earthquakes too small for the catalog.
* The catalog is a later revision, so a live forecast would see less, not more.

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
