---
date: 2026-12-20
categories:
  - Status
  - Data
  - Modeling
  - Italy
---

# Six months lost, a GPU gained, and a count target

ELFQuake does not predict earthquakes. Nothing below changes that.

## Where things stand

**The record restarted.** The collector machine's data disk failed in late
2026. It held the only copy of every Cumiana capture from 2026-06-28 onward, and
the Cumiana site serves current images only, so those images are gone
([log item 115](../../findings-log.md)). Collection resumed on a new machine on
2026-12-12, and the receiver's colour scale had changed again during the outage
(`+8.42 dB`). The live record is therefore a new era, `era_4`, starting from zero.
A nightly append-only backup of `data/raw` to a second disk now runs, and the
missing second copy is recorded in `MISTAKES.md`.

**A GPU arrived** (RTX 5070, 12 GB). It does not touch the real constraint,
which is the number of held-out label changes. It does make label-free work
cheap, and that is where it went:

* A **spectrogram encoder** trained by masked-patch reconstruction on 373
  Cumiana tiles and 2,007 tiles from ISEE's Moshiri station
  ([VLF Tile Pretraining](../../vlf-tile-pretraining.md)). With rotary (RoPE)
  positions, it beats every cheap fill on Cumiana held-out tiles; learned
  positions do not. The first result was four times too good: broadband sferics
  make frequency interpolation a strong baseline, and the comparison only meant
  something once that baseline was included. Pretraining on Japan lifts Cumiana
  skill from `0.11` to `0.27` ([items 116–117](../../findings-log.md)).
* A **count target** (A3) that scores Poisson deviance instead of binary flips
  ([Count Target](../../count-target.md)). It doubles the evidence unit: 20
  held-out count changes against 10 flips. Aftershock clustering plus hour of day
  clearly predicts counts. VLF embeddings add a small, consistent `+0.0097`
  that is **not significant**. Before hour of day went into the baseline, that
  increment looked three times larger
  ([item 118](../../findings-log.md)).

## Where this is going

1. **C1: an ETAS baseline (next, starting now).** Clustering is currently
   three crude recent-count terms. ETAS, the standard aftershock model in
   seismology, is the bar any VLF claim must eventually clear. The `M≥1.5`
   catalog back to June is enough to fit it without waiting for `era_4`.
2. **Re-read the count target around 2026-12-31**, when `era_4` passes about 20
   days. Before then, the day-aligned null, which keeps VLF's time of day intact,
   has too few shifts to reject anything.
3. **Write to the Cumiana operator.** An archive covering July–December 2026 is
   the only route back to the lost record.
4. **Keep collecting.** Calendar time in one unbroken era is still the main
   lever.

## Later the same day

* **ETAS is in** ([ETAS Baseline](../../etas-baseline.md)). On months of
  catalog it beats stationary cell rates by 0.08–0.093 deviance per cell-day (corrected December 28), a
  gain whose interval excludes zero. On `era_4` it does not yet improve on
  recent counts plus hour.
* **B1 removes the rest.** With hour of day, Kp, Dst and F10.7 fitted out of the
  VLF embeddings, what was left of the VLF increment falls inside both nulls
  ([Count Target](../../count-target.md)).
* **A weekly job now runs everything** and appends one line to a summary file.
  Its first run moved the raw embedding increment from `+0.0124` to `+0.0023`
  across a single refresh: a reminder to read the series, not a line.
* **Next: B2,** the path-specific observables the VLF literature actually
  claims (terminator times and night-time amplitude on named transmitter
  paths), in place of a generic embedding.
