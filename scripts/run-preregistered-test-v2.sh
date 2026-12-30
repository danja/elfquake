#!/usr/bin/env bash
# The pre-registered confirmatory test, version 2 (docs/pre-registration-v2.md).
# Every setting below is fixed by the registration. Do not edit them; a change
# needs a new registration on unseen dates. Refuses to run before RUN_NOT_BEFORE
# unless DRY_RUN=1, which writes elsewhere and must never be quoted.
set -euo pipefail

PYTHON_BIN="${PYTHON_BIN:-.venv/bin/python}"
REGISTRATION_REF=prereg-era4-v2
ERA=era_4
ERA_START=2026-12-12T17:45:00Z
TRAIN_END=2027-01-15T00:00:00Z
TEST_END=2027-02-14T00:00:00Z
RUN_NOT_BEFORE=2027-02-16T00:00:00Z
SEEDS="1 2 3 4 5"
EPOCHS=40
ANY_OFFSET_SHIFTS=1000
LABELED=data/derived/multimodal/all_italy.spatial_vlf_image_windows.h1m15.labeled.csv
EVENTS=data/derived/ingv/m15/events_italy_m15.current.normalized.csv
PALETTE=data/derived/reports/italy_vlf_palette_shift/report.json
OUT_DIR=data/derived/reports/preregistered_v2
REGISTERED_PATHS=(src/elfquake scripts/run-preregistered-test-v2.sh docs/pre-registration-v2.md)

if [[ "${DRY_RUN:-0}" == 1 ]]; then
  TRAIN_END="${DRY_TRAIN_END:?set DRY_TRAIN_END inside the training period}"
  TEST_END="${DRY_TEST_END:?set DRY_TEST_END inside the training period}"
  if [[ "$TEST_END" > "2027-01-15T00:00:00Z" ]]; then
    echo "refusing: a dry run may not touch the registered test window" >&2
    exit 2
  fi
  ANY_OFFSET_SHIFTS="${DRY_SHIFTS:-50}"
  SEEDS="${DRY_SEEDS:-$SEEDS}"
  EPOCHS="${DRY_EPOCHS:-$EPOCHS}"
  OUT_DIR=data/derived/reports/preregistered_v2_dry_run
  echo "DRY RUN: results in $OUT_DIR are not the registered test"
elif [[ "$(date -u +%Y-%m-%dT%H:%M:%SZ)" < "$RUN_NOT_BEFORE" ]]; then
  echo "refusing: the registered test may not run before $RUN_NOT_BEFORE" >&2
  exit 2
fi

MODEL_DIR="$OUT_DIR/models"
mkdir -p "$MODEL_DIR"
# Old reports must not be read as part of this run.
rm -f "$OUT_DIR"/primary_seed*.json "$OUT_DIR"/secondary_*.json "$OUT_DIR/result.json"
run() { PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=src "$PYTHON_BIN" "$@"; }

{
  echo "run_utc=$(date -u +%Y-%m-%dT%H:%M:%SZ)"
  echo "head=$(git rev-parse HEAD)"
  echo "registration=$REGISTRATION_REF $(git rev-parse -q --verify "$REGISTRATION_REF" || echo MISSING-TAG)"
  if git diff --quiet "$REGISTRATION_REF" -- "${REGISTERED_PATHS[@]}" 2>/dev/null; then
    echo "code_changed_since_registration=no"
  else
    echo "code_changed_since_registration=yes  (list each change and its log item in the report)"
    git diff --stat "$REGISTRATION_REF" -- "${REGISTERED_PATHS[@]}" 2>/dev/null || true
  fi
} | tee "$OUT_DIR/provenance.txt"

./scripts/refresh-prospective-labels.sh > "$OUT_DIR/refresh.log" 2>&1 \
  || echo "label refresh failed; see $OUT_DIR/refresh.log" >&2
./scripts/diagnose-vlf-palette-shift.sh > "$OUT_DIR/palette.log" 2>&1

run -m elfquake.cli build-vlf-tiles-cumiana --image-root data/raw/vlf/cumiana/captures \
  --era "$ERA" --era-start "$ERA_START" --out-prefix "$MODEL_DIR/cumiana_$ERA"
for seed in $SEEDS; do
  run -m elfquake.cli pretrain-vlf-tile-mae --tiles "$MODEL_DIR/cumiana_$ERA" --tiles data/derived/vlf_tiles/isee_mos \
    --position rope --seed "$seed" --epochs "$EPOCHS" --train-end "$TRAIN_END" \
    --out "$MODEL_DIR/seed$seed.report.json" --embeddings-out "$MODEL_DIR/seed$seed.embeddings.csv"
done
run -m elfquake.cli build-vlf-ionosphere-cumiana --image-root data/raw/vlf/cumiana/captures \
  --era-start "$ERA_START" --reference-end "$TRAIN_END" --out-prefix "$MODEL_DIR/ionosphere_$ERA"

score() {
  local tag="$1" baseline="$2"; shift 2
  run -m elfquake.cli evaluate-count-target --labeled "$LABELED" --events "$EVENTS" --era-start "$ERA_START" \
    --holdout-start "$TRAIN_END" --holdout-end "$TEST_END" --baseline "$baseline" \
    --shifts "$ANY_OFFSET_SHIFTS" --out "$OUT_DIR/$tag.json" "$@"
}
for seed in $SEEDS; do
  score "primary_seed$seed" etas --vlf-source embeddings --embeddings "$MODEL_DIR/seed$seed.embeddings.csv" \
    --residualize --residual-drivers all
done
first="$MODEL_DIR/seed${SEEDS%% *}.embeddings.csv"
score secondary_v1_primary clustering_etas --vlf-source embeddings --embeddings "$first" --residualize --residual-drivers all
score secondary_embeddings_raw etas --vlf-source embeddings --embeddings "$first"
score secondary_ionosphere etas --vlf-source ionosphere --embeddings "$MODEL_DIR/ionosphere_$ERA.daily.csv"
score secondary_image etas --vlf-source image

# shellcheck disable=SC2086
run -m elfquake.models.prereg_verdict --reports "$OUT_DIR" --palette "$PALETTE" --seeds $SEEDS \
  --era-start "$ERA_START" --test-end "$TEST_END" --out "$OUT_DIR/result.json"
