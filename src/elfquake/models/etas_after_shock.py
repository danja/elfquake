"""Forecasts issued about 3 hours after an M5+ (docs/etas-after-shock.md).

    python -m elfquake.models.etas_after_shock --model <model.json> --root <dir>

Each run sends one small INGV request for recent M5+ events. Only when a forecast
or a score is due does it pull the full catalog. Forecasts and scores are written
once. Research output. It is not a warning service and establishes no prediction
skill.
"""

from __future__ import annotations

import argparse
import json
import subprocess
from datetime import datetime, timedelta, timezone
from pathlib import Path

import numpy as np

from elfquake.connectors.ingv import build_event_url
from elfquake.features.common import format_utc, parse_utc
from elfquake.http import fetch_bytes
from elfquake.models.etas_live import (
    HORIZONS, MODELS, REPORTING_DELAY, checked_pull, geometry, issue, score_closed,
)
from elfquake.models.etas_sequences import SHOCK
from elfquake.models.seismic_cycle import write_json

SERIES_START = datetime(2026, 12, 30, 14, tzinfo=timezone.utc)
WAIT, LATEST = timedelta(hours=3), timedelta(hours=6)
LOOKBACK = timedelta(days=10)
LEAD = timedelta(minutes=2)                  # issue time to window start
SCORE_RETRY = timedelta(hours=6)
# Days ahead -> (multiplier, negative binomial shape) for the national count, fitted on
# 36 post-shock windows from 2009 to 2026 (scripts/freeze-live-scoring.py). Do not change them.
RANGE = {1: (1.4, 5.0), 7: (1.4, 3.0)}
RANGE_TARGETS = {1: ("M2.5+", "M4+"), 7: ("M2.5+",)}      # the 7-day M4+ range failed its test


def parse_shocks(text, setup, minimum=SHOCK):
    """Earthquakes of `minimum` or more in the scored cells from an INGV text response."""
    _, projection, grid = setup
    rows = []
    for line in text.splitlines():
        if not line.strip() or line.startswith("#"):
            continue
        field = line.split("|")
        when = parse_utc(field[1] if field[1].endswith("Z") else field[1] + "Z")
        magnitude, lat, lon = float(field[10]), float(field[2]), float(field[3])
        x, y = projection.xy(np.array([lat]), np.array([lon]))
        if magnitude >= minimum - 1e-9 and field[13].strip() == "earthquake" and grid.index(x, y)[0] >= 0:
            rows.append({"event_id": field[0], "time_utc": format_utc(when), "latitude": lat,
                         "longitude": lon, "magnitude": magnitude})
    return rows


def fetch_shocks(now, setup):
    url = build_event_url(format_utc(now - LOOKBACK), format_utc(now), min_magnitude=SHOCK, limit=1000)
    capture = fetch_bytes(url)
    if capture.status not in (200, 204):
        raise ValueError(f"INGV answered {capture.status}")
    return parse_shocks(capture.body.decode("utf-8"), setup)


def full_pull(root, now):
    stamp = f"{now:%Y-%m-%dT%H-%M-%SZ}"
    work = root / "pulls" / stamp
    subprocess.run(["./scripts/etas-live-pull.sh", f"data/raw/ingv/etas_after_shock/{stamp}", str(work)],
                   check=True, stdout=subprocess.DEVNULL)
    return sorted(work.glob("*.csv"))


def count_ranges(report):
    """Learned 95% ranges for the national count, from the `both` forecast."""
    from scipy.stats import nbinom

    multiplier, shape = RANGE[report["horizon_days"]]
    out = {}
    for target in RANGE_TARGETS[report["horizon_days"]]:
        mean = multiplier * sum(report["expected"]["both"]) * (report["large_fraction"] if target == "M4+" else 1)
        low, high = nbinom.ppf([0.025, 0.975], shape, shape / (shape + mean))
        out[target] = {"expected": round(mean, 2), "low": int(low), "high": int(high)}
    return out


def due(root, shocks, now, series_start=SERIES_START):
    """(shocks and days ahead to issue, shocks missed, whether a closed window awaits its score)."""
    todo, missed = [], []
    for shock in shocks:
        when = parse_utc(shock["time_utc"])
        for horizon in HORIZONS:
            if when < series_start or list((root / "forecasts").glob(f"*_{shock['event_id']}_{horizon}d.json")):
                continue
            if WAIT <= now - when <= LATEST:
                todo.append((shock, horizon))
            elif now - when > LATEST:
                missed.append({**shock, "horizon_days": horizon})
    unscored = [p for p in (root / "forecasts").glob("*.json") if not (root / "scores" / p.name).exists()]
    closed = any(parse_utc(json.loads(p.read_text())["end_utc"]) + REPORTING_DELAY <= now for p in unscored)
    attempt = root / "last_score_attempt.json"
    if closed and attempt.exists():
        closed = now - parse_utc(json.loads(attempt.read_text())["utc"]) >= SCORE_RETRY
    return todo, missed, closed


def newly_missed(root, missed):
    """Missed shocks that the summary does not list yet."""
    path = root / "summary.json"
    known = {(m["event_id"], m["horizon_days"]) for m in json.loads(path.read_text())["missed"]} if path.exists() else set()
    return [m for m in missed if (m["event_id"], m["horizon_days"]) not in known]


def summarize(root, scores, pending, missed):
    """Windows overlap within a sequence, so these are descriptions, not tests."""
    old = json.loads((root / "summary.json").read_text())["missed"] if (root / "summary.json").exists() else []
    result = {"pending": pending, "missed": old + newly_missed(root, missed)}
    for horizon in HORIZONS:
        used = [s for s in scores if s["horizon_days"] == horizon]
        for target in ("M2.5+", "M4+"):
            values = [s["score"][target] for s in used]
            events = sum(v["events"] for v in values)
            entry = {"windows": len(used), "events": events,
                     "expected": {m: round(sum(v["models"][m]["expected"] for v in values), 3) for m in MODELS}}
            if events:
                entry["wide_gain_per_event_vs_recent"] = {m: round(sum(
                    v["models"][m]["wide_log_score"] - v["models"]["recent_smoothed"]["wide_log_score"]
                    for v in values) / events, 4) for m in MODELS}
            if target in RANGE_TARGETS[horizon]:
                ranges = [json.loads((root / "forecasts" / f"{s['name']}.json").read_text())["range_95"][target]
                          for s in used]
                entry["inside_95_range"] = sum(r["low"] <= v["events"] <= r["high"] for r, v in zip(ranges, values))
            result[f"{horizon}d_{target}"] = entry
    return result


def run(model_path, root, *, clock=None, shocks_from=fetch_shocks, pull_from=full_pull):
    clock = clock or (lambda: datetime.now(timezone.utc))
    now, setup = clock(), geometry()
    todo, missed, closed = due(root, shocks_from(now, setup), now)
    if not todo and not closed:
        new = newly_missed(root, missed)
        if new:
            path = root / "summary.json"
            result = json.loads(path.read_text()) if path.exists() else summarize(root, [], [], [])
            write_json(path, {**result, "missed": result["missed"] + new}, replace=True)
        return {"issued": [], "missed": len(missed), "scored": False}
    if closed:
        root.mkdir(parents=True, exist_ok=True)
        write_json(root / "last_score_attempt.json", {"utc": format_utc(now)}, replace=True)
    catalog, sources, coverage = checked_pull(pull_from(root, now), clock())
    model, issued = json.loads(model_path.read_text()), []
    for shock, horizon in todo:
        when = parse_utc(shock["time_utc"])
        start = (clock() + LEAD).replace(second=0, microsecond=0) + timedelta(minutes=1)
        name = f"{when:%Y-%m-%dT%H-%M}_{shock['event_id']}_{horizon}d"
        issue(root / "forecasts" / f"{name}.json", model_path, model, catalog, sources, start, horizon, clock, setup,
              name=name, shock=shock, hours_after_shock=round((start - when).total_seconds() / 3600, 2),
              range_95=count_ranges)
        issued.append(name)
    scores, pending = score_closed(root, catalog, sources, coverage, setup)
    write_json(root / "summary.json", summarize(root, scores, pending, missed), replace=True)
    return {"issued": issued, "missed": len(missed), "scored": closed}


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--model", type=Path, required=True)
    parser.add_argument("--root", type=Path, required=True)
    args = parser.parse_args()
    print(json.dumps(run(args.model, args.root)))


if __name__ == "__main__":
    main()
