"""The weekly chance of light shaking at every station, in quiet periods too (docs/shaking-chance.md).

    python -m elfquake.models.weekly_shaking inputs --year 2016 --events <csv> --records <csv> --stores <a.npz ...> --out-dir <dir>
    python -m elfquake.models.weekly_shaking count --inputs <y*.npz>
    python -m elfquake.models.weekly_shaking score --inputs <y*.npz> --out <report.json>

`shaking_chance` answers only after an M4+. Here every week of 2009 to 2025 and every
strong-motion station inside the scored cells gets a chance, issued at the start of the week.
The outcome is the same: a horizontal peak acceleration of 10 cm/s^2 or more from an M4+
earthquake shallower than 30 km. A station counts between its first and last records. One
without a record of an M4+ that had more than a 2% chance of the level is unknown.

* `shaking`: the M4+ rate of the corrected ETAS model on a 2 km map, times the ITA18 chance
  of the level at the station, added up within 120 km. One multiplier and shape for all
  stations, averaged over how well they did in earlier years, turn the sum into a chance.
* `history`: logistic in the station's own past rate of such weeks (drawn towards the rate of
  all stations by 10 years of weight), the long-term rate of the level implied by M4+
  earthquakes since 1985 and ITA18, and ground stiffness. No knowledge of recent events.
* `recent`: `history` plus the number of M2.5+ events within 50 km in 7 and 90 days, the
  largest in 7 days, and the strongest median shaking they imply in 7 and 90 days.
* `rate`: the share of all earlier station-weeks. For context only.

Settings for a year come from the years before it, so 2009 is used only to learn. A week is
quiet for a station when no M4+ came within 50 km in the 90 days before it.

Fixed before scoring, after seeing only the numbers of weeks and outcomes. Gains are in log
score per station-week with the level reached. Intervals resample whole half-years, so a
long sequence is mostly one unit.

A. The weekly chance is useful at all if `shaking` over both `history` and `recent`
   1. has a 95% interval above zero;
   2. is above zero in 2010 to 2016 and in 2017 to 2025;
   3. is above zero without the three half-years that have the most shaking;
   and 4. the expected number is 0.5 to 2 times the observed one in both periods. The range is
   wide because a few main shocks decide the observed number.
B. It is useful in quiet weeks if, on those alone, `shaking` over `history` has an interval
   above zero, over `recent` is not below zero, and 4 holds.
Chances for quiet periods will be issued only if B passes.

Outcome: both passed. `follow_up` was added afterwards and is not part of the test. `history`
turned out weaker than `rate` in quiet weeks, because both learn their level from years with
large sequences. The checks add `steady`, the ETAS background alone, and let every control
learn from earlier weeks of the same kind, so each knows that a week is quiet.

`shallow` is a correction, also added after the test. The ETAS rate includes earthquakes too
deep to shake the surface, and `shaking` expected 3.6 times too much where most are deep. It
multiplies the rate in each cell by the share of earlier M2.5+ events above 30 km there, drawn
towards the share of all cells by 10 events of weight. Rule fixed before scoring it: the live
series uses it if its gain over `shaking` is above zero for all weeks and not below zero in
either period.
"""

from __future__ import annotations

import argparse
import csv
import json
from pathlib import Path

import numpy as np

from elfquake.models.etas import OMORI_MAX_DAYS, _omori_cdf, cell_indices, days_since
from elfquake.models.etas_depth import read_sets
from elfquake.models.etas_long import load_catalog
from elfquake.models.etas_rolling import M0, START, TARGET_LARGE
from elfquake.models.etas_sequences import WEEK, missing_events, shock_threshold
from elfquake.models.etas_shock_chance import SHRINKAGE, fit_logistic, geometry, grid_chance
from elfquake.models.ground_motion import MAX_DEPTH_KM, median_log10_pga
from elfquake.models.shaking_chance import LAST_ANCHOR, Stations, load_large, load_records, outcomes, reach_table
from elfquake.models.start_places import smooth

LEVEL = 10.0                                 # cm/s^2
REACH_KM, STEP_KM, NEAR_KM = 120.0, 2.0, 50.0
SAMPLES = 256
QUIET_DAYS = 90.0
OWN_WEEKS = 520.0                            # weight of the common rate in a station's own rate
SMOOTH_KM, EVEN = 20.0, 0.01
STATION_WEIGHT = 0.1                         # a week with shaking reaches about 12 stations, so rows are not independent
FLOOR = 1e-6                                 # smallest chance used in scoring
FIRST_SCORED = 2010
MODELS = ("rate", "history", "recent", "shaking")
HALVES = {"2010-2016": (2010, 2016), "2017-2025": (2017, 2025)}
CALIBRATION = (0.5, 2.0)
SHALLOW_WEIGHT = 10.0
BANDS = (0, 0.0003, 0.001, 0.003, 0.01, 0.03, 0.1, 0.3, 1.0)
HISTORY = slice(0, 3)


class FineMap:
    """2 km squares over the scored cells, and the chance that an M4+ in each reaches the level at each station."""

    def __init__(self, grid, stations, sites, fraction):
        from scipy.sparse import csr_matrix

        self.grid = grid
        self.x0, self.y0 = grid.x_edges[0], grid.y_edges[0]
        self.nx = int(np.ceil((grid.x_edges[-1] - self.x0) / STEP_KM))
        self.ny = int(np.ceil((grid.y_edges[-1] - self.y0) / STEP_KM))
        half = int(REACH_KM // STEP_KM) + 1
        dx, dy = (v.ravel() for v in np.meshgrid(np.arange(-half, half + 1), np.arange(-half, half + 1), indexing="ij"))
        rows, columns, values = [], [], []
        for k, s in enumerate(sites):
            i, j = int((stations.x[s] - self.x0) // STEP_KM) + dx, int((stations.y[s] - self.y0) // STEP_KM) + dy
            keep = (i >= 0) & (i < self.nx) & (j >= 0) & (j < self.ny)
            i, j = i[keep], j[keep]
            far = np.hypot(self.x0 + (i + 0.5) * STEP_KM - stations.x[s], self.y0 + (j + 0.5) * STEP_KM - stations.y[s])
            near = far <= REACH_KM
            rows.append(np.full(near.sum(), k))
            columns.append((i * self.ny + j)[near])
            values.append(np.interp(far[near], *reach_table(LEVEL, stations.vs30[s], fraction)))
        size = self.nx * self.ny
        self.reach = csr_matrix((np.concatenate(values), (np.concatenate(rows), np.concatenate(columns))), shape=(len(sites), size))
        gx, gy = np.meshgrid(self.x0 + (np.arange(self.nx) + 0.5) * STEP_KM, self.y0 + (np.arange(self.ny) + 0.5) * STEP_KM, indexing="ij")
        cell = grid.index(gx.ravel(), gy.ravel())
        inside = np.flatnonzero(cell >= 0)
        self.square_cell = cell
        # A rate given for a coarse cell is spread evenly over the squares inside it.
        count = np.bincount(cell[inside], minlength=int(grid.active.sum()))
        spread = csr_matrix((1 / count[cell[inside]], (inside, cell[inside])), shape=(size, len(count)))
        self.cell_reach = np.asarray((self.reach @ spread).todense())

    def index(self, x, y):
        return ((x - self.x0) // STEP_KM).astype(int) * self.ny + ((y - self.y0) // STEP_KM).astype(int)


def shallow_share(events, setup, before):
    """Share of M2.5+ events since 2005 and before `before` (days) that are above 30 km, for each coarse cell."""
    region, projection, grid = setup
    rows = [r for r in csv.DictReader(Path(events).open(newline="", encoding="utf-8"))
            if r["event_type"] == "earthquake" and r["magnitude"] and float(r["magnitude"]) >= M0 - 1e-9 and r["event_time_utc"] >= START]
    t = days_since(START, [r["event_time_utc"] for r in rows])
    lat, lon, depth = (np.array([float(r[k] or 0) for r in rows]) for k in ("latitude", "longitude", "depth_km"))
    cell = grid.index(*projection.xy(lat, lon))
    use = (cell >= 0) & (t < before)
    size = int(grid.active.sum())
    every, near = np.bincount(cell[use], minlength=size), np.bincount(cell[use], depth[use] < MAX_DEPTH_KM, minlength=size)
    return (near + SHALLOW_WEIGHT * near.sum() / every.sum()) / (every + SHALLOW_WEIGHT)


class Offspring:
    """Where the aftershocks of each event fall: sample points, fixed for a year, weighted anew each week."""

    def __init__(self, p, curve, catalog, fine):
        from scipy.stats import qmc

        self.p, (self.t, x, y, magnitudes) = p, catalog
        extra = missing_events(shock_threshold(self.t, x, y, magnitudes, curve), curve)
        self.kappa = np.exp(p["alpha"] * (magnitudes - M0)) + extra[0] * np.exp(p["alpha"] * extra[1])
        points = qmc.Sobol(2, seed=7).random(SAMPLES)
        r = p["D"] * np.exp(p["gamma"] * (magnitudes - M0) / 2)[:, None] * np.sqrt((1 - points[:, 0]) ** (1 / (1 - p["q"])) - 1)
        px, py = x[:, None] + r * np.cos(2 * np.pi * points[:, 1]), y[:, None] + r * np.sin(2 * np.pi * points[:, 1])
        self.cell = fine.grid.index(px.ravel(), py.ravel()).reshape(px.shape)
        self.square = np.where(self.cell >= 0, fine.index(px, py), 0)
        self.size, self.cells = fine.nx * fine.ny, int(fine.grid.active.sum())

    def week(self, anchor, scale):
        """(expected events per square, per coarse cell before scaling) in the week from `anchor`."""
        past = slice(np.searchsorted(self.t, anchor - OMORI_MAX_DAYS - WEEK), np.searchsorted(self.t, anchor))
        elapsed = anchor - self.t[past]
        weight = self.p["K"] * self.kappa[past] * (_omori_cdf(elapsed + WEEK, self.p) - _omori_cdf(elapsed, self.p)) / SAMPLES
        cell, inside = self.cell[past], self.cell[past] >= 0
        w = np.broadcast_to(weight[:, None], cell.shape)[inside]
        ahead = np.bincount(cell[inside], w, minlength=self.cells)
        return np.bincount(self.square[past][inside], w * scale[cell[inside]], minlength=self.size), ahead


def own_history(path, stations, origin):
    """For each station, the times of its past weeks with the level reached (first time in each week)."""
    code = {name: k for k, name in enumerate(stations.names)}
    rows = [r for r in csv.DictReader(Path(path).open(newline="", encoding="utf-8"))
            if float(r["pga_cm_s2"]) >= LEVEL and r["magnitude"] and float(r["magnitude"]) >= TARGET_LARGE - 1e-9
            and float(r["depth_km"] or 0) < MAX_DEPTH_KM]
    t = days_since(START, [r["event_time_utc"] for r in rows])
    first = {}
    for time, r in zip(t, rows):
        key = code[r["station"]], int((time - origin) // WEEK)
        first[key] = min(time, first.get(key, np.inf))
    return np.array([k for k, _ in first]), np.array(list(first.values()))


def recent_features(stations, sites, catalog, anchor):
    """Activity within 50 km of each station, all before `anchor`."""
    t, x, y, magnitudes = catalog
    past = slice(np.searchsorted(t, anchor - QUIET_DAYS), np.searchsorted(t, anchor))
    age, sizes = anchor - t[past], magnitudes[past]
    far = np.hypot(stations.x[sites][:, None] - x[past], stations.y[sites][:, None] - y[past])
    near, last = far <= NEAR_KM, age <= WEEK
    implied = np.where(near, median_log10_pga(sizes, far, stations.vs30[sites][:, None]), -3.0)
    return np.c_[np.log1p((near & last).sum(axis=1)), np.log1p(near.sum(axis=1)),
                 np.max(np.where(near & last, sizes, 2.0), axis=1, initial=2.0),
                 np.max(implied[:, last], axis=1, initial=-3.0), np.max(implied, axis=1, initial=-3.0)]


def inputs(year, events, records_path, stores):
    region, projection, grid, _ = geometry()
    data = read_sets(stores, ("weekly",))["weekly"]
    fits = {k: v for p in stores for k, v in json.loads(str(np.load(p)["fits"])).items()}
    fit, origin = fits[str(year)], float(data["anchor"][0])
    last = float(days_since(START, [LAST_ANCHOR])[0])
    weeks = np.flatnonzero((data["year"] == year) & (data["anchor"] + WEEK <= last))
    fraction = np.unique(data["fraction"][weeks])
    if len(fraction) != 1:
        raise ValueError("the share of M4+ events must be the same all year")
    t, lat, lon, magnitudes = load_catalog(events, magnitude_min=M0, start_utc=START)
    keep = cell_indices(lat, lon, region) >= 0
    x, y = projection.xy(lat[keep], lon[keep])
    begin, stop = data["anchor"][weeks[0]] - OMORI_MAX_DAYS - WEEK, data["anchor"][weeks[-1]] + WEEK
    use = slice(np.searchsorted(t[keep], begin), np.searchsorted(t[keep], stop))
    catalog = tuple(v[use] for v in (t[keep], x, y, magnitudes[keep]))
    ids, lt, llat, llon, lm = load_large(events)
    large = ids, lt, *projection.xy(llat, llon), lm
    stations = Stations(load_records(records_path), projection)
    sites = np.flatnonzero(grid.index(stations.x, stations.y) >= 0)
    fine = FineMap(grid, stations, sites, float(fraction[0]))
    offspring = Offspring(fit["missing"], fit["detection_curve"], catalog, fine)
    before = (lt < data["anchor"][weeks[0]]) & (grid.index(large[2], large[3]) >= 0)
    long_term = fine.cell_reach @ ((1 - EVEN) * smooth(grid, large[2][before], large[3][before], SMOOTH_KM) + EVEN / grid.active.sum())
    code, times = own_history(records_path, stations, origin)
    share = shallow_share(events, (region, projection, grid), data["anchor"][weeks[0]])
    square_share = np.where(fine.square_cell >= 0, share[fine.square_cell], 0.0)
    out, extra, error = [], [], []
    for i in weeks:
        anchor = data["anchor"][i]
        scale = (SHRINKAGE + data["week_observed"][i]) / (SHRINKAGE + data["missing_week"][i])
        squares, ahead = offspring.week(anchor, scale)
        error.append((ahead.sum(), data["missing_ahead"][i].sum()))
        mean = (fine.reach @ squares + fine.cell_reach @ data["missing_background"][i]) * data["missing_cascade"][i]
        count = np.bincount(code[times < anchor], minlength=len(stations.names))[sites]
        weeks_seen = np.maximum(anchor - stations.start[sites], 0) / WEEK
        common = (count.sum() + 0.5) / (weeks_seen.sum() + 1)
        own = np.log((count + OWN_WEEKS * common) / (weeks_seen + OWN_WEEKS))
        recent_large = (lt < anchor) & (lt >= anchor - QUIET_DAYS)
        nearest = np.min(np.hypot(stations.x[sites][:, None] - large[2][recent_large],
                                  stations.y[sites][:, None] - large[3][recent_large]), axis=1, initial=np.inf)
        quiet = nearest > NEAR_KM
        on = (stations.start[sites] < anchor) & (stations.end[sites] >= anchor + WEEK)
        result = outcomes(sites[on], stations, large, anchor, anchor + WEEK, LEVEL)
        out.append(np.c_[np.full(on.sum(), anchor), np.full(on.sum(), year), sites[on], result, quiet[on], mean[on],
                         own[on], np.log(np.maximum(long_term[on], 1e-12)), np.log(stations.vs30[sites][on]),
                         recent_features(stations, sites[on], catalog, anchor)])
        shallow = (fine.reach @ (squares * square_share) + fine.cell_reach @ (data["missing_background"][i] * share)) * data["missing_cascade"][i]
        deep = 1 - share[grid.index(stations.x[sites], stations.y[sites])]
        extra.append(np.c_[fine.cell_reach @ data["missing_background"][i], nearest, shallow, deep][on])
    a, b = np.array(error).T
    return np.concatenate(out), np.concatenate(extra), float(np.max(np.abs(a / b - 1)))


def load_inputs(paths):
    rows, extra = (np.concatenate([np.load(p)[k] for p in paths]) for k in ("rows", "extra"))
    order = np.lexsort((rows[:, 2], rows[:, 0]))
    rows, extra = rows[order], extra[order]
    return {"anchor": rows[:, 0], "year": rows[:, 1].astype(int), "site": rows[:, 2].astype(int), "outcome": rows[:, 3].astype(int),
            "quiet": rows[:, 4] == 1, "mean": rows[:, 5], "features": rows[:, 6:],
            "steady": extra[:, 0], "nearest": extra[:, 1],
            "shallow": extra[:, 2], "deep": extra[:, 3]}


def linear(fit, features):
    centre, spread, beta = fit
    return 1 / (1 + np.exp(-np.clip(np.c_[np.ones(len(features)), (features - centre) / spread] @ beta, -30, 30)))


def multiplier_weight(mean, outcome):
    """Weight of each (multiplier, shape). Rows without the level are grouped by size of `mean` for speed."""
    order = np.argsort(mean)
    no, yes = order[~outcome[order]], mean[outcome]
    groups = np.array_split(mean[no], min(2000, max(len(no), 1)))
    centre, size = np.array([g.mean() for g in groups]), np.array([len(g) for g in groups])
    clip = lambda m: np.clip(grid_chance(m), 1e-12, 1 - 1e-12)
    value = STATION_WEIGHT * ((np.log1p(-clip(centre)) * size).sum(axis=2) + np.log(clip(yes)).sum(axis=2))
    share = np.exp(value - value.max())
    return share / share.sum()


def rolling(d):
    """Chances for each year, with settings from the years before it."""
    out = {m: np.full(len(d["year"]), np.nan) for m in MODELS}
    y = d["outcome"] == 1
    for k in np.unique(d["year"]):
        past, here = d["year"] < k, d["year"] == k
        if k < FIRST_SCORED or not y[past].any():
            continue
        out["rate"][here] = y[past].mean()
        for name, columns in (("history", HISTORY), ("recent", slice(None))):
            out[name][here] = linear(fit_logistic(d["features"][past][:, columns], y[past].astype(float)), d["features"][here][:, columns])
        share = multiplier_weight(d["mean"][past], y[past])
        out["shaking"][here] = np.tensordot(share, grid_chance(d["mean"][here]), axes=2)
    return out


def ratio_interval(change, yes, block, seed=11, draws=4000):
    """95% interval of the summed gain per yes, resampling whole blocks."""
    label = np.unique(block, return_inverse=True)[1]
    g, n = np.bincount(label, change), np.bincount(label, yes)
    pick = np.random.default_rng(seed).integers(0, len(g), (draws, len(g)))
    return [round(float(v), 4) for v in np.percentile(g[pick].sum(axis=1) / np.maximum(n[pick].sum(axis=1), 1), [2.5, 97.5])]


def half_year(year, anchor):
    return 2 * year + ((anchor - days_since(START, ["2009-01-01T00:00:00Z"])[0]) % 365.25 >= 182.6)


def compare(d, chance, use):
    y, year, week = d["outcome"][use] == 1, d["year"][use], d["anchor"][use]
    block = half_year(year, week)
    p = {m: np.clip(v[use], FLOOR, 1 - FLOOR) for m, v in chance.items()}
    value = {m: np.where(y, np.log(v), np.log1p(-v)) for m, v in p.items()}
    halves = {k: (year >= a) & (year <= b) for k, (a, b) in HALVES.items()}
    names, counts = np.unique(block[y], return_counts=True)
    rest = ~np.isin(block, names[np.argsort(-counts, kind="stable")[:3]])
    out = {"station_weeks": len(y), "yes": int(y.sum()), "weeks_with_yes": len(np.unique(week[y])), "half_years_with_yes": len(names),
           "expected_over_observed": {m: {k: round(float(v[u].sum() / max(y[u].sum(), 1)), 3) for k, u in halves.items()} for m, v in p.items()},
           "gain_over": {}, "share_caught": {}, "bands": {}}
    for m in MODELS[:-1]:
        change = value["shaking"] - value[m]
        per = lambda u: round(float(change[u].sum() / max(y[u].sum(), 1)), 4)
        out["gain_over"][m] = {"mean": per(slice(None)), "interval": ratio_interval(change, y, block), **{k: per(u) for k, u in halves.items()},
                               "without_three_half_years": per(rest)}
    for m, v in p.items():
        order = np.argsort(-v, kind="stable")
        out["share_caught"][m] = {f"top {a:.0%}": round(float(y[order[:int(a * len(y))]].sum() / max(y.sum(), 1)), 3) for a in (0.01, 0.05)}
    for m in ("recent", "shaking"):
        out["bands"][m] = [{"band": [low, high], "station_weeks": int(u.sum()), "yes": int(y[u].sum()), "half_years_with_yes": len(np.unique(block[u & y])),
                            "mean_chance": float(f"{p[m][u].mean():.3g}"), "observed": float(f"{y[u].mean():.3g}")}
                           for low, high in zip(BANDS, BANDS[1:]) if (u := (p[m] >= low) & (p[m] < high)).any()]
    return out


def score(d):
    known = d["outcome"] >= 0
    d = {k: v[known] for k, v in d.items()}
    chance = rolling(d)
    scored = np.isfinite(chance["shaking"])
    report = {name: compare(d, chance, scored & use) for name, use in (("all", True), ("quiet", d["quiet"]), ("after an M4+", ~d["quiet"]))}
    inside = lambda e: all(CALIBRATION[0] <= v <= CALIBRATION[1] for v in e["expected_over_observed"]["shaking"].values())
    every, quiet = report["all"], report["quiet"]
    a = {"intervals_above_zero": all(every["gain_over"][m]["interval"][0] > 0 for m in ("history", "recent")),
         "better_in_both_halves": all(every["gain_over"][m][k] > 0 for m in ("history", "recent") for k in HALVES),
         "better_without_three_half_years": all(every["gain_over"][m]["without_three_half_years"] > 0 for m in ("history", "recent")),
         "calibrated": inside(every)}
    b = {"interval_over_history_above_zero": quiet["gain_over"]["history"]["interval"][0] > 0,
         "not_worse_than_recent": quiet["gain_over"]["recent"]["mean"] >= 0, "calibrated": inside(quiet)}
    report["pass"] = {"A": {**a, "all": all(a.values())}, "B": {**b, "all": all(b.values())}}
    return report


def controls(d, use):
    """Simple forecasts for the rows `use`, learned only from earlier rows of the same kind."""
    y, year = d["outcome"] == 1, d["year"]
    out = {m: np.full(len(y), np.nan) for m in ("rate", "history", "recent", "steady")}
    for k in range(FIRST_SCORED, year.max() + 1):
        past, here = use & (year < k), use & (year == k)
        out["rate"][here] = (y[past].sum() + 0.5) / (past.sum() + 1)
        for name, columns in (("history", HISTORY), ("recent", slice(None))):
            out[name][here] = linear(fit_logistic(d["features"][past][:, columns], y[past].astype(float)), d["features"][here][:, columns])
        out["steady"][here] = np.tensordot(multiplier_weight(d["steady"][past], y[past]), grid_chance(d["steady"][here]), axes=2)
    return out


def shallow_check(d):
    """Gain of the shallow correction over the tested forecast, and expected over observed by depth."""
    d = {k: v[d["outcome"] >= 0] for k, v in d.items()}
    y, year = d["outcome"] == 1, d["year"]
    chance = {"shaking": rolling(d)["shaking"], "shallow": rolling({**d, "mean": d["shallow"]})["shaking"]}
    p = {m: np.clip(v, FLOOR, 1 - FLOOR) for m, v in chance.items()}
    change = np.where(y, np.log(p["shallow"] / p["shaking"]), np.log1p(-p["shallow"]) - np.log1p(-p["shaking"]))
    scored, block, out = year >= FIRST_SCORED, half_year(year, d["anchor"]), {}
    for name, kind in (("all", scored), ("quiet", scored & d["quiet"]), ("under 5% deep", scored & (d["deep"] < 0.05)),
                       ("5 to 50% deep", scored & (d["deep"] >= 0.05) & (d["deep"] < 0.5)), ("over 50% deep", scored & (d["deep"] >= 0.5))):
        halves = {k: kind & (year >= a) & (year <= b) for k, (a, b) in HALVES.items()}
        per = lambda u: round(float(change[u].sum() / max(y[u].sum(), 1)), 4)
        out[name] = {"station_weeks": int(kind.sum()), "yes": int(y[kind].sum()), "gain": per(kind), "interval": ratio_interval(change[kind], y[kind], block[kind]),
                     **{k: per(u) for k, u in halves.items()},
                     "expected": {m: {k: round(float(p[m][u].sum()), 1) for k, u in halves.items()} for m in p}, "observed": {k: int(y[u].sum()) for k, u in halves.items()}}
    out["adopt"] = out["all"]["gain"] > 0 and all(out["all"][k] >= 0 for k in HALVES)
    return out


def follow_up(d):
    """Checks chosen after scoring. Is the gain more than knowing places, or than knowing that a week is quiet?"""
    out = {}
    known = d["outcome"] >= 0
    for treatment, e in (("known", {k: v[known] for k, v in d.items()}), ("unknown_as_no", {**d, "outcome": np.maximum(d["outcome"], 0)})):
        y, year = e["outcome"] == 1, e["year"]
        block = half_year(year, e["anchor"])
        shaking, out[treatment] = rolling(e)["shaking"], {}
        for name, kind in (("all", np.ones(len(y), bool)), ("quiet", e["quiet"]), ("no M4+ within 100 km", e["nearest"] > 100),
                           ("no M4+ within 200 km", e["nearest"] > 200)):
            use = kind & (year >= FIRST_SCORED)
            chance = {m: np.clip(v[use], FLOOR, 1 - FLOOR) for m, v in {**controls(e, kind), "shaking": shaking}.items()}
            yes, when, blocks = y[use], year[use], block[use]
            labels, counts = np.unique(blocks[yes], return_counts=True)
            rest = ~np.isin(blocks, labels[np.argsort(-counts, kind="stable")[:3]])
            value = {m: np.where(yes, np.log(v), np.log1p(-v)) for m, v in chance.items()}
            entry = {"station_weeks": len(yes), "yes": int(yes.sum()), "weeks_with_yes": len(np.unique(e["anchor"][use][yes])),
                     "half_years_with_yes": len(labels),
                     "chance_percentiles_50_90_99_100": [float(f"{v:.3g}") for v in np.percentile(chance["shaking"], [50, 90, 99, 100])],
                     "expected_over_observed": {m: {k: round(float(v[u].sum() / yes[u].sum()), 3) for k, (a, b) in HALVES.items()
                                                    if (u := (when >= a) & (when <= b)).any()} for m, v in chance.items()},
                     "caught_in_top_1_percent": {m: round(float(yes[np.argsort(-v, kind="stable")[:len(yes) // 100]].sum() / yes.sum()), 3)
                                                 for m, v in chance.items()}, "gain_over": {}}
            for m in value:
                change = value["shaking"] - value[m]
                per = lambda u: round(float(change[u].sum() / max(yes[u].sum(), 1)), 4)
                if m != "shaking":
                    entry["gain_over"][m] = {"mean": per(slice(None)), "interval": ratio_interval(change, yes, blocks),
                                             **{k: per((when >= a) & (when <= b)) for k, (a, b) in HALVES.items()}, "without_three_half_years": per(rest)}
            out[treatment][name] = entry
    return out


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("command", choices=("inputs", "count", "score"))
    parser.add_argument("--year", type=int)
    parser.add_argument("--events", type=Path)
    parser.add_argument("--records", type=Path)
    parser.add_argument("--stores", type=Path, nargs="+")
    parser.add_argument("--out-dir", type=Path)
    parser.add_argument("--inputs", type=Path, nargs="+")
    parser.add_argument("--out", type=Path)
    args = parser.parse_args()
    if args.command == "inputs":
        rows, extra, error = inputs(args.year, args.events, args.records, args.stores)
        args.out_dir.mkdir(parents=True, exist_ok=True)
        np.savez_compressed(args.out_dir / f"y{args.year}.npz", rows=rows, extra=extra, map_error=error)
        print(f"{args.year}: {len(rows)} station-weeks, largest gap between the map and the tested ETAS totals {error:.4f}")
        return
    d = load_inputs(args.inputs)
    if args.command == "count":
        y = d["outcome"] == 1
        for name, use in (("all", np.ones(len(y), bool)), ("quiet", d["quiet"])):
            print(f"{name}: station-weeks {use.sum()}, unknown {(d['outcome'][use] < 0).sum()}, yes {y[use].sum()} in {len(np.unique(d['anchor'][y & use]))} weeks")
        return
    report = score(d)
    report["follow_up"], report["shallow_check"] = follow_up(d), shallow_check(d)
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    for name, entry in report.items():
        print(name)
        for k, v in entry.items():
            if name == "shallow_check":
                print("   ", k, json.dumps(v))
                continue
            if name == "follow_up":
                for part, checks in v.items():
                    print("   ", k, part)
                    for check, result in checks.items():
                        print("       ", check, json.dumps(result))
                continue
            print("   ", k, json.dumps(v) if k != "bands" else "")
            for m, bands in (v.items() if k == "bands" else ()):
                for band in bands:
                    print("       ", m, band)


if __name__ == "__main__":
    main()
