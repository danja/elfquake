---
hide:
  - navigation
  - toc
---

# ELFQuake

ELFQuake is a research project testing whether seismic, natural VLF radio, and astronomical data can be aligned into useful multimodal earthquake-modeling experiments.

* [README : English](https://github.com/danja/elfquake/blob/main/README.md)
* [README : italiano](https://github.com/danja/elfquake/blob/main/README.it.md)
* [日本語版](https://github.com/danja/elfquake/blob/main/README.jp.md)

## Current status

The project has a reproducible pipeline covering acquisition, normalization, synthetic avalanche simulation, multimodal windows, GPU self-supervised VLF representation learning, count-target scoring against an ETAS baseline, and chronological held-out evaluation. **No earthquake prediction capability is currently demonstrated.**

The live VLF record restarted on 2026-12-12 after a disk failure, as a new capture era. A weekly job re-evaluates it; see the [journal](blog/index.md).

The central research question is whether VLF observations add information beyond seismic history. That question remains open because the real VLF record is still short and sparsely aligned with both positive and negative seismic outcomes.

[Read the current status](status.md){ .md-button .md-button--primary }
[Read the journal](blog/index.md){ .md-button }

## Explore

- [Research overview](overview.md)
- [Latest report](report.md)
- [Data sources](source-inventory.md)
- [Earlier model experiments](model-candidates.md)
- [Simulation](sandpile-simulation.md)
- [Reproducible steps](steps.md)
- [How you can help](help.md)

![Cross-region smoke-test map](images/cross-region-generative-smoke.png)

This map is an engineering visualization of a held-out experiment, not a forecast.
