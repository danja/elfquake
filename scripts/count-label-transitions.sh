#!/usr/bin/env bash
# Count held-out label transitions for a labeled spatial target table.
#
# The rule in docs/next-actions.md is "print the transition count before the
# score". This is the tool that prints it. Rows are not observations: anchors
# are 30 minutes apart against a multi-day horizon, so consecutive target
# windows for a cell overlap by more than 99% and a cell's label can only change
# when an event enters or leaves its horizon. The honest sample size is the
# number of those changes (log items 103, 110).
#
# ERA_START restricts the count to one capture era. Item 96 forbids pooling
# across the 2026-07-06/2026-07-11 palette shift for anything derived from
# Cumiana pixel colour, so the era_3 figure is the one to quote for a VLF claim;
# the pooled figure overstates the evidence available to any single run.
set -euo pipefail

PYTHON_BIN="${PYTHON_BIN:-.venv/bin/python}"
ERA_START="${ERA_START:-}"
TRAIN_FRACTION="${TRAIN_FRACTION:-0.8}"

if [[ "$#" -eq 0 ]]; then
  echo "usage: [ERA_START=<utc>] $0 <labeled.csv> [label] ..." >&2
  exit 64
fi

ERA_START="$ERA_START" TRAIN_FRACTION="$TRAIN_FRACTION" "$PYTHON_BIN" - "$@" <<'PYEOF'
import collections, csv, os, sys

era_start = os.environ.get("ERA_START") or ""
train_fraction = float(os.environ.get("TRAIN_FRACTION", "0.8"))
TRUE = {"1", "True", "true"}


def report(path, label):
    rows = [
        r for r in csv.DictReader(open(path, newline="", encoding="utf-8"))
        if r.get("target_status") == "labeled" and r["window_start_utc"] >= era_start
    ]
    if not rows:
        print(f"{label}: no labeled rows at or after {era_start or 'start of record'}")
        return
    times = sorted({r["window_start_utc"] for r in rows})
    cut = times[int(len(times) * train_fraction)]
    by_cell = collections.defaultdict(list)
    for r in rows:
        by_cell[r["target_cell_id"]].append((r["window_start_utc"], r["target_occurred"]))

    full = held = two_class = held_rows = positives = 0
    for seq in by_cell.values():
        seq.sort()
        tail = [v for t, v in seq if t >= cut]
        held_rows += len(tail)
        positives += sum(1 for v in tail if v in TRUE)
        if len(set(tail)) > 1:
            two_class += 1
        for i in range(1, len(seq)):
            if seq[i][1] != seq[i - 1][1]:
                full += 1
                if seq[i][0] >= cut:
                    held += 1

    scope = f"era from {era_start}" if era_start else "whole record"
    print(f"{label}  [{scope}]")
    print(f"   anchors {len(times)}  labeled rows {len(rows)}  cells {len(by_cell)}")
    print(f"   span {times[0]} .. {times[-1]}  holdout opens {cut}")
    print(f"   held-out rows {held_rows}  positives {positives}"
          f"  positive rate {positives / max(held_rows, 1):.4f}")
    print(f"   transitions: full-record {full}   HELD OUT {held}"
          f"   two-class cells held out {two_class}/{len(by_cell)}")
    print()


args = sys.argv[1:]
while args:
    path = args.pop(0)
    label = args.pop(0) if args and not args[0].endswith(".csv") else path.split("/")[-1]
    report(path, label)
PYEOF
