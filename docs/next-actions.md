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

## Before 2027-01-15

1. **Decide on [pre-registration v2](pre-registration-v2.md).** The registered
   baseline lost to ETAS alone on every split checked (finding 138). If approved:
   write the v2 runner, dry-run it, tag and push. If not, version 1 stands.
2. **Push the branch and a registration tag.** `prereg-era4-v1` is not on GitHub.
   The nightly backup covers only `data/raw`, so unpushed code has one copy.

## Experiments, in order

### 1. ETAS on the long catalog

INGV serves `M≥2` for Italy from 1985. The current fit uses about six months.

1. **Measure completeness by year** on the stored pull
   (`data/raw/ingv/long_catalog`, finding 139). Magnitudes change from Md to ML
   around 2005, so fit 2005 onward first and treat earlier years as a check.
2. **Make the fit sparse.** `fit_etas` builds the full event-by-event matrix.
   Triggering stops at 365 days, so a list of pairs within that lag gives the
   same likelihood. Test it against the dense fit on the current catalog.
3. **Refit on rolling origins** with yearly test periods. Report L'Aquila 2009,
   Emilia 2012 and central Italy 2016 separately from quiet years.
4. **Simulate cascades** to replace first-generation forecasts, which undercount.

*Reading:* ETAS must beat the recent-activity blend of finding 129, not only the
stationary rate. Use whole-sequence or yearly blocks for intervals.

### 2. A neural correction to ETAS

Model only what ETAS misses, with ETAS intensity as the offset. In the
[EarthquakeNPP benchmark](https://arxiv.org/abs/2410.08226v3) none of five neural
point processes beat ETAS, so a replacement model is a poor bet.

*Blocked by:* experiment 1. *Reading:* information gain per event on later years,
over several seeds. Zero is the expected result.

### 3. Denser catalogs from waveforms

Run a pretrained picker on INGV continuous data, build a catalog of smaller
events, and test whether it improves M3.5+ forecasts. This is the best use of the
GPU. [INSTANCE](https://doi.org/10.13127/instance) has labelled Italian waveforms.

1. **Check archive depth first.** One hour of `IV.NRCA..HHZ` from 2026-12-28
   returned 450 kB. The same request for 2016-10-30 returned no data.
2. Check terms for INGV waveforms and INSTANCE.
3. Pilot on one region and one month. Compare with the INGV bulletin.

*Constraint:* storage, about 4 GB per channel per year at that rate.

### 4. VLF on real transmitter paths

[INFREP](https://infrep.iwf.oeaw.ac.at/?p=5) lists a receiver at L'Aquila and
transmitter ICV (20.27 kHz, Sardinia), at 60-second resolution. This could
unblock B2 and B4 with years of record. Data is
[on request](https://infrep.iwf.oeaw.ac.at/data-access/). Terms, dates and which
receivers log ICV are not stated. The request is in `HUMANS.md`.

*Reading:* follow the [source checklist](source-inventory.md#3-source-checklist-criteria)
before use. Register the analysis before comparing it with earthquakes.

### 5. A positive control for VLF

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
* **Weekly evaluation**, Mondays. Read the series in
  `data/derived/reports/weekly/summary.tsv`, not one line. It uses
  `clustering_etas` until v2 is decided.
* **Palette check** after each refresh: `./scripts/diagnose-vlf-palette-shift.sh`.
  A new variant splits `era_4` and voids the registered test.
* **Registered test** on or after 2027-02-16.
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
| B2: published VLF observables | Proxies only (item 122); needs experiment 4 |
| B3: raw samples | Blocked, no host (item 111) |
| B4: second receiver | Possible through experiment 4 |
| C1: ETAS | Done (items 119, 125); extended by experiment 1 |
| C2: seed ensembles | Done (item 112) |
| C3: small claim model | Satisfied (item 123) |
| C4: label-free encoder | Done (items 116, 117); no new variants |
| C5: pre-registration | v1 registered (item 123); v2 drafted (finding 138) |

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
