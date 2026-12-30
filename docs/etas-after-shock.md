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

The same check also issues the [chance of another M4+](etas-shock-chance.md#live-series)
after every M4+. Each series runs even if the other fails.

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

## The 7-day M4+ range

A second attempt, 2026-12-30. **Not adopted.** Code:
`src/elfquake/models/etas_shock_range.py`.

The 7 misses come from three events: May 2012, late October 2016 and January 2017. The
frozen method learns its multiplier from M2.5+ counts and treats it as exact. The new
method learns from M4+ counts, averages over all plausible settings, and counts the
overlapping windows of one sequence as one. The method and a pass mark of 90% inside
were fixed before the two unseen sets were scored.

| 7-day M4+ windows | Count | Inside, frozen method | Inside, new method |
| --- | ---: | ---: | ---: |
| After an M5+, 2009 to 2026 (already seen) | 30 | 23 | 28 |
| After an M5+, 1990 to 2004 (unseen) | 11 | 11 | 11 |
| After an M4.5 to 4.9, 2009 to 2026 (unseen) | 33 | 33 | 33 |

The new method met the pass mark, but the frozen method met it too. The unseen
sets hold mostly small counts (23 of the 33 had no M4+), so they cannot tell the two
apart. The pass mark was too weak because it ignored width.
Three of the 33 also overlap windows already seen, including the one with 30 events.

| M4+ expected in 7 days | New 95% range |
| ---: | ---: |
| 0.3 | 0 to 3 |
| 1.7 | 0 to 10 |
| 5 | 0 to 28 |
| 16 | 0 to 86 |

These ranges are honest but say little. They still miss the two windows of late October
2016, with 30 and 29 events against upper limits of 19 and 18. About 15 sequences are
too few to do better this way. The live series stays unchanged.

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
