#!/usr/bin/env bash
# One small INGV request. Forecasts are issued only 3 to 6 hours after an M5+
# (docs/etas-after-shock.md). Run by elfquake-after-shock.timer.
set -euo pipefail
export PYTHONPATH=src OMP_NUM_THREADS="${OMP_NUM_THREADS:-4}"
exec "${PYTHON_BIN:-.venv/bin/python}" -m elfquake.models.etas_after_shock \
  --model "${ETAS_LIVE_MODEL:-data/derived/models/etas_live/2026-12-30.json}" \
  --root "${ETAS_AFTER_SHOCK_ROOT:-data/derived/reports/etas_after_shock}"
