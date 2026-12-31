#!/usr/bin/env bash
# Fetch daily GNSS positions from the Nevada Geodetic Laboratory, slowly and resumably.
# CC BY 4.0. Terms, citation and sizes: docs/source-inventory.md. About 2 MB for 27 years.
#   RATE=200k ./scripts/fetch-gnss.sh AQUI [STATION ...]     or     ... < stations.txt
set -euo pipefail
out="${OUT_ROOT:-data/raw/gnss/ngl}"
base="https://geodesy.unr.edu"
mkdir -p "$out"

get() {
  local url="$1" file="$2" starts="$3"
  [[ -f "$file" ]] && return 0
  curl -fsSL --limit-rate "${RATE:-200k}" --retry 5 --retry-delay 30 -o "$file.part" "$url" || return 1
  # An error page can arrive with status 200, so check the first word.
  [[ "$(head -c "${#starts}" "$file.part")" == "$starts" ]] || { echo "unexpected content: $url" >&2; return 1; }
  mv "$file.part" "$file"
  printf '{"url": "%s", "license": "CC-BY-4.0", "sha256": "%s", "captured_at_utc": "%s"}\n' "$url" \
    "$(sha256sum "$file" | cut -d' ' -f1)" "$(date -u +%FT%TZ)" > "$file.metadata.json"
  sleep "${PAUSE:-1}"
}

get "$base/NGLStationPages/DataHoldings.txt" "$out/DataHoldings.txt" "Sta "
[[ $# -gt 0 ]] || mapfile -t stations
[[ $# -eq 0 ]] || stations=("$@")
missing=0
for station in "${stations[@]}"; do
  [[ "$station" =~ ^[A-Z0-9]{4}$ ]] || { echo "bad station name: $station" >&2; exit 2; }
  get "$base/gps_timeseries/IGS20/tenv3/IGS20/$station.tenv3" "$out/$station.IGS20.tenv3" "site " \
    || { echo "not fetched: $station" >&2; missing=$((missing + 1)); }
done
echo "stations asked for: ${#stations[@]}, not fetched: $missing"
[[ $missing -eq 0 ]]
