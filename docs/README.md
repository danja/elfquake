# Documentation Index

Use this as the master directory map for the `docs/` folder. Prefer updating an existing document in the appropriate group before creating a new one.

---

## 1. Project Entry Points
*   **[Overview](overview.md)**: Project scope, development phases, and system architecture boundaries.
*   **[Next Actions](next-actions.md)**: The immediate work queue, the blocking constraint, and the rules for reading a result.
*   **[Findings and Decisions Log](findings-log.md)**: The numbered record of what has been tried and what it found. Items are cited by number across the docs and are never renumbered.
*   **[Analysis Report](report.md)**: Current analysis status, experimental outcomes, and caveat logs.
*   **[Command Steps](steps.md)**: Full runnable command reference for pipelines, features, and model workflows.
*   **[Development Environment](development-environment.md)**: Local Python virtual environment setup, systemd production timer install, and deployment checklist.
*   **[Processing Graph](processing-graph.md)**: Diagram of the source-to-model data flow for synthetic and real paths.

---

## 2. Data Sources and Normalization
*   **[Source Inventory and Onboarding](source-inventory.md)**: Directory of Italy-relevant data endpoints, licensing terms, and onboarding checklist.
*   **[VLF Radio Feasibility](vlf-feasibility.md)**: Findings, endpoints, capture manifests, storage rules, and image/audio extraction details for Cumiana and Abelian VLF data.
*   **[Astronomical and Geomagnetic Feasibility](astronomical-feasibility.md)**: Solar cycle, lunar phase, and Kp/ap planetary index archives and live feeds.
*   **[Event Schema](event-schema.md)**: Specifications and fields for normalized earthquake events.
*   **[Source Data Normalization](normalization.md)**: Rules, schemas, and commands to convert raw INGV and space-weather files into normalized tables.

---

## 3. Modeling and Evaluation
*   **[Modeling and Evaluation Strategy](modeling-strategy.md)**: Principles, dynamic target labeling, model readiness checks, validation splits, and metrics.
*   **[Baseline Targets](baseline-targets.md)**: Reference targets, metrics, and chronological split rules for the naive historical-rate baseline.
*   **[Forecast Interface](forecast-interface.md)**: Stable weekly event-list input/output contract for trial and future learned scorers.
*   **[Success Criteria](success-criteria.md)**: Staged pass/fail criteria for scaffold, synthetic utility, real readiness, and prediction claims.
*   **[Model Candidates](model-candidates.md)**: Tabular, GRU, and Transformer neural candidate architectures.
*   **[Model Interface Shape](model-interface-shape.md)**: Tensor layouts, mask configurations, and dataset constraints.
*   **[Model Comparison](model-comparison.md)**: Diagnostic comparisons of baselines against synthetic/real sequence model runs.
*   **[Model Scaling Requirements](model-scaling-requirements.md)**: CPU limits, neural parameters, and sequence scaling constraints (written before the GPU, 2026-12-20).
*   **[VLF Tile Pretraining](vlf-tile-pretraining.md)**: Label-free GPU encoder on Cumiana and ISEE spectrogram tiles; learned vs RoPE positions.
*   **[Count Target](count-target.md)**: 1-day count scoring, nested Poisson baselines, B1 driver residualization, and the two VLF nulls.
*   **[ETAS Baseline](etas-baseline.md)**: Space-time ETAS fit and its catalog-only validation against cell rates.
*   **[ETAS on the Long Catalog](etas-long-catalog.md)**: Sparse fit from 2005, rolling yearly tests, M4+ forecast skill and its limits.
*   **[ETAS in Large Sequences](etas-sequences.md)**: Corrections for missing events and sequence productivity, and the live forecast series.
*   **[Simulated Aftershock Cascades](etas-simulation.md)**: Why simulation was not adopted, and count ranges after an M5+.
*   **[Forecasts After an M5+](etas-after-shock.md)**: The live series issued 3 hours after a large shock.
*   **[The Chance of Another M4+](etas-shock-chance.md)**: ETAS chances after an M4+ hold up from 1997 to 2026, and the live series that issues them.
*   **[The Chance of Shaking at a Place](shaking-chance.md)**: ETAS and a ground-motion formula, tested at strong-motion stations after an M4+.
*   **[A Weekly Chance of Shaking Everywhere](weekly-shaking.md)**: the same chance for every station and week. It works overall, with weak evidence in quiet periods. Includes the live series.
*   **[Would the Shaking Chances Have Helped?](shaking-lookback.md)**: a look back at acting on them. Useful within a sequence, with almost no notice of a first shock.
*   **[The Start of a Sequence](sequence-start.md)**: whether the first 3 hours show that something as large or larger will follow. They do not.
*   **[Where Sequences Start](start-places.md)**: whether old earthquakes and mapped faults improve the long-term map. They do not.
*   **[Older Earthquakes in the ETAS Background](etas-places.md)**: whether the catalog from 1985 to 2004 improves the live model. It does not.
*   **[A Neural Correction to ETAS](etas-neural.md)**: A network finds nothing in the catalog that ETAS misses.
*   **[Small Events as Triggers](etas-small-events.md)**: INGV's M2.0 to 2.4 events improve 1-day forecasts slightly.
*   **[Earthquake Depth in ETAS](etas-depth.md)**: Deep earthquakes trigger nothing, but adding this helps too little to adopt.
*   **[Pre-registration v1](pre-registration.md)**: Withdrawn. The first design, test window (2027-01-15 to 02-14) and decision rule for the `era_4` VLF test.
*   **[Pre-registration v2](pre-registration-v2.md)**: The registered `era_4` VLF test, with ETAS as the baseline and a stated power.
*   **[Point-Process Scoring](point-process.md)**: A4: VLF as a modulation of the ETAS background, scored by held-out log-likelihood per event.
*   **[VLF Ionosphere Observables](vlf-ionosphere-observables.md)**: B2: why no transmitter path exists in the record, and the natural-noise dawn/dusk and night-level proxies used instead.

---

## 4. Simulation
*   **[Sandpile Simulation](sandpile-simulation.md)**: Sandpile model design (Numba CPU kernels), terrain structures, sensors, and avalanche features.
*   **[Simulation Time Scale](simulation-time-scale.md)**: Time step to physical UTC mapping rules.
*   **[Signal Shape Comparison](signal-shape-comparison.md)**: Visual diagnostics comparing simulated piezo features against VLF shapes.

---

## 5. Operations
*   **[Prospective Labeling](prospective-labeling.md)**: Procedure and scheduling for label rollover checks and prospective table refreshes.
*   **[Development Environment](development-environment.md)**: venv, GPU requirements, systemd units, nightly raw-data backup, and the weekly evaluation timer.

---

## 6. Archived Documents
Stale logs, early planning checklists, and redundant summaries have been relocated to the **[archive/](archive/)** directory:
*   `archive/acquisition-smoke-run.md`: First live captures test summary.
*   `archive/archive-normalization.md`: Specific normalizer notes.
*   `archive/backfill-planning.md`: Long-run pull planning.
*   `archive/baseline-input.md`: Stale baseline schema rules.
*   `archive/baseline-run-smoke.md`: First baseline trial output.
*   `archive/batch-run-2026-06-29.md`: Ingest log from June 2026.
*   `archive/connector-notes.md`: Tested endpoint queries and failures.
*   `archive/data-acquisition-code.md`: Early Python CLI command references.
*   `archive/data-sources.md`: Checklist of candidate datasets.
*   `archive/derived-datasets.md`: Inventory of derived files.
*   `archive/design-matrix.md`: Legacy table specifications.
*   `archive/exploratory-report-smoke.md`: First usability counts.
*   `archive/feature-extraction.md`: Early visual feature extraction stubs.
*   `archive/initial-model-trials.md`: Early ablation scores on tiny samples.
*   `archive/model-readiness.md`: Old class balance logs.
*   `archive/model-targets.md`: Archive target guidelines.
*   `archive/multimodal-smoke-row.md`: Single-row test schematic.
*   `archive/noaa-archive-feasibility.md`: Early NOAA archive assessments.
*   `archive/pre-real-data-checklist.md`: Old deployment prep checklist.
*   `archive/roadmap.md`: Early roadmap layout.
*   `archive/smoke-dataset.md`: First INGV text pull details.
*   `archive/system-architecture.md`: Pipeline boundaries.
*   `archive/systemd-service.md`: Linux service install guides.
*   `archive/target-labeling.md`: Dynamic labeling parameters.
*   `archive/training-windows.md`: Legacy 7-day window details.
*   `archive/vlf-abelian.md`: Incomplete Abelian Natural Radio details.
*   `archive/vlf-capture-manifest.md`: Cumiana polling manifests.
*   `archive/vlf-coverage.md`: Multi-step feature table details.
*   `archive/vlf-cumiana-live.md`: Live image endpoints reference.
