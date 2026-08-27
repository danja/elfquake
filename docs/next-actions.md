# Next Actions

What to do next, and why. The record of what has already been tried and what it
found is in [Findings and Decisions Log](findings-log.md), whose numbered items
are cited from here and from the rest of the documentation.

Nothing in this project has demonstrated earthquake prediction. Every entry
below is either a measurement to make or a constraint that stops one from being
made.

## Options that could improve the odds

Candidates, not commitments. None of them has been tried, none is scheduled,
and the ordering is by expected effect on the blocking constraint below rather
than by effort. Tier A buys evidence without waiting for calendar time; tier B
makes a signal findable if one exists; tier C makes any eventual result
believable. **Tier C changes no score. It changes whether a score can be
reported as a finding**, and on this record that is worth as much as the rest.

### A. Buy evidence without waiting

**A1. Point the model path at the target design already measured as better.**
`scripts/build-common-transformer-fixture.sh:47` reads the 7-day / M≥2.5 table.
The 1-day / M≥2.0 table recommended by [log item 103](findings-log.md) was built
in August to scoped `*.h1m20.*` paths and never wired into the transformer or
transfer-trial path. In `era_3` it carries **19** held-out transitions against
the **5** the last cross-region run used
([log item 109](findings-log.md), [Target Design](target-design.md)).
Cost: rebuild the stale `h1m20` table and change one input path.
Caveat: 19 is four times 5 and still a fifth of what a claim needs.

**A2. Establish the real magnitude of completeness.** `M≥2.0` is treated as the
catalog floor, but it is the connector default (`src/elfquake/connectors/ingv.py:27`),
not a measured completeness threshold. If the INGV FDSN service serves below it
and Italian `Mc` sits nearer `1.5`, Gutenberg-Richter puts roughly three times
the events per magnitude unit into the label, and event supply is what every
target design is starved of. Cost: one catalog pull and a frequency-magnitude
fit. Caveat: below `Mc` the catalog is incomplete in a way that varies by region
and by year, which would write detection-network structure straight into the
target.

**A3. Replace the binary label with a count or rate target.** Under a count
target every anchor carries information even when a binary label would not flip,
so the transition count stops being the sample size. Score by Poisson deviance
against the same circular-shift null. Caveat: the base-rate problem returns in a
new costume as "predict the per-cell mean", so it needs its own stratified
control before any number is read.

**A4. Score as a point process rather than as a window classifier.** Model a
conditional intensity over time and space and evaluate by held-out log-likelihood
over events. The unit of evidence becomes the *event* — 13 in the week held out
in [log item 109](findings-log.md) — instead of the label transition. This is
the standard formulation in operational seismology and it is the cleanest exit
from the transition-count trap. Caveat: the largest change on this list; new
evaluation code, new null, and the fixed-cell contract retires with it.

**A5. Push hard on archival backfill.** The constraint is forward calendar time.
An archive converts it into compute. Abelian `retrieve.php` is confirmed as a
form but not as a reproducible nonempty pull, and archival access for the NOAA
and USNO series is still marked unconfirmed in
[Source Inventory](source-inventory.md). Any span that pulls reproducibly adds
history immediately. Caveat: the gain and palette history of an archived record
is unknown, so a backfill probably arrives pre-split into several more capture
eras.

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

**B3. Move from rendered JPGs to raw samples.** Palette-quantized pixels are the
reason the record is split into eras at all. The `vlf15` Ogg stream has real
dynamic range and no palette. Adopting it repairs nothing already captured but
stops the era-split mechanism for everything after. Caveat: same gate as any
source — a reproducible nonempty pull first.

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

**C2. Report seed ensembles with an interval, never a single-seed point score.**
The same configuration produced `0.513960` and then exactly `0.500000` a day
apart ([log item 109](findings-log.md)). Ten seeds and a spread would have
caught that on the first run. Cheap, and it removes a whole class of false
positive.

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

**C5. Pre-register before the transitions accrue.** There will be one first look
at a low-hundreds transition count, and every design, threshold and ablation
choice made after seeing it spends the claim. Write the design, metric, null and
decision rule down now, and record how many variants have already been tried.

## The blocking constraint

**Held-out label variation, not features, model capacity, or CPU time.**

The fixed-cell target uses 30-minute anchors against a multi-day horizon, so
consecutive target windows for one cell overlap by more than 99% and the rows
inside a cell are near-copies. The honest sample size is the number of times a
cell's label *changes* between consecutive anchors, and every report now prints
that count before any score
([log item 103](findings-log.md), [Target Design](target-design.md)).

Current counts, held out:

| Partition | Transitions | Scoreable cells |
| --- | --- | --- |
| `era_0` (2026-06-28 to 2026-07-06) | 1 | 1 of 19 |
| `era_3` (2026-07-28 onward) | 19 | 8 of 19 |
| pooled, 7-day horizon | 5 | 5 of 19 |

At those counts a swing of ten points is noise, and the two capture eras cannot
be pooled because a `17.9 dB` receiver-level step separates them
([log item 96](findings-log.md), [Cumiana Colour-Scale Change](vlf-palette-shift.md)).
No modality can be tested until this number reaches the low hundreds inside a
single era, which is a matter of calendar time.

**How much calendar time.** Measured on 2026-08-22: `era_3` has produced 78
label transitions over its 22.1 labeled days across all 19 cells, or `3.54` per
day, of which the held-out final fifth sees about `0.71` per day. Extrapolating
at that rate:

| Held-out transitions | Reached around |
| --- | --- |
| 100 | 2026-12-14 |
| 200 | 2027-05-04 |

This assumes `era_3` stays unbroken. A collector outage or a third palette
variant starts a new era and resets the count, which is why the palette check
below is run after every refresh rather than occasionally.

## Now

1. **Keep collecting.** `elfquake-prospective.timer` every 30 minutes for VLF
   and INGV, `elfquake-space-weather.timer` daily for the geomagnetic and solar
   archives, `elfquake-japan-vlf.timer` for the research-only Japan track. This
   is the only action that moves the blocking constraint.
2. **Ask the Cumiana operator whether receiver gain changed between 2026-07-06
   and 2026-07-11.** Images alone cannot separate a front-end gain reduction
   from a quieter ionosphere, and this is the only route to settling it
   ([log item 105(c)](findings-log.md)).
3. **Re-run `./scripts/diagnose-vlf-palette-shift.sh` after each capture
   refresh.** A third palette variant would split the record again.
4. **Re-run the fixed-cell evaluation through the
   `elfquake-fixed-cell-evaluation` skill when one era reaches held-out
   transitions in the low hundreds** — and not before. The skill pins the
   as-of and catalog-end stamps so a run is reproducible.

## After each data refresh

Run these, and read the caveat attached to each.

| Command | Caveat |
| --- | --- |
| `./scripts/run-real-transfer-trial.sh` | Seismic-history baseline; VLF and astronomy enter as missing masks. Currently `0.671167` against a `0.69222` historical-rate control — below its own control. |
| `./scripts/evaluate-italy-spatial-baseline.sh` | Set `STRATIFY_FIELD=target_cell_id`. Pools both capture eras, so its VLF features are not on one scale; cite the per-era numbers instead. |
| `./scripts/report-italy-data-coverage.sh` | Warns if the anomaly scores predate the catalog. |
| `./scripts/run-transfer-experiments.sh` | Compares historical rate, real-only init, synthetic transfer, and rolling-origin folds. |

A script that reads a derived model artifact now checks its age against the
event catalog first ([Input Freshness](input-freshness.md)). **A score that
reproduces to six decimal places across a refresh is a staleness signal, not a
stability result.**

## Rules for reading any result

* **Print the transition count before the score.** A balanced accuracy without
  it is not interpretable.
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
