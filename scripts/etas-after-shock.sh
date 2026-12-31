#!/usr/bin/env bash
# Two small INGV requests. Forecasts are issued only 3 to 6 hours after an M5+
# (docs/etas-live.md) or an M4+ (docs/etas-baseline.md).
# Run by elfquake-after-shock.timer. Each series runs even if the other fails.
set -euo pipefail
export PYTHONPATH=src OMP_NUM_THREADS="${OMP_NUM_THREADS:-4}"
status=0
"${PYTHON_BIN:-.venv/bin/python}" -m elfquake.models.etas_after_shock \
  --model "${ETAS_LIVE_MODEL:-data/derived/models/etas_live/2026-12-30.json}" \
  --root "${ETAS_AFTER_SHOCK_ROOT:-data/derived/reports/etas_after_shock}" || status=$?
./scripts/etas-shock-chance.sh || status=$?
# Contacts the time service only if a forecast is new, or an earlier try failed.
"${PYTHON_BIN:-.venv/bin/python}" -m elfquake.forecast_ledger stamp || status=$?
exit "$status"
