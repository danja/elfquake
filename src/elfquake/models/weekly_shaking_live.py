"""Live weekly chance of light shaking for stations and towns (docs/weekly-shaking.md).

    python -m elfquake.models.weekly_shaking_live freeze --model <model.json> --inputs <y*.npz> --events <csv> \
        --records <csv> --towns <IT.zip> --out <settings.json>
    python -m elfquake.models.weekly_shaking_live cycle --model <model.json> --settings <settings.json> --root <dir>

Runs after `etas_live cycle` with the same root. The 7-day ETAS forecast that opens on a
Monday gets a companion in `shaking/forecasts/`, from the same catalog pull and before the
week opens. It gives the chance that an M4+ brings 10 cm/s^2 or more. Every place is marked
quiet or not. The chances of quiet places are unproven (finding 154). Earthquakes too deep to
shake the surface are left out by their share in each cell.

Stations are scored once, 30 days after the week closes, with records from the ESM web
service (CC BY 4.0, https://doi.org/10.13127/esm.3). Towns are not scored. The two simple
forecasts, `history` and `recent`, are fitted apart for quiet and other weeks, so that they
too know which weeks are quiet.
Research output. It is not a warning service and establishes no prediction skill.
"""

from __future__ import annotations

import argparse
import hashlib
import json
from datetime import datetime, timezone
from pathlib import Path
from types import SimpleNamespace

import numpy as np

from elfquake.features.common import format_utc, parse_utc
from elfquake.models.etas import cell_indices, days_since
from elfquake.models.etas_live import geometry, read_pull
from elfquake.models.etas_rolling import M0, START
from elfquake.models.etas_sequences import WEEK
from elfquake.models.etas_shock_chance import MULTIPLIERS, SHAPES, fit_logistic
from elfquake.models.ground_motion import chance_above
from elfquake.models.seismic_cycle import write_json
from elfquake.models.shaking_chance import DEFAULT_VS30, DOUBT, LAST_ANCHOR, Stations, load_large, load_records, outcomes
from elfquake.models.shaking_live import (
    RECORDS_WAIT, STATION_SINCE, fetch_events, fetch_records, parse_events, parse_records, read_towns,
)
from elfquake.models.start_places import smooth
from elfquake.models.weekly_shaking import (
    EVEN, FLOOR, HISTORY, LEVEL, NEAR_KM, OWN_WEEKS, QUIET_DAYS, SMOOTH_KM, FineMap, Offspring, linear, load_inputs,
    multiplier_weight, own_history, recent_features, shallow_share,
)

CHUNK = 1000                                 # places per reach matrix, to limit memory
MODELS = ("history", "recent", "shaking")
KINDS = {"quiet": True, "active": False}
READING = {"all": {"weeks_with_shaking": 15}, "quiet": {"weeks_with_shaking": 30}}
SHOWN_TOWNS = 20


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def fit_settings(d):
    """Weights and rival fits from every known station-week of the retrospective test."""
    known = d["outcome"] >= 0
    y, mean, features, quiet = d["outcome"][known] == 1, d["shallow"][known], d["features"][known], d["quiet"][known]
    rivals = {}
    for kind, value in KINDS.items():
        use = quiet == value
        for name, columns in (("history", HISTORY), ("recent", slice(None))):
            fit = fit_logistic(features[use][:, columns], y[use].astype(float))
            rivals.setdefault(name, {})[kind] = dict(zip(("centre", "spread", "beta"), (v.tolist() for v in fit)))
    return {"station_weeks": int(known.sum()), "station_weeks_with_shaking": int(y.sum()),
            "multipliers": MULTIPLIERS.tolist(), "shapes": SHAPES.tolist(),
            "shaking_weight": multiplier_weight(mean, y).tolist(), "rivals": rivals}


def freeze(model_path, paths, events, records, towns_path):
    region, projection, grid = geometry()
    model, table = json.loads(model_path.read_text()), load_records(records)
    stations = Stations(table, projection)
    inside = np.flatnonzero(grid.index(stations.x, stations.y) >= 0)
    ids, t, lat, lon, magnitude = load_large(events)
    x, y = projection.xy(lat, lon)
    scored = grid.index(x, y) >= 0
    fine = FineMap(grid, stations, inside, model["large_fraction"])
    long_term = fine.cell_reach @ ((1 - EVEN) * smooth(grid, x[scored], y[scored], SMOOTH_KM) + EVEN / grid.active.sum())
    last = float(days_since(START, [LAST_ANCHOR])[0])     # the shaking table thins out after this
    code, times = own_history(records, stations, last)
    count = np.bincount(code[times < last], minlength=len(stations.names))[inside]
    seen = np.maximum(last - stations.start[inside], 0) / WEEK
    own = (count + OWN_WEEKS * (count.sum() + 0.5) / (seen.sum() + 1)) / (seen + OWN_WEEKS)
    since = days_since(START, [STATION_SINCE])[0]
    first = {n: i for i, n in reversed(list(enumerate(table["station"])))}
    places = [{"name": str(stations.names[s]), "latitude": float(table["lat"][first[stations.names[s]]]),
               "longitude": float(table["lon"][first[stations.names[s]]]), "vs30": float(stations.vs30[s]),
               "history": [float(np.log(own[k])), float(np.log(max(long_term[k], 1e-12))), float(np.log(stations.vs30[s]))]}
              for k, s in enumerate(inside) if stations.end[s] >= since]
    towns = read_towns(towns_path)
    tx, ty = projection.xy(np.array([v["latitude"] for v in towns]), np.array([v["longitude"] for v in towns]))
    return {"schema": "elfquake.weekly_shaking_settings.v1", "level_cm_s2": LEVEL, "model_sha256": digest(model_path),
            **fit_settings(load_inputs(paths)), "shallow_share": shallow_share(events, (region, projection, grid), np.inf).tolist(),
            "stations": places,
            "towns": [v for v, k in zip(towns, grid.index(tx, ty) >= 0) if k]}


def expected_shaking(part, curve, fraction, expected, catalog, begin, places, grid, share):
    """Expected number of times the level is reached at each place in the week from `begin`.

    `expected` holds the M2.5+ counts per coarse cell of the frozen forecast. The totals are
    taken from it, and only the pattern inside each cell is added here. `share` is the shallow
    part of each cell.
    """
    cascade, background = part["cascade"]["7"], np.asarray(part["background_per_day"]) * WEEK
    ahead = np.asarray(expected) / cascade - background
    if ahead.min() < -1e-6:
        raise ValueError("the forecast is below its own background")
    offspring, squares, out = None, None, []
    for first in range(0, len(places.x), CHUNK):
        fine = FineMap(grid, places, np.arange(first, min(first + CHUNK, len(places.x))), fraction)
        if offspring is None:
            offspring = Offspring(part["params"], curve, catalog, fine)
            mine = offspring.week(begin, np.ones(len(ahead)))[1]
            drawn = mine > 1e-12
            if ahead[~drawn].sum() > 0.01 * max(ahead.sum(), 1e-9):
                raise ValueError("the fine map misses part of the frozen forecast")
            squares = offspring.week(begin, share * np.divide(ahead, mine, out=np.zeros(len(ahead)), where=drawn))[0]
        out.append(cascade * (fine.reach @ squares + fine.cell_reach @ (background * share)))
    return np.concatenate(out)


def shaking_chance(settings, mean):
    q, r = np.array(settings["multipliers"])[:, None, None], np.array(settings["shapes"])[None, :, None]
    return np.tensordot(settings["shaking_weight"], -np.expm1(-r * np.log1p(q * mean / r)), axes=2)


def rival_chance(settings, name, features, quiet):
    out = np.zeros(len(features))
    for kind, value in KINDS.items():
        fit = [np.array(settings["rivals"][name][kind][k]) for k in ("centre", "spread", "beta")]
        out[quiet == value] = linear(fit, features[quiet == value])
    return out


def quiet_places(places, large, begin):
    """True where no M4+ came within 50 km in the 90 days before `begin`. `large` is (t, x, y)."""
    t, x, y = large
    use = (t < begin) & (t >= begin - QUIET_DAYS)
    return ~(np.hypot(places.x[:, None] - x[use], places.y[:, None] - y[use]) <= NEAR_KM).any(axis=1)


def located(rows, projection):
    x, y = projection.xy(np.array([p["latitude"] for p in rows]), np.array([p["longitude"] for p in rows]))
    return SimpleNamespace(x=x, y=y, vs30=np.array([p.get("vs30", DEFAULT_VS30) for p in rows]))


def pull_for(root, report):
    """Paths and catalog of the pull that the 7-day forecast was made from."""
    for folder in sorted((root / "pulls").glob("*"), reverse=True):
        paths = sorted(folder.glob("*.csv"))
        if paths:
            catalog, sources = read_pull(paths)
            if sources == report["sources"]:
                return paths, catalog
    raise ValueError("the catalog pull of the 7-day forecast is missing")


def week_chances(model, settings, report, paths, catalog, setup):
    region, projection, grid = setup
    if np.flatnonzero(grid.active).tolist() != report["cells"]:
        raise ValueError("the scoring cells differ from those of the forecast")
    cutoff, begin = map(float, days_since(START, [report["history_end_utc"], report["start_utc"]]))
    t, lat, lon, magnitudes = catalog
    keep = (cell_indices(lat, lon, region) >= 0) & (t < cutoff) & (magnitudes >= M0 - 1e-9)
    events = t[keep], *projection.xy(lat[keep], lon[keep]), magnitudes[keep]
    large = [np.concatenate(v) for v in zip(*(load_large(p)[1:4] for p in paths))]
    past = large[0] < cutoff
    large = large[0][past], *projection.xy(large[1][past], large[2][past])
    stations, towns = (located(settings[k], projection) for k in ("stations", "towns"))
    both = SimpleNamespace(**{k: np.concatenate([getattr(stations, k), getattr(towns, k)]) for k in ("x", "y", "vs30")})
    mean = expected_shaking(model["models"]["both"], tuple(model["detection_curve"]), model["large_fraction"],
                            report["expected"]["both"], events, begin, both, grid, np.array(settings["shallow_share"]))
    shaking, quiet, n = shaking_chance(settings, mean), quiet_places(both, large, begin), len(stations.x)
    features = np.c_[[p["history"] for p in settings["stations"]], recent_features(stations, np.arange(n), events, begin)]
    chance = {"history": rival_chance(settings, "history", features[:, HISTORY], quiet[:n]),
              "recent": rival_chance(settings, "recent", features, quiet[:n]), "shaking": shaking[:n]}
    return chance, shaking[n:], quiet[:n], quiet[n:]


def issue(root, model_path, settings_path, clock, setup):
    issued, short = [], lambda v: [float(f"{x:.4g}") for x in v]
    for path in sorted((root / "forecasts").glob("*_7d.json")):
        report, target = json.loads(path.read_text()), root / "shaking" / "forecasts" / path.name
        start = parse_utc(report["start_utc"])
        if start.weekday() != 0 or target.exists() or start <= clock():
            continue
        model, settings = json.loads(model_path.read_text()), json.loads(settings_path.read_text())
        if not report["model_sha256"] == settings["model_sha256"] == digest(model_path):
            raise ValueError("the forecast or the settings belong to another model")
        chance, towns, quiet, quiet_towns = week_chances(model, settings, report, *pull_for(root, report), setup)
        top = np.argsort(-towns, kind="stable")[:SHOWN_TOWNS]
        now = clock()
        if now >= start:
            raise ValueError("too late: the week has already opened")
        write_json(target, {
            "schema": "elfquake.weekly_shaking_live.v1",
            "note": "Research estimate. Not a warning. Light shaking from an M4+ only. Chances of quiet places are unproven.",
            "issued_utc": format_utc(now), "start_utc": report["start_utc"], "end_utc": report["end_utc"], "level_cm_s2": LEVEL,
            "forecast_sha256": digest(path), "model_sha256": report["model_sha256"], "settings_sha256": digest(settings_path),
            "order": "stations and towns are in the order of the settings file",
            "highest_towns": [{**settings["towns"][k], "chance": float(f"{towns[k]:.4g}"), "quiet": bool(quiet_towns[k])} for k in top],
            "stations": {"chance": {m: short(chance[m]) for m in MODELS}, "quiet": quiet.astype(int).tolist()},
            "towns": {"chance": short(towns), "quiet": quiet_towns.astype(int).tolist()}})
        issued.append(path.stem)
    return issued


def score_closed(root, settings_path, now, setup, events_from, records_from):
    home, scored = root / "shaking", []
    for path in sorted((home / "forecasts").glob("*.json")):
        report, target = json.loads(path.read_text()), home / "scores" / path.name
        begin, end = parse_utc(report["start_utc"]), parse_utc(report["end_utc"])
        if target.exists() or end + RECORDS_WAIT > now:
            continue
        if report["settings_sha256"] != digest(settings_path):
            raise ValueError("the forecast used other settings")
        places = json.loads(settings_path.read_text())["stations"]
        sites, position = located(places, setup[1]), {p["name"]: k for k, p in enumerate(places)}
        sites.pga, raw = {}, home / "raw" / path.stem
        raw.mkdir(parents=True, exist_ok=True)
        text = events_from(begin, end)
        (raw / f"events_{now:%Y-%m-%dT%H-%M-%SZ}.txt").write_text(text)
        ids, t, lat, lon, magnitude = parse_events(text)
        x, y = setup[1].xy(lat, lon)
        for j, event in enumerate(ids):
            if chance_above(LEVEL, magnitude[j], np.hypot(sites.x - x[j], sites.y - y[j]), sites.vs30).max() <= DOUBT:
                continue
            body = records_from(event)
            (raw / f"{event}_{now:%Y-%m-%dT%H-%M-%SZ}.xml").write_bytes(body)
            sites.pga.update({(event, position[name]): value for name, value in parse_records(body).items() if name in position})
        result = outcomes(np.arange(len(places)), sites, (ids, t, x, y, magnitude),
                          *map(float, days_since(START, [report["start_utc"], report["end_utc"]])), LEVEL)
        quiet, parts = np.array(report["stations"]["quiet"]) == 1, {}
        for kind, use in (("all", result >= 0), ("quiet", (result >= 0) & quiet)):
            yes, chance = result[use] == 1, {m: np.clip(np.array(report["stations"]["chance"][m])[use], FLOOR, 1 - FLOOR) for m in MODELS}
            parts[kind] = {"stations": int(use.sum()), "reached": int(yes.sum()),
                           "expected": {m: round(float(p.sum()), 6) for m, p in chance.items()},
                           "log_score": {m: round(float(np.where(yes, np.log(p), np.log1p(-p)).sum()), 6) for m, p in chance.items()}}
        names = lambda value: [places[k]["name"] for k in np.flatnonzero(result == value)]
        write_json(target, {"start_utc": report["start_utc"], "scored_utc": format_utc(now), "forecast_sha256": digest(path),
                            "m4_events": ids.tolist(), "reached": names(1), "unknown": names(-1), "score": parts})
        scored.append(path.stem)
    return scored


def summarize(root):
    home, out = root / "shaking", {"no_conclusion_before": READING}
    scores = [json.loads(p.read_text())["score"] for p in sorted((home / "scores").glob("*.json"))]
    out["pending"] = [p.stem for p in sorted((home / "forecasts").glob("*.json")) if not (home / "scores" / p.name).exists()]
    for kind in READING:
        used = [s[kind] for s in scores]
        reached = sum(s["reached"] for s in used)
        total = {k: {m: sum(s[k][m] for s in used) for m in MODELS} for k in ("expected", "log_score")}
        out[kind] = {"weeks": len(used), "weeks_with_shaking": sum(s["reached"] > 0 for s in used), "station_weeks_with_shaking": reached,
                     "expected": {m: round(v, 3) for m, v in total["expected"].items()},
                     "gain_of_shaking": {m: round((total["log_score"]["shaking"] - total["log_score"][m]) / reached, 4)
                                         for m in MODELS[:-1]} if reached else None}
    return out


def cycle(model_path, settings_path, root, *, clock=None, events_from=fetch_events, records_from=fetch_records):
    clock, setup = clock or (lambda: datetime.now(timezone.utc)), geometry()
    issued = issue(root, model_path, settings_path, clock, setup)
    if issued:                               # recorded first, so that a failed download below cannot hide it
        write_json(root / "shaking" / "summary.json", summarize(root), replace=True)
    scored = score_closed(root, settings_path, clock(), setup, events_from, records_from)
    if scored:
        write_json(root / "shaking" / "summary.json", summarize(root), replace=True)
    return {"issued": issued, "scored": scored}


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    commands = parser.add_subparsers(dest="command", required=True)
    make = commands.add_parser("freeze")
    for name in ("model", "events", "records", "towns", "out"):
        make.add_argument(f"--{name}", type=Path, required=True)
    make.add_argument("--inputs", type=Path, nargs="+", required=True)
    turn = commands.add_parser("cycle")
    for name in ("model", "settings", "root"):
        turn.add_argument(f"--{name}", type=Path, required=True)
    args = parser.parse_args()
    if args.command == "freeze":
        result = freeze(args.model, args.inputs, args.events, args.records, args.towns)
        write_json(args.out, result)
        print(f"settings: {args.out}, {result['station_weeks']} station-weeks, {len(result['stations'])} stations, {len(result['towns'])} towns")
    else:
        print(json.dumps(cycle(args.model, args.settings, args.root)))


if __name__ == "__main__":
    main()
