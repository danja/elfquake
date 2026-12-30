# Next Actions

What to do next, what blocks it, and how to read the result. Finished work is in
the [Findings and Decisions Log](findings-log.md), cited here by item number.

Nothing in this project has demonstrated earthquake prediction.

## Direction, from 2026-12-30

VLF evidence accrues only with calendar time, and a GPU does not change that.
The seismic side has decades of unused data. GPU effort therefore moves to the
seismic model, and VLF work moves to better sources than one spectrogram image.

**The goal is better probabilities, not alarms.** Of 52 M5+ events since 1985
in the query box that were not aftershocks, 27% had an M3+ within 30 km in the
previous week. An isolated M4 to M5 was followed by an M5+ within a week 1.1% of
the time (finding 139). Two targets follow:

* **Forecast target:** M4+ in the next 7 days on a fine grid, scored by
  information gain per event over ETAS and by the share of events caught when
  1% and 5% of space-time is flagged.
* **Sensor test:** the existing 1-day `M≥1.5` counts in 19 cells. It asks whether
  VLF carries anything. It is not a useful forecast.

## Experiments, in order

### 1. Let the live ETAS series run

The daily series ([result](etas-sequences.md), finding 142) and the
[after-shock series](etas-after-shock.md) are both running with frozen settings.
Nothing to build. Do not refit the model or change the scoring during a comparison.

*Reading:* use the negative binomial score, not Poisson (finding 143). The
retrospective years are all seen now. Use them to reject ideas, and the live series
to support them. About two M5+ a year are expected, in clusters.

*Open:* the 7-day M4+ range after a shock is not usable yet.

### 2. Denser catalogs

Do smaller events improve forecasts of M3+ inside a sequence? A network on the
present catalog found nothing beyond ETAS ([result](etas-neural.md), finding 144),
so new data is needed.

1. **Use published catalogs first.** They cover 2009 and 2016 to 2017 in 110 MB.
   Processing our own waveforms would take about 11 MB per channel per day, or 8 GB
   for eight three-channel stations over one month.
2. **Check each against INGV before use.** The 2009 catalog holds fewer M2.5+
   events than INGV in the same box (384 against 963) and its M3+ magnitudes are
   lower by a median of 0.3. Add its small events to the INGV catalog. Do not
   replace it.
3. **Test.** Add small events as triggers only. Keep INGV M3+ as the target.
4. **Waveforms only if that gains.** The archive reaches 2008 but has gaps during
   sequences. Check the availability service first.

*Constraint:* the connection is slow. Cap the rate, make downloads resumable, and
agree anything over a few hundred megabytes first.

*Reading:* gain over the corrected ETAS model with the two-number shape of finding
144, against a control without the new events and a placebo from the wrong dates.
[Published work](https://nora.nerc.ac.uk/id/eprint/533549/) on the 2016 sequence
found that dense catalogs did not significantly improve M3+ forecasts, so a small
gain or none is the likely result.

### 3. VLF on real transmitter paths

[INFREP](https://infrep.iwf.oeaw.ac.at/?p=5) lists a receiver at L'Aquila and
transmitter ICV (20.27 kHz, Sardinia), at 60-second resolution. This could
unblock B2 and B4 with years of record. Data is
[on request](https://infrep.iwf.oeaw.ac.at/data-access/). Terms, dates and which
receivers log ICV are not stated. The request is in `HUMANS.md`.

*Reading:* follow the [source checklist](source-inventory.md#3-source-checklist-criteria)
before use. Register the analysis before comparing it with earthquakes.

### 4. A positive control for VLF

Test whether the Cumiana features detect solar flares listed in the GOES X-ray
record. Daytime flares change VLF propagation. If the pipeline cannot see them,
a null result on earthquakes says little about the ionosphere.

## Keep running

* **Collection.** `elfquake-prospective.timer` every 30 minutes,
  `elfquake-space-weather.timer` daily. Check
  `/backup/elfquake/elfquake-raw.last-backup` after each refresh.
* **Daily seismic cycle**, 14:00 UTC user timer (finding 130). Compare ETAS with
  recent activity on paired days, and check count bias as well as deviance.
  Confirm the December 29 score appears after the December 30 run (finding 136).
  Keep the 19-cell series fixed. See the [daily cycle](etas-baseline.md#seismic-only-daily-cycle).
* **Live ETAS series**, issued by the same timer
  ([rules](etas-sequences.md#prospective-series)). Check that
  `data/derived/reports/etas_live/summary.json` advances each day. Forecasts are
  local files with no off-machine copy or public timestamp yet.
* **After-shock check**, every 30 minutes ([rules](etas-after-shock.md)). Quiet runs
  leave no files. Check it with `systemctl --user list-timers`.
* **Weekly evaluation**, Mondays. Read the series in
  `data/derived/reports/weekly/summary.tsv`, not one line. The
  baseline is ETAS from 2026-12-30, so start a new comparison there.
* **Palette check** after each refresh: `./scripts/diagnose-vlf-palette-shift.sh`.
  A new variant splits `era_4` and voids the registered test.
* **Registered test:** run [version 2](pre-registration-v2.md) on or after
  2027-02-16. Do not score labels from 2027-01-15 onward before then.
* **Japan.** The ISEE archive has refused connections since at least 2026-12-20.
  Local CDF files are excluded from the backup as re-fetchable, which is not
  true while the host is down. Include them, or accept the risk.
* **Moshiri credit** stays with all [joint encoder outputs](vlf-japan-isee.md#training-credit).

## Stopped

* **New Cumiana encoder variants.** Joint training lost at equal updates on two
  periods (findings 135, 137). The weekly run and the registered design stay. The
  [frozen replay](vlf-tile-pretraining.md#later-cumiana-captures) after seven more
  days of captures is optional.
* **Sandpile simulation and synthetic precursor search** (items 55-62). Reopen
  only with a stronger physical mechanism.
* **Japan cross-region supervised training.** Too few VLF-observed windows.

## GPU use

The RTX 5070 (12 GB) is shared with other work. A GPU job must check free memory
first, save checkpoints, resume, and still run on CPU. Do not stop other jobs.

## The VLF constraint

**Held-out label variation**, not features, capacity or compute. Anchors are 30
minutes apart against a 1-day horizon, so rows are near-copies. The sample size
is the number of label changes ([Target Design](target-design.md)). The only
live record is `era_4`, from `2026-12-12T17:45:00Z` (item 115). On 2026-12-28 it
held 16 held-out label flips and 33 count changes. At the `era_3` rate, 100
held-out flips arrive around March 2027.

## Status of the lettered options

Other pages cite these codes.

| Option | Status |
| --- | --- |
| A1, A2: 1-day `M≥1.5` target | Done (item 110) |
| A3: count target | Done (item 118) |
| A4: point-process score | Done, exploratory (item 124) |
| A5: archived VLF | Closed at Cumiana (item 111); INFREP is the new route |
| B1: regress out known drivers | Done (item 120) |
| B2: published VLF observables | Proxies only (item 122); needs experiment 3 |
| B3: raw samples | Blocked, no host (item 111) |
| B4: second receiver | Possible through experiment 3 |
| C1: ETAS | Done (items 119, 125); long catalog done (finding 141) |
| C2: seed ensembles | Done (item 112) |
| C3: small claim model | Satisfied (item 123) |
| C4: label-free encoder | Done (items 116, 117); no new variants |
| C5: pre-registration | v2 registered, v1 withdrawn (findings 138, 140) |

## After each data refresh

| Command | Caveat |
| --- | --- |
| `./scripts/run-real-transfer-trial.sh` | Seismic history only. Last score `0.671167`, below its `0.69222` control |
| `./scripts/evaluate-italy-spatial-baseline.sh` | Set `STRATIFY_FIELD=target_cell_id`. Pools eras, so do not quote its VLF result |
| `ERA_START=2026-12-12T17:45:00Z ./scripts/count-label-transitions.sh <labeled.csv>` | Print this before any score |
| `./scripts/report-italy-data-coverage.sh` | Warns if anomaly scores predate the catalog |
| `./scripts/run-transfer-experiments.sh` | Engineering comparison only |
| `systemctl list-units --all \| grep elfquake` | The freshness guard cannot see a stopped collector (item 111) |

A score that reproduces to six decimal places across a refresh signals stale
input, not stability ([Input Freshness](input-freshness.md)).

## Rules for reading any result

* **Print the evidence count before the score.**
* **Compare with the strongest simple baseline**, including ETAS alone and the
  cell mean. Beating a weak combined baseline is not a gain (finding 138).
* **Never quote a single-seed transformer score** (item 112).
* **Give the power of a test with any null result.**
* **Name the climatology pool alongside the distance.**
* **Use the circular-shift null, not a timestamp shuffle**
  ([Within-Cell Null Control](shift-control.md)). Refit every fitted step inside
  each shift.
* **Check the coordinate control.** Without cell coordinates the fixed-cell model
  has so far fallen to exactly `0.5`.
* **Check astronomy channels for date proxying**
  ([Astronomy Alignment](astronomy-alignment.md)).
* **Do not pool capture eras** for anything derived from pixel colour.
* **Train strictly before validation.**
* **Keep hour of day in the baseline.** A VLF claim must also clear the
  day-aligned null, which needs about 20 days of record (item 118).
