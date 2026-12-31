#!/usr/bin/env bash
# Download the historical catalog CPTI15 v4.0 (https://doi.org/10.13127/cpti/cpti15.4, by the
# ASMI web service) and the fault database DISS 3.0.4 of 2007
# (https://doi.org/10.6092/ingv.it-diss3.0.4). Both CC BY 4.0, INGV. A few MB in all.
set -euo pipefail
out="${OUT_ROOT:-data/raw/ingv/history}"
mkdir -p "$out"
fetch() {
  [[ -f "$out/$1" ]] && { echo "have $out/$1"; return; }
  curl -fsSL --limit-rate "${RATE:-200k}" --retry 5 --retry-delay 10 --max-time 600 -o "$out/$1.part" "$2"
  if head -c 300 "$out/$1.part" | grep -q "ServiceException"; then
    echo "the service answered with an error, see $out/$1.part" >&2; exit 1
  fi
  mv "$out/$1.part" "$out/$1"
  printf '{"url": "%s", "sha256": "%s", "captured_at_utc": "%s"}\n' "$2" \
    "$(sha256sum "$out/$1" | cut -d' ' -f1)" "$(date -u +%FT%TZ)" > "$out/$1.metadata.json"
}
fetch cpti15_v4.0.csv "https://emidius.mi.ingv.it/services/italy/ows?service=WFS&version=1.0.0&request=GetFeature&typeName=italy:CPTI15_v4&outputFormat=csv"
fetch diss_3.0.4.kml.zip "https://diss.ingv.it/images/downloads/DISS/DISS_3.0.4.kml.zip"
