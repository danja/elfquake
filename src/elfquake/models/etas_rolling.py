"""Rolling yearly test of long-catalog ETAS against simple baselines (experiment 1).

    python -m elfquake.models.etas_rolling --events <M2 catalog.csv> --out <report.json>

Each test year is forecast by models fitted only on earlier events, with frozen
parameters and the event history updated up to each forecast time. Cells are
0.5 degrees and touch Italian land. Scores are Poisson log-likelihoods, reported
as information gain per target event in nats. All models share one magnitude
distribution, so M4+ scores differ only through rate, place and time.

This is a retrospective check on a revised catalog, not a prospective test.
"""

from __future__ import annotations

import argparse
import json
import math
from pathlib import Path

import numpy as np

from elfquake.models.etas import Projection, cell_indices, days_since
from elfquake.models.etas_long import Grid, cascade_factor, fit_etas_sparse, forecast, load_catalog
from elfquake.models.seismic_coverage import SIZE, grids, intersects_land, italy_polygons

START = "2005-05-01T00:00:00Z"      # INGV local magnitudes dominate from here (finding 139)
BURN_IN_DAYS = 365.0
SHORT_FIT_DAYS = 180.0
M0, TARGET_LARGE = 2.5, 4.0
CELL = 0.5
MODELS = ("cell_rate", "smoothed", "recent", "recent_smoothed", "etas_180d", "etas", "etas_cascade")
FLAGGED = (0.01, 0.05)
SEQUENCE_YEARS = (2009, 2012, 2016, 2017)      # L'Aquila, Emilia, central Italy


def scoring_grid(projection, polygons):
    side = round(13 / CELL)
    active = np.array([
        intersects_land(polygons, 35 + CELL * (r + 0.5), 6 + CELL * (c + 0.5), CELL)
        for r in range(side) for c in range(side)
    ])
    return Grid(35, 6, side, side, CELL, active, projection)


def large_fraction(magnitudes):
    """Gutenberg-Richter share of events at TARGET_LARGE or above (Aki b-value, 0.1 bins)."""
    b = math.log10(math.e) / (magnitudes.mean() - (M0 - 0.05))
    return 10 ** (-b * (TARGET_LARGE - M0)), b


def recent_blend(rate, times, cells, anchors, horizon):
    out = np.empty((len(anchors), len(rate)))
    for a, anchor in enumerate(anchors):
        week = cells[(times >= anchor - 7) & (times < anchor) & (cells >= 0)]
        out[a] = horizon * (rate + np.bincount(week, minlength=len(rate)) / 7) / 2
    return out


def log_likelihood(observed, expected):
    """Poisson log-likelihood per anchor, without the constant log(n!) term."""
    return (observed * np.log(expected) - expected).sum(axis=1)


def caught(observed, expected, share):
    """Share of target events inside the highest-ranked `share` of cell-windows."""
    flat = np.argsort(-expected, axis=None, kind="stable")[:int(round(share * expected.size))]
    return float(observed.ravel()[flat].sum() / observed.sum())


def isolated(t, x, y, magnitudes):
    """Events with no equal or larger event within 50 km in the previous 90 days."""
    out = np.ones(len(t), dtype=bool)
    for i in np.flatnonzero(magnitudes >= TARGET_LARGE - 1e-9):
        before = np.arange(np.searchsorted(t, t[i] - 90), i)
        near = np.hypot(x[before] - x[i], y[before] - y[i]) <= 50
        out[i] = not (magnitudes[before][near] >= magnitudes[i]).any()
    return out


def interval(gain, events, groups, seed=11, draws=4000):
    """95% interval for the gain per event, resampling whole groups (years)."""
    labels = np.unique(groups)
    g = np.array([gain[groups == k].sum() for k in labels])
    n = np.array([events[groups == k].sum() for k in labels])
    picks = np.random.default_rng(seed).integers(0, len(labels), (draws, len(labels)))
    totals = n[picks].sum(axis=1)
    ratio = g[picks].sum(axis=1)[totals > 0] / totals[totals > 0]
    return [round(float(v), 4) for v in np.percentile(ratio, [2.5, 97.5])]


def run(events_csv, first_year, last_day_utc, device="auto"):
    polygons = italy_polygons()
    region = grids(polygons)[1]
    projection = Projection(*np.mean(region, axis=0)[:2])
    grid = scoring_grid(projection, polygons)
    t, lat, lon, mag = load_catalog(events_csv, magnitude_min=M0, start_utc=START)
    inside = cell_indices(lat, lon, region) >= 0
    t, lat, lon, mag = catalog = tuple(v[inside] for v in (t, lat, lon, mag))
    x, y = projection.xy(lat, lon)
    cells = grid.index(x, y)
    cell_count = int(grid.active.sum())
    first_shock = isolated(t, x, y, mag)
    end_of_data = float(days_since(START, [last_day_utc])[0])
    last_year = int(last_day_utc[:4])
    store = {h: {"anchors": [], "year": [], "all": [], "large": [], "isolated": [], "fraction": [],
                 **{m: [] for m in MODELS}} for h in (1, 7)}
    fits, start, weights = {}, None, None
    for year in range(first_year, last_year + 1):
        begin, stop = days_since(START, [f"{year}-01-01T00:00:00Z", f"{year + 1}-01-01T00:00:00Z"])
        stop = min(stop, end_of_data)
        known = t < begin
        settings = dict(times=t, latitudes=lat, longitudes=lon, magnitudes=mag, m0=M0,
                        fit_end=begin, projection=projection, device=device)
        # The previous year's fit is a starting point only; the objective is unchanged.
        if weights is not None:
            weights = np.concatenate([weights, np.full(known.sum() - len(weights), weights.mean())])
        model = fit_etas_sparse(**settings, fit_start=BURN_IN_DAYS, start=start, start_weights=weights)
        start, weights = model.params, model.background_weights
        short = fit_etas_sparse(**settings, fit_start=begin - SHORT_FIT_DAYS, start=start)
        fitted = known & (t >= BURN_IN_DAYS)
        days = begin - BURN_IN_DAYS
        fraction, b = large_fraction(mag[fitted])
        rate = np.bincount(cells[fitted & (cells >= 0)], minlength=cell_count).clip(min=0.5) / days
        smooth = fitted.sum() / days * grid.density_mass(x[fitted], y[fitted], np.ones(fitted.sum()))
        fits[year] = {**model.summary(), "b_value": round(b, 3), "large_fraction": round(fraction, 5),
                      "short_fit": short.summary()["parameters"]}
        for horizon, kept in store.items():
            anchors = np.arange(begin, stop - horizon + 1e-9, horizon)
            window = [(t >= a) & (t < a + horizon) & (cells >= 0) for a in anchors]
            kept["all"].append([np.bincount(cells[w], minlength=cell_count) for w in window])
            kept["large"].append([np.bincount(cells[w & (mag >= TARGET_LARGE - 1e-9)], minlength=cell_count)
                                  for w in window])
            kept["isolated"].append([
                np.bincount(cells[w & (mag >= TARGET_LARGE - 1e-9) & first_shock], minlength=cell_count)
                for w in window])
            kept["anchors"].append(anchors)
            kept["year"].append(np.full(len(anchors), year))
            kept["fraction"].append(np.full(len(anchors), fraction))
            first = forecast(model, grid, catalog, anchors, horizon)
            for name, value in (
                ("cell_rate", np.tile(rate * horizon, (len(anchors), 1))),
                ("smoothed", np.tile(smooth * horizon, (len(anchors), 1))),
                ("recent", recent_blend(rate, t, cells, anchors, horizon)),
                ("recent_smoothed", recent_blend(smooth, t, cells, anchors, horizon)),
                ("etas_180d", forecast(short, grid, catalog, anchors, horizon)),
                ("etas", first),
                ("etas_cascade", first * cascade_factor(model.params, model.magnitudes, M0, horizon)),
            ):
                kept[name].append(value)
        print(year, "events", int(known.sum()), "branching", fits[year]["branching_ratio"], flush=True)
    store = {h: {k: np.concatenate(v).astype(float) for k, v in kept.items()} for h, kept in store.items()}
    return store, fits, cell_count


def summarize(store):
    report = {}
    for horizon, data in store.items():
        for target in ("all", "large"):
            observed, scale = data[target], (data["fraction"][:, None] if target == "large" else 1.0)
            expected = {m: data[m] * scale for m in MODELS}
            score = {m: log_likelihood(observed, expected[m]) for m in MODELS}
            events, years = observed.sum(axis=1), data["year"]
            simple = max(MODELS[:4], key=lambda m: score[m].sum())
            entry = {"events": int(events.sum()), "windows": len(events), "best_simple": simple, "models": {}}
            for m in MODELS:
                gain = score[m] - score[simple]
                entry["models"][m] = {
                    "gain_vs_best_simple": round(float(gain.sum() / events.sum()), 4),
                    "interval_by_year": interval(gain, events, years),
                    "years_better": int(sum(gain[years == k].sum() > 0 for k in np.unique(years))),
                    "expected_over_observed": round(float(expected[m].sum() / events.sum()), 3),
                    "caught": {f"{s:.0%}": round(caught(observed, expected[m], s), 3) for s in FLAGGED},
                }
            paired = score["etas"] - score["etas_180d"]
            entry["long_fit_vs_180d_fit"] = {
                "gain": round(float(paired.sum() / events.sum()), 4),
                "interval_by_year": interval(paired, events, years)}
            quiet = ~np.isin(years, SEQUENCE_YEARS)
            gain = (score["etas_cascade"] - score[simple])[quiet]
            entry["cascade_gain_without_sequence_years"] = {
                "events": int(events[quiet].sum()),
                "gain": round(float(gain.sum() / events[quiet].sum()), 4),
                "interval_by_year": interval(gain, events[quiet], years[quiet])}
            if target == "large":
                # Ranking only: a rate forecast for all M4+ is not calibrated for this subset.
                alone = data["isolated"]
                entry["isolated"] = {"events": int(alone.sum()), "caught": {
                    m: {f"{s:.0%}": round(caught(alone, expected[m], s), 3) for s in FLAGGED} for m in MODELS}}
            entry["by_year"] = {
                int(k): {"events": int(events[years == k].sum()), **{
                    m: round(float((score[m] - score[simple])[years == k].sum()
                                   / max(events[years == k].sum(), 1)), 3)
                    for m in ("etas_180d", "etas", "etas_cascade")}}
                for k in np.unique(years)}
            report[f"{horizon}d_M{M0 if target == 'all' else TARGET_LARGE:g}+"] = entry
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--events", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--first-year", type=int, default=2009)
    parser.add_argument("--data-end", default="2026-12-30T00:00:00Z")
    parser.add_argument("--device", default="auto")
    args = parser.parse_args()
    store, fits, cell_count = run(args.events, args.first_year, args.data_end, args.device)
    report = {"events_csv": str(args.events), "start_utc": START, "data_end_utc": args.data_end, "m0": M0,
              "fit_squares_degrees": SIZE, "cells": cell_count, "cell_degrees": CELL,
              "scores": summarize(store), "fits": fits,
              "note": "Retrospective, on a revised catalog. Gains are nats per target event."}
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    for name, entry in report["scores"].items():
        print(f"\n{name}: {entry['events']} events, best simple = {entry['best_simple']}")
        for m, v in entry["models"].items():
            print(f"  {m:16s} gain {v['gain_vs_best_simple']:+.3f} {v['interval_by_year']} "
                  f"years {v['years_better']} exp/obs {v['expected_over_observed']} caught {v['caught']}")
        print("  long vs 180d fit:", entry["long_fit_vs_180d_fit"])
        print("  cascade, sequence years removed:", entry["cascade_gain_without_sequence_years"])
        if "isolated" in entry:
            print("  isolated M4+:", entry["isolated"]["events"], entry["isolated"]["caught"])


if __name__ == "__main__":
    main()
