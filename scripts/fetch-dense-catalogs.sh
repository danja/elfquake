#!/usr/bin/env bash
# Fetch published dense catalogs of two Italian sequences (docs/source-inventory.md).
# CC BY 4.0. Capped at RATE and resumable, for slow connections:
#   RATE=150k ./scripts/fetch-dense-catalogs.sh [laquila2009] [amatrice2016]
set -euo pipefail
rate="${RATE:-150k}"
root=data/raw/dense_catalogs
[[ $# -gt 0 ]] || set -- laquila2009 amatrice2016

fetch() {
  local name="$1" record="$2" file="$3" md5="$4"
  local url="https://zenodo.org/records/$record/files/$file?download=1"
  local out="$root/$name/$file"
  mkdir -p "$root/$name"
  if [[ ! -f "$out" ]]; then
    curl -fsSL --limit-rate "$rate" --retry 5 --retry-delay 60 -C - -o "$out.part" "$url"
    echo "$md5  $out.part" | md5sum -c --quiet
    mv "$out.part" "$out"
    printf '{"url": "%s", "doi": "10.5281/zenodo.%s", "license": "CC-BY-4.0", "md5": "%s", "captured_at_utc": "%s"}\n' \
      "$url" "$record" "$md5" "$(date -u +%FT%TZ)" > "$out.metadata.json"
  fi
  echo "$out"
}

for name in "$@"; do
  case "$name" in
    laquila2009) fetch laquila2009 4036248 Valoroso_et_al_2013.csv 9790f5091cac79c2d0c7d3d8f6b887fb ;;
    amatrice2016) fetch amatrice2016 4736089 Amatrice_CAT5.v20210504.csv 381ed815227c5aeecf849b49bdcf4dc2 ;;
    *) echo "unknown catalog: $name" >&2; exit 2 ;;
  esac
done
