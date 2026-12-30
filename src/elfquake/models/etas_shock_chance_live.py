"""Live chance of another M4+ nearby, issued about 3 hours after every M4+ (finding 148).

    python -m elfquake.models.etas_shock_chance_live freeze --events <csv> --stores <a.npz> ... --out <settings.json>
    python -m elfquake.models.etas_shock_chance_live cycle --model <model.json> --settings <settings.json> --root <dir>

`freeze` learns the settings of `etas`, `activity` and `rate` from every past window.
`cycle` asks INGV for recent M4+ events. For one that is 3 to 6 hours old it pulls the
full catalog and writes a 1-day and a 7-day forecast before their window opens. Closed
windows are scored once, from the M4+ list alone. The ETAS model is the frozen one of
`etas_live`. See docs/etas-shock-chance.md.
Research output. It is not a warning service and establishes no prediction skill.
"""

from __future__ import annotations

import argparse
import hashlib
import json
from datetime import datetime, timedelta, timezone
from pathlib import Path

import numpy as np

from elfquake.connectors.ingv import build_event_url
from elfquake.features.common import format_utc, parse_utc
from elfquake.http import fetch_bytes
from elfquake.models.etas import cell_indices, days_since
from elfquake.models.etas_after_shock import LEAD, LOOKBACK, due, full_pull, newly_missed, parse_shocks
from elfquake.models.etas_live import HORIZONS, REPORTING_DELAY, checked_pull, forecast, geometry
from elfquake.models.etas_rolling import M0, START, TARGET_LARGE
from elfquake.models.etas_sequences import WEEK, neighbours
from elfquake.models.etas_shock_chance import (
    MULTIPLIERS, SHAPES, apply_logistic, fit_logistic, grid_weight, log_score, prepared, sequences,
)
from elfquake.models.seismic_cycle import write_json

SERIES_START = datetime(2026, 12, 31, tzinfo=timezone.utc)
PULL_GAP = timedelta(minutes=55)             # full pulls in a sequence are at least this far apart
ROW_LIMIT = 1000
MODELS = ("rate", "activity", "etas")
READING = {"windows": 30, "sequences": 15}   # draw no conclusion before both are reached


def freeze(events_csv, stores):
    out = {"schema": "elfquake.etas_shock_chance_settings.v1", "multipliers": MULTIPLIERS.tolist(),
           "shapes": SHAPES.tolist(), "horizons": {}}
    for horizon, (data, found, mean) in prepared(events_csv, stores).items():
        outcome = found["M4+"]
        centre, spread, beta = fit_logistic(found["features"], outcome.astype(float))
        out["horizons"][str(horizon)] = {
            "windows": len(outcome), "yes": int(outcome.sum()), "rate": (outcome.sum() + 0.5) / (len(outcome) + 1),
            "activity": {"centre": centre.tolist(), "spread": spread.tolist(), "beta": beta.tolist()},
            "etas_weight": grid_weight(mean["M4+"], outcome).tolist()}
    return out


def etas_chance(settings, horizon, mean):
    q, r = np.array(settings["multipliers"])[:, None], np.array(settings["shapes"])[None]
    chance = -np.expm1(-r * np.log1p(q * mean / r))
    return float((np.array(settings["horizons"][str(horizon)]["etas_weight"]) * chance).sum())


def chances(model, settings, catalog, cutoff, start, horizon, shock, setup):
    """Chance of another M4+ near `shock` in the window, from events before `cutoff` (days)."""
    region, projection, grid = setup
    cell = grid.index(*projection.xy(np.array([shock["latitude"]]), np.array([shock["longitude"]])))[0]
    near = neighbours(grid)[cell] > 0
    t, lat, lon, magnitudes = catalog
    cells = grid.index(*projection.xy(lat, lon))
    past = (cell_indices(lat, lon, region) >= 0) & (cells >= 0) & near[cells] & (magnitudes >= M0 - 1e-9)
    past = magnitudes[past & (t >= cutoff - WEEK) & (t < cutoff)]
    features = np.array([shock["magnitude"], max(past.max(initial=0), shock["magnitude"]), np.log(max(len(past), 1))])
    mean = float(forecast(model, catalog, cutoff, start, horizon, setup)["both"][near].sum() * model["large_fraction"])
    part = settings["horizons"][str(horizon)]
    fit = [np.array(part["activity"][k]) for k in ("centre", "spread", "beta")]
    return {"near_cells": np.array(model["cells"])[near].tolist(), "nearby_events_7d": len(past),
            "largest_nearby_7d": float(features[1]), "expected_near": round(mean, 6),
            "chance": {"rate": round(part["rate"], 6), "activity": round(apply_logistic(fit, features), 6),
                       "etas": round(etas_chance(settings, horizon, mean), 6)}}


def fetch_large(now, since):
    """(response text, URL) for M4+ events in the query box from `since` to `now`."""
    url = build_event_url(format_utc(since), format_utc(now), min_magnitude=TARGET_LARGE, limit=ROW_LIMIT)
    capture = fetch_bytes(url)
    if capture.status not in (200, 204):
        raise ValueError(f"INGV answered {capture.status}")
    text = capture.body.decode("utf-8")
    if sum(1 for line in text.splitlines() if line.strip() and not line.startswith("#")) >= ROW_LIMIT:
        raise ValueError("the M4+ list is capped")
    return text, url


def waiting(root):
    """Forecasts without a score, oldest window first."""
    rows = [(json.loads(p.read_text()), p) for p in (root / "forecasts").glob("*.json")
            if not (root / "scores" / p.name).exists()]
    return sorted(rows, key=lambda r: r[0]["start_utc"])


def score_closed(root, events, now, evidence, setup):
    """Score each window once, at least 12 hours after it closes."""
    _, projection, grid = setup
    all_cells = np.flatnonzero(grid.active)
    for report, path in waiting(root):
        if parse_utc(report["end_utc"]) + REPORTING_DELAY > now:
            continue
        inside, (begin, end) = [], (parse_utc(report[k]) for k in ("start_utc", "end_utc"))
        for e in events:
            cell = grid.index(*projection.xy(np.array([e["latitude"]]), np.array([e["longitude"]])))[0]
            if begin <= parse_utc(e["time_utc"]) < end and all_cells[cell] in report["near_cells"]:
                inside.append(e)
        yes = bool(inside)
        write_json(root / "scores" / path.name, {
            "name": path.stem, "start_utc": report["start_utc"], "horizon_days": report["horizon_days"],
            "scored_utc": format_utc(now), "evidence": evidence, "shock": report["shock"],
            "forecast_sha256": hashlib.sha256(path.read_bytes()).hexdigest(), "another_m4": yes, "events": inside,
            "chance": report["chance"],
            "log_score": {m: round(float(log_score(np.array(report["chance"][m]), yes)), 6) for m in MODELS}})


def summarize(root, pending, missed, setup):
    _, projection, _ = setup
    path = root / "summary.json"
    old = json.loads(path.read_text())["missed"] if path.exists() else []
    out = {"pending": pending, "missed": old + newly_missed(root, missed), "no_conclusion_before": READING}
    scores = sorted((json.loads(p.read_text()) for p in (root / "scores").glob("*.json")), key=lambda s: s["start_utc"])
    for horizon in HORIZONS:
        used = [s for s in scores if s["horizon_days"] == horizon]
        entry = {"windows": len(used), "with_another_m4": sum(s["another_m4"] for s in used)}
        if used:
            x, y = projection.xy(*(np.array([s["shock"][k] for s in used]) for k in ("latitude", "longitude")))
            entry["sequences"] = len(set(sequences(days_since(START, [s["start_utc"] for s in used]), x, y).tolist()))
            entry["expected"] = {m: round(sum(s["chance"][m] for s in used), 3) for m in MODELS}
            entry["mean_log_score"] = {m: round(float(np.mean([s["log_score"][m] for s in used])), 4) for m in MODELS}
        out[f"{horizon}d"] = entry
    return out


def issue(root, model_path, settings_path, todo, catalog, sources, clock, setup):
    model, settings = (json.loads(p.read_text()) for p in (model_path, settings_path))
    digest = {k: hashlib.sha256(p.read_bytes()).hexdigest() for k, p in (("model", model_path), ("settings", settings_path))}
    history_end, names = sources[-1]["end_utc"], []
    for shock, horizon in sorted(todo, key=lambda v: (v[0]["time_utc"], v[1])):
        when = parse_utc(shock["time_utc"])
        start = (clock() + LEAD).replace(second=0, microsecond=0) + timedelta(minutes=1)
        cutoff, begin = map(float, days_since(START, [history_end, format_utc(start)]))
        result = chances(model, settings, catalog, cutoff, begin, horizon, shock, setup)
        issued = clock()
        if issued >= start:
            raise ValueError("too late: the forecast window has already opened")
        name = f"{when:%Y-%m-%dT%H-%M}_{shock['event_id']}_{horizon}d"
        write_json(root / "forecasts" / f"{name}.json", {
            "schema": "elfquake.etas_shock_chance_live.v1", "issued_utc": format_utc(issued),
            "start_utc": format_utc(start), "end_utc": format_utc(start + timedelta(days=horizon)),
            "horizon_days": horizon, "history_end_utc": history_end, "shock": shock,
            "hours_after_shock": round((start - when).total_seconds() / 3600, 2), "sha256": digest,
            **result, "sources": sources})
        names.append(name)
    return names


def cycle(model_path, settings_path, root, *, clock=None, large_from=fetch_large, pull_from=full_pull):
    clock = clock or (lambda: datetime.now(timezone.utc))
    now, setup = clock(), geometry()
    open_windows = [parse_utc(r["start_utc"]) for r, _ in waiting(root)]
    since = min([now - LOOKBACK, *open_windows])
    text, url = large_from(now, since)
    events = parse_shocks(text, setup, TARGET_LARGE)
    todo, missed, closed = due(root, [e for e in events if parse_utc(e["time_utc"]) >= now - LOOKBACK], now, SERIES_START)
    stamp, last = root / "last_pull.json", None
    if stamp.exists():
        last = parse_utc(json.loads(stamp.read_text())["utc"])
    wait = bool(todo) and last is not None and now - last < PULL_GAP
    issued = []
    if closed:
        raw = root / "raw" / f"m4_{now:%Y-%m-%dT%H-%M-%SZ}.txt"
        raw.parent.mkdir(parents=True, exist_ok=True)
        raw.write_text(text, encoding="utf-8")
        score_closed(root, events, now, {"raw_file": str(raw), "url": url}, setup)
    if todo and not wait:
        root.mkdir(parents=True, exist_ok=True)
        write_json(stamp, {"utc": format_utc(now)}, replace=True)
        catalog, sources, _ = checked_pull(pull_from(root, now), clock())
        issued = issue(root, model_path, settings_path, todo, catalog, sources, clock, setup)
    if issued or closed or newly_missed(root, missed):
        write_json(root / "summary.json", summarize(root, [p.stem for _, p in waiting(root)], missed, setup), replace=True)
    return {"issued": issued, "waiting_for_pull_gap": wait, "missed": len(missed), "scored": closed}


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    commands = parser.add_subparsers(dest="command", required=True)
    make = commands.add_parser("freeze")
    make.add_argument("--events", type=Path, required=True)
    make.add_argument("--stores", type=Path, nargs="+", required=True)
    make.add_argument("--out", type=Path, required=True)
    turn = commands.add_parser("cycle")
    for name in ("model", "settings", "root"):
        turn.add_argument(f"--{name}", type=Path, required=True)
    args = parser.parse_args()
    if args.command == "freeze":
        write_json(args.out, freeze(args.events, args.stores))
        print(f"settings: {args.out}")
    else:
        print(json.dumps(cycle(args.model, args.settings, args.root)))


if __name__ == "__main__":
    main()
