#!/usr/bin/env bash
# Chance of another M4+ nearby, issued 3 to 6 hours after every M4+
# (docs/etas-shock-chance.md). Called by etas-after-shock.sh. Quiet runs make one small request.
set -euo pipefail
export PYTHONPATH=src OMP_NUM_THREADS="${OMP_NUM_THREADS:-4}"
exec "${PYTHON_BIN:-.venv/bin/python}" -m elfquake.models.etas_shock_chance_live cycle \
  --model "${ETAS_LIVE_MODEL:-data/derived/models/etas_live/2026-12-30.json}" \
  --settings "${ETAS_SHOCK_CHANCE_SETTINGS:-data/derived/models/etas_shock_chance/2026-12-31.json}" \
  --root "${ETAS_SHOCK_CHANCE_ROOT:-data/derived/reports/etas_shock_chance_live}"
