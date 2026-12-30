#!/usr/bin/env bash
# Score closed windows and issue tomorrow's sequence-aware ETAS forecasts
# (docs/etas-sequences.md). Called by scripts/seismic-cycle.sh.
set -euo pipefail
export PYTHONPATH=src OMP_NUM_THREADS="${OMP_NUM_THREADS:-4}"
python_bin="${PYTHON_BIN:-.venv/bin/python}"
model="${ETAS_LIVE_MODEL:-data/derived/models/etas_live/2026-12-30.json}"
root="${ETAS_LIVE_ROOT:-data/derived/reports/etas_live}"
stamp="$(date -u +%Y-%m-%dT%H-%M-%SZ)"
raw="data/raw/ingv/etas_live/$stamp"
work="$root/pulls/$stamp"
mkdir -p "$raw" "$work"
now="$(date -u +%FT%TZ)"
recent="$(date -u -d '30 days ago' +%FT00:00:00Z)"
oldest="$(date -u -d '385 days ago' +%FT00:00:00Z)"

# Two pulls keep a large sequence below the 10,000-row service limit.
fetch() {
  "$python_bin" -m elfquake.cli fetch-ingv-events --start "$1" --end "$2" --min-mag 2 --limit 10000 --out-root "$raw/$3"
  "$python_bin" -m elfquake.cli normalize-ingv-events --raw "$raw/$3"/*.txt --out "$work/$3.csv"
}
fetch "$oldest" "$recent" older
fetch "$recent" "$now" recent
"$python_bin" -m elfquake.models.etas_live cycle --model "$model" \
  --pull "$work/older.csv" "$work/recent.csv" --root "$root"
