#!/usr/bin/env bash
# Download the GeoNames list of Italian places, 4.4 MB (CC BY 4.0, https://www.geonames.org/).
set -euo pipefail
out="${OUT_ROOT:-data/raw/geonames}"
url="https://download.geonames.org/export/dump/IT.zip"
mkdir -p "$out"
[[ -f "$out/IT.zip" ]] && { echo "have $out/IT.zip"; exit 0; }
curl -fsSL --limit-rate "${RATE:-200k}" --retry 5 --retry-delay 10 -C - -o "$out/IT.zip.part" "$url"
unzip -tq "$out/IT.zip.part"
mv "$out/IT.zip.part" "$out/IT.zip"
printf '{"url": "%s", "sha256": "%s", "captured_at_utc": "%s"}\n' "$url" \
  "$(sha256sum "$out/IT.zip" | cut -d' ' -f1)" "$(date -u +%FT%TZ)" > "$out/IT.zip.metadata.json"
