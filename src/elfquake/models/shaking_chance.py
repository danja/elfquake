"""The chance of shaking at a place after an M4+ (docs/shaking-chance.md).

    python -m elfquake.models.shaking_chance count --events <csv> --records <csv> --stores <y*.npz> --fits <a.npz ...>
    python -m elfquake.models.shaking_chance score <same> --out <report.json>

Every M4+ in a scored cell opens a 1-day and a 7-day window 3 hours later, as in
`etas_shock_chance`. The places are strong-motion stations within 50 km. The outcome is a
horizontal peak acceleration at or above a level, from an earthquake of M4 or more that is
shallower than 30 km.

`shaking` adds up, over a 2 km map, the M4+ rate expected by the corrected ETAS model times
the ITA18 chance that such an earthquake reaches the level at the station. A negative
binomial averaged over multipliers and shapes turns the sum into a chance, as before.
Baselines, learned on the same earlier windows:

* `rate`: share of earlier sites that reached the level.
* `distance`: logistic in the opening magnitude, distance and ground stiffness (Vs30).
* `activity`: as `distance`, plus the largest magnitude and number of M2.5+ events within
  50 km in 7 days, and the strongest median shaking they imply at the site.
* `zone`: the ETAS M4+ rate within 50 km, the same for every site. For context only.

Each window counts once, however many sites it has, in fitting and in scoring.
Fixed before scoring, after seeing only the number of windows and outcomes. The test is
the 7-day chance of 10 cm/s^2 or more. `shaking` passes only if
1. its gain in log score over `activity` has a 95% interval above zero (resampling sequences);
2. that gain is above zero in both halves, 2009 to 2016 and 2017 to 2025;
3. the expected share of sites is 0.75 to 1.33 times the observed share in both halves.
1-day windows and 50 cm/s^2 have a yes in only 4 to 7 sequences and are described, not tested.

Outcome: passed. `follow_up` and `score --unknown-as-no` were added afterwards and are not
part of the test.
"""

from __future__ import annotations

import argparse
import csv
import json
from pathlib import Path

import numpy as np

from elfquake.features.common import parse_utc
from elfquake.models.etas import OMORI_MAX_DAYS, _omori_cdf, cell_indices, days_since
from elfquake.models.etas_long import load_catalog
from elfquake.models.etas_rolling import M0, START, TARGET_LARGE
from elfquake.models.etas_sequences import HORIZON, WEEK, missing_events, shock_threshold
from elfquake.models.etas_shock_chance import (
    SHRINKAGE, apply_logistic, fit_logistic, geometry, grid_chance, interval, log_score, sequences,
)
from elfquake.models.ground_motion import MAX_DEPTH_KM, chance_above, median_log10_pga

LEVELS = (10.0, 50.0)                        # cm/s^2, about 1% and 5% of gravity
SITE_KM = 50.0
MAP_KM, STEP_KM = 120.0, 2.0                 # half width and step of the map around the opener
SAMPLES = 256
TOP_MAGNITUDE = 7.5
DEFAULT_VS30 = 600.0
DOUBT = 0.02                                 # an unrecorded M4+ this likely to reach the level leaves a site unknown
MINIMUM = 40                                 # closed windows needed before the first forecast
MODELS = ("rate", "distance", "activity", "zone", "shaking")
HALVES = {"2009-2016": (2009, 2016), "2017-2025": (2017, 2025)}
TESTED = (7, 10.0)
CALIBRATION = (0.75, 1.33)
BANDS = (0, 0.02, 0.05, 0.1, 0.2, 0.4, 0.6, 1.0)
LAST_ANCHOR = "2025-12-31T00:00:00Z"         # the shaking table thins out in 2026


def load_records(path):
    rows = list(csv.DictReader(Path(path).open(newline="", encoding="utf-8")))
    number = lambda key, default=np.nan: np.array([float(r[key]) if r[key] else default for r in rows])
    return {"t": days_since(START, [r["event_time_utc"] for r in rows]), "station": np.array([r["station"] for r in rows]),
            "event": np.array([r["ingv_id"] for r in rows]), "lat": number("station_latitude"), "lon": number("station_longitude"),
            "vs30": number("vs30", DEFAULT_VS30), "pga": number("pga_cm_s2")}


def load_large(path):
    """M4+ earthquakes above 30 km as (id, days, lat, lon, magnitude)."""
    rows = [r for r in csv.DictReader(Path(path).open(newline="", encoding="utf-8")) if r["event_type"] == "earthquake"
            and r["magnitude"] and float(r["magnitude"]) >= TARGET_LARGE - 1e-9 and float(r["depth_km"] or 0) < MAX_DEPTH_KM]
    rows.sort(key=lambda r: parse_utc(r["event_time_utc"]))
    return (np.array([r["event_id"] for r in rows]), days_since(START, [r["event_time_utc"] for r in rows]),
            *(np.array([float(r[k]) for r in rows]) for k in ("latitude", "longitude", "magnitude")))


def load_windows(stores, name):
    parts = [np.load(p) for p in stores]
    parts = sorted((p for p in parts if str(p["since"]) == START), key=lambda p: p[f"{name}/anchor"][0])
    keys = [k for k in parts[0].files if k.startswith(name + "/")]
    return {k.split("/")[1]: np.concatenate([p[k] for p in parts]) for k in keys}


class Stations:
    def __init__(self, records, projection):
        self.names, first = np.unique(records["station"], return_index=True)
        self.x, self.y = projection.xy(records["lat"][first], records["lon"][first])
        self.vs30 = records["vs30"][first]
        code = np.searchsorted(self.names, records["station"])
        self.start, self.end = np.full(len(self.names), np.inf), np.full(len(self.names), -np.inf)
        np.minimum.at(self.start, code, records["t"])
        np.maximum.at(self.end, code, records["t"])
        self.pga = {(e, c): p for e, c, p in zip(records["event"], code, records["pga"]) if e}

    def near(self, x, y, begin, stop):
        """Stations within SITE_KM that have records both before the window and after it."""
        return np.flatnonzero((np.hypot(self.x - x, self.y - y) <= SITE_KM) & (self.start < begin) & (self.end >= stop))


def outcomes(sites, stations, large, begin, stop, level):
    """1 yes, 0 no, -1 unknown for each site. `large` is (ids, t, x, y, magnitude)."""
    ids, t, x, y, magnitude = large
    out = np.zeros(len(sites), dtype=int)
    for j in np.flatnonzero((t >= begin) & (t < stop)):
        doubt = chance_above(level, magnitude[j], np.hypot(stations.x[sites] - x[j], stations.y[sites] - y[j]), stations.vs30[sites])
        for k, site in enumerate(sites):
            value = stations.pga.get((ids[j], site))
            if value is not None and value >= level:
                out[k] = 1
            elif value is None and doubt[k] > DOUBT and out[k] == 0:
                out[k] = -1
    return out


def reach_table(level, vs30, fraction):
    """(distances, M4+ share times the chance to reach the level) for a Gutenberg-Richter mix."""
    b = -np.log10(fraction) / (TARGET_LARGE - M0)
    magnitude = np.arange(TARGET_LARGE - 0.05, TOP_MAGNITUDE, 0.1) + 0.05
    share = 10 ** (-b * (magnitude - TARGET_LARGE))
    distance = np.r_[0:60:1.0, 60:260:5.0]
    return distance, fraction * (share / share.sum()) @ chance_above(level, magnitude[:, None], distance[None], vs30)


def rate_map(p, curve, catalog, grid, data, i, x0, y0, horizon):
    """Expected M2.5+ events per 2 km square around (x0, y0), and the coarse-cell totals for checking."""
    from scipy.stats import qmc

    t, x, y, magnitudes = catalog
    anchor = data["anchor"][i]
    past = np.arange(np.searchsorted(t, anchor - OMORI_MAX_DAYS - WEEK), np.searchsorted(t, anchor))
    extra = missing_events(shock_threshold(t[past], x[past], y[past], magnitudes[past], curve), curve)
    kappa = np.exp(p["alpha"] * (magnitudes[past] - M0)) + extra[0] * np.exp(p["alpha"] * extra[1])
    elapsed = anchor - t[past]
    weight = p["K"] * kappa * (_omori_cdf(elapsed + horizon, p) - _omori_cdf(elapsed, p))
    points = qmc.Sobol(2, seed=7).random(SAMPLES)
    reach = p["D"] * np.exp(p["gamma"] * (magnitudes[past] - M0) / 2)
    r = reach[:, None] * np.sqrt((1 - points[:, 0]) ** (1 / (1 - p["q"])) - 1)
    px = (x[past][:, None] + r * np.cos(2 * np.pi * points[:, 1])).ravel()
    py = (y[past][:, None] + r * np.sin(2 * np.pi * points[:, 1])).ravel()
    w = np.repeat(weight / SAMPLES, SAMPLES)
    cell = grid.index(px, py)
    scale = (SHRINKAGE + data["week_observed"][i]) / (SHRINKAGE + data["missing_week"][i])
    inside = cell >= 0
    ahead = np.bincount(cell[inside], w[inside], minlength=len(scale))
    edges = np.arange(-MAP_KM, MAP_KM + STEP_KM / 2, STEP_KM)
    centres = (edges[:-1] + edges[1:]) / 2
    spread = np.histogram2d(px[inside] - x0, py[inside] - y0, bins=(edges, edges), weights=(w[inside] * scale[cell[inside]]))[0]
    gx, gy = np.meshgrid(x0 + centres, y0 + centres, indexing="ij")
    where = grid.index(gx.ravel(), gy.ravel())
    # Each coarse cell's background is spread evenly over its own area.
    row, column = np.divmod(np.flatnonzero(grid.active), grid.columns)
    area = np.diff(grid.x_edges)[column] * np.diff(grid.y_edges)[row]
    background = np.where(where >= 0, data["missing_background"][i][where] * STEP_KM**2 / area[where], 0).reshape(gx.shape)
    return gx, gy, (spread + background) * data["missing_cascade"][i], ahead


def site_inputs(px, py, vs30, opener, catalog, anchor, rate_grid, fraction, levels=LEVELS):
    """(features, {level: expected exceedances}, `zone` rate) for places near an opening earthquake.

    `opener` is (x, y, magnitude), `catalog` is (t, x, y, magnitude) and `rate_grid` comes from
    `rate_map`. Features are the opening magnitude, log distance, log Vs30, largest nearby
    magnitude, log number of nearby events and strongest implied shaking, all from the past.
    """
    (x0, y0, size), (t, x, y, magnitudes), (gx, gy, rate) = opener, catalog, rate_grid
    distance = np.hypot(px - x0, py - y0)
    week = np.flatnonzero((t >= anchor - WEEK) & (t < anchor) & (np.hypot(x - x0, y - y0) <= SITE_KM))
    wx, wy, sizes = (v[week] for v in (x, y, magnitudes))
    if not len(week):                        # a live pull may not hold the opening earthquake yet
        wx, wy, sizes = (np.array([float(v)]) for v in opener)
    zone = float(rate[np.hypot(gx - x0, gy - y0) <= SITE_KM].sum() * fraction)
    used, gxu, gyu = rate[rate > 0], gx[rate > 0], gy[rate > 0]
    features, means = [], {level: [] for level in levels}
    for k in range(len(px)):
        recent = median_log10_pga(sizes, np.hypot(wx - px[k], wy - py[k]), vs30[k])
        features.append((size, np.log10(np.hypot(distance[k], 7)), np.log10(vs30[k]), sizes.max(), np.log(len(sizes)), recent.max()))
        far = np.hypot(gxu - px[k], gyu - py[k])
        for level in levels:
            means[level].append(float(used @ np.interp(far, *reach_table(level, vs30[k], fraction))))
    return np.array(features), {level: np.array(v) for level, v in means.items()}, zone


def build(events, records_path, stores, fit_stores):
    """Every site and window: inputs, outcomes and the expected number of exceedances."""
    region, projection, grid, _ = geometry()
    t, lat, lon, magnitudes = load_catalog(events, magnitude_min=M0, start_utc=START)
    keep = cell_indices(lat, lon, region) >= 0
    t, lat, lon, magnitudes = (v[keep] for v in (t, lat, lon, magnitudes))
    x, y = projection.xy(lat, lon)
    ids, lt, llat, llon, lm = load_large(events)
    large = ids, lt, *projection.xy(llat, llon), lm
    stations = Stations(load_records(records_path), projection)
    fits = {k: v for p in fit_stores for k, v in json.loads(str(np.load(p)["fits"])).items()}
    last, out = float(days_since(START, [LAST_ANCHOR])[0]), {}
    for name in ("shock_1d", "shock_7d"):
        data, horizon, rows, error = load_windows(stores, name), HORIZON[name], [], []
        for i, anchor in enumerate(data["anchor"]):
            if anchor + horizon > last:
                continue
            opener = int(np.argmin(np.abs(t + 0.125 - anchor)))
            sites = stations.near(x[opener], y[opener], anchor, anchor + horizon)
            if not len(sites):
                continue
            fit = fits[str(data["year"][i])]
            gx, gy, rate, ahead = rate_map(fit["missing"], fit["detection_curve"], (t, x, y, magnitudes), grid, data, i,
                                           x[opener], y[opener], horizon)
            error.append((ahead.sum(), data["missing_ahead"][i].sum()))
            features, means, zone = site_inputs(stations.x[sites], stations.y[sites], stations.vs30[sites], (x[opener], y[opener], magnitudes[opener]),
                                                (t, x, y, magnitudes), anchor, (gx, gy, rate), data["fraction"][i])
            for k, s in enumerate(sites):
                rows.append((i, anchor, x[opener], y[opener], s, *features[k], *(means[level][k] for level in LEVELS), zone, data["year"][i]))
        rows = np.array(rows)
        window = rows[:, 0].astype(int)
        result = {level: np.concatenate([outcomes(rows[window == i, 4].astype(int), stations, large, a, a + horizon, level)
                                         for i, a in zip(*np.unique(rows[:, [0, 1]], axis=0).T)]) for level in LEVELS}
        out[horizon] = {"window": window, "anchor": rows[:, 1], "x": rows[:, 2], "y": rows[:, 3], "site": rows[:, 4].astype(int),
                        "features": rows[:, 5:11], "zone": rows[:, 13], "year": rows[:, 14].astype(int), "mean": dict(zip(LEVELS, rows[:, 11:13].T)), "outcome": result,
                        "map_error": float(np.max(np.abs(np.divide(*np.array(error).T) - 1)))}
    return out


def window_labels(d):
    """Sequence of each row's window."""
    first = np.unique(d["window"], return_index=True)[1]
    label = np.zeros(d["window"].max() + 1, int)
    label[d["window"][first]] = sequences(d["anchor"][first], d["x"][first], d["y"][first])
    return label[d["window"]]


def rolling(horizon, window, anchor, outcome, features, means):
    """Chance per site, learned from windows closed at issue. `means` maps `zone` and `shaking` to rates."""
    weight = 1.0 / np.bincount(window)[window]
    first = np.unique(window, return_index=True)[1]
    out, tables = {m: np.full(len(window), np.nan) for m in MODELS}, {}
    for name, mean in means.items():
        p = np.clip(grid_chance(mean), 1e-12, 1 - 1e-12)
        term = np.where(outcome, np.log(p), np.log1p(-p)) * weight
        tables[name] = p, np.add.reduceat(term, first, axis=2)
    for k, i in enumerate(first):
        closed = anchor[first] + horizon <= anchor[i]
        if closed.sum() < MINIMUM:
            continue
        here = window == window[i]
        past = np.isin(window, window[first][closed])
        y, w = outcome[past].astype(float), weight[past]
        out["rate"][here] = ((y * w).sum() + 0.5) / (w.sum() + 1)
        for name, columns in (("distance", slice(0, 3)), ("activity", slice(0, 6))):
            fit = fit_logistic(features[past][:, columns], y, w)
            out[name][here] = [apply_logistic(fit, f) for f in features[here][:, columns]]
        for name, (p, total) in tables.items():
            value = total[:, :, closed].sum(axis=2)
            grid = np.exp(value - value.max())
            out[name][here] = np.tensordot(grid / grid.sum(), p[:, :, here], axes=2)
    return out


def follow_up(value, chance, outcome, window, group, weight):
    """Checks chosen after scoring: does the gain over `activity` rest on a few large sequences?"""
    gain, windows = value["shaking"] - value["activity"], np.array([len(np.unique(window[group == g])) for g in range(group.max() + 1)])
    largest = np.argsort(-windows, kind="stable")[:3]
    opening = np.isin(window, [window[group == g].min() for g in range(group.max() + 1)])
    out = {}
    for name, use, w in (("each_sequence_counts_once", np.ones(len(gain), bool), weight / windows[group]),
                         ("without_three_largest", ~np.isin(group, largest), weight),
                         ("first_window", opening, weight), ("later_windows", ~opening, weight)):
        part = np.unique(group[use], return_inverse=True)[1]
        out[name] = {"windows": len(np.unique(window[use])), "sequences_with_yes": len(np.unique(part[outcome[use]])),
                     "gain_over_activity": [round(float((gain * w)[use].sum() / w[use].sum()), 4), *interval(gain[use], part, weight=w[use])],
                     **{k: round(float((v * w)[use].sum() / w[use].sum()), 4) for k, v in (("mean_chance", chance["shaking"]), ("observed", outcome))}}
    return out


def evaluate(d, horizon, level, unknown_as_no=False):
    known = (d["outcome"][level] >= 0) | unknown_as_no
    window = np.unique(d["window"][known], return_inverse=True)[1]
    label, year, outcome = window_labels(d)[known], d["year"][known], d["outcome"][level][known] == 1
    chance = rolling(horizon, window, d["anchor"][known], outcome, d["features"][known],
                     {"zone": d["zone"][known], "shaking": d["mean"][level][known]})
    ok = np.isfinite(chance["shaking"])
    window, label, year, outcome = window[ok], label[ok], year[ok], outcome[ok]
    chance = {m: p[ok] for m, p in chance.items()}
    weight = 1.0 / np.bincount(window)[window]
    group = np.unique(label, return_inverse=True)[1]
    value = {m: log_score(p, outcome) for m, p in chance.items()}
    average = lambda v, use=slice(None): float((v * weight)[use].sum() / weight[use].sum())
    halves = {k: (year >= a) & (year <= b) for k, (a, b) in HALVES.items()}
    entry = {"windows": len(np.unique(window)), "sequences": int(group.max() + 1), "sites": len(outcome), "yes": int(outcome.sum()),
             "unknown_left_out": int((~known).sum()), "sequences_with_yes": len(np.unique(group[outcome])), "models": {}, "gain_over": {}}
    for m, p in chance.items():
        bands = []
        for low, high in zip(BANDS, BANDS[1:]):
            use = (p >= low) & ((p < high) | (high == 1.0))
            if use.any():
                bands.append({"band": [low, high], "sites": int(use.sum()), "windows": len(np.unique(window[use])), "sequences": len(np.unique(group[use])),
                              "mean_chance": round(average(p, use), 3), "observed": round(average(outcome.astype(float), use), 3)})
        entry["models"][m] = {"log_score": round(average(value[m]), 4), "bands": bands, "expected_over_observed": {
            k: round(average(p, u) / max(average(outcome.astype(float), u), 1e-9), 3) for k, u in halves.items()}}
    for m in MODELS[:-1]:
        gain = value["shaking"] - value[m]
        entry["gain_over"][m] = {"mean": round(average(gain), 4), "interval": interval(gain, group, weight=weight),
                                 **{k: round(average(gain, u), 4) for k, u in halves.items()}}
    if (horizon, level) == TESTED:
        best, ratio = entry["gain_over"]["activity"], entry["models"]["shaking"]["expected_over_observed"]
        checks = {"interval_over_activity_above_zero": best["interval"][0] > 0,
                  "better_in_both_halves": all(best[k] > 0 for k in HALVES),
                  "calibrated_in_both_halves": all(CALIBRATION[0] <= ratio[k] <= CALIBRATION[1] for k in HALVES)}
        entry["pass"] = {**checks, "all": all(checks.values())}
    entry["follow_up"] = follow_up(value, chance, outcome, window, group, weight)
    return entry


def show(report):
    for name, entry in report.items():
        print(f"\n{name}: {entry['windows']} windows, {entry['sequences']} sequences ({entry['sequences_with_yes']} with a yes), "
              f"{entry['sites']} sites ({entry['yes']} yes)")
        for m, v in entry["models"].items():
            print(f"  {m:9s} log {v['log_score']} exp/obs {v['expected_over_observed']}")
        for m, v in entry["gain_over"].items():
            print(f"  shaking over {m:9s} {v}")
        for band in entry["models"]["shaking"]["bands"]:
            print("   ", band)
        print("  pass:", entry.get("pass", "not tested"))
        for check, v in entry["follow_up"].items():
            print(f"  after the test, {check}: {v}")


def count(data):
    for horizon, d in data.items():
        label = window_labels(d)
        for level in LEVELS:
            y = d["outcome"][level]
            yes = y == 1
            print(f"{horizon}d PGA >= {level:g} cm/s2: windows {len(set(d['window']))}, sequences {len(set(label))}, sites {len(y)}, "
                  f"unknown {(y < 0).sum()}, yes {yes.sum()} in {len(set(d['window'][yes]))} windows and {len(set(label[yes]))} sequences")
        print(f"   largest relative gap between the map and the tested ETAS totals: {d['map_error']:.4f}")


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("command", choices=("count", "score"))
    parser.add_argument("--events", type=Path, required=True)
    parser.add_argument("--records", type=Path, required=True)
    parser.add_argument("--stores", type=Path, nargs="+", required=True)
    parser.add_argument("--fits", type=Path, nargs="+", required=True)
    parser.add_argument("--unknown-as-no", action="store_true", help="count stations without a record as below the level")
    parser.add_argument("--out", type=Path)
    args = parser.parse_args()
    data = build(args.events, args.records, args.stores, args.fits)
    count(data)
    if args.command == "score":
        report = {f"{h}d PGA >= {level:g} cm/s2": evaluate(d, h, level, args.unknown_as_no) for h, d in data.items() for level in LEVELS}
        args.out.parent.mkdir(parents=True, exist_ok=True)
        args.out.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
        show(report)


if __name__ == "__main__":
    main()
