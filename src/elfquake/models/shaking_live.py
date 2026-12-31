"""Live chance of light shaking near an M4+, for stations and towns (docs/shaking-chance.md).

    python -m elfquake.models.shaking_live freeze --events <csv> --records <csv> --stores <y*.npz> \
        --fits <a.npz ...> --towns <IT.zip> --out <settings.json>
    python -m elfquake.models.shaking_live cycle --model <model.json> --settings <settings.json> --root <dir>

Runs after `etas_shock_chance_live cycle` with the same root. For each open 7-day forecast it
writes a companion in `shaking/forecasts/`, from the same catalog pull and before the window
opens. It gives the chance that another M4+ brings 10 cm/s^2 or more, at strong-motion
stations, which are scored, and at towns, which are not. A window is scored once, 30 days
after it closes, with records from the ESM web service (CC BY 4.0,
https://doi.org/10.13127/esm.3).
Research output. It is not a warning service and establishes no prediction skill.
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import io
import json
import urllib.error
import xml.etree.ElementTree as ElementTree
import zipfile
from datetime import datetime, timedelta, timezone
from pathlib import Path

import numpy as np

from elfquake.connectors.ingv import build_event_url
from elfquake.features.common import format_utc, parse_utc
from elfquake.http import fetch_bytes
from elfquake.models.etas import cell_indices, days_since
from elfquake.models.etas_live import FrozenBackground, forecast, geometry, read_pull
from elfquake.models.etas_long import EtasModel
from elfquake.models.etas_rolling import M0, START, TARGET_LARGE
from elfquake.models.etas_sequences import WEEK, components, missing_events, neighbours, shock_threshold
from elfquake.models.etas_shock_chance import MULTIPLIERS, SHAPES, apply_logistic, fit_logistic, grid_weight, log_score, sequences
from elfquake.models.ground_motion import MAX_DEPTH_KM, chance_above
from elfquake.models.seismic_cycle import write_json
from elfquake.models.shaking_chance import (
    DEFAULT_VS30, DOUBT, SITE_KM, TESTED, Stations, build, load_records, outcomes, rate_map, site_inputs,
)

HORIZON, LEVEL = TESTED
STATION_SINCE = "2022-01-01T00:00:00Z"       # stations with a record since then are forecast
TOWN_POPULATION = 1000
RECORDS_WAIT = timedelta(days=30)            # time for records to reach the service
RETRY = timedelta(hours=24)
SERVICE = "https://esm-db.eu/esmws/shakemap/1/query?eventid={}&catalog=INGV&format=event_dat"
MODELS = ("activity", "shaking")
READING = {"windows": 30, "sequences": 15, "sequences_with_shaking": 5}


def read_towns(path):
    """Places of 1000 people or more from the GeoNames country file, without city districts."""
    with zipfile.ZipFile(path) as archive, archive.open("IT.txt") as handle:
        rows = csv.reader(io.TextIOWrapper(handle, "utf-8"), delimiter="\t", quoting=csv.QUOTE_NONE)
        towns = [{"name": r[1], "latitude": float(r[4]), "longitude": float(r[5]), "population": int(r[14])}
                 for r in rows if r[6] == "P" and r[7] != "PPLX" and int(r[14] or 0) >= TOWN_POPULATION]
    return sorted(towns, key=lambda v: (v["name"], v["latitude"]))


def freeze(events, records, stores, fits, towns):
    d = build(events, records, stores, fits)[HORIZON]
    known = d["outcome"][LEVEL] >= 0
    window, outcome = d["window"][known], d["outcome"][LEVEL][known] == 1
    weight = 1.0 / np.bincount(window)[window]
    centre, spread, beta = fit_logistic(d["features"][known], outcome.astype(float), weight)
    table = load_records(records)
    recent = table["t"] >= days_since(START, [STATION_SINCE])[0]
    names, first = np.unique(table["station"][recent], return_index=True)
    return {"schema": "elfquake.shaking_live_settings.v1", "horizon_days": HORIZON, "level_cm_s2": LEVEL,
            "windows": len(np.unique(window)), "windows_with_shaking": len(np.unique(window[outcome])),
            "multipliers": MULTIPLIERS.tolist(), "shapes": SHAPES.tolist(),
            "shaking_weight": grid_weight(d["mean"][LEVEL][known], outcome, weight).tolist(),
            "activity": {"centre": centre.tolist(), "spread": spread.tolist(), "beta": beta.tolist()},
            "stations": [{"name": str(n), "latitude": float(table["lat"][recent][i]), "longitude": float(table["lon"][recent][i]),
                          "vs30": float(table["vs30"][recent][i])} for n, i in zip(names, first)],
            "towns": read_towns(towns)}


def live_rates(model, catalog, cutoff, start, shock, setup):
    """2 km map of expected M2.5+ around the shock, checked against the frozen forecast, and the catalog used."""
    region, projection, grid = setup
    t, lat, lon, magnitudes = catalog
    keep = (cell_indices(lat, lon, region) >= 0) & (t < cutoff) & (magnitudes >= M0 - 1e-9)
    t, magnitudes = t[keep], magnitudes[keep]
    x, y = projection.xy(lat[keep], lon[keep])
    part, curve, cells = model["models"]["both"], tuple(model["detection_curve"]), grid.index(x, y)
    background = np.asarray(part["background_per_day"])
    fitted = EtasModel(params=part["params"], times=t, x=x, y=y, magnitudes=magnitudes, m0=M0, background_weights=None,
                       projection=projection, fit_start=0, fit_end=0, log_likelihood=0, device="frozen")
    extra = missing_events(shock_threshold(t, x, y, magnitudes, curve), curve)
    _, _, week = components(fitted, FrozenBackground(grid, background, part["params"]["mu"]), (t, x, y, magnitudes),
                            np.array([cutoff]), HORIZON, extra)
    touching = neighbours(grid)
    seen = np.bincount(cells[(t >= cutoff - WEEK) & (cells >= 0)], minlength=len(background))
    data = {"anchor": [start], "week_observed": (seen @ touching)[None], "missing_week": (week + WEEK * background) @ touching,
            "missing_background": background[None] * HORIZON, "missing_cascade": [part["cascade"][str(HORIZON)]]}
    (x0,), (y0,) = projection.xy(np.array([shock["latitude"]]), np.array([shock["longitude"]]))
    gx, gy, rate, ahead = rate_map(part["params"], curve, (t, x, y, magnitudes), grid, data, 0, x0, y0, HORIZON)
    scale = (model["shrinkage"] + data["week_observed"][0]) / (model["shrinkage"] + data["missing_week"][0])
    mine = float(((background * HORIZON + scale * ahead) * part["cascade"][str(HORIZON)]).sum())
    frozen = float(forecast(model, catalog, cutoff, start, HORIZON, setup)["both"].sum())
    if abs(mine / frozen - 1) > 0.02:
        raise ValueError(f"the shaking map gives {mine:.3f} events, the frozen forecast {frozen:.3f}")
    return (x0, y0, shock["magnitude"]), (t, x, y, magnitudes), (gx, gy, rate)


def place_chances(settings, model, places, rates, start, projection):
    """Places within 50 km with their chance from each model."""
    if not places:
        return []
    opener, catalog, grid_rates = rates
    px, py = projection.xy(np.array([p["latitude"] for p in places]), np.array([p["longitude"] for p in places]))
    near = np.flatnonzero(np.hypot(px - opener[0], py - opener[1]) <= SITE_KM)
    vs30 = np.array([places[k].get("vs30", DEFAULT_VS30) for k in near])
    if not len(near):
        return []
    features, means, _ = site_inputs(px[near], py[near], vs30, opener, catalog, start, grid_rates, model["large_fraction"], (LEVEL,))
    q, r = np.array(settings["multipliers"])[:, None, None], np.array(settings["shapes"])[None, :, None]
    shaking = np.tensordot(settings["shaking_weight"], -np.expm1(-r * np.log1p(q * means[LEVEL] / r)), axes=2)
    fit = [np.array(settings["activity"][k]) for k in ("centre", "spread", "beta")]
    return [{**places[k], "distance_km": round(float(np.hypot(px[k] - opener[0], py[k] - opener[1])), 1),
             "chance": {"activity": round(apply_logistic(fit, f), 6), "shaking": round(float(s), 6)}}
            for k, f, s in zip(near, features, shaking)]


def pull_for(root, report):
    """The catalog pull that the M4+ forecast was made from."""
    for folder in sorted((root / "pulls").glob("*"), reverse=True):
        paths = sorted(folder.glob("*.csv"))
        if paths:
            catalog, sources = read_pull(paths)
            if sources == report["sources"]:
                return catalog
    raise ValueError("the catalog pull of the M4+ forecast is missing")


def issue(root, model_path, settings_path, clock, setup):
    issued = []
    for path in sorted((root / "forecasts").glob(f"*_{HORIZON}d.json")):
        target, report = root / "shaking" / "forecasts" / path.name, json.loads(path.read_text())
        start = parse_utc(report["start_utc"])
        if target.exists() or start <= clock():
            continue
        digest = hashlib.sha256(model_path.read_bytes()).hexdigest()
        if report["sha256"]["model"] != digest:
            raise ValueError("the M4+ forecast used another model")
        model, settings = json.loads(model_path.read_text()), json.loads(settings_path.read_text())
        cutoff, begin = map(float, days_since(START, [report["history_end_utc"], report["start_utc"]]))
        rates = live_rates(model, pull_for(root, report), cutoff, begin, report["shock"], setup)
        stations, towns = (place_chances(settings, model, settings[k], rates, begin, setup[1]) for k in ("stations", "towns"))
        now = clock()
        if now >= start:
            raise ValueError("too late: the forecast window has already opened")
        write_json(target, {
            "schema": "elfquake.shaking_live.v1", "note": "Research estimate. Not a warning. Light shaking from another M4+ only.",
            "issued_utc": format_utc(now), "start_utc": report["start_utc"], "end_utc": report["end_utc"], "level_cm_s2": LEVEL,
            "shock": report["shock"], "m4_forecast_sha256": hashlib.sha256(path.read_bytes()).hexdigest(), "model_sha256": digest,
            "settings_sha256": hashlib.sha256(settings_path.read_bytes()).hexdigest(), "stations": stations,
            "towns": sorted(towns, key=lambda v: -v["chance"]["shaking"])})
        issued.append(path.stem)
    return issued


def fetch_events(begin, end):
    capture = fetch_bytes(build_event_url(format_utc(begin), format_utc(end), min_magnitude=TARGET_LARGE, limit=1000))
    if capture.status not in (200, 204):
        raise ValueError(f"INGV answered {capture.status}")
    return capture.body.decode("utf-8")


def fetch_records(event_id):
    """The service answer for one INGV event, or empty when it holds no records."""
    try:
        capture = fetch_bytes(SERVICE.format(event_id))
    except urllib.error.HTTPError as error:
        if error.code in (204, 404):
            return b""
        raise
    if capture.status not in (200, 204):
        raise ValueError(f"the ESM service answered {capture.status}")
    return capture.body


def parse_events(text):
    """Shallow M4+ earthquakes as (id, days, lat, lon, magnitude) arrays."""
    rows = [line.split("|") for line in text.splitlines() if line.strip() and not line.startswith("#")]
    rows = [r for r in rows if float(r[10]) >= TARGET_LARGE - 1e-9 and float(r[4] or 0) < MAX_DEPTH_KM and r[13].strip() == "earthquake"]
    when = [format_utc(parse_utc(r[1] if r[1].endswith("Z") else r[1] + "Z")) for r in rows]
    return (np.array([r[0] for r in rows]), np.array(days_since(START, when) if rows else []),
            *(np.array([float(r[k]) for r in rows]) for k in (2, 3, 10)))


def parse_records(body):
    """Station -> PGA in cm/s^2, the geometric mean of two unflagged horizontal components."""
    out = {}
    if not body.strip():
        return out
    for station in ElementTree.fromstring(body).iter("station"):
        sensors = {}
        for part in station.iter("comp"):
            value = part.find("acc")
            if value is not None and value.get("flag") == "0" and part.get("name")[-1] != "Z":
                sensors.setdefault(part.get("name")[:-1], []).append(float(value.get("value")) * 9.80665)
        pairs = [float(np.sqrt(v[0] * v[1])) for v in sensors.values() if len(v) == 2]
        if pairs:
            out[f"{station.get('netid')}.{station.get('code')}"] = max(pairs)
    return out


def score_closed(root, now, setup, events_from, records_from):
    projection, home, answers, scored = setup[1], root / "shaking", {}, []
    for path in sorted((home / "forecasts").glob("*.json")):
        report, target = json.loads(path.read_text()), home / "scores" / path.name
        begin, end = parse_utc(report["start_utc"]), parse_utc(report["end_utc"])
        if target.exists() or end + RECORDS_WAIT > now:
            continue
        text = events_from(begin, end)
        ids, t, lat, lon, magnitude = parse_events(text)
        places = report["stations"]
        sites = Stations.__new__(Stations)
        sites.x, sites.y = projection.xy(np.array([p["latitude"] for p in places]), np.array([p["longitude"] for p in places]))
        sites.vs30, sites.pga = np.array([p["vs30"] for p in places]), {}
        x, y = projection.xy(lat, lon)
        for j, event in enumerate(ids):
            reach = chance_above(LEVEL, magnitude[j], np.hypot(sites.x - x[j], sites.y - y[j]), sites.vs30)
            if not len(places) or reach.max() <= DOUBT:
                continue
            if event not in answers:
                body = records_from(event)
                raw = home / "raw" / f"{event}_{now:%Y-%m-%dT%H-%M-%SZ}.xml"
                raw.parent.mkdir(parents=True, exist_ok=True)
                raw.write_bytes(body)
                answers[event] = parse_records(body)
            for k, place in enumerate(places):
                if place["name"] in answers[event]:
                    sites.pga[(event, k)] = answers[event][place["name"]]
        begin_days, end_days = map(float, days_since(START, [report["start_utc"], report["end_utc"]]))
        result = outcomes(np.arange(len(places)), sites, (ids, t, x, y, magnitude), begin_days, end_days, LEVEL)
        known = result >= 0
        chance = {m: np.array([p["chance"][m] for p in places]) for m in MODELS}
        write_json(target, {
            "start_utc": report["start_utc"], "scored_utc": format_utc(now), "shock": report["shock"],
            "forecast_sha256": hashlib.sha256(path.read_bytes()).hexdigest(), "m4_events": ids.tolist(),
            "stations": int(known.sum()), "unknown": int((~known).sum()), "reached": int((result == 1).sum()),
            "outcome": dict(zip([p["name"] for p in places], result.tolist())),
            "mean_chance": {m: round(float(v[known].mean()), 6) for m, v in chance.items()} if known.any() else None,
            "mean_log_score": {m: round(float(log_score(v[known], result[known] == 1).mean()), 6) for m, v in chance.items()} if known.any() else None})
        scored.append(path.stem)
    return scored


def summarize(root, setup):
    home = root / "shaking"
    scores = [json.loads(p.read_text()) for p in sorted((home / "scores").glob("*.json"))]
    used, out = [s for s in scores if s["stations"]], {"no_conclusion_before": READING, "windows": 0}
    out["pending"] = [p.stem for p in sorted((home / "forecasts").glob("*.json")) if not (home / "scores" / p.name).exists()]
    if used:
        x, y = setup[1].xy(*(np.array([s["shock"][k] for s in used]) for k in ("latitude", "longitude")))
        label, reached = sequences(days_since(START, [s["start_utc"] for s in used]), x, y), np.array([s["reached"] > 0 for s in used])
        out.update(windows=len(used), sequences=len(np.unique(label)), sequences_with_shaking=len(np.unique(label[reached])),
                   observed_share=round(float(np.mean([s["reached"] / s["stations"] for s in used])), 4),
                   mean_chance={m: round(float(np.mean([s["mean_chance"][m] for s in used])), 4) for m in MODELS},
                   mean_log_score={m: round(float(np.mean([s["mean_log_score"][m] for s in used])), 4) for m in MODELS})
    return out


def cycle(model_path, settings_path, root, *, clock=None, events_from=fetch_events, records_from=fetch_records):
    clock = clock or (lambda: datetime.now(timezone.utc))
    if not (root / "forecasts").exists():
        return {"issued": [], "scored": []}
    setup, home = geometry(), root / "shaking"
    issued, scored, attempt = issue(root, model_path, settings_path, clock, setup), [], home / "last_score_attempt.json"
    now = clock()
    due = [p for p in (home / "forecasts").glob("*.json") if not (home / "scores" / p.name).exists()
           and parse_utc(json.loads(p.read_text())["end_utc"]) + RECORDS_WAIT <= now]
    if due and not (attempt.exists() and now - parse_utc(json.loads(attempt.read_text())["utc"]) < RETRY):
        write_json(attempt, {"utc": format_utc(now)}, replace=True)
        scored = score_closed(root, now, setup, events_from, records_from)
    if issued or scored:
        write_json(home / "summary.json", summarize(root, setup), replace=True)
    return {"issued": issued, "scored": scored}


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    commands = parser.add_subparsers(dest="command", required=True)
    make = commands.add_parser("freeze")
    for name in ("events", "records", "towns", "out"):
        make.add_argument(f"--{name}", type=Path, required=True)
    for name in ("stores", "fits"):
        make.add_argument(f"--{name}", type=Path, nargs="+", required=True)
    turn = commands.add_parser("cycle")
    for name in ("model", "settings", "root"):
        turn.add_argument(f"--{name}", type=Path, required=True)
    args = parser.parse_args()
    if args.command == "freeze":
        result = freeze(args.events, args.records, args.stores, args.fits, args.towns)
        write_json(args.out, result)
        print(f"settings: {args.out}, {result['windows']} windows, {len(result['stations'])} stations, {len(result['towns'])} towns")
    else:
        print(json.dumps(cycle(args.model, args.settings, args.root)))


if __name__ == "__main__":
    main()
