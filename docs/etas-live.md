# Live Forecasts

These series test the [ETAS model](etas-baseline.md) on earthquakes that have not happened yet.
Each forecast is written before its window opens, and each window is scored once. **Do not change
a model, setting or score while a series runs.** A new model needs a new series.

These are research records, kept as local files. This is not a warning service. For official
information in Italy use INGV and the Civil Protection Department.

## The series

| Series | Issued | Forecast | Output under `data/derived/reports/` |
| --- | --- | --- | --- |
| [19 cells](#19-cell-daily-series) | Daily, 14:00 UTC | M1.5+ counts, next day | `seismic_cycle/` |
| [National](#national-daily-series) | Daily, 14:00 UTC | M2.5+ and M4+ counts, 1 and 7 days | `etas_live/` |
| [Small events](#small-events-companion) | With the national series | M2.5+ counts, 1 day | `etas_live/small/` |
| [After an M5+](#after-an-m5) | 3 to 6 hours after it | Count ranges, 1 and 7 days | `etas_after_shock/` |
| [After an M4+](#after-an-m4) | 3 to 6 hours after it | Chance of another M4+, 1 and 7 days | `etas_shock_chance_live/` |
| [Shaking after an M4+](shaking-chance.md#live-series) | With the M4+ series | Chance of light shaking, 7 days | `etas_shock_chance_live/shaking/` |
| [Weekly shaking](shaking-chance.md#live-series) | Sundays, 14:00 UTC | Chance of light shaking, next week | `etas_live/shaking/` |

Each folder holds `forecasts/`, `scores/` and `summary.json`, except `seismic_cycle/`, where
forecasts are in the folder itself. The folders of the M4+ and M5+ series appear with the first
such earthquake.

Two user timers run them. `elfquake-seismic-cycle.timer` runs daily at 14:00 UTC, and
`elfquake-after-shock.timer` runs every 30 minutes. They run only while the user is logged in,
unless lingering is enabled.

## Proof of date

Each forecast is listed with its SHA-256 in `data/derived/reports/forecast_ledger/ledger.txt`. The
timers then get a signed time for the whole list from [FreeTSA](https://freetsa.org/freetsa.html), a free
public time service (RFC 3161). A later change to a forecast or to the list breaks the proof. Only the
SHA-256 of the list is sent, which does not reveal a forecast or a file name.

```sh
PYTHONPATH=src .venv/bin/python -m elfquake.forecast_ledger verify
```

A forecast is `proven` if a valid signed time is earlier than the start of its window. The proof shows
when a forecast existed.

The list and the signed times are public in
[`forecast-ledger/`](https://github.com/danja/elfquake/tree/main/forecast-ledger), so a missing or hidden
forecast can be noticed. The copy is updated at each push. The forecasts themselves are not published. Their
SHA-256 lets anyone check one that is shown later. The number in a stamp's name is how many lines
it covers. To check one:

```sh
head -n 9 forecast-ledger/ledger.txt > part.txt
openssl ts -verify -data part.txt -in forecast-ledger/stamps/000009.tsr -CAfile src/elfquake/freetsa-root.pem
openssl ts -reply -in forecast-ledger/stamps/000009.tsr -text | grep 'Time stamp'
```

Forecasts issued before 2026-12-31 19:12 UTC are listed, but only the ones for 2027-01-01 were still
open to proof.

## 19-cell daily series

`scripts/seismic-cycle.sh` pulls M1.5+ events from 2026-06-29 to now, fits the first ETAS model
and forecasts the next UTC day. It compares ETAS with the historical cell rate, a uniform rate and
a recent blend (half cell rate, half the last 7 days).

Coverage must reach within two hours of the run. A day is scored once coverage extends 12 hours
beyond it. Compare ETAS with the recent blend on paired days only (`paired_recent`), by mean
Poisson deviance per cell-day. Lower is better.

The fit uses the GPU if it can. If the run fails, for example because another program has filled the
GPU, it is tried once more on the CPU, which takes about two minutes. The `device` field of each
forecast says which was used. A failure here does not stop the other series or the signed date.

## National daily series

`scripts/etas-live-cycle.sh` runs after the 19-cell series. It pulls M2+ events of the last 385
days and refuses capped, stale or gapped pulls. It issues forecasts from `recent_smoothed` (the
simple baseline), `base` (ETAS with cascade only) and `both` (all corrections), then scores windows
that closed at least 12 hours earlier.

* **Frozen model:** `data/derived/models/etas_live/2026-12-30.json`, SHA-256
  `ad13393594dc3787f559ec8be67380a24771c61e8482450e9c648be177b26cd5`.
* **Score to use:** `wide_gain_per_event_vs_recent`, a negative binomial that allows for
  clustering. Its frozen shapes are 0.03 for `recent_smoothed` at 1 day and 0.1 for the rest. The
  Poisson score is secondary.
* **Saved zeros:** the 1-day forecasts for 2026-12-31 and 2027-01-01 were rounded to nine decimals, so
  one or two very quiet cells hold 0. All scores read a saved 0 as 5e-10, the largest value it can
  stand for. Later forecasts keep nine significant digits. This was set before the first national
  score (finding 159).
* **Windows in the summary:** every 1-day window, and 7-day windows that start on a Monday.
* **Reading it:** ask first whether `both` beats `recent_smoothed` and `base` on M2.5+. Most of
  the past gain came from large sequences, so the answer may need one. About 20 M4+ events a year
  are expected.

## Small-events companion

This adds M2.0 to 2.4 events as triggers to the 1-day M2.5+ forecast
([test](etas-ideas.md#small-events-as-triggers)). It uses the same pull and model, and first
checks that it can reproduce `both`. The first can be for 2027-01-01.

| Frozen setting | Value |
| --- | ---: |
| Share of triggering moved to small events | 0.5 |
| Ratio that equalises the totals | 0.9605 |
| `log(shape) = a + b log(mean)`, both models | -1.0586, 0.6226 |

**Reading it:** `gain_per_event_small_vs_both` was 0.02 to 0.03 in the past test. A year or more
is needed.

## After an M5+

For each M5+ in the 231 cells, this gives the expected count and a 95% range for all of Italy.
An M5+ found more than 6 hours late is listed as missed. About two a year are expected.

| Window | Multiplier on `both` | Shape | Range given for |
| --- | ---: | ---: | --- |
| 1 day | 1.4 | 5 | M2.5+ and M4+ |
| 7 days | 1.4 | 3 | M2.5+ only |

The settings were learned from forecasts after earlier shocks. In the past test 31 of 33 one-day
M2.5+ counts fell inside the range, and 27 of 30 seven-day counts. The ranges are wide: 11 to 84
events for one M5.5, where 39 occurred. No 7-day M4+ range is given
([why](etas-ideas.md#simulated-aftershocks-and-count-ranges)).

## After an M4+

For each M4+, this gives the [chance of another one](etas-baseline.md#the-chance-of-another-m4)
nearby, from `etas`, `activity` and `rate`. Settings were learned from all windows of 1990 to 2026
and frozen. In a busy sequence, pulls are at least 55 minutes apart. The share of past windows with
another M4+ is 0.236 for 1 day and 0.350 for 7 days.

**Reading it:** draw no conclusion before 30 windows from 15 sequences are scored, for each window
length. Then compare the mean log score of `etas` and `activity`, and the number of windows expected
and observed with another M4+.

## Commands and full detail

<details markdown="1"><summary>Install or stop the timers</summary>

For a checkout at `~/github/elfquake`:

```sh
mkdir -p ~/.config/systemd/user
cp deploy/systemd/user/elfquake-seismic-cycle.{service,timer} ~/.config/systemd/user/
systemctl --user daemon-reload
systemctl --user enable --now elfquake-seismic-cycle.timer
systemctl --user list-timers elfquake-seismic-cycle.timer
```

```sh
cp deploy/systemd/user/elfquake-after-shock.* ~/.config/systemd/user/
systemctl --user daemon-reload
systemctl --user enable --now elfquake-after-shock.timer
```

To stop one: `systemctl --user disable --now elfquake-after-shock.timer`.

</details>

<details markdown="1"><summary>Draw a 19-cell forecast, or replay an archived one</summary>

```sh
PYTHONPATH=src .venv/bin/python -m elfquake.visualization.seismic_day \
  data/derived/reports/seismic_cycle/2026-12-29.json \
  data/derived/maps/2026-12-29/forecast.png
```

A replay needs two normalized pulls with their raw files. The first must precede the target day and
the second must cover it. Replays stay outside the live summary. To check a closed day against a
later catalog, pass its frozen JSON to `scripts/seismic-cycle.sh` as the only argument.

```sh
PYTHONPATH=src OMP_NUM_THREADS=4 .venv/bin/python -m elfquake.models.seismic_cycle \
  "$TRAIN_CSV" data/derived/reports/seismic_cycle/replay/check.score.json \
  --replay "$LATER_CSV"
```

</details>

<details markdown="1"><summary>Recompute the frozen settings, as a check only</summary>

`scripts/freeze-live-scoring.py` covers the national and M5+ series, and
`scripts/freeze-small-events.py` the small events. For the M4+ series:

```sh
PYTHONPATH=src .venv/bin/python -m elfquake.models.etas_shock_chance_live freeze \
  --events $events --stores $root/y*.npz --out <settings.json>
```

</details>

Earlier versions with more detail:
[19-cell series](https://github.com/danja/elfquake/blob/b45c8f7/docs/etas-baseline.md#seismic-only-daily-cycle),
[national series](https://github.com/danja/elfquake/blob/b45c8f7/docs/etas-sequences.md#prospective-series),
[small events](https://github.com/danja/elfquake/blob/b45c8f7/docs/etas-small-events.md#live-companion),
[after an M5+](https://github.com/danja/elfquake/blob/b45c8f7/docs/etas-after-shock.md),
[after an M4+](https://github.com/danja/elfquake/blob/b45c8f7/docs/etas-shock-chance.md#live-series).
