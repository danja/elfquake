#!/usr/bin/env bash
set -euo pipefail

. "$(dirname "$0")/lib/staleness.sh"

PYTHON_BIN="${PYTHON_BIN:-.venv/bin/python}"
START="${START:-2026-06-29T00:00:00Z}"
AS_OF="${AS_OF:-$(date -u +%Y-%m-%dT%H:%M:%SZ)}"
END="${END:-$AS_OF}"
COMBINE_START_DATE="${COMBINE_START_DATE:-2026-06-01}"
LOOKBACK_HOURS="${LOOKBACK_HOURS:-24}"
HORIZON_DAYS="${HORIZON_DAYS:-7}"
TARGET_MAGNITUDE_MIN="${TARGET_MAGNITUDE_MIN:-3.0}"
MIN_ANCHOR_GAP_SECONDS="${MIN_ANCHOR_GAP_SECONDS:-60}"
VLF_METADATA_ROOT="${VLF_METADATA_ROOT:-data/raw/vlf/cumiana/captures}"
SPACE_WEATHER_ROOT="${SPACE_WEATHER_ROOT:-data/derived/astronomy}"
START_DATE="${START:0:10}"
END_DATE="${END:0:10}"

# Fetch, normalize, and combine INGV events. Extracted to its own script so the
# live `elfquake-prospective.service` runs exactly this code every 30 minutes
# instead of leaving the catalog frozen between manual runs (see MISTAKES.md,
# 2026-08-21). `START` is passed through explicitly here, so this stays a
# full-window refresh rather than the service's rolling one.
START="$START" END="$END" AS_OF="$AS_OF" COMBINE_START_DATE="$COMBINE_START_DATE" \
ALL_ITALY_EVENTS="${ALL_ITALY_EVENTS:-data/derived/ingv/events_italy_all_available.combined.normalized.csv}" \
ALL_CENTRAL_EVENTS="${ALL_CENTRAL_EVENTS:-data/derived/ingv/events_central_italy_all_available.combined.normalized.csv}" \
  ./scripts/refresh-ingv-events.sh

ITALY_CURRENT_EVENTS="data/derived/ingv/events_italy_prospective.current.normalized.csv"
CENTRAL_CURRENT_EVENTS="data/derived/ingv/events_central_italy_prospective.current.normalized.csv"

VLF_IMAGE_FEATURES="data/derived/multimodal/cumiana_last_E_VLF.image_features.csv"
PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=src "$PYTHON_BIN" -m elfquake.cli extract-vlf-image-features \
  --image-root "$VLF_METADATA_ROOT" \
  --filename-prefix last_E_VLF \
  --out "$VLF_IMAGE_FEATURES"

for scope in all_italy central_italy; do
  if [[ "$scope" == "all_italy" ]]; then
    events="$ITALY_CURRENT_EVENTS"
  else
    events="$CENTRAL_CURRENT_EVENTS"
  fi
  table="data/derived/multimodal/${scope}.prospective_vlf_windows.csv"
  image_table="data/derived/multimodal/${scope}.prospective_vlf_image_windows.csv"
  PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=src "$PYTHON_BIN" -m elfquake.cli update-prospective-vlf-table \
    --table "$table" \
    --events "$events" \
    --vlf-metadata-root "$VLF_METADATA_ROOT" \
    --space-weather-root "$SPACE_WEATHER_ROOT" \
    --region-id "$scope" \
    --lookback-hours "$LOOKBACK_HOURS" \
    --horizon-days "$HORIZON_DAYS" \
    --min-anchor-gap-seconds "$MIN_ANCHOR_GAP_SECONDS" \
    --target-magnitude-min "$TARGET_MAGNITUDE_MIN" \
    --out "$table"
  PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=src "$PYTHON_BIN" -m elfquake.cli join-vlf-image-features \
    --windows "$table" \
    --image-features "$VLF_IMAGE_FEATURES" \
    --out "$image_table"
done

# Coverage end from the freshness report `refresh-ingv-events.sh` just wrote,
# not `$END`. On a successful fetch these are the same value; on a failed one
# `$END` would assert coverage the catalog does not have, which is the defect
# that put 22 events' worth of false negatives into a held-out partition on
# 2026-08-21 (see MISTAKES.md).
CATALOG_END="$(catalog_coverage_end "${FRESHNESS:-data/derived/ingv/catalog_freshness.json}" "$END")"
printf 'labeling against catalog coverage end: %s\n' "$CATALOG_END"

PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=src "$PYTHON_BIN" -m elfquake.cli label-multimodal-targets \
  --input data/derived/multimodal/all_italy.prospective_vlf_image_windows.csv \
  --events "$ITALY_CURRENT_EVENTS" \
  --as-of "$AS_OF" \
  --catalog-end "$CATALOG_END" \
  --out data/derived/multimodal/all_italy.prospective_vlf_image_windows.labeled.csv

PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=src "$PYTHON_BIN" -m elfquake.cli label-multimodal-targets \
  --input data/derived/multimodal/central_italy.prospective_vlf_image_windows.csv \
  --events "$CENTRAL_CURRENT_EVENTS" \
  --as-of "$AS_OF" \
  --catalog-end "$CATALOG_END" \
  --out data/derived/multimodal/central_italy.prospective_vlf_image_windows.labeled.csv

for scope in all_italy central_italy; do
  PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=src "$PYTHON_BIN" -m elfquake.cli summarize-prospective-table \
    --input "data/derived/multimodal/${scope}.prospective_vlf_image_windows.labeled.csv" \
    --as-of "$AS_OF" \
    --out "data/derived/multimodal/${scope}.prospective_vlf_image_windows.labeled.summary.json"

  PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=src "$PYTHON_BIN" -m elfquake.cli summarize-model-readiness \
    --input "data/derived/multimodal/${scope}.prospective_vlf_image_windows.labeled.csv" \
    --out "data/derived/multimodal/${scope}.prospective_vlf_image_windows.labeled.readiness.json"
done

# Spatial fixed-cell targets. These were not on the refresh path until
# 2026-09-04, which is the item-89 pattern once more: the five
# evaluate-italy-spatial-*.sh scripts each guard SPATIAL_LABELS with
# require_fresh_inputs, but nothing wrote SPATIAL_LABELS, so the guard was
# checking a file that could only ever get older. On 2026-09-04 the live table
# was 13 days behind a current catalog and every spatial evaluation was
# reporting an August record with a September timestamp.
#
# Both designs are built. The 7-day / M>=2.5 table is the historical default
# that existing reports cite; the 1-day / M>=1.5 table carries roughly twenty
# times the held-out label transitions in era_3 and is what current model runs
# use (log item 110, docs/target-design.md).
INPUT=data/derived/multimodal/all_italy.prospective_vlf_image_windows.csv \
OUT=data/derived/multimodal/all_italy.spatial_vlf_image_windows.labeled.csv \
EVENTS="$ITALY_CURRENT_EVENTS" \
TARGET_MAGNITUDE_MIN=2.5 CELL_DEGREES=1.5 AS_OF="$AS_OF" CATALOG_END="$CATALOG_END" \
  ./scripts/build-italy-spatial-vlf-targets.sh

# The M>=1.5 catalog lives under data/{raw,derived}/ingv/m15/ so refresh-ingv-events.sh,
# which globs at -maxdepth 1, cannot sweep a lower-threshold catalog into the
# M>=2.0 combined tables. Refresh it here only if it already exists; building it
# the first time is a deliberate act, not a side effect of a routine refresh.
M15_EVENTS="data/derived/ingv/m15/events_italy_m15.current.normalized.csv"
if [[ -f "$M15_EVENTS" ]]; then
  mkdir -p data/raw/ingv/m15
  if PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=src "$PYTHON_BIN" -m elfquake.cli fetch-ingv-events \
      --start "$START" --end "$END" --min-mag 1.5 --limit 10000 --out-root data/raw/ingv/m15; then
    M15_RAW="$(find data/raw/ingv/m15 -maxdepth 1 -name 'events_italy_*.txt' | sort | tail -n 1)"
    PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=src "$PYTHON_BIN" -m elfquake.cli normalize-ingv-events \
      --raw "$M15_RAW" --out "$M15_EVENTS"
  else
    echo "M>=1.5 fetch failed; keeping existing $M15_EVENTS" >&2
  fi

  PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=src "$PYTHON_BIN" -m elfquake.cli build-prospective-vlf-windows \
    --events "$M15_EVENTS" \
    --vlf-metadata-root "$VLF_METADATA_ROOT" \
    --space-weather-root "$SPACE_WEATHER_ROOT" \
    --region-id all_italy --lookback-hours "$LOOKBACK_HOURS" --horizon-days 1 \
    --min-anchor-gap-seconds "$MIN_ANCHOR_GAP_SECONDS" --target-magnitude-min 1.5 \
    --out data/derived/multimodal/all_italy.prospective_vlf_windows.h1m15.csv

  # The join the item-104 recipe omitted, which cost every VLF ablation in that
  # item its meaning (log item 110(a), MISTAKES.md). Without it the table is
  # named *_image_windows but carries no vlf_image_* columns.
  PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=src "$PYTHON_BIN" -m elfquake.cli join-vlf-image-features \
    --windows data/derived/multimodal/all_italy.prospective_vlf_windows.h1m15.csv \
    --image-features "$VLF_IMAGE_FEATURES" \
    --out data/derived/multimodal/all_italy.prospective_vlf_image_windows.h1m15.csv

  INPUT=data/derived/multimodal/all_italy.prospective_vlf_image_windows.h1m15.csv \
  OUT=data/derived/multimodal/all_italy.spatial_vlf_image_windows.h1m15.labeled.csv \
  EVENTS="$M15_EVENTS" \
  TARGET_MAGNITUDE_MIN=1.5 CELL_DEGREES=1.5 AS_OF="$AS_OF" CATALOG_END="$CATALOG_END" \
    ./scripts/build-italy-spatial-vlf-targets.sh
fi

# The count that must precede any score (docs/next-actions.md).
# era_4 starts at the third palette (findings-log item 115); era_3 is lost.
ERA_START="${ERA_START:-2026-12-12T17:45:00Z}" ./scripts/count-label-transitions.sh \
  data/derived/multimodal/all_italy.spatial_vlf_image_windows.labeled.csv "7-day / M>=2.5" \
  data/derived/multimodal/all_italy.spatial_vlf_image_windows.h1m15.labeled.csv "1-day / M>=1.5" \
  || true
