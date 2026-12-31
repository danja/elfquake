#!/usr/bin/env bash
# Fetch daily GNSS positions from the Nevada Geodetic Laboratory, slowly and resumably.
# CC BY 4.0. Terms, citation and sizes: docs/source-inventory.md. About 2 MB for 27 years.
#   ./scripts/list-gnss-stations.py > stations.txt
#   RATE=200k ./scripts/fetch-gnss.sh < stations.txt     or     ./scripts/fetch-gnss.sh AQUI [STATION ...]
# To resume, run the same command again. Finished stations are skipped. A file that was cut off is
# fetched again from its start, because the source updates files and two halves may not match.
set -euo pipefail
out="${OUT_ROOT:-data/raw/gnss/ngl}"
base="${BASE_URL:-https://geodesy.unr.edu}"
mkdir -p "$out"
exec 9> "$out/.lock"
flock -n 9 || { echo "another fetch is running in $out" >&2; exit 3; }

# Returns 0 when the file is there, 4 when the source does not have it, 1 for any other failure.
get() {
  local url="$1" file="$2" starts="$3" status
  [[ -f "$file" ]] && { have=$((have + 1)); return 0; }
  rm -f "$file.part"
  status=$(curl -sSL --limit-rate "${RATE:-200k}" --connect-timeout 30 --speed-limit 1000 --speed-time 60 \
    --retry "${RETRIES:-5}" --retry-delay "${RETRY_DELAY:-30}" --retry-all-errors \
    -o "$file.part" -w '%{http_code}' "$url") || return 1
  [[ "$status" == 404 ]] && { rm -f "$file.part"; return 4; }
  # An error page can arrive with status 200, so check the first word too.
  [[ "$status" == 200 && "$(head -c "${#starts}" "$file.part")" == "$starts" ]] \
    || { echo "unexpected answer ($status): $url" >&2; return 1; }
  # The record is written first, so a file under its final name is always complete.
  printf '{"url": "%s", "license": "CC-BY-4.0", "sha256": "%s", "captured_at_utc": "%s"}\n' "$url" \
    "$(sha256sum "$file.part" | cut -d' ' -f1)" "$(date -u +%FT%TZ)" > "$file.metadata.json"
  mv "$file.part" "$file"
  new=$((new + 1))
  sleep "${PAUSE:-1}"
}

if [[ $# -gt 0 ]]; then stations=("$@"); else mapfile -t stations; fi
for station in "${stations[@]}"; do
  [[ "$station" =~ ^[A-Z0-9]{4}$ ]] || { echo "bad station name: $station" >&2; exit 2; }
done
have=0 new=0 absent=0 failed=0 in_a_row=0
get "$base/NGLStationPages/DataHoldings.txt" "$out/DataHoldings.txt" "Sta " || { echo "no station list" >&2; exit 1; }
have=0 new=0
for station in "${stations[@]}"; do
  code=0
  get "$base/gps_timeseries/IGS20/tenv3/IGS20/$station.tenv3" "$out/$station.IGS20.tenv3" "site " || code=$?
  case $code in
    0) in_a_row=0; [[ $((new % 50)) -eq 0 && $new -gt 0 ]] && echo "$(date -u +%T) new $new, already here $have" ;;
    4) in_a_row=0; absent=$((absent + 1)); echo "not at the source: $station" >&2 ;;
    *) failed=$((failed + 1)); in_a_row=$((in_a_row + 1)); echo "failed: $station" >&2
       [[ $in_a_row -lt 3 ]] || { echo "three failures in a row, stopping. Run again to resume." >&2; break; } ;;
  esac
done
echo "asked for ${#stations[@]}: new $new, already here $have, not at the source $absent, failed $failed"
[[ $((new + have + absent)) -eq ${#stations[@]} ]]
