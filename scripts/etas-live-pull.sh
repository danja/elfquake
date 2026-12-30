#!/usr/bin/env bash
# Pull and normalize the last 385 days of M>=2 events: etas-live-pull.sh <raw dir> <work dir>
# Pulls of at most 60 days stay below the 10,000-row service limit. The busiest
# 60 days on record (2016) held 7,656 rows.
set -euo pipefail
export PYTHONPATH=src
python_bin="${PYTHON_BIN:-.venv/bin/python}"
raw="$1"
work="$2"
mkdir -p "$raw" "$work"
now="$(date -u +%FT%TZ)"
edges=()
for days in 385 325 265 205 145 85 30; do
  edges+=("$(date -u -d "$days days ago" +%FT00:00:00Z)")
done
edges+=("$now")
for ((i = 0; i < ${#edges[@]} - 1; i++)); do
  "$python_bin" -m elfquake.cli fetch-ingv-events --start "${edges[i]}" --end "${edges[i + 1]}" \
    --min-mag 2 --limit 10000 --out-root "$raw/$i"
  "$python_bin" -m elfquake.cli normalize-ingv-events --raw "$raw/$i"/*.txt --out "$work/$i.csv"
done
