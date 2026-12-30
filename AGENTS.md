# AGENTS.md

Guidance for agents working in this repository.

## General

The language used will be plain technical English.

Log mistakes in MISTAKES.md (what happened, root cause, prevention).

## Project Scope

ELFQuake is aresearch project for testing whether seismic, VLF radio, and astronomical data contain useful earthquake-related signals.

The central hypothesis is that VLF radio data may augment seismic data enough to make useful predictive models possible.

Do not claim earthquake prediction capability unless it is demonstrated against reproducible baselines and held-out data.

## Current Priority

Prioritize feasibility and reproducibility:

1. Verify VLF and astronomical data access, licensing, timestamps, and station/source metadata.
2. Keep the seismic smoke pipeline reproducible.
3. Define multimodal time-window alignment.
4. Compare seismic-only baselines against multimodal variants.
5. Use ablations to measure whether VLF or astronomical features add value.

## Documentation

Keep docs concise and modular. Prefer one document per concern under `docs/`.

Start with:

* `docs/overview.md`
* `docs/source-inventory.md`
* `docs/multimodal-feasibility.md`
* `docs/event-schema.md`
* `docs/sample-dataset.md`
* `docs/exploratory-report.md`
* `docs/baseline-targets.md`
* `docs/next-actions.md`
* `docs/findings-log.md`

Update `docs/next-actions.md` whenever completing or changing the immediate work queue. Keep it a queue: what to do next, the constraint that blocks it, and how to read a result.

Record findings in `docs/findings-log.md`, appending a new numbered item. **Never renumber an item** — they are cited by number from the docs, the skills, and `MISTAKES.md`. Mark a wrong or superseded item in place with a pointer to whatever replaced it.

The repository site is https://github.com/danja/elfquake. The public site is built with MkDocs Material. Keep stable technical pages in the curated navigation, put dated journal updates under `docs/blog/posts/`, and exclude generated datasets from site navigation. Preserve research-use restrictions and prediction disclaimers in public pages.

## Repo-local Skills

Use `.codex/skills/` for concise workflow skills that capture repeatable repository operations. Prefer skills for scripted data refresh, simulation, and model-training workflows so future agents can run commands in the expected order without rediscovery.

## Data Rules

* Keep earthquake targets and evaluation Italy-scoped. Japan data may be used for scientific research training with source credit. For Moshiri VLF, preserve the dataset citation and publication contact requirement in `docs/vlf-japan-isee.md`.
* Store raw source records unchanged before normalization.
* Normalize timestamps to UTC.
* Preserve source identifiers, source URIs, and uncertainty fields.
* Preserve modality provenance for seismic, VLF, and astronomical features.
* Keep source connectors separate from normalization, feature generation, modeling, and evaluation.

## Source Validation

Mark a source usable only after a reproducible sample pull works.

For INGV, prefer the public FDSN event service documented in `docs/source-inventory.md`. Some query variants may fail; record the exact working request shape before relying on it.

For VLF, Cumiana live JPG spectrograms are the first confirmed usable capture candidate. Abelian Cumiana `vlf15` live Ogg audio and `retrieve.php` archive requests are raw-sample candidates, but use requires a reproducible nonempty pull.

For astronomical and geomagnetic data, NOAA SWPC live JSON and USNO moon phase JSON are confirmed candidates. Confirm archival access before using them for historical backtests.

## Modeling Rules

Start with naive and historical-rate seismic baselines, then compare against multimodal models. While supervised real VLF labels are one-class or sparse, use self-supervised real VLF representation learning as the default model-development path.

Do not claim value from VLF or astronomical features without ablation tests on held-out data.

Use time-based validation first. Training data must occur before validation data.

Supervised synthetic pretraining and synthetic-to-real diagnostics are useful engineering checks, but the preferred long-term route is label-free real VLF pretraining followed by supervised fine-tuning only after real target labels contain both classes.

## Python Environment

Ubuntu may block user-level `pip` installs through PEP 668. Use a project virtual environment for non-apt Python packages.

Recommended setup:

```sh
python3 -m venv .venv
. .venv/bin/activate
pip install -r requirements-optional.txt
```

If repairing an existing venv after NumPy was upgraded too far for Numba, reinstall with the same constraint:

```sh
pip install --upgrade --force-reinstall --no-cache-dir -r requirements-optional.txt
```

Numba requires `numpy<2.5`; do not let `pip` upgrade NumPy to `2.5.x` until Numba support catches up.

Run project commands with the venv activated when using optional simulation or visualization dependencies.

PyTorch with CUDA is installed in the venv (RTX 5070, 12 GB; see `requirements-gpu.txt`). Choose the device at run time (`cuda` when available, else `cpu`) and keep every path runnable on CPU. Preserve swappable model backends.

## Simulation Environment

The system has a CUDA GPU (RTX 5070, 12 GB). Sandpile simulation stays on Numba CPU kernels unless the synthetic route reopens (log items 55-62); smoke tests must still pass on CPU. Do not add GPU-only dependencies without a CPU fallback.

## Simulation Code Practices

Keep simulation extensions modular:

* Put new simulated modalities or sensor families in their own `src/elfquake/sim/` module.
* Keep source loading, state evolution, sensors, visualization, and reporting separate.
* Write separate CSV outputs for distinct modalities instead of overloading existing sensor tables.
* Preserve timing semantics: precursor channels must be sampled before relaxation/toppling; seismic-like avalanche outputs are sampled after relaxation.
* Keep deterministic seeds stable. Optional sensors should not change the core sandpile trajectory.
