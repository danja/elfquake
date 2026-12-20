#!/usr/bin/env bash
# Copy data/raw to a second disk. Raw captures (Cumiana in particular) cannot be
# re-fetched, so this is the only second copy (MISTAKES.md, 2026-12-20).
#
# Append-only: files deleted from data/raw are kept at the destination.
# BACKUP_DEST must already exist; the script never creates a mount point, so an
# unmounted disk fails loudly instead of filling the root filesystem.
set -euo pipefail

BACKUP_DEST="${BACKUP_DEST:?set BACKUP_DEST to a directory on a second disk}"
SRC="${SRC:-data/raw}"
# Space-separated paths under SRC to skip, e.g. "vlf/japan" (re-fetchable from ISEE).
BACKUP_EXCLUDE="${BACKUP_EXCLUDE:-}"
STAMP_FILE="$BACKUP_DEST/elfquake-raw.last-backup"

[[ -d "$SRC" ]] || { echo "source missing: $SRC" >&2; exit 2; }
[[ -d "$BACKUP_DEST" ]] || { echo "backup destination missing (disk not mounted?): $BACKUP_DEST" >&2; exit 3; }

src_dev="$(stat -c %d "$SRC")"
dst_dev="$(stat -c %d "$BACKUP_DEST")"
if [[ "$src_dev" == "$dst_dev" && "${ALLOW_SAME_DEVICE:-0}" != "1" ]]; then
  echo "refusing: $BACKUP_DEST is on the same device as $SRC" >&2
  exit 4
fi

mkdir -p "$BACKUP_DEST/elfquake-raw"
excludes=()
for path in $BACKUP_EXCLUDE; do excludes+=(--exclude "/$path"); done
rsync -a --partial --info=stats1 "${excludes[@]}" "$SRC/" "$BACKUP_DEST/elfquake-raw/"
date -u +%Y-%m-%dT%H:%M:%SZ > "$STAMP_FILE"
echo "backup complete: $SRC -> $BACKUP_DEST/elfquake-raw ($(cat "$STAMP_FILE"))"
