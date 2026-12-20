#!/usr/bin/env bash
# Label-free VLF encoder pretraining on fixed-grid spectrogram tiles (option C4).
# See docs/vlf-tile-pretraining.md. Uses the GPU when present, CPU otherwise.
set -euo pipefail

PYTHON_BIN="${PYTHON_BIN:-.venv/bin/python}"
ERA="${ERA:-era_4}"
ERA_START="${ERA_START:-2026-12-12T17:45:00Z}"
TILE_DIR="${TILE_DIR:-data/derived/vlf_tiles}"
OUT_DIR="${OUT_DIR:-data/derived/models/vlf_tile_mae}"
SOURCES="${SOURCES:-cumiana}"          # cumiana, japan, or "cumiana japan"
REBUILD_JAPAN="${REBUILD_JAPAN:-0}"     # Japan tiles take tens of minutes; reuse by default
SEEDS="${SEEDS:-1 2 3 4 5}"
EPOCHS="${EPOCHS:-40}"
DEVICE="${DEVICE:-auto}"
POSITION="${POSITION:-rope}"            # rope (default since log item 116) or learned

run() { PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=src "$PYTHON_BIN" -m elfquake.cli "$@"; }

mkdir -p "$TILE_DIR" "$OUT_DIR"
tile_args=()
name=""
for source in $SOURCES; do
  case "$source" in
    cumiana)
      run build-vlf-tiles-cumiana --image-root data/raw/vlf/cumiana/captures \
        --era "$ERA" --era-start "$ERA_START" --out-prefix "$TILE_DIR/cumiana_$ERA"
      tile_args+=(--tiles "$TILE_DIR/cumiana_$ERA")
      name="${name}cumiana_${ERA}_" ;;
    japan)
      if [[ "$REBUILD_JAPAN" == "1" || ! -f "$TILE_DIR/isee_mos.npz" ]]; then
        run build-vlf-tiles-japan --cdf-root data/raw/vlf/japan --out-prefix "$TILE_DIR/isee_mos"
      fi
      tile_args+=(--tiles "$TILE_DIR/isee_mos")
      name="${name}isee_mos_" ;;
    *) echo "unknown source: $source" >&2; exit 2 ;;
  esac
done
name="${name%_}"
[[ "$POSITION" == "learned" ]] || name="${name}_${POSITION}"

seed_args=()
for seed in $SEEDS; do seed_args+=(--seed "$seed"); done

run pretrain-vlf-tile-mae "${tile_args[@]}" "${seed_args[@]}" \
  --epochs "$EPOCHS" --device "$DEVICE" --position "$POSITION" \
  --out "$OUT_DIR/$name.report.json" \
  --checkpoint-out "$OUT_DIR/$name.pt" \
  --embeddings-out "$OUT_DIR/$name.embeddings.csv"
