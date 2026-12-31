#!/usr/bin/env bash
# Download the INGV strong-motion tables used by docs/shaking-chance.md, slowly and resumably.
#   scripts/fetch-strong-motion.sh [ita18|esm25]
# ITA18 is 4.7 MB, the ESM25 table 144 MB. RATE caps the speed for a slow connection.
# Both are CC BY 4.0: https://doi.org/10.13127/ita18/sa_flatfile and https://doi.org/10.13127/ai/esm25
set -euo pipefail
base="https://shake.mi.ingv.it"
out="${OUT_ROOT:-data/raw/ingv/strong_motion}"
rate="${RATE:-200k}"
mkdir -p "$out"

fetch() {
  local url="$base/$1" file="$out/$(basename "$1")"
  [[ -f "$file" ]] && { echo "have $file"; return; }
  curl -fsSL --limit-rate "$rate" --retry 8 --retry-delay 20 --retry-all-errors -C - -o "$file.part" "$url"
  local expected actual
  expected="$(curl -fsSIL "$url" | tr -d '\r' | awk 'tolower($1) == "content-length:" {n = $2} END {print n}')"
  actual="$(stat -c %s "$file.part")"
  [[ "$expected" == "$actual" ]] || { echo "size $actual, expected $expected" >&2; exit 1; }
  mv "$file.part" "$file"
  printf '{"url": "%s", "bytes": %s, "sha256": "%s", "captured_at_utc": "%s"}\n' \
    "$url" "$actual" "$(sha256sum "$file" | cut -d' ' -f1)" "$(date -u +%FT%TZ)" > "$file.metadata.json"
  echo "saved $file"
}

case "${1:-all}" in
  ita18) fetch ita18-flatfile/ITA18_SA_flatfile.zip ;;
  esm25) fetch esm25/metadata_good.csv.gz ;;
  all) fetch ita18-flatfile/ITA18_SA_flatfile.zip; fetch esm25/metadata_good.csv.gz ;;
  *) echo "usage: $0 [ita18|esm25]" >&2; exit 2 ;;
esac
