#!/usr/bin/env bash
# The pre-registered confirmatory test (docs/pre-registration.md, C5).
# Every setting below is fixed by the registration. Do not edit them; a change
# needs a new registration. Refuses to run before RUN_NOT_BEFORE unless
# DRY_RUN=1, which writes to a separate directory and must never be quoted.
set -euo pipefail

PYTHON_BIN="${PYTHON_BIN:-.venv/bin/python}"
REGISTRATION_REF=prereg-era4-v1   # git tag on the registration commit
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
OUT_DIR=data/derived/reports/preregistered

if [[ "${DRY_RUN:-0}" == 1 ]]; then
  # Dry run only: allow the dates to be moved so the pipeline can be exercised.
  TRAIN_END="${DRY_TRAIN_END:-$TRAIN_END}"
  TEST_END="${DRY_TEST_END:-$TEST_END}"
  ANY_OFFSET_SHIFTS="${DRY_SHIFTS:-50}"
  SEEDS="${DRY_SEEDS:-$SEEDS}"
  EPOCHS="${DRY_EPOCHS:-$EPOCHS}"
  OUT_DIR=data/derived/reports/preregistered_dry_run
  echo "DRY RUN: results in $OUT_DIR are not the registered test"
elif [[ "$(date -u +%Y-%m-%dT%H:%M:%SZ)" < "$RUN_NOT_BEFORE" ]]; then
  echo "refusing: the registered test may not run before $RUN_NOT_BEFORE" >&2
  exit 2
fi

mkdir -p "$OUT_DIR"
# Labels must reach the test end; the prospective timer normally keeps them fresh.
./scripts/refresh-prospective-labels.sh > "$OUT_DIR/refresh.log" 2>&1 || echo "label refresh failed; see $OUT_DIR/refresh.log" >&2
MODEL_DIR="$OUT_DIR/models"; mkdir -p "$MODEL_DIR"
run() { PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=src "$PYTHON_BIN" -m elfquake.cli "$@"; }

{
  echo "run_utc=$(date -u +%Y-%m-%dT%H:%M:%SZ)"
  echo "head=$(git rev-parse HEAD)"
  echo "registration=$REGISTRATION_REF $(git rev-parse "$REGISTRATION_REF" 2>/dev/null || echo MISSING-TAG)"
  if git diff --quiet "$REGISTRATION_REF" -- src/elfquake scripts/run-preregistered-test.sh 2>/dev/null; then
    echo "code_changed_since_registration=no"
  else
    echo "code_changed_since_registration=yes  (list each change and its log item in the report)"
    git diff --stat "$REGISTRATION_REF" -- src/elfquake scripts/run-preregistered-test.sh 2>/dev/null || true
  fi
} | tee "$OUT_DIR/provenance.txt"

./scripts/diagnose-vlf-palette-shift.sh > "$OUT_DIR/palette.log" 2>&1

run build-vlf-tiles-cumiana --image-root data/raw/vlf/cumiana/captures \
  --era "$ERA" --era-start "$ERA_START" --out-prefix "$MODEL_DIR/cumiana_$ERA"
for seed in $SEEDS; do
  run pretrain-vlf-tile-mae --tiles "$MODEL_DIR/cumiana_$ERA" --tiles data/derived/vlf_tiles/isee_mos \
    --position rope --seed "$seed" --epochs "$EPOCHS" --train-end "$TRAIN_END" \
    --out "$MODEL_DIR/seed$seed.report.json" --embeddings-out "$MODEL_DIR/seed$seed.embeddings.csv"
done
run build-vlf-ionosphere-cumiana --image-root data/raw/vlf/cumiana/captures \
  --era-start "$ERA_START" --reference-end "$TRAIN_END" --out-prefix "$MODEL_DIR/ionosphere_$ERA"

score() {
  local tag="$1"; shift
  run evaluate-count-target --labeled "$LABELED" --events "$EVENTS" --era-start "$ERA_START" \
    --holdout-start "$TRAIN_END" --holdout-end "$TEST_END" --baseline clustering_etas \
    --shifts "$ANY_OFFSET_SHIFTS" --out "$OUT_DIR/$tag.json" "$@"
}
for seed in $SEEDS; do
  score "primary_seed$seed" --vlf-source embeddings --embeddings "$MODEL_DIR/seed$seed.embeddings.csv" \
    --residualize --residual-drivers all
done
first_seed="${SEEDS%% *}"
score secondary_embeddings_raw --vlf-source embeddings --embeddings "$MODEL_DIR/seed$first_seed.embeddings.csv"
score secondary_ionosphere --vlf-source ionosphere --embeddings "$MODEL_DIR/ionosphere_$ERA.daily.csv"
score secondary_image --vlf-source image

OUT_DIR="$OUT_DIR" SEEDS="$SEEDS" ERA_START="$ERA_START" TEST_END="$TEST_END" "$PYTHON_BIN" - <<'PYEOF'
import json, os
from pathlib import Path

out = Path(os.environ["OUT_DIR"])
seeds = os.environ["SEEDS"].split()
load = lambda name: json.loads((out / f"{name}.json").read_text(encoding="utf-8"))
primary = load(f"primary_seed{seeds[0]}")
evidence = primary["evidence"]
palette = json.loads(Path("data/derived/reports/italy_vlf_palette_shift/report.json").read_text())
variants = [v for v in palette.get("palette_variants", [])
            if os.environ["ERA_START"] <= str(v.get("last_capture_utc", "")) and
            str(v.get("first_capture_utc", "")) < os.environ["TEST_END"]]
seed_increments = [load(f"primary_seed{s}")["vlf_increment"] for s in seeds]
p_any = primary["vlf_null_any_offset"]["p_value"]
p_day = primary["vlf_null_day_aligned"]["p_value"]
from datetime import datetime, timedelta
last = datetime.strptime(primary["last_anchor_utc"], "%Y-%m-%dT%H:%M:%SZ")
covered = last >= datetime.strptime(os.environ["TEST_END"], "%Y-%m-%dT%H:%M:%SZ") - timedelta(hours=2)
checks = {
    "palette_single_variant": len(variants) <= 1,
    "labels_cover_test_window": covered,
    "enough_evidence (>=50 held-out count changes)": evidence["holdout_count_changes"] >= 50,
    "increment_positive": primary["vlf_increment"] > 0,
    "any_offset_p<=0.05": p_any <= 0.05,
    "day_aligned_p<=0.05": p_day <= 0.05,
    "day_aligned_shifts>=19": primary["vlf_null_day_aligned"]["shifts"] >= 19,
    "seeds_positive>=4of5": sum(v > 0 for v in seed_increments) >= min(4, len(seeds)),
}
if not checks["labels_cover_test_window"]:
    verdict = "NOT RUN: labelled anchors stop before the test end; refresh labels and rerun"
elif not checks["palette_single_variant"] or not checks["enough_evidence (>=50 held-out count changes)"] \
        or not checks["day_aligned_shifts>=19"]:
    verdict = "VOID: preconditions failed; no result in either direction"
elif all(checks.values()):
    verdict = "PASS: VLF adds held-out skill over clustering_etas on era_4 (this test only; not a prediction claim)"
else:
    verdict = "FAIL: no evidence that VLF adds held-out skill"
result = {
    "verdict": verdict, "checks": checks, "evidence": evidence,
    "primary_increment": primary["vlf_increment"], "p_any_offset": p_any, "p_day_aligned": p_day,
    "seed_increments": seed_increments,
    "secondary_exploratory": {name: load(name)["vlf_increment"] for name in
                              ("secondary_embeddings_raw", "secondary_ionosphere", "secondary_image")},
}
(out / "result.json").write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
print(json.dumps(result, indent=2))
PYEOF
