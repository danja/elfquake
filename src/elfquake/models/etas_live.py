"""Prospective series for the sequence-aware ETAS forecast (finding 142).

    python -m elfquake.models.etas_live fit --events <M2 catalog.csv> --data-end <utc> --out <model.json>
    python -m elfquake.models.etas_live cycle --model <model.json> --pull <a.csv> <b.csv> --root <dir>

`fit` freezes every parameter. `cycle` issues the forecast for the next UTC day
and the seven days from the same midnight, using only events before the end of
the pull, then scores closed windows. Forecasts and scores are written once.
Research output. It is not a warning service and establishes no prediction skill.
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import json
from datetime import datetime, timedelta, timezone
from pathlib import Path

import numpy as np

from elfquake.features.common import format_utc, parse_utc
from elfquake.models.etas import Projection, cell_indices, days_since
from elfquake.models.etas_long import EtasModel, cascade_factor, fit_etas_sparse, load_catalog
from elfquake.models.etas_rolling import (
    BURN_IN_DAYS, M0, START, TARGET_LARGE, large_fraction, log_likelihood, recent_blend, scoring_grid,
)
from elfquake.models.etas_sequences import (
    CATALOG_MIN, WEEK, blackouts, components, expected, fit_detection, missing_events, neighbours,
    shock_threshold,
)
from elfquake.models.etas_simulation import log_score
from elfquake.models.seismic_coverage import grids, italy_polygons
from elfquake.models.seismic_cycle import write_json

HORIZONS = (1, 7)
SHRINKAGE = 1.0             # chosen in every year of the retrospective test after the first
HISTORY_DAYS = 380.0        # the Omori kernel ends at 365 days
REPORTING_DELAY = timedelta(hours=12)
MODELS = ("recent_smoothed", "base", "both")
# Negative binomial shape per cell, days ahead -> model, fitted on 2009 to 2026 before
# any live window was scored (scripts/freeze-live-scoring.py). Do not change them.
WIDE_SHAPE = {1: {"recent_smoothed": 0.03, "base": 0.1, "both": 0.1},
              7: {"recent_smoothed": 0.1, "base": 0.1, "both": 0.1}}
LEAST = 5e-10               # the first forecasts kept 9 decimals, so a stored 0 means less than this


def stored(values):
    """Expected counts of a saved forecast, never zero."""
    values = np.asarray(values, dtype=float)
    return np.where(values > 0, values, LEAST)


def geometry():
    polygons = italy_polygons()
    region = grids(polygons)[1]
    projection = Projection(*np.mean(region, axis=0)[:2])
    return region, projection, scoring_grid(projection, polygons)


def fit(events_csv, data_end, device="auto", start=None):
    region, projection, grid = geometry()
    end = float(days_since(START, [data_end])[0])
    t, lat, lon, mag = load_catalog(events_csv, magnitude_min=CATALOG_MIN, start_utc=START)
    keep = (cell_indices(lat, lon, region) >= 0) & (t < end)
    t, lat, lon, mag = (v[keep] for v in (t, lat, lon, mag))
    x, y = projection.xy(lat, lon)
    curve = fit_detection(t, x, y, mag)
    main = mag >= M0 - 1e-9
    t, lat, lon, mag, x, y = (v[main] for v in (t, lat, lon, mag, x, y))
    extra = missing_events(shock_threshold(t, x, y, mag, curve), curve)
    settings = dict(times=t, latitudes=lat, longitudes=lon, magnitudes=mag, m0=M0, fit_start=BURN_IN_DAYS,
                    fit_end=end, projection=projection, device=device)
    start = start or {}
    models = {"base": fit_etas_sparse(**settings, start=start.get("base")),
              "both": fit_etas_sparse(**settings, start=start.get("both"), missing=extra,
                                      excluded=blackouts(t, mag, curve))}
    fitted = t >= BURN_IN_DAYS
    fraction, b = large_fraction(mag[fitted])
    smooth = fitted.sum() / (end - BURN_IN_DAYS) * grid.density_mass(x[fitted], y[fitted], np.ones(fitted.sum()))
    return {
        "schema": "elfquake.etas_live_model.v1", "fit_events_csv": str(events_csv), "fit_end_utc": data_end,
        "fit_events": len(t), "m0": M0, "target_large": TARGET_LARGE, "large_fraction": fraction, "b_value": b,
        "detection_curve": list(curve), "shrinkage": SHRINKAGE, "cells": np.flatnonzero(grid.active).tolist(),
        "smoothed_per_day": smooth.tolist(),
        "models": {name: {
            "params": m.params, "background_per_day": (m.params["mu"] * grid.density_mass(
                m.x, m.y, m.background_weights)).tolist(),
            "cascade": {str(h): cascade_factor(m.params, m.magnitudes, M0, h) for h in HORIZONS},
        } for name, m in models.items()},
    }


class FrozenBackground:
    """Stands in for the grid so `components` uses the stored background map."""

    def __init__(self, grid, per_day, mu):
        self.trigger_mass, self.share = grid.trigger_mass, np.asarray(per_day) / mu

    def density_mass(self, *_):
        return self.share


def forecast(model, catalog, cutoff, start, horizon, setup=None):
    """Expected M0+ counts per cell in [start, start + horizon) from events before `cutoff` (days)."""
    region, projection, grid = setup or geometry()
    if np.flatnonzero(grid.active).tolist() != model["cells"]:
        raise ValueError("the scoring cells differ from those of the fitted model")
    t, lat, lon, mag = catalog
    keep = (cell_indices(lat, lon, region) >= 0) & (t < cutoff) & (mag >= M0 - 1e-9)
    t, mag = t[keep], mag[keep]
    x, y = projection.xy(lat[keep], lon[keep])
    cells, touching = grid.index(x, y), neighbours(grid)
    known, issue = np.array([cutoff]), np.array([start])
    seen = np.bincount(cells[(t >= cutoff - WEEK) & (cells >= 0)], minlength=len(model["cells"]))
    curve = tuple(model["detection_curve"])
    extra = missing_events(shock_threshold(t, x, y, mag, curve), curve)
    out = {"recent_smoothed": recent_blend(np.asarray(model["smoothed_per_day"]), t, cells, known, horizon)[0]}
    for name in ("base", "both"):
        part = model["models"][name]
        fitted = EtasModel(params=part["params"], times=t, x=x, y=y, magnitudes=mag, m0=M0,
                           background_weights=None, projection=projection, fit_start=0, fit_end=0,
                           log_likelihood=0, device="frozen")
        frozen = FrozenBackground(grid, part["background_per_day"], part["params"]["mu"])
        used = extra if name == "both" else None
        background, ahead, _ = components(fitted, frozen, (t, x, y, mag), issue, horizon, used)
        _, _, week = components(fitted, frozen, (t, x, y, mag), known, horizon, used)
        data = {"m_background": background[None] * horizon, "m_ahead": ahead,
                "m_week": (week + WEEK * background) @ touching, "week_observed": (seen @ touching)[None],
                "m_cascade": np.array([part["cascade"][str(horizon)]])}
        out[name] = expected(data, "m", model["shrinkage"] if name == "both" else None)[0]
    return out


def read_pull(paths):
    """Merge normalized pulls into one catalog, refusing capped, failed or gapped ones."""
    sources = []
    for path in paths:
        header, first = path.read_text(encoding="utf-8").splitlines()[:2]
        raw = Path(dict(zip(header.split(","), next(csv.reader([first]))))["raw_file"])
        meta = json.loads(Path(f"{raw}.metadata.json").read_text())
        rows = sum(1 for line in raw.read_bytes().splitlines() if line.strip() and not line.startswith(b"#"))
        if meta["status"] != 200 or rows >= int(meta["limit"]) or float(meta["min_magnitude"]) > CATALOG_MIN:
            raise ValueError(f"unusable or capped pull: {raw}")
        sources.append({"raw_file": str(raw), "url": meta["url"], "start_utc": meta["start_utc"],
                        "end_utc": meta["end_utc"], "captured_at_utc": meta["captured_at_utc"]})
    sources.sort(key=lambda s: s["start_utc"])
    if any(a["end_utc"] != b["start_utc"] for a, b in zip(sources, sources[1:])):
        raise ValueError("the pulls do not join without a gap")
    parts = np.concatenate([load_catalog(p, magnitude_min=CATALOG_MIN, start_utc=START) for p in paths], axis=1)
    return np.unique(parts, axis=1), sources


def score(report, catalog, setup=None):
    region, projection, grid = setup or geometry()
    t, lat, lon, mag = catalog
    start = float(days_since(START, [report["start_utc"]])[0])
    cells = grid.index(*projection.xy(lat, lon))
    window = (cells >= 0) & (t >= start) & (t < start + report["horizon_days"])
    shape, result = WIDE_SHAPE[report["horizon_days"]], {}
    for target, minimum, scale in (("M2.5+", M0, 1.0), ("M4+", TARGET_LARGE, report["large_fraction"])):
        observed = np.bincount(cells[window & (mag >= minimum - 1e-9)], minlength=len(report["cells"]))
        values = {}
        for m in MODELS:
            mean = stored(report["expected"][m])[None] * scale
            values[m] = {"expected": float(mean.sum()),
                         "log_likelihood": float(log_likelihood(observed[None], mean)[0]),
                         "wide_log_score": float(log_score(observed[None], mean, mean / shape[m])[0])}
        result[target] = {"observed": observed.tolist(), "events": int(observed.sum()), "models": values}
    return result


def summarize(scores):
    """Non-overlapping windows only: every day, and seven-day windows that start on a Monday."""
    summary = {}
    for horizon in HORIZONS:
        used = [s for s in scores if s["horizon_days"] == horizon
                and (horizon == 1 or parse_utc(s["start_utc"]).weekday() == 0)]
        for target in ("M2.5+", "M4+"):
            events = sum(s["score"][target]["events"] for s in used)
            gains = {}
            for label, key in (("gain_per_event_vs_recent", "log_likelihood"),
                               ("wide_gain_per_event_vs_recent", "wide_log_score")):
                total = {m: sum(s["score"][target]["models"][m][key] for s in used) for m in MODELS}
                gains[label] = {m: round((total[m] - total["recent_smoothed"]) / events, 4)
                                for m in MODELS} if events else None
            summary[f"{horizon}d_{target}"] = {
                "windows": len(used), "events": events,
                "expected": {m: round(sum(s["score"][target]["models"][m]["expected"] for s in used), 3) for m in MODELS},
                **gains}
    return summary


def checked_pull(pulls, now):
    catalog, sources = read_pull(pulls)
    coverage = parse_utc(sources[-1]["end_utc"])
    if not now - timedelta(hours=2) <= coverage <= now:
        raise ValueError("the pull is stale or ends in the future")
    if now - parse_utc(sources[0]["start_utc"]) < timedelta(days=HISTORY_DAYS):
        raise ValueError(f"the pull must reach back {HISTORY_DAYS:g} days")
    return catalog, sources, coverage


def score_closed(root, catalog, sources, coverage, setup):
    """Score every closed, unscored window once. Returns (all scores, pending names)."""
    scores, pending = [], []
    for path in sorted((root / "forecasts").glob("*.json")):
        report, target = json.loads(path.read_text()), root / "scores" / path.name
        if target.exists():
            scores.append(json.loads(target.read_text()))
        elif parse_utc(report["end_utc"]) + REPORTING_DELAY <= coverage:
            result = {"name": path.stem, "start_utc": report["start_utc"], "horizon_days": report["horizon_days"], "scored_with": sources,
                      "forecast_sha256": hashlib.sha256(path.read_bytes()).hexdigest(),
                      "score": score(report, catalog, setup)}
            write_json(target, result)
            scores.append(result)
        else:
            pending.append(path.stem)
    return scores, pending


def issue(path, model_path, model, catalog, sources, start, horizon, clock, setup, **extra):
    """Write one forecast, which must be complete before its window opens."""
    history_end = sources[-1]["end_utc"]
    cutoff, begin = days_since(START, [history_end, format_utc(start)])
    values = forecast(model, catalog, float(cutoff), float(begin), horizon, setup)
    issued = clock()
    if issued >= start:
        raise ValueError("too late: the forecast window has already opened")
    report = {
        "schema": "elfquake.etas_live_forecast.v1", "issued_utc": format_utc(issued),
        "start_utc": format_utc(start), "end_utc": format_utc(start + timedelta(days=horizon)),
        "horizon_days": horizon, "history_end_utc": history_end, "sources": sources,
        "model": str(model_path), "model_sha256": hashlib.sha256(model_path.read_bytes()).hexdigest(),
        "cells": model["cells"], "large_fraction": model["large_fraction"],
        "expected": {m: [float(f"{v:.9g}") for v in values[m]] for m in MODELS}}
    write_json(path, {**report, **{k: v(report) if callable(v) else v for k, v in extra.items()}})
    return report


def cycle(model_path, pulls, root, now=None):
    clock = (lambda: now) if now else (lambda: datetime.now(timezone.utc))
    now = clock()
    model = json.loads(model_path.read_text())
    catalog, sources, coverage = checked_pull(pulls, now)
    setup = geometry()
    start = (now + timedelta(days=1)).replace(hour=0, minute=0, second=0, microsecond=0)
    for horizon in HORIZONS:
        path = root / "forecasts" / f"{start:%Y-%m-%d}_{horizon}d.json"
        if path.exists():
            continue
        issue(path, model_path, model, catalog, sources, start, horizon, clock, setup)
    scores, pending = score_closed(root, catalog, sources, coverage, setup)     # last, so a fault here cannot stop an issue
    summary = {"coverage_end_utc": format_utc(coverage), "pending": pending, "scores": summarize(scores)}
    write_json(root / "summary.json", summary, replace=True)
    return summary


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    commands = parser.add_subparsers(dest="command", required=True)
    make = commands.add_parser("fit")
    make.add_argument("--events", type=Path, required=True)
    make.add_argument("--data-end", required=True)
    make.add_argument("--device", default="auto")
    make.add_argument("--out", type=Path, required=True)
    turn = commands.add_parser("cycle")
    turn.add_argument("--model", type=Path, required=True)
    turn.add_argument("--pull", type=Path, nargs="+", required=True)
    turn.add_argument("--root", type=Path, required=True)
    args = parser.parse_args()
    if args.command == "fit":
        write_json(args.out, fit(args.events, args.data_end, args.device))
        print(f"model: {args.out}")
    else:
        print(json.dumps(cycle(args.model, args.pull, args.root), indent=2))


if __name__ == "__main__":
    main()
