#!/usr/bin/env bash
# Fetch GOES X-ray flare lists: fetch-goes-flares.sh <first day> <last day>
# One 45 kB file per day from NOAA NCEI, then the SWPC 7-day list for days not yet archived.
set -euo pipefail
first="$1"
last="$2"
root=data/raw/astronomy/goes_flares
base=https://data.ngdc.noaa.gov/platforms/solar-space-observing-satellites/goes/goes19/l2/data/xrsf-l2-flsum_science
mkdir -p "$root"
note() { printf '{"url": "%s", "captured_at_utc": "%s"}\n' "$1" "$(date -u +%FT%TZ)" > "$2.metadata.json"; }
month=""
listing=""
for ((day = $(date -u -d "$first" +%s); day <= $(date -u -d "$last" +%s); day += 86400)); do
  folder="$(date -u -d "@$day" +%Y/%m)"
  if [[ "$folder" != "$month" ]]; then
    month="$folder"
    listing="$(curl -fsS -m 30 "$base/$folder/" || true)"
  fi
  stamp="$(date -u -d "@$day" +%Y%m%d)"
  name="$(grep -oE "sci_xrsf-l2-flsum_g19_d${stamp}_v[0-9-]+\.nc" <<< "$listing" | sort -V | tail -1 || true)"
  if [[ -z "$name" ]]; then echo "not archived yet: $stamp"; continue; fi
  if [[ ! -f "$root/$name" ]]; then
    curl -fsS -m 30 --limit-rate 150k -o "$root/$name.part" "$base/$folder/$name"
    mv "$root/$name.part" "$root/$name"
    note "$base/$folder/$name" "$root/$name"
  fi
done
recent=https://services.swpc.noaa.gov/json/goes/primary/xray-flares-7-day.json
out="$root/swpc_flares_7d_$(date -u +%FT%H-%M-%SZ).json"
curl -fsS -m 30 -o "$out" "$recent"
note "$recent" "$out"
