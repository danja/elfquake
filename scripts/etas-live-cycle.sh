#!/usr/bin/env bash
# Score closed windows and issue tomorrow's sequence-aware ETAS forecasts
# (docs/etas-sequences.md). Called by scripts/seismic-cycle.sh.
set -euo pipefail
export PYTHONPATH=src OMP_NUM_THREADS="${OMP_NUM_THREADS:-4}"
python_bin="${PYTHON_BIN:-.venv/bin/python}"
model="${ETAS_LIVE_MODEL:-data/derived/models/etas_live/2026-12-30.json}"
root="${ETAS_LIVE_ROOT:-data/derived/reports/etas_live}"
stamp="$(date -u +%Y-%m-%dT%H-%M-%SZ)"
./scripts/etas-live-pull.sh "data/raw/ingv/etas_live/$stamp" "$root/pulls/$stamp"
"$python_bin" -m elfquake.models.etas_live cycle --model "$model" --pull "$root/pulls/$stamp"/*.csv --root "$root"
# Companion with small events as triggers (docs/etas-small-events.md). It runs last
# and only reads the files above.
"$python_bin" -m elfquake.models.etas_live_small --model "$model" --pull "$root/pulls/$stamp"/*.csv --root "$root"
