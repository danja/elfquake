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

The daily series ([result](etas-sequences.md), finding 142), its
[small-events companion](etas-small-events.md#live-companion) (finding 145) and the
[after-shock series](etas-after-shock.md) are running with frozen settings. So is the
[chance of another M4+](etas-shock-chance.md#live-series) after every M4+ (finding 148).
Nothing to build. Do not refit the model or change the scoring during a comparison.

*Reading:* use the negative binomial score, not Poisson (finding 143). The
retrospective years are all seen now. Use them to reject ideas, and the live series
to support them. About two M5+ a year are expected, in clusters.

*Closed:* a 7-day M4+ count range after a shock. A valid one is too wide to help
(finding 147). A chance of another M5+ was too high, so do not issue one (finding 148).

*Closed:* [depth](etas-depth.md) (finding 149). Deep earthquakes trigger nothing, but the
gain is small. Include it only if the live model is refitted for a new series.

The [chance of light shaking](shaking-chance.md#live-series) at stations and towns is
issued with each M4+ forecast (finding 150). Do not issue a chance of strong shaking,
which is not tested.

*Closed:* the [start of a sequence](sequence-start.md) (finding 151). The first 3 hours of
catalog events do not show whether it will grow.

*Closed:* the historical catalog and a fault map as guides to
[where sequences start](start-places.md) (finding 152). Ground strain rates were not
tried, for lack of an open strain grid older than the test years.

*Closed:* [older earthquakes](etas-places.md) in the ETAS background (finding 153). Depth,
small events, the first hours, old earthquakes, faults and a longer catalog have now each
been tried. None gives a gain for M4+ that is worth adopting, so stop tuning the catalog
model.

The [weekly chance of light shaking](weekly-shaking.md#live-series) at stations and towns
starts with the week of 2027-01-04 (findings 154 and 155). Chances of quiet places are marked
as unproven. Expect years, not months, before they can be judged.

*Closed:* a [look back](shaking-lookback.md) at acting on these chances (finding 156). They
suit cheap precautions during a sequence and give almost no notice of a first shock. State a
weekly chance only as below 1% or at 1% and above.

*Candidate:* ground movement from GNSS stations, which the catalog does not contain. Ask
whether unusual movement over days to weeks raises the chance of an M4+ nearby beyond ETAS.
First check the terms, the size and one sample station. Agree the download before starting.
Fix the test before comparing anything with earthquakes. Movement *after* a large earthquake is
expected and must not count as a signal.

*Not now:* our own waveform processing. Dense catalogs did no better than INGV's small
events. The connection is slow, so agree any download over a few hundred megabytes
first.

### 2. VLF on real transmitter paths

[INFREP](https://infrep.iwf.oeaw.ac.at/?p=5) lists a receiver at L'Aquila and
transmitter ICV (20.27 kHz, Sardinia), at 60-second resolution. This could
unblock B2 and B4 with years of record. Data is
[on request](https://infrep.iwf.oeaw.ac.at/data-access/). Terms, dates and which
receivers log ICV are not stated. The request is in `HUMANS.md`.

*Reading:* follow the [source checklist](source-inventory.md#3-source-checklist-criteria)
before use. Register the analysis before comparing it with earthquakes.

### 3. Finish the positive control for VLF

Daytime solar flares change the lower ionosphere at known times. If the VLF features
cannot show them, a null result on earthquakes says little. Cumiana has only had weak
flares under a low sun (finding 146). Rerun it after 2027-02-16, not before, so the
registered test window stays unread. Use M1+ flares with the sun above 20 degrees.

*On hold:* the Moshiri write-up is on the local branch `vlf-flare-control`. Do not
merge, push or publish it until the data provider agrees to publication
([terms](vlf-japan-isee.md#training-credit)). That branch replaces finding 146.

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
  On Sundays it also issues the weekly shaking chance. Check that
  `data/derived/reports/etas_live/shaking/summary.json` gains a week.
* **After-shock check**, every 30 minutes, after an M5+ ([rules](etas-after-shock.md))
  and an M4+ ([rules](etas-shock-chance.md#live-series)), with
  [shaking](shaking-chance.md#live-series). Quiet runs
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
| B2: published VLF observables | Proxies only (item 122); needs experiment 2 |
| B3: raw samples | Blocked, no host (item 111) |
| B4: second receiver | Possible through experiment 2 |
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
