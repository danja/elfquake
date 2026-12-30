# Forecasts After an M5+

A prospective series that issues when a forecast is most wanted: about 3 hours
after an M5+ in Italy. It uses the frozen model of
[ETAS in Large Sequences](etas-sequences.md#prospective-series) and the count
ranges of [Simulated Aftershock Cascades](etas-simulation.md#ranges-after-a-shock).
Code: `src/elfquake/models/etas_after_shock.py`.

These are research estimates of aftershock counts. This is not a warning service,
and it does not predict main shocks. For official information in Italy use INGV and
the Civil Protection Department.

## How it runs

`elfquake-after-shock.timer` runs `scripts/etas-after-shock.sh` every 30 minutes.

1. One small request asks INGV for M5+ earthquakes of the last 10 days. With none
   due, the run ends there.
2. For an M5+ in the 231 scored cells, 3 to 6 hours old, it pulls the last 385 days
   of `M≥2` events and issues a 1-day and a 7-day forecast. Each must be written
   before its window opens, 2 to 3 minutes later.
3. An M5+ found later than 6 hours is listed as missed. No forecast is made.
4. Windows are scored once, at least 12 hours after they close.

The event identifier prevents a second forecast when INGV revises the origin time.
Every M5+ in a sequence gets its own forecasts, so windows overlap.

Files are under `data/derived/reports/etas_after_shock/`: `forecasts/`, `scores/`
and `summary.json`. The folder appears with the first M5+. The series starts at
2026-12-30 14:00 UTC.

## Frozen settings

The national count has a negative binomial 95% range. Its mean is the forecast of
`both` times a multiplier. Both settings were fitted on 2009 to 2026.

| Window | Multiplier | Shape | Range given for |
| --- | ---: | ---: | --- |
| 1 day | 1.4 | 5 | M2.5+ and M4+ |
| 7 days | 1.4 | 3 | M2.5+ only |

The 7-day M4+ range missed 7 of 30 counts in the retrospective test, so it is left
out. `scripts/freeze-live-scoring.py` recomputes the settings.

## Check

A replay of the M5.5 of 2026-10-23, 3.1 hours after it, expected 28.1 events of
M2.5+ in one day and 62.8 in seven. The retrospective test gave 28.3 and 62.0. The
replay used the catalog as revised by 2026-12-30.

## Limits

* The first hours of a live catalog hold fewer events than the revised catalog used
  in the test, so live forecasts may run lower.
* About two M5+ a year are expected, mostly in clusters. `inside_95_range` in the
  summary will take years to mean much.
* A user timer runs only while the user is logged in, unless lingering is enabled.

## Install

```sh
cp deploy/systemd/user/elfquake-after-shock.* ~/.config/systemd/user/
systemctl --user daemon-reload
systemctl --user enable --now elfquake-after-shock.timer
```

To stop it: `systemctl --user disable --now elfquake-after-shock.timer`.
