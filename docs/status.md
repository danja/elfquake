# Status

ELFQuake is a reproducible research pipeline, not a validated prediction system. **No earthquake prediction capability is demonstrated.**

**Data.** The Italy track collects INGV seismic events, live Cumiana VLF spectrograms every 30 minutes, and geomagnetic and solar indices. The Cumiana record restarted on 2026-12-12 after a disk failure, with a new receiver colour scale (`era_4`). Raw data is now copied nightly to a second disk. The Japan track (ISEE Moshiri, research use only) supplies unlabeled spectra for pretraining.

**Method.** Targets are 1-day `M≥1.5` event counts in 19 fixed cells, scored by Poisson deviance on held-out time ([Count Target](count-target.md)). VLF must improve on recent cell counts plus hour of day plus an ETAS forecast ([ETAS Baseline](etas-baseline.md)), after hour and space weather are fitted out of it. It must also beat circular-shift and day-aligned nulls. The VLF encoder is a GPU-trained masked-patch transformer ([VLF Tile Pretraining](vlf-tile-pretraining.md)).

**Result so far.** On `era_4`, VLF adds nothing distinguishable from the nulls. The record is too short for the day-aligned null to reject anything before early January 2027. A weekly job appends one line of results; read the series, not a single line.

See [next actions](next-actions.md), the [findings log](findings-log.md) and the [journal](blog/index.md).
