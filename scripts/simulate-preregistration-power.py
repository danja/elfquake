#!/usr/bin/env python3
"""False-positive rate and power of the registered count test (findings log item 138).

Uses real INGV counts and frozen ETAS forecasts for September to December 2026.
The VLF features are synthetic: eight autoregressive series with a two-day
memory. The first also carries a planted link of strength `rho` to the coming
day's regional event count relative to ETAS. Nothing here uses real VLF.

    PYTHONPATH=src OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 \
      .venv/bin/python scripts/simulate-preregistration-power.py --out <report.json>

100 repeats take about a minute on nine free cores. Finding 138 used 200.
"""

from __future__ import annotations

import argparse
import csv
import json
from multiprocessing import get_context
from pathlib import Path
import tempfile

import numpy as np

ANCHORS_PER_DAY = 8      # the registered test uses 48; thinner anchors keep this fast
RECORD_DAYS, TRAIN_DAYS, TEST_START_DAY = 64, 33, 34
FIT_START_DAY, FIT_END_DAY, LAST_DAY = 14.0, 64.0, 173.0
ORIGIN = "2026-06-29T00:00:00Z"
STRENGTHS = (0.0, 0.4, 0.7, 1.0)


def prepare(labeled: Path, events: Path, out: Path) -> None:
    from elfquake.models.etas import Projection, cell_indices, fit_etas, read_catalog

    with labeled.open(newline="", encoding="utf-8") as handle:
        cells = sorted({
            (row["target_cell_id"], float(row["target_cell_latitude"]),
             float(row["target_cell_longitude"]), float(row["target_cell_degrees"]))
            for row in csv.DictReader(handle)
        })
    cells = [cell[1:] for cell in cells]
    t, lat, lon, mag = read_catalog(events, magnitude_min=1.5, rectangles_deg=cells, origin_utc=ORIGIN)
    projection = Projection(float(np.mean([c[0] for c in cells])), float(np.mean([c[1] for c in cells])))
    model = fit_etas(times=t, latitudes=lat, longitudes=lon, magnitudes=mag, m0=1.5,
                     fit_start=FIT_START_DAY, fit_end=FIT_END_DAY, projection=projection)
    anchors = np.arange(FIT_END_DAY, LAST_DAY, 1 / ANCHORS_PER_DAY)
    expected = model.expected_counts(
        anchor_days=anchors, horizon_days=1.0, trigger_catalog=(t, lat, lon, mag),
        rectangles=[projection.cell_rectangle(*cell) for cell in cells],
    )
    cell_of = cell_indices(lat, lon, cells)

    def counts(start, end):
        return np.array([
            np.bincount(cell_of[(t >= a + start) & (t < a + end) & (cell_of >= 0)], minlength=len(cells))
            for a in anchors
        ], dtype=float)

    recent = np.stack([np.log1p(counts(-days, 0)) for days in (1, 7, 30)], axis=2)
    np.savez(out, anchors=anchors, expected=expected, counts=counts(0, 1), recent=recent)


def one_repeat(job):
    from elfquake.models.count_target import _fit_and_score

    data_path, strength, seed = job
    data = np.load(data_path)
    rng = np.random.default_rng(1000 * seed + int(strength * 10))
    size = RECORD_DAYS * ANCHORS_PER_DAY
    first = int(rng.integers(0, len(data["anchors"]) - size + 1))
    window = slice(first, first + size)
    counts, expected, recent, anchors = (data[k][window] for k in ("counts", "expected", "recent", "anchors"))
    train = np.arange(size) < TRAIN_DAYS * ANCHORS_PER_DAY
    test = np.arange(size) >= TEST_START_DAY * ANCHORS_PER_DAY
    hour = np.stack([np.sin(2 * np.pi * anchors), np.cos(2 * np.pi * anchors)], axis=1)

    memory = np.exp(-1 / (2 * ANCHORS_PER_DAY))
    vlf = rng.normal(size=(size, 8))
    for i in range(1, size):
        vlf[i] = memory * vlf[i - 1] + np.sqrt(1 - memory ** 2) * vlf[i]
    signal = np.log((counts.sum(axis=1) + 0.5) / (expected.sum(axis=1) + 0.5))
    signal = (signal - signal.mean()) / signal.std()
    vlf[:, 0] = strength * signal + np.sqrt(1 - strength ** 2) * vlf[:, 0]

    results = {}
    for scope in ("cell", "regional"):
        if scope == "regional":
            y, e = counts.sum(axis=1, keepdims=True), expected.sum(axis=1, keepdims=True)
            r = np.log1p(np.expm1(recent).sum(axis=1, keepdims=True))
        else:
            y, e, r = counts, expected, recent
        controls = np.broadcast_to(hour[:, None], (size, y.shape[1], 2)).copy()
        log_etas = np.log(np.clip(e, 1e-6, None))[..., None]
        for name, base, offset in (("etas", controls, e),
                                   ("clustering_etas", np.concatenate([r, controls, log_etas], axis=2), None)):
            def increment(features):
                return _fit_and_score(y, base, features, train, test, 1.0,
                                      name=name, expected=offset)["vlf_increment"]
            real = increment(vlf)
            shifted = [increment(np.roll(vlf, day * ANCHORS_PER_DAY, axis=0)) for day in range(1, RECORD_DAYS)]
            p_value = (1 + sum(value >= real for value in shifted)) / RECORD_DAYS
            results[f"{scope}/{name}"] = (real > 0 and p_value <= 0.05, real)
    return strength, results


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--labeled", type=Path, default=Path(
        "data/derived/multimodal/all_italy.spatial_vlf_image_windows.h1m15.labeled.csv"))
    parser.add_argument("--events", type=Path, default=Path(
        "data/derived/ingv/m15/events_italy_m15.current.normalized.csv"))
    parser.add_argument("--repeats", type=int, default=100)
    parser.add_argument("--processes", type=int, default=9)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    collected: dict[tuple[str, float], list] = {}
    with tempfile.TemporaryDirectory() as tmp:
        data_path = Path(tmp) / "counts.npz"
        prepare(args.labeled, args.events, data_path)
        jobs = [(str(data_path), s, seed) for seed in range(args.repeats) for s in STRENGTHS]
        with get_context("spawn").Pool(args.processes) as pool:
            for strength, results in pool.imap_unordered(one_repeat, jobs):
                for design, value in results.items():
                    collected.setdefault((design, strength), []).append(value)
    rows = [
        {"design": design, "planted_strength": strength, "repeats": len(values),
         "pass_rate": round(float(np.mean([v[0] for v in values])), 4),
         "median_increment": round(float(np.median([v[1] for v in values])), 5)}
        for (design, strength), values in sorted(collected.items())
    ]
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps({"null": "day_aligned", "rows": rows}, indent=2) + "\n", encoding="utf-8")
    for row in rows:
        print(f"{row['design']:26s} rho={row['planted_strength']:.1f} pass={row['pass_rate']:.2f} "
              f"median increment={row['median_increment']:+.4f} (n={row['repeats']})")


if __name__ == "__main__":
    main()
