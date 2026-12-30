#!/usr/bin/env bash
# Weekly refresh and evaluation, in the order the docs require:
# labels -> palette check -> encoder pretraining -> count target.
# Appends one tab-separated summary line per run to SUMMARY and prints it.
# Nothing here is evidence of prediction; the line exists so that a re-read
# happens on schedule rather than when someone remembers (log item 121).
set -euo pipefail

PYTHON_BIN="${PYTHON_BIN:-.venv/bin/python}"
ERA="${ERA:-era_4}"
ERA_START="${ERA_START:-2026-12-12T17:45:00Z}"
REPORT_DIR="${REPORT_DIR:-data/derived/reports/weekly}"
SUMMARY="${SUMMARY:-$REPORT_DIR/summary.tsv}"
STAMP="$(date -u +%Y-%m-%dT%H-%M-%SZ)"
LOG="$REPORT_DIR/run_$STAMP.log"

mkdir -p "$REPORT_DIR"
exec > >(tee -a "$LOG") 2>&1
echo "weekly evaluation $STAMP  era $ERA from $ERA_START"

./scripts/refresh-prospective-labels.sh
./scripts/diagnose-vlf-palette-shift.sh
ERA="$ERA" ERA_START="$ERA_START" SOURCES="cumiana japan" POSITION=rope \
  ./scripts/run-vlf-tile-pretraining.sh
# B2 observables. Dawn/dusk templates use only the first 80% of the era, which
# matches the count target's training share.
REFERENCE_END="$("$PYTHON_BIN" -c "
from datetime import datetime, timezone
s = datetime.strptime('$ERA_START', '%Y-%m-%dT%H:%M:%SZ').replace(tzinfo=timezone.utc)
print((s + 0.8 * (datetime.now(timezone.utc) - s)).strftime('%Y-%m-%dT%H:%M:%SZ'))")"
PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=src "$PYTHON_BIN" -m elfquake.cli build-vlf-ionosphere-cumiana \
  --image-root data/raw/vlf/cumiana/captures --era-start "$ERA_START" \
  --reference-end "$REFERENCE_END" --out-prefix "data/derived/vlf_ionosphere/cumiana_$ERA"
# Blind to the pre-registered test window (docs/pre-registration-v2.md): labelled
# anchors from 2027-01-15 on are never scored here. The ionosphere templates
# above use no labels.
# Baseline of pre-registration v2 (finding 138).
BASELINE=etas ERA_START="$ERA_START" DATA_END="${DATA_END:-2027-01-15T00:00:00Z}" IONOSPHERE="data/derived/vlf_ionosphere/cumiana_$ERA.daily.csv" \
  ./scripts/evaluate-italy-count-target.sh

# A4 (log item 124), exploratory: event-level log-likelihood gain, blind to the
# pre-registered test window. Remove the old result so a failure cannot be
# read as this week's line.
rm -f data/derived/models/point_process/embeddings_residual.json
PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=src "$PYTHON_BIN" -m elfquake.cli evaluate-point-process \
  --labeled data/derived/multimodal/all_italy.spatial_vlf_image_windows.h1m15.labeled.csv \
  --events data/derived/ingv/m15/events_italy_m15.current.normalized.csv \
  --era-start "$ERA_START" --holdout-end "${DATA_END:-2027-01-15T00:00:00Z}" \
  --vlf-source embeddings \
  --embeddings data/derived/models/vlf_tile_mae/cumiana_era_4_isee_mos_rope.embeddings.csv \
  --out data/derived/models/point_process/embeddings_residual.json || true

ERA_START="$ERA_START" SUMMARY="$SUMMARY" STAMP="$STAMP" "$PYTHON_BIN" - <<'PYEOF'
import json, os
from datetime import datetime, timezone
from pathlib import Path

era_start = os.environ["ERA_START"]
summary = Path(os.environ["SUMMARY"])
models = Path("data/derived/models")
count_dir = models / "count_target"

def load(path):
    return json.loads(Path(path).read_text(encoding="utf-8"))

palette = load("data/derived/reports/italy_vlf_palette_shift/report.json")
in_era = [v for v in palette.get("palette_variants", []) if str(v.get("last_capture_utc", v.get("last_captured_at_utc", ""))) >= era_start]
palette_flag = "ok" if len(in_era) <= 1 else f"CHANGED({len(in_era)} variants in era)"

tile = load(models / "vlf_tile_mae" / "cumiana_era_4_isee_mos_rope.report.json")["summary"]
skill = tile["skill_vs_best_cheap_by_source"].get("cumiana", {})
probe = tile.get("diurnal_probe_by_source", {}).get("cumiana", {})

raw = load(count_dir / "count_target.etas.embeddings.json")
res = load(count_dir / "count_target.etas.embeddings_residual.json")
iono_path = count_dir / "count_target.etas.ionosphere.json"
iono = load(iono_path) if iono_path.exists() else None
pp_path = models / "point_process" / "embeddings_residual.json"
pp = load(pp_path) if pp_path.exists() else None
evidence = raw["evidence"]
era_days = (datetime.now(timezone.utc) - datetime.strptime(era_start, "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=timezone.utc)).days

def p(report, key):
    return report[key].get("p_value", report[key].get("fraction_at_or_above_real", ""))

row = {
    "run_utc": os.environ["STAMP"],
    "era_days": era_days,
    "palette": palette_flag,
    "anchors": raw["anchors"],
    "holdout_count_changes": evidence["holdout_count_changes"],
    "holdout_binary_transitions": evidence["holdout_binary_transitions"],
    "holdout_events": evidence["holdout_events_in_cells"],
    "tile_skill_cumiana": skill.get("mean", ""),
    "probe_cumiana_freq_row": probe.get("freq_row_embedding_r2", {}).get("mean", ""),
    "probe_cumiana_spectrum": probe.get("tile_spectrum_r2", {}).get("mean", ""),
    "dev_cell_mean": raw["deviance"]["cell_mean"],
    "dev_etas_raw": raw["deviance"]["etas_raw"],
    "dev_etas": raw["deviance"]["etas"],
    "vlf_incr_raw": raw["vlf_increment"],
    "vlf_incr_residual": res["vlf_increment"],
    "p_any_residual": p(res, "vlf_null_any_offset"),
    "p_day_residual": p(res, "vlf_null_day_aligned"),
    "vlf_incr_iono": iono["vlf_increment"] if iono else "",
    "pp_holdout_events": pp["holdout_events"] if pp else "",
    "pp_incr_nats_per_event": pp.get("vlf_increment_nats_per_event", "") if pp else "",
    "pp_p_any": pp["vlf_null_any_offset"].get("p_value", "") if pp else "",
    "day_shifts": res["vlf_null_day_aligned"].get("shifts", 0),
}
header = "\t".join(row)
existing = summary.read_text(encoding="utf-8").splitlines() if summary.exists() else []
if existing and existing[0] != header:
    # Columns changed: keep the old file and start a new one with this header.
    summary.rename(summary.with_name(f"{summary.stem}.{os.environ['STAMP']}.old.tsv"))
    existing = []
with summary.open("a", encoding="utf-8") as handle:
    if not existing:
        handle.write(header + "\n")
    handle.write("\t".join(str(v) for v in row.values()) + "\n")
print("summary:", json.dumps(row))
if palette_flag != "ok":
    print("WARNING: palette changed inside the era; start a new era before reading any VLF result")
if row["day_shifts"] < 19:
    print(f"note: day-aligned null has {row['day_shifts']} shifts; it cannot reject below about 19")
PYEOF
