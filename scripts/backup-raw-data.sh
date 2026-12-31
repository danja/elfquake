#!/usr/bin/env bash
# Copy data/raw and the live forecast record to a second disk.
#
# Raw data: captures (Cumiana in particular) cannot be re-fetched, so this is the
# only second copy (MISTAKES.md, 2026-12-20).
#
# Live record: forecasts, scores, signed dates and the frozen settings they use.
# It also holds the prepared Moshiri input that the registered test needs.
# The copied forecasts are then checked against the ledger's SHA-256 list.
#
# Append-only: files deleted from the source are kept at the destination. If a
# file of the live record changes, the old version goes to elfquake-live-replaced/.
# BACKUP_DEST must already exist; the script never creates a mount point, so an
# unmounted disk fails loudly instead of filling the root filesystem.
set -euo pipefail

BACKUP_DEST="${BACKUP_DEST:?set BACKUP_DEST to a directory on a second disk}"
SRC="${SRC:-data/raw}"
# Space-separated paths under SRC to skip. Only list data that can be fetched again now.
BACKUP_EXCLUDE="${BACKUP_EXCLUDE:-}"
STAMP_FILE="$BACKUP_DEST/elfquake-raw.last-backup"
DERIVED="${DERIVED:-data/derived}"
LEDGER=reports/forecast_ledger
# Every live series in src/elfquake/forecast_ledger.py must be under one of these.
LIVE=(reports/seismic_cycle reports/etas_live reports/etas_after_shock reports/etas_shock_chance_live
  reports/weekly models/etas_live models/etas_shock_chance models/shaking models/weekly_shaking
  vlf_tiles/isee_mos.npz vlf_tiles/isee_mos.index.csv)

[[ -d "$SRC" ]] || { echo "source missing: $SRC" >&2; exit 2; }
[[ -d "$BACKUP_DEST" ]] || { echo "backup destination missing (disk not mounted?): $BACKUP_DEST" >&2; exit 3; }

src_dev="$(stat -c %d "$SRC")"
dst_dev="$(stat -c %d "$BACKUP_DEST")"
if [[ "$src_dev" == "$dst_dev" && "${ALLOW_SAME_DEVICE:-0}" != "1" ]]; then
  echo "refusing: $BACKUP_DEST is on the same device as $SRC" >&2
  exit 4
fi

copy_live() {
  local now live="$BACKUP_DEST/elfquake-live" paths=() path old shrunk=0
  now="$(date -u +%Y-%m-%dT%H-%M-%SZ)"
  for path in "$LEDGER" "${LIVE[@]}"; do
    if [[ -e "$DERIVED/$path" ]]; then
      paths+=("$path")
    elif [[ -e "$live/$path" ]]; then
      echo "in the backup but missing here: $DERIVED/$path" >&2
      return 5
    fi  # Otherwise it does not exist yet, such as a series that has not issued anything.
  done
  [[ -d "$DERIVED/$LEDGER" ]] || { echo "source missing: $DERIVED/$LEDGER" >&2; return 2; }
  mkdir -p "$live" || return
  old="$live/$LEDGER/ledger.txt"
  if [[ -f "$old" ]] && ! cmp -s -n "$(stat -c %s "$old")" "$old" "$DERIVED/$LEDGER/ledger.txt"; then
    echo "the ledger no longer starts with the lines already backed up" >&2
    shrunk=6  # Copy anyway: the old ledger is kept in elfquake-live-replaced/.
  fi
  # The ledger goes first, so every forecast it lists already exists when the rest is copied.
  for path in "${paths[@]}"; do
    rsync -a --relative --backup --backup-dir="$BACKUP_DEST/elfquake-live-replaced/$now" \
      "$DERIVED/./$path" "$live/" || return
  done
  (cd "$live/reports" && sha256sum --check --quiet --strict forecast_ledger/ledger.txt) || return
  [[ "$shrunk" == 0 ]] || return "$shrunk"
  date -u +%Y-%m-%dT%H:%M:%SZ > "$BACKUP_DEST/elfquake-live.last-backup"
  echo "live record copied and checked: $(wc -l < "$live/$LEDGER/ledger.txt") forecasts"
}

# The live record is small and goes first. If it fails, raw data is still copied and the run still fails.
status=0
copy_live || { status=$?; echo "LIVE RECORD BACKUP FAILED" >&2; }

mkdir -p "$BACKUP_DEST/elfquake-raw"
excludes=()
for path in $BACKUP_EXCLUDE; do excludes+=(--exclude "/$path"); done
rsync -a --partial --info=stats1 "${excludes[@]}" "$SRC/" "$BACKUP_DEST/elfquake-raw/"
date -u +%Y-%m-%dT%H:%M:%SZ > "$STAMP_FILE"
echo "backup complete: $SRC -> $BACKUP_DEST/elfquake-raw ($(cat "$STAMP_FILE"))"
exit "$status"
