"""Do the historical catalog and a fault map show where sequences start? (docs/start-places.md)

    python -m elfquake.models.start_places count --events <csv> --history <cpti15.csv> --faults <diss.kml.zip> --stores <y*.npz>
    python -m elfquake.models.start_places score <same> --out <report.json>

A start is an earthquake in a scored 0.5 degree cell with no equal or larger one within
50 km in the 90 days before. Each year has one map of where starts fall, made from data
before that year. The score is the log of the map's share in the cell of each M4+ start.

Every map is a weighted sum of layers that each add up to 1 over the scored cells:

* `current`: the background map of the corrected ETAS model.
* `modern`: `current`, M3+ starts since 1985 smoothed by 20 km and by 50 km, and an even
  map. This control can smooth and widen the modern catalog, but knows nothing older.
* `history`: `modern` plus CPTI15 earthquakes before 1985: Mw 4.5+ smoothed by 15 km and by
  40 km, and Mw 5.5+ by 30 km.
* `faults`: `modern` plus the share of each cell covered by the seismogenic areas of DISS
  3.0.4, published in 2007.
* `all`: every layer.

Weights are learned from M3.5+ starts of earlier years from 1990, by expectation
maximisation with 10 pseudo-counts, 8 on `current` and 2 shared by the other layers.

Fixed before scoring, after seeing only the number of starts:
H. The historical catalog helps if the gain of `history` over `modern` per M4+ start, 1995
   to 2026, has a 95% interval above zero (resampling sequences) and is above zero in 1995
   to 2008 and in 2009 to 2026.
F. The fault map helps if the same holds for `faults` over `modern` for 2008 to 2026, and
   for 2008 to 2016 and 2017 to 2026. Its weight is learned partly from years before 2008,
   which its authors knew, so it may be set too high.
M5+ starts are too few to test and are only described.

Outcome: neither passed. `follow_up` was added afterwards and is not part of the test. The
report floors shares at 1e-5, because `current` gave one start no chance at all.
"""

from __future__ import annotations

import argparse
import csv
import json
import re
import zipfile
from pathlib import Path

import numpy as np

from elfquake.models.etas import cell_indices, days_since
from elfquake.models.etas_long import load_catalog
from elfquake.models.etas_rolling import M0
from elfquake.models.etas_sequences import SHOCK
from elfquake.models.etas_shock_chance import EARLY, geometry, interval, load, sequences

FIRST_YEAR, SCORE_FROM, LAST_YEAR = 1990, 1995, 2026
TARGET, LEARN, SMALL = 4.0, 3.5, 3.0
HISTORY_END = 1985
PSEUDO, KEEP = 10.0, 0.8
FLOOR = 1e-5                                 # smallest share in the report, for `current` only
FINE, FINE_KM = 0.1, (10, 20, 50)            # follow-up: cell size and smoothing of the modern layers
PLANTED, REPEATS = (0.1, 0.2, 0.3), 100
LAYERS = {"modern": ("current", "starts_20km", "starts_50km", "even")}
LAYERS["current"] = ("current",)
LAYERS["history"] = LAYERS["modern"] + ("old_15km", "old_40km", "old_large_30km")
LAYERS["faults"] = LAYERS["modern"] + ("fault_areas",)
LAYERS["all"] = LAYERS["history"] + ("fault_areas",)
TESTS = {"H": ("history", (1995, 2026), ((1995, 2008), (2009, 2026))), "F": ("faults", (2008, 2026), ((2008, 2016), (2017, 2026)))}


def start_flags(t, x, y, magnitudes, minimum):
    """Events of `minimum` or more with no equal or larger event within 50 km in the 90 days before."""
    out = np.zeros(len(t), dtype=bool)
    for i in np.flatnonzero(magnitudes >= minimum - 1e-9):
        low = np.searchsorted(t, t[i] - 90)
        near = np.hypot(x[low:i] - x[i], y[low:i] - y[i]) <= 50
        out[i] = not (magnitudes[low:i][near] >= magnitudes[i] - 1e-9).any()
    return out


def smooth(grid, x, y, km):
    """Share of equal Gaussian kernels in each scored cell, adding up to 1."""
    from scipy.special import erf

    px = np.diff(erf((grid.x_edges[None] - x[:, None]) / (km * np.sqrt(2))), axis=1) / 2
    py = np.diff(erf((grid.y_edges[None] - y[:, None]) / (km * np.sqrt(2))), axis=1) / 2
    mass = (py.T @ px).ravel()[grid.active]
    return mass / mass.sum()


def load_history(path):
    """CPTI15 earthquakes before 1985 with a place and a size, as (lat, lon, Mw)."""
    with Path(path).open(newline="", encoding="utf-8") as handle:
        rows = [r for r in csv.DictReader(handle) if int(r["Year"]) < HISTORY_END and r["LatDef"] and r["LonDef"] and r["MwDef"]]
    return np.array([(float(r["LatDef"]), float(r["LonDef"]), float(r["MwDef"])) for r in rows]).T


def load_fault_areas(path):
    """Outlines of the DISS seismogenic areas, each an array of (lon, lat)."""
    with zipfile.ZipFile(path) as archive:
        text = archive.read(next(n for n in archive.namelist() if n.lower().endswith(".kml"))).decode("utf-8", "replace")
    out = []
    for name, body in re.findall(r"<Placemark>\s*<name>([^<]*)</name>(.*?)</Placemark>", text, re.S):
        if re.match(r"[A-Z]{2}SA\d+", name):
            for ring in re.findall(r"<Polygon>.*?<outerBoundaryIs>.*?<coordinates>(.*?)</coordinates>", body, re.S):
                out.append(np.array([[float(v) for v in p.split(",")[:2]] for p in ring.split()]))
    return out


def inside(polygon, lon, lat):
    """Even-odd rule for points against one closed outline."""
    x0, y0 = polygon.T
    x1, y1 = np.roll(x0, -1), np.roll(y0, -1)
    hit = np.zeros(len(lon), dtype=bool)
    for a, b, c, d in zip(x0, y0, x1, y1):
        if b != d:
            hit ^= ((b > lat) != (d > lat)) & (lon < (c - a) * (lat - b) / (d - b) + a)
    return hit


def fault_layer(grid, polygons, side=20):
    step = (np.arange(side) + 0.5) / side * grid.size
    lat = (grid.lat_edges[:-1, None] + step).ravel()
    lon = (grid.lon_edges[:-1, None] + step).ravel()
    points = np.meshgrid(lat, lon, indexing="ij")
    covered = np.zeros(points[0].size, dtype=bool)
    for polygon in polygons:
        covered |= inside(polygon, points[1].ravel(), points[0].ravel())
    share = covered.reshape(grid.rows, side, grid.columns, side).mean(axis=(1, 3)).ravel()[grid.active]
    area = share * np.repeat(np.cos(np.radians(grid.lat_edges[:-1] + grid.size / 2)), grid.columns)[grid.active]
    return area / area.sum()


def layers(grid, projection, catalog, history, polygons, backgrounds):
    """Per year: {layer: share of each cell}, all from data before that year."""
    t, x, y, magnitudes, year = catalog
    small = start_flags(t, x, y, magnitudes, SMALL)
    lat, lon, size = history
    hx, hy = projection.xy(lat, lon)
    large = size >= 5.5 - 1e-9
    middle = size >= 4.5 - 1e-9
    fixed = {"even": np.full(int(grid.active.sum()), 1 / grid.active.sum()), "old_15km": smooth(grid, hx[middle], hy[middle], 15),
             "old_40km": smooth(grid, hx[middle], hy[middle], 40), "old_large_30km": smooth(grid, hx[large], hy[large], 30),
             "fault_areas": fault_layer(grid, polygons)}
    out = {}
    for k, background in backgrounds.items():
        past = small & (year < k)
        out[k] = {"current": background / background.sum(), "starts_20km": smooth(grid, x[past], y[past], 20),
                  "starts_50km": smooth(grid, x[past], y[past], 50), **fixed}
    return out


def learn(shares, rounds=300):
    """Layer weights from a (starts, layers) table. The first layer is the current map."""
    n = shares.shape[1]
    if n == 1:
        return np.ones(1)
    prior = PSEUDO * np.r_[KEEP, np.full(n - 1, (1 - KEEP) / (n - 1))]
    weight = prior / prior.sum()
    for _ in range(rounds):
        part = shares * weight
        weight = (part / part.sum(axis=1, keepdims=True)).sum(axis=0) + prior
        weight /= weight.sum()
    return weight


def shares_at(maps, names, years, cells):
    return np.array([[maps[k][n][c] for n in names] for k, c in zip(years, cells)]).reshape(-1, len(names))


def forecasts(maps, starts, models=tuple(LAYERS), sets=LAYERS):
    """Log share given to every start by each model, with weights from earlier years only."""
    year, cell, size = starts
    learnable = size >= LEARN - 1e-9
    out, weights = {}, {}
    for model in models:
        names = sets[model]
        table, value = shares_at(maps, names, year, cell), np.full(len(year), np.nan)
        for k in range(SCORE_FROM, LAST_YEAR + 1):
            weights[model, k] = learn(table[learnable & (year < k)])
            value[year == k] = np.log(np.maximum(table[year == k] @ weights[model, k], FLOOR))
        out[model] = value
    return out, weights


def prepared(events, history, faults, stores):
    region, projection, grid, _ = geometry()
    t, lat, lon, magnitudes = load_catalog(events, magnitude_min=M0, start_utc=EARLY)
    keep = cell_indices(lat, lon, region) >= 0
    t, lat, lon, magnitudes = (v[keep] for v in (t, lat, lon, magnitudes))
    x, y = projection.xy(lat, lon)
    edges = days_since(EARLY, [f"{k}-01-01T00:00:00Z" for k in range(1985, LAST_YEAR + 2)])
    year = 1985 + np.searchsorted(edges, t, side="right") - 1
    data = load(stores, "shock_7d")
    backgrounds = {int(k): data["missing_background"][np.argmax(data["year"] == k)] for k in np.unique(data["year"])}
    if sorted(backgrounds) != list(range(FIRST_YEAR, LAST_YEAR + 1)):
        raise ValueError("a yearly background map is missing")
    cells = grid.index(x, y)
    use = start_flags(t, x, y, magnitudes, LEARN) & (cells >= 0) & (year >= FIRST_YEAR)
    maps = layers(grid, projection, (t, x, y, magnitudes, year), load_history(history), load_fault_areas(faults), backgrounds)
    return maps, {"t": t[use], "x": x[use], "y": y[use], "year": year[use], "cell": cells[use], "size": magnitudes[use]}


def gains(value, use, label, first, second):
    gain = (value[first] - value[second])[use]
    return {"starts": int(use.sum()), "mean": round(float(gain.mean()), 4),
            "interval": interval(gain, np.unique(label[use], return_inverse=True)[1]), "share_better": round(float((gain > 0).mean()), 3)}


def score(maps, starts):
    value, weights = forecasts(maps, (starts["year"], starts["cell"], starts["size"]))
    year, large = starts["year"], starts["size"] >= TARGET - 1e-9
    label = sequences(starts["t"], starts["x"], starts["y"])
    out = {"tests": {}, "log_share": {}, "gain": {}, "weights": {}}
    for name, (model, (a, b), parts) in TESTS.items():
        whole = gains(value, large & (year >= a) & (year <= b), label, model, "modern")
        halves = {f"{c}-{d}": gains(value, large & (year >= c) & (year <= d), label, model, "modern") for c, d in parts}
        out["tests"][name] = {"model": model, "years": [a, b], "over_modern": whole, "parts": halves,
                              "pass": whole["interval"][0] > 0 and all(v["mean"] > 0 for v in halves.values())}
    for span in ((SCORE_FROM, LAST_YEAR), (2008, LAST_YEAR)):
        use, key = large & (year >= span[0]) & (year <= span[1]), f"{span[0]}-{span[1]}"
        out["log_share"][key] = {m: round(float(v[use].mean()), 4) for m, v in value.items()}
        out["gain"][key] = {f"{a} over {b}": gains(value, use, label, a, b)
                            for a, b in (("modern", "current"), ("history", "modern"), ("faults", "modern"), ("all", "modern"),
                                         ("history", "current"), ("all", "current"))}
        strong = use & (starts["size"] >= SHOCK - 1e-9)
        out["gain"][key + " M5+, not tested"] = {f"{a} over modern": gains(value, strong, label, a, "modern") for a in ("history", "faults")}
    out["weights"] = {m: dict(zip(names, np.round(weights[m, LAST_YEAR], 3).tolist())) for m, names in LAYERS.items()}
    return out


def power(maps, starts, value_label, seed=9):
    """How often the test would pass if a share of all starts followed the new layers."""
    year, size, label = starts["year"], starts["size"], value_label
    rng, out = np.random.default_rng(seed), {}
    known = forecasts(maps, (year, starts["cell"], size), ("modern",))[1]
    pick = {k: np.sum([w * maps[k][n] for w, n in zip(known["modern", max(k, SCORE_FROM)], LAYERS["modern"])], axis=0) for k in maps}
    for name, (model, (a, b), parts) in TESTS.items():
        extra = [n for n in LAYERS[model] if n not in LAYERS["modern"]]
        for share in PLANTED:
            passed, mean = 0, []
            for _ in range(REPEATS):
                cell = np.zeros(len(year), dtype=int)
                for k in np.unique(year):
                    truth = (1 - share) * pick[k] + share * np.mean([maps[k][n] for n in extra], axis=0)
                    cell[year == k] = rng.choice(len(truth), (year == k).sum(), p=truth / truth.sum())
                value, _ = forecasts(maps, (year, cell, size), ("modern", model))
                part = [gains(value, (size >= TARGET - 1e-9) & (year >= c) & (year <= d), label, model, "modern") for c, d in ((a, b), *parts)]
                passed += part[0]["interval"][0] > 0 and all(v["mean"] > 0 for v in part[1:])
                mean.append(part[0]["mean"])
            out[f"{name}, {share:.0%} of starts"] = {"passed": round(passed / REPEATS, 2), "mean_gain": round(float(np.mean(mean)), 4)}
    return out


def fine_test(args, starts, label):
    """The same comparison on 0.1 degree cells, with modern starts smoothed by 10 to 50 km as control."""
    from elfquake.models.etas_long import Grid

    _, projection, grid, _ = geometry()
    side = round(grid.size / FINE)
    active = np.repeat(np.repeat(grid.active.reshape(grid.rows, grid.columns), side, axis=0), side, axis=1).ravel()
    fine = Grid(grid.lat_edges[0], grid.lon_edges[0], grid.rows * side, grid.columns * side, FINE, active, projection)
    t, lat, lon, magnitudes = load_catalog(args.events, magnitude_min=M0, start_utc=EARLY)
    region = geometry()[0]
    keep = cell_indices(lat, lon, region) >= 0
    t, magnitudes = t[keep], magnitudes[keep]
    x, y = projection.xy(lat[keep], lon[keep])
    small = start_flags(t, x, y, magnitudes, SMALL)
    first = np.array([starts["t"][starts["year"] >= k].min() for k in range(FIRST_YEAR, LAST_YEAR + 1)])
    lat0, lon0, size = load_history(args.history)
    hx, hy = projection.xy(lat0, lon0)
    fixed = {"even": np.full(int(active.sum()), 1 / active.sum()), "fault_areas": fault_layer(fine, load_fault_areas(args.faults), 4)}
    for name, least, km in (("old_15km", 4.5, 15), ("old_40km", 4.5, 40), ("old_large_30km", 5.5, 30)):
        fixed[name] = smooth(fine, hx[size >= least - 1e-9], hy[size >= least - 1e-9], km)
    maps = {k: {**fixed, **{f"starts_{km}km": smooth(fine, x[small & (t < a)], y[small & (t < a)], km) for km in FINE_KM}}
            for k, a in zip(range(FIRST_YEAR, LAST_YEAR + 1), first)}
    base = tuple(f"starts_{km}km" for km in FINE_KM) + ("even",)
    sets = {"modern": base, "history": base + LAYERS["history"][-3:], "faults": base + ("fault_areas",), "even": ("even",)}
    cell = fine.index(starts["x"], starts["y"])
    value, weights = forecasts(maps, (starts["year"], cell, starts["size"]), tuple(sets), sets)
    out, large = {}, starts["size"] >= TARGET - 1e-9
    for model, begin in (("history", 1995), ("faults", 2008)):
        out[f"{model} over modern, {begin}-{LAST_YEAR}"] = gains(value, large & (starts["year"] >= begin), label, model, "modern")
        out[f"{model} weights"] = dict(zip(sets[model], np.round(weights[model, LAST_YEAR], 3).tolist()))
    out["modern over even"] = gains(value, large & (starts["year"] >= SCORE_FROM), label, "modern", "even")
    return out


def follow_up(args, maps, starts):
    """Checks chosen after scoring: what each layer knows alone, the test's power, finer cells."""
    label, large, year = sequences(starts["t"], starts["x"], starts["y"]), starts["size"] >= TARGET - 1e-9, starts["year"]
    names = LAYERS["all"]
    share = np.maximum(shares_at(maps, names, year, starts["cell"]), FLOOR)
    alone = {n: np.log(share[:, k]) for k, n in enumerate(names)}
    since = large & (year >= 2008)
    value, _ = forecasts(maps, (year, starts["cell"], starts["size"]), ("current", "modern"))
    return {"alone_over_even_2008_2026": {n: gains(alone, since, label, n, "even") for n in names if n != "even"},
            "modern_over_current": {f"{a}-{b}": gains(value, large & (year >= a) & (year <= b), label, "modern", "current")
                                    for a, b in ((1995, 2008), (2009, 2016), (2017, 2026), (2009, 2026))},
            "starts_with_no_chance_in_current": [{"year": int(year[i]), "magnitude": float(starts["size"][i])}
                                                 for i in np.flatnonzero(large & (share[:, 0] <= FLOOR) & (year >= SCORE_FROM))],
            "power": power(maps, starts, label), "fine_cells": fine_test(args, starts, label)}


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("command", choices=("count", "score"))
    for name in ("events", "history", "faults"):
        parser.add_argument(f"--{name}", type=Path, required=True)
    parser.add_argument("--stores", type=Path, nargs="+", required=True)
    parser.add_argument("--out", type=Path)
    args = parser.parse_args()
    maps, starts = prepared(args.events, args.history, args.faults, args.stores)
    if args.command == "count":
        for size in (LEARN, TARGET, SHOCK):
            print(f"M{size}+ starts", {f"{a}-{b}": int(((starts["size"] >= size - 1e-9) & (starts["year"] >= a) & (starts["year"] <= b)).sum())
                                       for a, b in ((1990, 1994), (1995, 2008), (2009, 2026), (2008, 2016), (2017, 2026))})
        return
    report = score(maps, starts)
    report["follow_up"] = follow_up(args, maps, starts)
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(report, indent=1))


if __name__ == "__main__":
    main()
