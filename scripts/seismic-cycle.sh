#!/usr/bin/env bash
# Issue tomorrow's UTC count forecast or score a previously issued JSON.
set -euo pipefail
export PYTHONPATH=src OMP_NUM_THREADS="${OMP_NUM_THREADS:-4}"
python_bin="${PYTHON_BIN:-.venv/bin/python}"
root=data/derived/reports/seismic_cycle
stamp="$(date -u +%Y-%m-%dT%H-%M-%SZ)"
raw="data/raw/ingv/seismic_cycle/$stamp"
events="$root/$stamp.csv"
mkdir -p "$root" "$raw"
"$python_bin" -m elfquake.cli fetch-ingv-events \
  --start 2026-06-29T00:00:00Z --end "$(date -u +%FT%TZ)" \
  --min-mag 1.5 --limit 10000 --out-root "$raw"
"$python_bin" -m elfquake.cli normalize-ingv-events --raw "$raw"/*.txt --out "$events"
if [[ $# == 0 ]]; then
  "$python_bin" -m elfquake.models.seismic_cycle "$events" "$root" --daily
  # Separate series (finding 142). It runs last, so a failure here is reported
  # by the timer but cannot affect the 19-cell series above.
  status=0
  ./scripts/etas-live-cycle.sh || status=$?
  "$python_bin" -m elfquake.forecast_ledger stamp || status=$?
  exit "$status"
else
  "$python_bin" -m elfquake.models.seismic_cycle "$events" "$root/$stamp.score.json" --score "$1"
fi
