#!/usr/bin/env bash
# Count-target (A3) evaluation on the 1-day / M>=1.5 fixed-cell table.
# Prints the evidence counts before any score. See docs/count-target.md.
set -euo pipefail

PYTHON_BIN="${PYTHON_BIN:-.venv/bin/python}"
LABELED="${LABELED:-data/derived/multimodal/all_italy.spatial_vlf_image_windows.h1m15.labeled.csv}"
EVENTS="${EVENTS:-data/derived/ingv/m15/events_italy_m15.current.normalized.csv}"
ERA_START="${ERA_START:-2026-12-12T17:45:00Z}"
EMBEDDINGS="${EMBEDDINGS:-data/derived/models/vlf_tile_mae/cumiana_era_4_isee_mos_rope.embeddings.csv}"
OUT_DIR="${OUT_DIR:-data/derived/models/count_target}"
SHIFTS="${SHIFTS:-200}"
# DATA_END: drop anchors at or after this UTC time (keeps the pre-registered
# test window unseen; see docs/pre-registration.md).
DATA_END="${DATA_END:-}"
IONOSPHERE="${IONOSPHERE:-data/derived/vlf_ionosphere/cumiana_era_4.daily.csv}"
BASELINE="${BASELINE:-clustering_etas}"   # clustering, etas, or clustering_etas (log item 119)

mkdir -p "$OUT_DIR"
run_one() {
  local source="$1" tag="$2"; shift 2
  echo "== vlf source: $tag"
  PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=src "$PYTHON_BIN" -m elfquake.cli evaluate-count-target \
    --labeled "$LABELED" --events "$EVENTS" --era-start "$ERA_START" \
    --vlf-source "$source" --embeddings "$EMBEDDINGS" --shifts "$SHIFTS" \
    --baseline "$BASELINE" --out "$OUT_DIR/count_target.$BASELINE.$tag.json" \
    ${DATA_END:+--holdout-end "$DATA_END"} "$@"
}

run_one none none
run_one image image
if [[ -f "$EMBEDDINGS" ]]; then
  run_one embeddings embeddings
  # B1 (log item 120): the same embeddings after fitting out hour and space
  # weather on training anchors. Quote this one for any VLF claim.
  run_one embeddings embeddings_residual --residualize --residual-drivers all
else
  echo "skipping embeddings: $EMBEDDINGS missing (run scripts/run-vlf-tile-pretraining.sh)" >&2
fi
# B2 (log item 122): natural-noise dawn/dusk shifts and night level, per day.
if [[ -f "$IONOSPHERE" ]]; then
  run_one ionosphere ionosphere --embeddings "$IONOSPHERE"
else
  echo "skipping ionosphere: $IONOSPHERE missing (build-vlf-ionosphere-cumiana)" >&2
fi
