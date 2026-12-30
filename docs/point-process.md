# Point-Process Scoring (A4)

Scores VLF by held-out **log-likelihood per earthquake**, not by label
transitions (`src/elfquake/models/point_process.py`). Exploratory: the
pre-registered test is the count target ([Pre-registration](pre-registration-v2.md)).
This page adds one more variant to the list examined.

## Model

ETAS is fitted on events before the holdout and frozen
([ETAS Baseline](etas-baseline.md)). Its background is modulated in time:

    lambda(t, x) = mu u(x) exp(theta . w(t)) + triggering(t, x)

* **Baseline:** `w(t)` holds a level term and two hour-of-day harmonics. The
  detection of small events varies with time of day, and VLF must not be
  credited with that.
* **VLF model:** `w(t)` also holds the count target's VLF features,
  B1-residualized by default.

`w` is a step function on 30-minute bins. `theta` is fitted by ridge-penalized
maximum likelihood on training events in the era. The triggering compensator is
the same in both models and cancels. The score is the held-out log-likelihood
gain per event (nats). Nulls shift the VLF bin sequence circularly, by any
offset and by whole days, and refit each time.

```sh
PYTHONPATH=src .venv/bin/python -m elfquake.cli evaluate-point-process \
  --labeled data/derived/multimodal/all_italy.spatial_vlf_image_windows.h1m15.labeled.csv \
  --events data/derived/ingv/m15/events_italy_m15.current.normalized.csv \
  --era-start 2026-12-12T17:45:00Z --holdout-end 2027-01-15T00:00:00Z \
  --vlf-source embeddings --embeddings <embeddings.csv> --out <report.json>
```

The weekly job runs this, always with `--holdout-end 2027-01-15` so that it
stays blind to the registered test window.

## First reading, `era_4` ([log item 124](findings-log.md))

67 training events and 15 held-out events (last 20% of the record):

| VLF | Gain (nats/event) | Any-offset p | Day-aligned p |
| --- | --- | --- | --- |
| Residualized embeddings | `−0.029` | 0.51 | 0.57 (7 shifts) |
| Ionosphere observables | `−0.298` | 0.99 | 1.00 |

Neither adds anything. Fifteen events is little, but it is already the same
order as the count target's held-out count changes. Events accrue at about 10 a
day in these cells, so this score gains evidence faster than label flips do.
