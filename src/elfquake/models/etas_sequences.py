"""ETAS during large sequences: missing small events and adaptive productivity.

    python -m elfquake.models.etas_sequences run --events <M2 catalog.csv> --years 2009 2017 --store <a.npz>
    python -m elfquake.models.etas_sequences score --store <a.npz> <b.npz> --out <report.json>

Two corrections to the long-catalog model of `etas_long`, tested alone and together:

* `missing`: after an M5+ the network misses small events for hours. A detection
  curve is fitted to earlier sequences. The worst hours leave the likelihood, and
  each recorded event stands in for the unrecorded ones as a trigger.
* `adaptive`: triggering in a cell is scaled by (a + observed) / (a + expected)
  over the previous seven days in that cell and its neighbours. The shrinkage `a`
  is chosen for each year on the test years before it.

Every fitted quantity uses only events before the test year, and every forecast
only events before its issue time. The catalog is a later revision.
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path

import numpy as np

from elfquake.models.etas import OMORI_MAX_DAYS, Projection, _omori_cdf, cell_indices, days_since
from elfquake.models.etas_long import cascade_factor, fit_etas_sparse, load_catalog
from elfquake.models.etas_rolling import (
    BURN_IN_DAYS, M0, SEQUENCE_YEARS, START, TARGET_LARGE, interval, isolated, large_fraction,
    log_likelihood, recent_blend, scoring_grid,
)
from elfquake.models.seismic_coverage import grids, italy_polygons

SHOCK, NEAR_KM, SHOCK_DAYS = 5.0, 50.0, 10.0
CATALOG_MIN = 2.0
DEFAULT_CURVE = (2.3, 4.5, 0.75, 0.3)       # beta, G, H, sigma, until 300 aftershocks are available
WEEK = 7.0
SHRINKAGE = (1.0, 3.0, 10.0, 30.0, 100.0)
FIRST_SHRINKAGE = 10.0
ISSUE_DELAY = 0.125                          # days after an M5+ for the shock-triggered forecasts
SETS = ("daily", "weekly", "shock_1d", "shock_7d")
HORIZON = {"daily": 1, "weekly": 7, "shock_1d": 1, "shock_7d": 7}
MODELS = ("recent_smoothed", "base", "missing", "adaptive", "both")


def shock_threshold(t, x, y, magnitudes, curve):
    """Magnitude recorded half the time at each event, set by earlier nearby M5+ shocks."""
    _, g, h, _ = curve
    out = np.full(len(t), -np.inf)
    for j in np.flatnonzero(magnitudes >= SHOCK - 1e-9):
        after = np.arange(np.searchsorted(t, t[j], side="right"), np.searchsorted(t, t[j] + SHOCK_DAYS))
        after = after[np.hypot(x[after] - x[j], y[after] - y[j]) < NEAR_KM]
        out[after] = np.maximum(out[after], magnitudes[j] - g - h * np.log10(t[after] - t[j]))
    return out


def fit_detection(t, x, y, magnitudes):
    """Maximum likelihood for density ~ exp(-beta m) Phi((m - mu) / sigma) after M5+ shocks."""
    from scipy.optimize import minimize
    from scipy.stats import norm

    floor = CATALOG_MIN - 0.05
    # The curve only needs elapsed time and shock size, so find those once.
    elapsed, size = np.full(len(t), np.nan), np.full(len(t), -np.inf)
    for j in np.flatnonzero(magnitudes >= SHOCK - 1e-9):
        after = np.arange(np.searchsorted(t, t[j], side="right"), np.searchsorted(t, t[j] + SHOCK_DAYS))
        after = after[np.hypot(x[after] - x[j], y[after] - y[j]) < NEAR_KM]
        lag = t[after] - t[j]
        stronger = np.isnan(elapsed[after]) | (
            magnitudes[j] - 0.75 * np.log10(lag) > size[after] - 0.75 * np.log10(elapsed[after]))
        elapsed[after[stronger]], size[after[stronger]] = lag[stronger], magnitudes[j]
    known = np.isfinite(elapsed)
    if known.sum() < 300:
        return DEFAULT_CURVE
    m, lag, big = magnitudes[known], np.log10(elapsed[known]), size[known]

    def loss(z):
        beta, g, h, sigma = np.exp(z[0]), z[1], z[2], np.exp(z[3])
        mu = np.maximum(big - g - h * lag, 1.0)
        norming = recorded_share(mu, (beta, g, h, sigma), floor) / beta
        return -(-beta * (m - floor) + norm.logcdf((m - mu) / sigma) - np.log(norming)).sum()

    z = minimize(loss, [np.log(2.3), 4.5, 0.75, np.log(0.3)], method="Nelder-Mead",
                 options={"maxiter": 3000}).x
    return tuple(float(v) for v in (np.exp(z[0]), z[1], z[2], np.exp(z[3])))


def recorded_share(mu, curve, minimum):
    """Share of true events at or above `minimum` that are recorded, given threshold `mu`."""
    from scipy.stats import norm

    beta, _, _, sigma = curve
    mu = np.maximum(mu, -5.0)
    a = (minimum - mu) / sigma
    return norm.cdf(a) + np.exp(-beta * (mu - minimum) + (beta * sigma) ** 2 / 2) * norm.sf(a + beta * sigma)


def missing_events(mu, curve, limit=20.0):
    """(unrecorded events per recorded event, their mean magnitude excess over M0)."""
    from scipy.stats import norm

    beta, _, _, sigma = curve
    share = recorded_share(mu, curve, M0 - 0.05)
    excess = np.linspace(0, 4, 161)
    lost = np.exp(-beta * excess) * norm.sf((M0 - 0.05 + excess - np.maximum(mu, -5.0)[:, None]) / sigma)
    mean = (lost * excess).sum(axis=1) / np.maximum(lost.sum(axis=1), 1e-300)
    return np.minimum(1 / share - 1, limit), np.where(share < 1 - 1e-9, mean, 0.0)


def blackouts(t, magnitudes, curve):
    """Merged times when events at M0 are recorded less than about 84% of the time."""
    _, g, h, sigma = curve
    spans = [(t[j], t[j] + min(10 ** ((magnitudes[j] + sigma - g - M0) / h), SHOCK_DAYS))
             for j in np.flatnonzero(magnitudes >= SHOCK - 1e-9)]
    merged = []
    for a, b in sorted(spans):
        # Start just after the shock, which is itself recorded.
        a += 1e-6
        if merged and a <= merged[-1][1]:
            merged[-1][1] = max(merged[-1][1], b)
        else:
            merged.append([a, b])
    return [tuple(v) for v in merged]


def neighbours(grid):
    """Matrix summing each active cell with the active cells touching it."""
    row, column = np.divmod(np.flatnonzero(grid.active), grid.columns)
    return ((np.abs(row[:, None] - row) <= 1) & (np.abs(column[:, None] - column) <= 1)).astype(float)


def components(model, grid, catalog, anchors, horizon, missing=None):
    """Background, first-generation triggering, and triggering expected over the past week."""
    t, x, y, magnitudes = catalog
    p = model.params
    used = (t >= anchors[0] - OMORI_MAX_DAYS - WEEK) & (t < anchors[-1])
    kappa = np.exp(p["alpha"] * (magnitudes - M0))
    if missing is not None:
        kappa = kappa + missing[0] * np.exp(p["alpha"] * missing[1])
    times, kappa = t[used], p["K"] * kappa[used]
    mass = grid.trigger_mass(p, M0, x[used], y[used], magnitudes[used])
    background = p["mu"] * grid.density_mass(model.x, model.y, model.background_weights)
    ahead, week = np.empty((2, len(anchors), mass.shape[1]))
    for a, anchor in enumerate(anchors):
        past = times < anchor
        elapsed = anchor - times[past]
        now = _omori_cdf(elapsed, p)
        ahead[a] = (kappa[past] * (_omori_cdf(elapsed + horizon, p) - now)) @ mass[past]
        week[a] = (kappa[past] * (now - _omori_cdf(np.maximum(elapsed - WEEK, 0), p))) @ mass[past]
    return background, ahead, week


def run(events_csv, first_year, last_year, data_end, device="auto", start=None, *, since=START, sets=SETS, choose=None,
        variant=None):
    """`start` maps model name to starting parameters, to skip the slow global search.

    `since` is the first catalog day. `choose(t, magnitudes, cells)` picks the events that
    open the shock windows; the default is every M5+ in the scored cells.

    `variant` is (name, adjust), where `adjust(year, magnitudes, missing)` returns another
    `missing` pair and the magnitudes for the cascade factor given alpha. Only that model
    is then fitted, starting from `start[year]`.
    """
    polygons = italy_polygons()
    region = grids(polygons)[1]
    projection = Projection(*np.mean(region, axis=0)[:2])
    grid = scoring_grid(projection, polygons)
    touching = neighbours(grid)
    t, lat, lon, mag = load_catalog(events_csv, magnitude_min=CATALOG_MIN, start_utc=since)
    keep = cell_indices(lat, lon, region) >= 0
    t2, lat2, lon2, mag2 = (v[keep] for v in (t, lat, lon, mag))
    x2, y2 = projection.xy(lat2, lon2)
    main = mag2 >= M0 - 1e-9
    t, lat, lon, mag, x, y = (v[main] for v in (t2, lat2, lon2, mag2, x2, y2))
    cells = grid.index(x, y)
    size = int(grid.active.sum())
    first_shock = isolated(t, x, y, mag)
    shocks = choose(t, mag, cells) if choose else np.flatnonzero((mag >= SHOCK - 1e-9) & (cells >= 0))
    end = float(days_since(since, [data_end])[0])
    kept = {s: {} for s in sets}
    fits, start = {}, dict(start or {})
    for year in range(first_year, last_year + 1):
        begin, stop = days_since(since, [f"{year}-01-01T00:00:00Z", f"{year + 1}-01-01T00:00:00Z"])
        stop = min(stop, end)
        old = t2 < begin
        curve = fit_detection(t2[old], x2[old], y2[old], mag2[old])
        missing = missing_events(shock_threshold(t, x, y, mag, curve), curve)
        gaps = [g for g in blackouts(t, mag, curve) if g[0] < begin]
        settings = dict(times=t, latitudes=lat, longitudes=lon, magnitudes=mag, m0=M0, fit_start=BURN_IN_DAYS,
                        fit_end=begin, projection=projection, device=device)
        effective = None
        if variant:
            adjusted, effective = variant[1](year, mag, missing)
            models = {variant[0]: (fit_etas_sparse(**settings, start=start.get(year), missing=adjusted, excluded=gaps),
                                   adjusted)}
        else:
            models = {"base": (fit_etas_sparse(**settings, start=start.get("base")), None),
                      "missing": (fit_etas_sparse(**settings, start=start.get("missing"), missing=missing,
                                                  excluded=gaps), missing)}
            start = {k: m.params for k, (m, _) in models.items()}
        fitted = (t >= BURN_IN_DAYS) & (t < begin)
        fraction, b = large_fraction(mag[fitted])
        smooth = fitted.sum() / (begin - BURN_IN_DAYS) * grid.density_mass(x[fitted], y[fitted], np.ones(fitted.sum()))
        fits[str(year)] = {"detection_curve": [round(v, 3) for v in curve], "b_value": round(b, 3),
                           "excluded_hours": round(24 * sum(g[1] - g[0] for g in gaps), 1),
                           **{k: m.summary()["parameters"] for k, (m, _) in models.items()}}
        for name in sets:
            horizon = HORIZON[name]
            if name.startswith("shock"):
                anchors = t[shocks] + ISSUE_DELAY
                anchors = anchors[(anchors >= begin) & (anchors <= stop - horizon)]
            else:
                anchors = np.arange(begin, stop - horizon + 1e-9, horizon)
            if not len(anchors):
                continue
            window = [(t >= a) & (t < a + horizon) & (cells >= 0) for a in anchors]
            count = lambda extra: np.array([np.bincount(cells[w & extra], minlength=size) for w in window])
            large = mag >= TARGET_LARGE - 1e-9
            week = np.array([np.bincount(cells[(t >= a - WEEK) & (t < a) & (cells >= 0)], minlength=size)
                             for a in anchors])
            data = {"anchor": anchors, "year": np.full(len(anchors), year), "all": count(True),
                    "large": count(large), "isolated": count(large & first_shock),
                    "fraction": np.full(len(anchors), fraction), "week_observed": week @ touching,
                    "recent_smoothed": recent_blend(smooth, t, cells, anchors, horizon)}
            for key, (model, extra) in models.items():
                background, ahead, past = components(model, grid, (t, x, y, mag), anchors, horizon, extra)
                data[f"{key}_background"] = np.tile(background * horizon, (len(anchors), 1))
                data[f"{key}_ahead"] = ahead
                data[f"{key}_week"] = (past + WEEK * background) @ touching
                data[f"{key}_cascade"] = np.full(len(anchors), cascade_factor(
                    model.params, effective(model.params["alpha"])[t < begin] if effective else model.magnitudes, M0, horizon))
            for k, v in data.items():
                kept[name].setdefault(k, []).append(v)
        print(year, fits[str(year)], flush=True)
    return {f"{s}/{k}": np.concatenate(v) for s, d in kept.items() for k, v in d.items()}, fits


def expected(data, key, shrinkage=None):
    scale = 1.0
    if shrinkage is not None:
        scale = (shrinkage + data["week_observed"]) / (shrinkage + data[f"{key}_week"])
    return (data[f"{key}_background"] + scale * data[f"{key}_ahead"]) * data[f"{key}_cascade"][:, None]


def choose_shrinkage(daily, key):
    """For each year, the best `a` on the daily M0 score of earlier test years."""
    years = np.unique(daily["year"])
    score = np.array([[log_likelihood(daily["all"], expected(daily, key, a))[daily["year"] == k].sum()
                       for a in SHRINKAGE] for k in years])
    before = np.cumsum(score, axis=0) - score
    return {int(k): FIRST_SHRINKAGE if i == 0 else SHRINKAGE[int(before[i].argmax())] for i, k in enumerate(years)}


def score(store):
    sets = {s: {k.split("/")[1]: v for k, v in store.items() if k.startswith(s + "/")} for s in SETS}
    chosen = {key: choose_shrinkage(sets["daily"], key) for key in ("base", "missing")}
    report = {"shrinkage": chosen, "scores": {}}
    for name, data in sets.items():
        years = data["year"]
        def adaptive(key):
            return expected(data, key, np.array([chosen[key][int(k)] for k in years])[:, None])
        forecasts = {"recent_smoothed": data["recent_smoothed"], "base": expected(data, "base"),
                     "missing": expected(data, "missing"), "adaptive": adaptive("base"), "both": adaptive("missing")}
        for target in ("all", "large"):
            observed = data[target]
            scale = data["fraction"][:, None] if target == "large" else 1.0
            events = observed.sum(axis=1)
            value = {m: log_likelihood(observed, f * scale) for m, f in forecasts.items()}
            sequence = np.isin(years, SEQUENCE_YEARS)
            entry = {"windows": len(events), "events": int(events.sum())}
            for m in MODELS:
                over = value[m] - value["recent_smoothed"]
                change = value[m] - value["base"]
                entry[m] = {
                    "gain_vs_recent": round(float(over.sum() / events.sum()), 4),
                    "gain_vs_base": round(float(change.sum() / events.sum()), 4),
                    "gain_vs_base_interval": interval(change, events, years),
                    "gain_vs_base_sequence_years": round(float(change[sequence].sum() / events[sequence].sum()), 4),
                    "gain_vs_base_other_years": round(float(change[~sequence].sum() / max(events[~sequence].sum(), 1)), 4),
                    "years_better_than_base": int(sum(change[years == k].sum() > 0 for k in np.unique(years))),
                    "expected_over_observed": round(float((forecasts[m] * scale).sum() / events.sum()), 3)}
            report["scores"][f"{name}_M{M0 if target == 'all' else TARGET_LARGE:g}+"] = entry
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    commands = parser.add_subparsers(dest="command", required=True)
    make = commands.add_parser("run")
    make.add_argument("--events", type=Path, required=True)
    make.add_argument("--years", type=int, nargs=2, required=True)
    make.add_argument("--data-end", default="2026-12-30T00:00:00Z")
    make.add_argument("--device", default="auto")
    make.add_argument("--start-from", type=Path, help="log-likelihood search starts from the last fit in this store")
    make.add_argument("--store", type=Path, required=True)
    read = commands.add_parser("score")
    read.add_argument("--store", type=Path, nargs="+", required=True)
    read.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    if args.command == "run":
        start = None
        if args.start_from:
            previous = json.loads(str(np.load(args.start_from)["fits"]))
            start = {k: previous[max(previous)][k] for k in ("base", "missing")}
        store, fits = run(args.events, *args.years, args.data_end, args.device, start)
        args.store.parent.mkdir(parents=True, exist_ok=True)
        np.savez_compressed(args.store, fits=json.dumps(fits), **store)
        return
    parts = [dict(np.load(path)) for path in args.store]
    fits = {k: v for part in parts for k, v in json.loads(str(part.pop("fits"))).items()}
    keys = sorted(set().union(*parts))
    report = score({k: np.concatenate([part[k] for part in parts if k in part]) for k in keys})
    report["fits"] = fits
    args.out.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print("shrinkage", report["shrinkage"])
    for name, entry in report["scores"].items():
        print(f"\n{name}: {entry['windows']} windows, {entry['events']} events")
        for m in MODELS:
            v = entry[m]
            print(f"  {m:16s} vs recent {v['gain_vs_recent']:+.3f} | vs base {v['gain_vs_base']:+.3f} "
                  f"{v['gain_vs_base_interval']} seq {v['gain_vs_base_sequence_years']:+.3f} other "
                  f"{v['gain_vs_base_other_years']:+.3f} years {v['years_better_than_base']} "
                  f"exp/obs {v['expected_over_observed']}")


if __name__ == "__main__":
    main()
