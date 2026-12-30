"""INGV M2.0 to 2.4 events as extra triggers in the national forecast, 2009 to 2026.

    python -m elfquake.models.etas_small --events <M2 catalog.csv> --store <etas_sequences .npz> ... --out <report.json>

Confirms or rejects the gain that `etas_dense` found in two sequences. The forecast
is the corrected ETAS model on 0.5 degree cells, with a share `w` of its scaled
triggering moved to small events:

    mean = background + scale * ((1 - w) * triggering + w * ratio * small-event triggering)

`ratio` equalises the two totals. `ratio`, `w` and the two-number shape of finding 144
come from earlier test years only. `placebo` uses the small-event field of 14 days
earlier. The first test year has no earlier years, so scores start with the second.
Fixed before any score was seen: these rules, the grid of `w`, and the split into
years that `etas_dense` used and years it did not.
"""

from __future__ import annotations

import argparse
import json
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import numpy as np

from elfquake.models.etas import Projection, cell_indices
from elfquake.models.etas_dense import PLACEBO_DAYS, trigger_field
from elfquake.models.etas_long import load_catalog
from elfquake.models.etas_neural import cell_log_score, fit_formula
from elfquake.models.etas_rolling import M0, START, TARGET_LARGE, interval, scoring_grid
from elfquake.models.etas_sequences import CATALOG_MIN, HORIZON
from elfquake.models.seismic_coverage import grids, italy_polygons

SETS = ("daily", "weekly")
WEIGHTS = tuple(np.round(np.arange(0, 1.01, 0.1), 1))
VARIANTS = ("small", "placebo")
SEEN_YEARS = (2009, 2016, 2017)              # used by etas_dense


def small_fields(job):
    """Small-event triggering for the windows of one set and year, now and 14 days earlier."""
    events_csv, params, name, anchors = job
    polygons = italy_polygons()
    region = grids(polygons)[1]
    projection = Projection(*np.mean(region, axis=0)[:2])
    grid = scoring_grid(projection, polygons)
    t, lat, lon, mag = load_catalog(events_csv, magnitude_min=CATALOG_MIN, start_utc=START)
    keep = (cell_indices(lat, lon, region) >= 0) & (mag < M0 - 1e-9)
    x, y = projection.xy(lat[keep], lon[keep])
    return [trigger_field(params, grid, t[keep], x, y, mag[keep], at, HORIZON[name])
            for at in (anchors, anchors - PLACEBO_DAYS)]


def blended(d, field, w, ratio):
    scale = (1 + d["week_observed"]) / (1 + d["missing_week"])
    mean = d["missing_background"] + scale * ((1 - w) * d["missing_ahead"] + w * ratio * field)
    return mean * d["missing_cascade"][:, None]


def forecast_years(d, field):
    """Mean and shape per window, with every setting taken from earlier years. NaN in the first year."""
    years = np.unique(d["year"])
    mean, shape, chosen = np.full(field.shape, np.nan), np.full(field.shape, np.nan), {}
    for year in years[1:]:
        old, now = d["year"] < year, d["year"] == year
        past = {k: v[old] for k, v in d.items()}
        ratio = d["missing_ahead"][old].sum() / field[old].sum()
        plain = blended(past, field[old], 0.0, ratio)
        a, b, _, _ = fit_formula(plain, past["all"], np.ones(old.sum(), dtype=bool), change_mean=False, device="cpu")
        score = [cell_log_score(past["all"], m, np.exp(a + b * np.log(m))).sum()
                 for m in (blended(past, field[old], w, ratio) for w in WEIGHTS)]
        w = WEIGHTS[int(np.argmax(score))]
        this = {k: v[now] for k, v in d.items()}
        mean[now] = blended(this, field[now], w, ratio)
        shape[now] = np.exp(a + b * np.log(mean[now]))
        chosen[int(year)] = [float(w), round(float(ratio), 3)]
    return mean, shape, chosen


def compare(d, results):
    """Scores against the same model with w = 0, which `results` holds as `none`."""
    use = d["year"] > d["year"].min()
    label, out = d["year"][use], {}
    for target in ("all", "large"):
        observed = d[target][use]
        scale = d["fraction"][use][:, None] if target == "large" else 1.0
        events = observed.sum(axis=1)
        value = {k: cell_log_score(observed, mean[use] * scale, shape[use]).sum(axis=1) for k, (mean, shape, _) in results.items()}
        entry = {"events": int(events.sum())}
        for k in VARIANTS:
            change = value[k] - value["none"]
            new = ~np.isin(label, SEEN_YEARS)
            entry[k] = {"gain": round(float(change.sum() / events.sum()), 4), "interval": interval(change, events, label),
                        "unseen_years": round(float(change[new].sum() / events[new].sum()), 4),
                        "unseen_interval": interval(change[new], events[new], label[new]),
                        "seen_years": round(float(change[~new].sum() / events[~new].sum()), 4),
                        "years_better": f"{sum(change[label == y].sum() > 0 for y in np.unique(label))} of {len(np.unique(label))}",
                        "expected_over_observed": round(float((results[k][0][use] * scale).sum() / events.sum()), 3)}
        out[f"M{M0 if target == 'all' else TARGET_LARGE:g}+"] = entry
    return out


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--events", type=Path, required=True)
    parser.add_argument("--store", type=Path, nargs="+", required=True)
    parser.add_argument("--workers", type=int, default=8)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    parts = [dict(np.load(path)) for path in args.store]
    fits = {k: v for part in parts for k, v in json.loads(str(part.pop("fits"))).items()}
    wanted = ("anchor", "year", "all", "large", "fraction", "week_observed", "missing_background", "missing_ahead",
              "missing_week", "missing_cascade")
    data = {s: {k: np.concatenate([q[f"{s}/{k}"] for q in parts]) for k in wanted} for s in SETS}
    jobs = [(args.events, fits[str(y)]["missing"], s, data[s]["anchor"][data[s]["year"] == y])
            for s in SETS for y in np.unique(data[s]["year"])]
    with ProcessPoolExecutor(args.workers) as pool:
        fields = list(pool.map(small_fields, jobs))
    report = {}
    for s in SETS:
        mine = [f for f, job in zip(fields, jobs) if job[2] == s]
        now, earlier = (np.concatenate([f[k] for f in mine]) for k in (0, 1))
        results = {"small": forecast_years(data[s], now), "placebo": forecast_years(data[s], earlier)}
        zero = dict(data[s])
        plain_mean, plain_shape = np.full(now.shape, np.nan), np.full(now.shape, np.nan)
        for year in np.unique(zero["year"])[1:]:
            old, this = zero["year"] < year, zero["year"] == year
            base = blended(zero, now, 0.0, 1.0)
            a, b, _, _ = fit_formula(base, zero["all"], old, change_mean=False, device="cpu")
            plain_mean[this], plain_shape[this] = base[this], np.exp(a + b * np.log(base[this]))
        results["none"] = (plain_mean, plain_shape, {})
        report[s] = {**compare(data[s], results), "weight_and_ratio": {k: results[k][2] for k in VARIANTS}}
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    for s, entry in report.items():
        for target in ("M2.5+", "M4+"):
            for k in VARIANTS:
                v = entry[target][k]
                print(f"{s:6s} {target:5s} {entry[target]['events']:6d} {k:8s} {v['gain']:+.4f} {v['interval']} unseen "
                      f"{v['unseen_years']:+.4f} {v['unseen_interval']} seen {v['seen_years']:+.4f} years {v['years_better']} "
                      f"exp/obs {v['expected_over_observed']}")
        print(s, "weights", {k: {y: w[0] for y, w in entry["weight_and_ratio"][k].items()} for k in VARIANTS})


if __name__ == "__main__":
    main()
