# Next Actions

What to do next, and why. The record of what has already been tried and what it
found is in [Findings and Decisions Log](findings-log.md), whose numbered items
are cited from here and from the rest of the documentation.

Nothing in this project has demonstrated earthquake prediction. Every entry
below is either a measurement to make or a constraint that stops one from being
made.

## Options that could improve the odds

Candidates ordered by expected effect on the blocking constraint below rather
than by effort. Tier A buys evidence without waiting for calendar time; tier B
makes a signal findable if one exists; tier C makes any eventual result
believable. **Tier C changes no score. It changes whether a score can be
reported as a finding**, and on this record that has already proved worth more
than the rest: C2 retired three numbers this project had written up as results.

**Done:** A1, A2 (2026-08-27), A5 (2026-08-27, route closed), C2 (2026-09-04).
**Blocked:** B3, by the same dead host as A5.
**Done:** A3 machinery (2026-12-20, [log item 118](findings-log.md)); C4 first encoder (items 116–117); C1 ETAS (item 119); B1 residualization (item 120); B2 natural-noise proxies (item 122; path-specific B2 needs a transmitter receiver); C5 pre-registration and C3 (item 123); A4 point-process scoring, exploratory (item 124).
**Open and untried:** B4 (needs a second receiver; outside this repository).

### A. Buy evidence without waiting

**A1 and A2 are done. Together they multiplied `era_3` held-out label
transitions by about ten with no additional calendar time**, through target
design and catalog threshold alone. Measured on the same day, on the same
anchors:

| Design | Held-out transitions, `era_3` | Two-class cells |
| --- | --- | --- |
| 7-day / `M≥2.5`, the design used until 2026-08-27 | **4** | 4 of 19 |
| 1-day / `M≥1.5`, A1+A2, in use now | **41** | 13 of 19 |

That changes what a run *could* demonstrate; it demonstrates nothing itself.
Run on the new design with five seeds, `italy_multimodal` has a 95% confidence
interval of **`0.4772` to `0.5376`** — chance is inside it
([log item 112](findings-log.md)).

An earlier draft of this section called the `0.502434` single-seed score "the
first `0.5` that carries weight". **That was overstated and C2 disproved it.**
The weight came from the transition count; the point estimate itself had an
unmeasured spread of `0.066`, and `0.502434` was simply one draw near the
middle of it.

**A1. Point the model path at the target design already measured as better.**
**Done 2026-08-27, and it found a defect on the way**
([log item 110](findings-log.md)). The `h1m20` table the recommendation rested
on had been built without `join-vlf-image-features`, so it was missing all 16
`vlf_image_*` columns and every VLF ablation in item 104 had been scored on file
bookkeeping rather than spectrogram content
([Target Design](target-design.md), `MISTAKES.md`). Rebuilt through the join.
`scripts/build-common-transformer-fixture.sh` now takes `ITALY_LABELED`, so
which target design a run trains on is one environment variable rather than an
edit.

**A2. Establish the real magnitude of completeness. Done 2026-08-27, and the
premise was wrong in our favour.** `M≥2.0` was the connector default, not a
catalog floor: the INGV FDSN service serves down to `M0.0`, and measured
maximum-curvature completeness for Italy is **`Mc = 1.1`** with a b-value of
`0.787` over 17,196 events in 360 days. `M≥1.5` sits safely above `Mc` and
multiplies event supply by **`2.64`**
([Target Design](target-design.md) for the working request shape and the
frequency-magnitude table). Caveat, unchanged and now load-bearing: `Mc = 1.1`
is a whole-Italy aggregate, per-cell completeness is worse in some of the 19
cells, and a threshold near `Mc` writes network geometry into the target.
`M≥1.5` is chosen for margin.

**A3. Replace the binary label with a count or rate target.** Under a count
target every anchor carries information even when a binary label would not flip,
so the transition count stops being the sample size. Score by Poisson deviance
against the same circular-shift null. Caveat: the base-rate problem returns in a
new costume as "predict the per-cell mean", so it needs its own stratified
control before any number is read.

**A4. Done, exploratory, 2026-12-20 ([Point-Process Scoring](point-process.md), item 124).**
**A4. Score as a point process rather than as a window classifier.** Model a
conditional intensity over time and space and evaluate by held-out log-likelihood
over events. The unit of evidence becomes the *event* — 13 in the week held out
in [log item 109](findings-log.md) — instead of the label transition. This is
the standard formulation in operational seismology and it is the cleanest exit
from the transition-count trap. Caveat: the largest change on this list; new
evaluation code, new null, and the fixed-cell contract retires with it.

**A5. Archival backfill. Attempted 2026-08-27; the VLF route is closed**
([log item 111](findings-log.md)). `abelian.org` no longer resolves —
`SERVFAIL` with no NS records from a public resolver, against `NOERROR` for
`vlf.it` — so both the `retrieve.php` archive and the `vlf15` raw stream are
gone with the domain. `www.vlf.it`, which is where the live captures actually
come from, serves current images only and has directory listing disabled. The
astronomy half needed no work at all: `gfz_kp_ap.csv` already holds 276,576 rows
back to **1932** and `f107_daily.csv` 23,883 rows back to **2004**, so the
"archival access unconfirmed" note this item was based on was stale. Astronomy
alone cannot extend the record, since every anchor needs a VLF capture.
**The only remaining route to historical VLF is the operator** — see the email
below, which this now shares a purpose with.

### B. Make a signal findable if there is one

**B1. Regress out the known drivers and model the residual.** VLF amplitude is
dominated by diurnal, seasonal, solar (`F10.7`) and geomagnetic (`Kp`, `Dst`)
terms. Fit those first, model what is left. This also dissolves the date-proxy
problem: astronomy stops being a classifier input, where five channels correlate
above `0.6` with anchor index, and becomes a nuisance regressor, where that
correlation is exactly what you want it to have
([Astronomy Alignment](astronomy-alignment.md)).

**B2. Compute the observables the literature actually claims, not a generic
anomaly score.** The published candidates are terminator-time shift — the timing
of the sunrise and sunset minima on a named transmitter-to-receiver path —
nighttime amplitude fluctuation, and trend residual. All three are path-specific.
The current pipeline scores whole-frame anomaly, which is not the same quantity.
Caveat: requires identifying which spectrogram column belongs to which
transmitter.
**Partly done 2026-12-20 ([log item 122](findings-log.md)).** The Cumiana panel
(1–15 kHz) contains no transmitter, so the path-specific version is blocked on a
receiver that logs ICV, GQD or NSY amplitude. Natural-noise proxies are built
and in the weekly job: dawn/dusk shift, night level and night fluctuation. See
[VLF Ionosphere Observables](vlf-ionosphere-observables.md).

**B3. Move from rendered JPGs to raw samples. Blocked as of 2026-08-27** — the
`vlf15` Ogg stream was hosted on `abelian.org`, which no longer exists
([log item 111](findings-log.md)). The reasoning still holds: palette-quantized
pixels are the reason the record is split into eras at all, and raw samples
would stop that mechanism for everything captured after. There is simply no
endpoint to get them from. Reopening this needs the operator, or new hardware
(B4).

**B4. Add a second receiver.** One station cannot separate a local RFI change
from an ionospheric one, and it has no spatial resolution at all — the fixed-cell
target asks a single-point sensor to say *where*. Two separated receivers permit
common-mode rejection. Caveat: outside this repository, and dependent on another
operator or on new hardware.

### C. Make an eventual result believable

**C1. Add ETAS as the baseline.** There is no ETAS or Omori model anywhere in
the repository. The controls in use are historical rate and climatology; the
field-standard bar is aftershock clustering. The transfer trial already loses to
a historical-rate control (`0.671167` against `0.69222`), so ETAS is a harder
bar — but it is the bar a result would have to clear to mean anything. The
stronger variant: make the **ETAS residual** the target, so trivially
predictable clustering is removed and VLF is asked only about what ETAS cannot
do.

**C2. Report seed ensembles with an interval. Done 2026-09-04, and it
retired three earlier numbers.** `run-cross-region-generative-smoke.sh` now
takes `SEEDS` and defaults to five; the evaluator already looped over `--seed`,
so this cost nothing but run time. Five seeds on identical data spread
`0.475160` to `0.541439` — mean `0.507415`, 95% CI **`0.4772` to `0.5376`**,
which contains chance. The single-seed values reported in items 107, 109 and 110
(`0.513960`, `0.500000`, `0.502434`) all sit between the 40th and 60th
percentile of that spread ([log item 112](findings-log.md)). **A single-seed
transformer score on this data is not a result**, and two of the three had been
written up as though it were.

**C3. Satisfied (item 123):** the registered claim uses a ridge Poisson GLM head.
**C3. Shrink the model that makes the claim.** At tens of transitions a
transformer cannot be justified on evidence. A logistic model or gradient-boosted
trees over a handful of B1 and B2 features would score no worse and would fail
interpretably. Keep the transformer for representation learning; put a small
model on the head of anything reported.

**C4. Pretrain on the unlabeled stream with a forecasting objective.** Labels are
the scarce resource; VLF frames are not. Next-interval spectrum prediction, or
contrastive matching across time, uses the entire record regardless of event
supply. Caveat: representation quality cannot be checked without labels, so this
improves the odds without producing a result.

**C5. Done 2026-12-20: [Pre-registration](pre-registration.md), log item 123.**
Run `scripts/run-preregistered-test.sh` on or after 2027-02-16 and report the
verdict as it comes out.
**C5. Pre-register before the transitions accrue.** There will be one first look
at a low-hundreds transition count, and every design, threshold and ablation
choice made after seeing it spends the claim. Write the design, metric, null and
decision rule down now, and record how many variants have already been tried.

## The blocking constraint

**Held-out label variation, not features, model capacity, or compute.**

The fixed-cell target uses 30-minute anchors against a multi-day horizon, so
consecutive target windows for one cell overlap by more than 99% and the rows
inside a cell are near-copies. The honest sample size is the number of times a
cell's label *changes* between consecutive anchors, and every report now prints
that count before any score
([log item 103](findings-log.md), [Target Design](target-design.md)).

**2026-12-20: the record restarted.** The collector's disk failed and every
Cumiana capture from 2026-06-28 to the failure is gone, `era_3` with it
([log item 115](findings-log.md)). The new captures carry a third colour scale
(`+8.42 dB` against `era_3`), so the only usable era is **`era_4`, from
`2026-12-12T17:45:00Z`**, and its count starts from zero. The `era_3` figures
below are history and cannot be re-run.

| Partition | Transitions | Status |
| --- | --- | --- |
| `era_4` (from 2026-12-12), 1-day / `M≥1.5`, held out (2026-12-20) | **10** (48 full-record, 8 of 19 cells two-class) | the only live era |
| `era_3`, 1-day / `M≥1.5`, held out (2026-09-04) | 41 | lost, not reproducible |
| `era_3`, full record (2026-10-07) | 407 | lost, not reproducible |

No modality can be tested until the held-out count reaches the low hundreds
inside a single era. Era boundaries come from palette changes, which so far have
both happened during collector outages
([Cumiana Colour-Scale Change](vlf-palette-shift.md)).

**How much calendar time.** `era_3` delivered about `1.1`–`1.25` held-out
transitions per day under the 1-day / `M≥1.5` design. At that rate, counting from
2026-12-12, 100 held-out transitions arrive around **March 2027** and 200 around
**June 2027**, provided `era_4` stays unbroken. Options A3 and A4 change the unit
of evidence and are the way to shorten this.

## Now

0. **Score the frozen December 29 seismic forecast** once INGV covers
   December 30 12:00 UTC including the reporting buffer. Follow the [daily cycle](etas-baseline.md#seismic-only-daily-cycle).
   Accumulate non-overlapping days and compare deviance with both baselines.
   Rebuild older ETAS count comparisons before quoting them (finding 125).
   **Compare ETAS with recent activity** on paired daily forecasts (finding 129).
   Check mean count bias as well as deviance. The [land and sea experiment](etas-baseline.md#matched-land-and-sea-scores)
   found no clear advantage over recent activity. Keep the 19-cell series
   fixed. The 14:00 UTC user timer is enabled (finding 130). Verify the December 29 score after the December 30 run (finding 136).
   **B1 done 2026-12-20** ([log item 120](findings-log.md)). Residualized
   embeddings are the VLF figure to quote. On `era_4`, nothing specific to VLF
   remains once hour and space weather are fitted out.
1. **Keep collecting, and keep a second copy.** `elfquake-prospective.timer`
   every 30 minutes for VLF and INGV, `elfquake-space-weather.timer` daily.
   `elfquake-backup.timer` copies `data/raw` nightly to `/backup/elfquake`
   (ORICO disk, installed 2026-12-20, Japan excluded as re-fetchable). Check
   `/backup/elfquake/elfquake-raw.last-backup` after each refresh
   ([Development Environment](development-environment.md)). An off-site copy
   is still open.
2. **Write to the Cumiana operator.** (a) Did receiver gain or display range
   change around 2026-07-06 to 07-11 and again between 2026-10-10 and 12-12?
   (b) Does any archive of past spectrograms exist, in particular for
   July–December 2026? This is now the only route back to the lost record.
   (c) Are raw samples available in any form (B3)?
3. **Re-run `./scripts/diagnose-vlf-palette-shift.sh` after each capture
   refresh.** Another palette variant would split `era_4`.
4. **Use the GPU on label-free work while `era_4` accrues** (next section). None
   of it can produce a result on its own; it prepares the encoder that the first
   adequately powered evaluation will use.
5. **Keep the [Moshiri training credit](vlf-japan-isee.md#training-credit)**
   with joint encoder outputs. After seven more days of stable captures, repeat
   the [frozen replay](vlf-tile-pretraining.md#later-cumiana-captures) with
   `--after 2026-12-30T08:15:00Z`. Compare tuned frequency-row UTC-hour R²
   with the tuned spectrum and check whether the paired gain persists across
   days. The first 44 tiles gave an inconclusive gain (finding 137).
6. **Read `data/derived/reports/weekly/summary.tsv` each Monday.** The
   `elfquake-weekly-evaluation.timer` writes it ([log item 121](findings-log.md)).
   Read the series, not one line: the raw embedding increment went from `+0.0124`
   to `+0.0023` across one refresh. The day-aligned null cannot reject anything
   until `era_4` is about 20 days old (around 2026-12-31).
7. **Re-run the fixed-cell evaluation through the
   `elfquake-fixed-cell-evaluation` skill when `era_4` reaches held-out
   transitions in the low hundreds** — and not before.

## GPU work (RTX 5070, 12 GB, from 2026-12-20)

The GPU does not move the blocking constraint. It makes the label-free routes
cheap. In order:

1. **Environment. Done 2026-12-20:** CUDA PyTorch 2.14.1, device chosen at run
   time, CPU fallback.
2. **C4 tile encoder. First runs done 2026-12-20**
   ([log item 116](findings-log.md)). The apparent benefit of joint
   training reversed at equal optimizer updates on the December 29 split,
   and neither encoder beat the spectrum on the hour probe (item 135).
   Keep the registered evaluation unchanged.
3. **Re-run after each week of `era_4`.** `SOURCES="cumiana japan"
   POSITION=rope ./scripts/run-vlf-tile-pretraining.sh`. Read
   `skill_vs_best_cheap_by_source.cumiana`, never the pooled figure.
4. **B1 and B2: done 2026-12-20** (log items 120, 122). Quote residualized
   embeddings. Per-transmitter terminator times need a transmitter receiver;
   the natural-noise proxies are in the weekly job. Keep the head small (C3).
5. **Cheap rigour.** Seed ensembles of 20 or more, and circular-shift nulls with
   hundreds of draws.

**How to read it.** An embedding is better only if the small downstream model,
on held-out `era_4` data with matched seeds, beats the summary-statistic
features. The transition count is printed first, as for every score.

## After each data refresh

Run these, and read the caveat attached to each.

| Command | Caveat |
| --- | --- |
| `./scripts/run-real-transfer-trial.sh` | Seismic-history baseline; VLF and astronomy enter as missing masks. Currently `0.671167` against a `0.69222` historical-rate control — below its own control. |
| `./scripts/evaluate-italy-spatial-baseline.sh` | Set `STRATIFY_FIELD=target_cell_id`. Pools both capture eras, so its VLF features are not on one scale; cite the per-era numbers instead. |
| `ERA_START=2026-07-28T08:51:25Z ./scripts/count-label-transitions.sh <labeled.csv>` | The count that must precede any score. `refresh-prospective-labels.sh` now prints it for both designs at the end of every refresh. |
| `./scripts/report-italy-data-coverage.sh` | Warns if the anomaly scores predate the catalog. |
| `./scripts/run-transfer-experiments.sh` | Compares historical rate, real-only init, synthetic transfer, and rolling-origin folds. |

A script that reads a derived model artifact now checks its age against the
event catalog first ([Input Freshness](input-freshness.md)). **A score that
reproduces to six decimal places across a refresh is a staleness signal, not a
stability result.**

`refresh-prospective-labels.sh` now also builds both spatial labeled tables.
Until 2026-09-04 it built neither, so the table every fixed-cell evaluation
reads was 13 days stale while a guard watched it — a guard on a file nothing
writes only reports the decay it cannot prevent
([log item 113](findings-log.md)).

**Also run `systemctl list-units --all | grep elfquake`.** On 2026-08-27 two of
the three timer-driven collectors were sitting in `failed` state and neither had
surfaced anywhere — not in the docs, not in the freshness guard, not in any
evaluation. The guard compares derived artifacts against the event catalog; it
cannot see a collector that stopped, because the file it would check is the one
that stopped being written ([log item 111](findings-log.md)).

## Rules for reading any result

* **Print the transition count before the score.** A balanced accuracy without
  it is not interpretable. `./scripts/count-label-transitions.sh` prints it, and
  the refresh runs it automatically.
* **Never quote a single-seed transformer score.** Five seeds on identical data
  spread `0.475160` to `0.541439`. Three numbers written up as results in this
  log — `0.513960`, `0.500000`, `0.502434` — were draws from that one spread
  ([log item 112](findings-log.md)). Run `SEEDS`, report the mean and interval.
* **Name the climatology pool alongside the distance.** The same coordinate
  result scored `57.8%` against a target-matched `M≥1.5` pool and `73.7%`
  against the deeper `M≥2.0` history. The pool is part of the number.
* **Use the circular-shift null, not a timestamp shuffle.** The shuffle carries
  up to a hundred times the evidence of the run it is meant to control and is
  not a null ([Within-Cell Null Control](shift-control.md)).
* **Check the coordinate control.** Removing the two cell-coordinate columns has
  so far collapsed the fixed-cell model to exactly `0.5`, which means the score
  was per-cell base rate.
* **Check astronomy channels for date proxying.** Five of them correlate above
  `0.6` with the anchor index over the current record, so under a time-based
  split they approximate an indicator for which side of the split a row is on
  ([Astronomy Alignment](astronomy-alignment.md)).
* **Do not pool capture eras** for anything derived from Cumiana pixel colour.
* **Time-based validation only.** Training data must precede validation data.
* **Hour of day goes in the baseline.** The tile embeddings encode it, and it
  was two-thirds of the first apparent VLF gain on counts
  ([log item 118](findings-log.md)). A VLF claim must also clear the
  day-aligned null, which needs about 20 days of record to be able to reject.

## Held open, no action available

* **Per-cell rate residual and single-regional-target designs.** Two candidate
  replacements for the fixed-cell contract. Both need enough label variation to
  tell them apart, so neither can be tested yet
  ([log item 103](findings-log.md)).
* **Japan cross-region training.** 9 VLF-observed windows against 124 missing.
  Interface checks pass; there is nothing to train on. Research-use-only terms
  apply to all ISEE data.
* **Synthetic precursor search.** Delayed-failure damage, two-stage maturation,
  per-receiver readouts, and a bounded stress reservoir have each failed their
  causal confirmation gates. Do not tune scalar parameters further without a
  stronger mechanism ([log items 55-62](findings-log.md)).

## Where things are written up

| Concern | Document |
| --- | --- |
| The numbered record | [Findings and Decisions Log](findings-log.md) |
| Target contract and evidence counting | [Target Design](target-design.md) |
| The matched null control | [Within-Cell Null Control](shift-control.md) |
| Capture-era split and the dB step | [Cumiana Colour-Scale Change](vlf-palette-shift.md), [Capture-Era Shift](capture-era-shift.md) |
| Astronomy channels and alignment | [Astronomy Alignment](astronomy-alignment.md) |
| Stale-input defects and the guard | [Input Freshness](input-freshness.md) |
| Mistakes and their prevention | `MISTAKES.md` |
