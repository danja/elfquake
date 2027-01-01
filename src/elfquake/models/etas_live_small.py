"""Live companion: small events as triggers in the 1-day M2.5+ forecast (finding 145).

    python -m elfquake.models.etas_live_small --model <model.json> --pull <a.csv> ... --root <dir>

Runs after `etas_live cycle` with the same pull and root. For each 1-day forecast it
writes a companion, bound to it by SHA-256, in `small/forecasts/`. When the original
is scored it scores both on the same counts, with the same shape formula, in
`small/scores/`. It only reads the frozen series and never changes it. M4+ and 7 days
are left out because the correction does not help there.
Research output. It establishes no prediction skill.
"""

from __future__ import annotations

import argparse
import hashlib
import json
from datetime import datetime, timezone
from pathlib import Path

import numpy as np

from elfquake.features.common import format_utc, parse_utc
from elfquake.models.etas import cell_indices, days_since
from elfquake.models.etas_dense import trigger_field
from elfquake.models.etas_live import FrozenBackground, checked_pull, geometry, stored
from elfquake.models.etas_long import EtasModel
from elfquake.models.etas_neural import cell_log_score
from elfquake.models.etas_rolling import M0, START
from elfquake.models.etas_sequences import WEEK, components, missing_events, neighbours, shock_threshold
from elfquake.models.seismic_cycle import write_json

# Fitted on 2009 to 2026 before any live companion was issued
# (scripts/freeze-small-events.py). Do not change them during a comparison.
SHARE, RATIO = 0.5, 0.9605
SHAPE = (-1.0586, 0.6226)                    # log shape = a + b log(mean), for both models
HORIZON = 1
MODELS = ("both", "small")


def companion(model, catalog, cutoff, start, setup=None):
    """(`both`, `small`): expected M2.5+ counts per cell for the day from `start`, using events before `cutoff`."""
    region, projection, grid = setup or geometry()
    t, lat, lon, mag = catalog
    keep = (cell_indices(lat, lon, region) >= 0) & (t < cutoff)
    t, mag = t[keep], mag[keep]
    x, y = projection.xy(lat[keep], lon[keep])
    main = mag >= M0 - 1e-9
    big = (t[main], x[main], y[main], mag[main])
    curve, part = tuple(model["detection_curve"]), model["models"]["both"]
    p = part["params"]
    extra = missing_events(shock_threshold(*big, curve), curve)
    fitted = EtasModel(params=p, times=big[0], x=big[1], y=big[2], magnitudes=big[3], m0=M0, background_weights=None,
                       projection=projection, fit_start=0, fit_end=0, log_likelihood=0, device="frozen")
    frozen = FrozenBackground(grid, part["background_per_day"], p["mu"])
    background, ahead, _ = components(fitted, frozen, big, np.array([start]), HORIZON, extra)
    _, _, week = components(fitted, frozen, big, np.array([cutoff]), HORIZON, extra)
    cells, touching = grid.index(big[1], big[2]), neighbours(grid)
    seen = np.bincount(cells[(big[0] >= cutoff - WEEK) & (cells >= 0)], minlength=len(background))
    a = model["shrinkage"]
    scale = (a + seen @ touching) / (a + (week[0] + WEEK * background) @ touching)
    field = trigger_field(p, grid, t[~main], x[~main], y[~main], mag[~main], np.array([start]), HORIZON)[0]
    cascade = part["cascade"][str(HORIZON)]
    return tuple(cascade * (background * HORIZON + scale * ((1 - w) * ahead[0] + w * RATIO * field)) for w in (0.0, SHARE))



def issue(root, model_path, catalog, sources, coverage, clock, setup):
    """Write companions for open 1-day forecasts made from this same pull."""
    model, digest = json.loads(model_path.read_text()), hashlib.sha256(model_path.read_bytes()).hexdigest()
    issued = []
    for path in sorted((root / "forecasts").glob(f"*_{HORIZON}d.json")):
        target = root / "small" / "forecasts" / path.name
        report = json.loads(path.read_text())
        start = parse_utc(report["start_utc"])
        if target.exists() or start <= clock() or parse_utc(report["history_end_utc"]) != coverage:
            continue
        if report["model_sha256"] != digest:
            raise ValueError("the original forecast used another model")
        both, small = companion(model, catalog, *map(float, days_since(START, [format_utc(coverage), report["start_utc"]])),
                                setup)
        if not np.allclose(both, report["expected"]["both"], rtol=1e-6, atol=2e-9):
            raise ValueError("cannot reproduce the original forecast from this pull")
        now = clock()
        if now >= start:
            raise ValueError("too late: the forecast window has already opened")
        write_json(target, {
            "schema": "elfquake.etas_live_small.v1", "issued_utc": format_utc(now), "start_utc": report["start_utc"],
            "end_utc": report["end_utc"], "history_end_utc": report["history_end_utc"], "sources": sources,
            "forecast_sha256": hashlib.sha256(path.read_bytes()).hexdigest(), "model_sha256": digest,
            "share": SHARE, "ratio": RATIO, "shape": SHAPE, "expected_small": [float(f"{v:.9g}") for v in small]})
        issued.append(path.stem)
    return issued


def score(root):
    """Score companions whose original has been scored, on the same observed counts."""
    results = []
    for path in sorted((root / "small" / "forecasts").glob("*.json")):
        target, original = root / "small" / "scores" / path.name, root / "scores" / path.name
        if target.exists():
            results.append(json.loads(target.read_text()))
            continue
        if not original.exists():
            continue
        mine, source = json.loads(path.read_text()), root / "forecasts" / path.name
        if mine["forecast_sha256"] != hashlib.sha256(source.read_bytes()).hexdigest():
            raise ValueError(f"the original forecast changed: {path.name}")
        if parse_utc(mine["issued_utc"]) >= parse_utc(mine["start_utc"]):
            raise ValueError(f"companion issued after its window opened: {path.name}")
        observed = np.asarray(json.loads(original.read_text())["score"]["M2.5+"]["observed"])
        a, b = mine["shape"]
        result = {"start_utc": mine["start_utc"], "events": int(observed.sum()), "models": {}}
        for name, mean in (("both", json.loads(source.read_text())["expected"]["both"]), ("small", mine["expected_small"])):
            mean = stored(mean)
            result["models"][name] = {"expected": round(float(mean.sum()), 6), "log_score": float(
                cell_log_score(observed, mean, np.exp(a + b * np.log(mean))).sum())}
        write_json(target, result)
        results.append(result)
    return results


def cycle(model_path, pulls, root, now=None):
    clock = (lambda: now) if now else (lambda: datetime.now(timezone.utc))
    catalog, sources, coverage = checked_pull(pulls, clock())
    issued, scores = issue(root, model_path, catalog, sources, coverage, clock, geometry()), score(root)
    events = sum(s["events"] for s in scores)
    total = {m: sum(s["models"][m]["log_score"] for s in scores) for m in MODELS}
    summary = {"coverage_end_utc": format_utc(coverage), "days": len(scores), "events": events,
               "expected": {m: round(sum(s["models"][m]["expected"] for s in scores), 3) for m in MODELS},
               "gain_per_event_small_vs_both": round((total["small"] - total["both"]) / events, 4) if events else None,
               "retrospective_gain": 0.0235}
    write_json(root / "small" / "summary.json", summary, replace=True)
    return {"issued": issued, **summary}


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--model", type=Path, required=True)
    parser.add_argument("--pull", type=Path, nargs="+", required=True)
    parser.add_argument("--root", type=Path, required=True)
    args = parser.parse_args()
    print(json.dumps(cycle(args.model, args.pull, args.root)))


if __name__ == "__main__":
    main()
