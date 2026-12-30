"""Do small events from published dense catalogs improve forecasts inside a sequence?

    python -m elfquake.models.etas_dense --events <M2 catalog.csv> --dense-root <dir> \\
        --store <etas_sequences .npz with 2009 and 2016> --out <report.json>

Target: INGV M2.5+ counts per 0.1 degree cell, in windows of 1 day (primary) and 6
hours, through the 2009 L'Aquila and 2016 to 2017 central Italy sequences. The base
is the corrected ETAS model fitted before the sequence year. Each variant adds
triggering by small events with the same kernels:

    mean = background + s1 * scaled ETAS triggering + s2 * scaled small-event triggering

s1, s2 and a negative binomial shape are refitted every day on closed windows only.

* `control`: s2 = 0.
* `ingv_small`: INGV M2.0 to 2.4.
* `dense`: dense-catalog events from about M1.5 up to M2.4. Primary variant.
* `placebo`: the `dense` triggering field of 14 days earlier.

Added after the first scores, because the refitted `control` expected four times too
many events in the 2016 one-day test:

* `fixed`: s1 = 1 and s2 = 0. Only the shape is refitted. The stricter reference.
* `mix_ingv`, `mix_dense`: s1 = 1 - w and s2 = w * (past ETAS total /
  past small-event total). One weight w moves triggering to the small events without
  changing its past total. A placebo of this form failed: 14 days earlier there was
  no sequence yet, so its rescaling diverged. `placebo` above is the valid one.

The dense catalogs were made after the event with extra stations, so a gain here is
an upper bound on what a live system could reach.
"""

from __future__ import annotations

import argparse
import csv
import json
from concurrent.futures import ProcessPoolExecutor
from datetime import datetime, timezone
from pathlib import Path

import numpy as np

from elfquake.models.etas import OMORI_MAX_DAYS, Projection, _omori_cdf, cell_indices, days_since
from elfquake.models.etas_live import FrozenBackground
from elfquake.models.etas_long import EtasModel, Grid, cascade_factor, load_catalog
from elfquake.models.etas_neural import cell_log_score
from elfquake.models.etas_rolling import CELL, M0, START, scoring_grid
from elfquake.models.etas_sequences import CATALOG_MIN, components, missing_events, neighbours, shock_threshold
from elfquake.models.seismic_coverage import grids, italy_polygons

FINE = 0.1
SMALL_MIN = 1.5                              # on the INGV scale
TARGET_M3 = 3.0
PLACEBO_DAYS = 14
MIXED = {"mix_ingv": "ingv_small", "mix_dense": "dense"}
VARIANTS = ("control", "ingv_small", "dense", "placebo", "fixed", *MIXED)
HORIZONS = (1.0, 0.25)
SEQUENCES = {
    # box: south, west, rows, columns. shift: added to dense magnitudes to match INGV M3+.
    "laquila2009": {"year": 2009, "start": "2009-04-06T06:00:00Z", "end": "2009-12-31T00:00:00Z",
                    "box": (42.0, 13.0, 10, 10), "file": "laquila2009/Valoroso_et_al_2013.csv", "shift": 0.3},
    "amatrice2016": {"year": 2016, "start": "2016-08-24T06:00:00Z", "end": "2017-08-15T00:00:00Z",
                     "box": (42.0, 12.0, 20, 15), "file": "amatrice2016/Amatrice_CAT5.v20210504.csv", "shift": 0.0},
}


def load_dense(path, shift):
    """(days since START, lat, lon, magnitude on the INGV scale), time-ordered."""
    origin = datetime.fromisoformat(START.replace("Z", "+00:00")).timestamp()
    rows = []
    with path.open(newline="", encoding="utf-8") as handle:
        first = handle.readline()
        handle.seek(0)
        for r in csv.DictReader(handle, delimiter=";" if ";" in first else ","):
            if "origin_time" in r:
                when = datetime.fromisoformat(r["origin_time"].rstrip("Z")).replace(tzinfo=timezone.utc).timestamp()
                magnitude = float(r["mag"])
            else:
                if float(r["split"] or 0) > 0:          # duplicate detections, flagged by the authors
                    continue
                when = datetime(*(int(r[k]) for k in ("year", "month", "day", "hour", "minute")),
                                tzinfo=timezone.utc).timestamp() + float(r["second"])
                magnitude = float(r["mw"] or "nan")
            if np.isfinite(magnitude) and magnitude + shift >= SMALL_MIN - 1e-9:
                rows.append(((when - origin) / 86400, float(r["lat"]), float(r["lon"]), magnitude + shift))
    return np.array(sorted(rows)).T


def not_recorded_above(t, x, y, main_t, main_x, main_y, seconds=3.0, km=15.0):
    """False for events that are the same earthquake as one in the main catalog."""
    keep = np.ones(len(t), dtype=bool)
    first, last = np.searchsorted(t, main_t - seconds / 86400), np.searchsorted(t, main_t + seconds / 86400)
    for a, b, u, v in zip(first, last, main_x, main_y):
        keep[a:b] &= np.hypot(x[a:b] - u, y[a:b] - v) > km
    return keep


def trigger_field(p, grid, t, x, y, magnitudes, anchors, horizon):
    """Expected direct offspring per anchor and cell, with the ETAS kernels extended below M0."""
    kappa = p["K"] * np.exp(p["alpha"] * (magnitudes - M0))
    # Below M0 the spatial reach is held at its M0 value.
    mass = np.concatenate([grid.trigger_mass(p, M0, x[i:i + 20000], y[i:i + 20000], np.maximum(magnitudes[i:i + 20000], M0))
                           for i in range(0, max(len(t), 1), 20000)])
    out = np.zeros((len(anchors), mass.shape[1]))
    for i, anchor in enumerate(anchors):
        a, b = np.searchsorted(t, [anchor - OMORI_MAX_DAYS, anchor])
        elapsed = anchor - t[a:b]
        out[i] = (kappa[a:b] * (_omori_cdf(elapsed + horizon, p) - _omori_cdf(elapsed, p))) @ mass[a:b]
    return out


def fields(name, events_csv, dense_root, store_path, horizon):
    """Observed counts and forecast ingredients per window and fine cell."""
    setting = SEQUENCES[name]
    store = np.load(store_path)
    fit = json.loads(str(store["fits"]))[str(setting["year"])]
    p, curve = fit["missing"], tuple(fit["detection_curve"])
    polygons = italy_polygons()
    region = grids(polygons)[1]
    projection = Projection(*np.mean(region, axis=0)[:2])
    coarse = scoring_grid(projection, polygons)
    south, west, rows, columns = setting["box"]
    fine = Grid(south, west, rows, columns, FINE, np.ones(rows * columns, dtype=bool), projection)

    t2, lat, lon, mag2 = load_catalog(events_csv, magnitude_min=CATALOG_MIN, start_utc=START)
    keep = cell_indices(lat, lon, region) >= 0
    t2, lat, lon, mag2 = (v[keep] for v in (t2, lat, lon, mag2))
    x2, y2 = projection.xy(lat, lon)
    main = mag2 >= M0 - 1e-9
    t, x, y, mag = (v[main] for v in (t2, x2, y2, mag2))
    extra = missing_events(shock_threshold(t, x, y, mag, curve), curve)
    begin, end = days_since(START, [setting["start"], setting["end"]])
    anchors = np.arange(begin, end - horizon + 1e-9, horizon)

    # Background and sequence scale come from the 0.5 degree cell around each fine cell.
    row = int(np.flatnonzero(store["daily/year"] == setting["year"])[0])
    per_day = store["daily/missing_background"][row]
    lat_mid = south + FINE * (np.arange(rows * columns) // columns + 0.5)
    lon_mid = west + FINE * (np.arange(rows * columns) % columns + 0.5)
    around = coarse.index(*projection.xy(lat_mid, lon_mid))
    model = EtasModel(params=p, times=t, x=x, y=y, magnitudes=mag, m0=M0, background_weights=None, projection=projection,
                      fit_start=0, fit_end=0, log_likelihood=0, device="stored")
    background, _, week = components(model, FrozenBackground(coarse, per_day, p["mu"]), (t, x, y, mag), anchors,
                                     horizon, extra)
    touching, cells = neighbours(coarse), coarse.index(x, y)
    seen = np.stack([np.bincount(cells[(t >= a - 7) & (t < a) & (cells >= 0)], minlength=len(per_day)) for a in anchors])
    scale = (1 + seen @ touching) / (1 + (week + 7 * background) @ touching)
    scale = np.where(around >= 0, scale[:, around], 1.0)
    flat = np.where(around >= 0, per_day[around], per_day.min()) * (FINE / CELL) ** 2
    _, ahead, _ = components(model, FrozenBackground(fine, flat, p["mu"]), (t, x, y, mag), anchors, horizon, extra)
    cascade = cascade_factor(p, mag[t < days_since(START, [f"{setting['year']}-01-01T00:00:00Z"])[0]], M0, horizon)

    def small_field(st, sx, sy, sm, at):
        near = fine.index(sx, sy) >= 0
        st, sx, sy, sm = (v[near] for v in (st, sx, sy, sm))
        fresh = not_recorded_above(st, sx, sy, t, x, y)
        return trigger_field(p, fine, st[fresh], sx[fresh], sy[fresh], sm[fresh], at, horizon), int(fresh.sum())

    dt, dlat, dlon, dm = load_dense(dense_root / setting["file"], setting["shift"])
    dx, dy = projection.xy(dlat, dlon)
    below = dm < M0 - 0.05
    dense, dense_count = small_field(dt[below], dx[below], dy[below], dm[below], anchors)
    earlier, _ = small_field(dt[below], dx[below], dy[below], dm[below], anchors - PLACEBO_DAYS)
    ingv, ingv_count = small_field(t2[~main], x2[~main], y2[~main], mag2[~main], anchors)
    target = fine.index(x, y)
    count = lambda pick: np.stack([np.bincount(target[(t >= a) & (t < a + horizon) & (target >= 0) & pick],
                                               minlength=rows * columns) for a in anchors])
    return {"anchors": anchors, "observed": count(mag > 0), "observed_m3": count(mag >= TARGET_M3 - 1e-9),
            "fraction": 10 ** (-fit["b_value"] * (TARGET_M3 - M0)),
            "background": np.tile(flat * horizon * cascade, (len(anchors), 1)), "etas": ahead * scale * cascade,
            "small": {"ingv_small": ingv * scale * cascade, "dense": dense * scale * cascade,
                      "placebo": earlier * scale * cascade},
            "used": {"ingv_small": ingv_count, "dense": dense_count}}


def penalised_loss(z, background, etas, small, y, hit):
    """Negative binomial loss plus weak priors that hold before any window has closed."""
    from scipy.special import gammaln

    s1, r = np.exp(z[0]), np.exp(z[1])
    mean = background + s1 * etas
    if small is not None:
        mean = mean + np.exp(z[2]) * small
    value = (r * np.log1p(mean / r)).sum()
    n, m = y[hit], mean[hit]
    value -= (gammaln(n + r) - gammaln(r) + n * np.log(m / (m + r))).sum()
    prior = z[0] ** 2 / 2 + (z[1] - np.log(0.3)) ** 2 / 2
    return value + prior + ((z[2] - np.log(0.1)) ** 2 / 8 if small is not None else 0.0)


def rolling_forecast(data, variant, horizon):
    """Mean and shape per window, refitted once a day on windows closed at the issue time."""
    from scipy.optimize import minimize

    anchors, y = data["anchors"], data["observed"]
    small = None if variant == "control" else data["small"][variant]
    z = np.array([0.0, np.log(0.3)] + ([] if small is None else [np.log(0.1)]))
    mean, shape, path = np.empty(y.shape), np.empty(len(anchors)), []
    fitted_at = -np.inf
    for i, anchor in enumerate(anchors):
        closed = int(np.sum(anchors + horizon <= anchor + 1e-9))
        if closed and anchor - fitted_at >= 1 - 1e-9:
            part = slice(0, closed)
            z = minimize(penalised_loss, z, method="L-BFGS-B", args=(
                data["background"][part], data["etas"][part], None if small is None else small[part], y[part],
                y[part] > 0), bounds=[(-4, 4), (-5, 4)] + ([] if small is None else [(-10, 3)])).x
            fitted_at = anchor
        mean[i] = data["background"][i] + np.exp(z[0]) * data["etas"][i]
        if small is not None:
            mean[i] += np.exp(z[2]) * small[i]
        shape[i] = np.exp(z[1])
        path.append(np.exp(z).tolist())
    return mean, shape, path


def mixed_loss(z, background, etas, small, y, hit):
    """As `penalised_loss`, for (log shape, logit of w) with `small` rescaled to the total of `etas`."""
    from scipy.special import expit, gammaln

    r, w = np.exp(z[0]), 0.0 if small is None else expit(z[1])
    mean = background + (1 - w) * etas + (0 if small is None else w * small)
    n, m = y[hit], mean[hit]
    value = (r * np.log1p(mean / r)).sum() - (gammaln(n + r) - gammaln(r) + n * np.log(m / (m + r))).sum()
    return value + (z[0] - np.log(0.3)) ** 2 / 2 + (0 if small is None else (z[1] + 2) ** 2 / 4)


def rolling_mixture(data, variant, horizon):
    """`rolling_forecast` for `fixed` and the `mix_` variants."""
    from scipy.optimize import minimize
    from scipy.special import expit

    anchors, y, etas = data["anchors"], data["observed"], data["etas"]
    small = data["small"][MIXED[variant]] if variant in MIXED else None
    z = np.array([np.log(0.3)] + ([] if small is None else [-2.0]))
    mean, shape, path, fitted_at, ratio = np.empty(y.shape), np.empty(len(anchors)), [], -np.inf, 1.0
    for i, anchor in enumerate(anchors):
        closed = int(np.sum(anchors + horizon <= anchor + 1e-9))
        if small is not None and closed:
            ratio = etas[:closed].sum() / max(small[:closed].sum(), 1e-9)
        if closed and anchor - fitted_at >= 1 - 1e-9:
            part = slice(0, closed)
            z = minimize(mixed_loss, z, method="L-BFGS-B", args=(
                data["background"][part], etas[part], None if small is None else ratio * small[part], y[part],
                y[part] > 0), bounds=[(-5, 4)] + ([] if small is None else [(-8, 8)])).x
            fitted_at = anchor
        w = expit(z[1]) if small is not None and closed else 0.0
        mean[i] = data["background"][i] + (1 - w) * etas[i] + (w * ratio * small[i] if w else 0)
        shape[i] = np.exp(z[0])
        path.append([1 - w, float(shape[i]), w])
    return mean, shape, path


def block_interval(change, events, block, seed=11, draws=4000):
    """95% interval of the gain per event, resampling blocks of consecutive windows."""
    group = np.arange(len(change)) // block
    g, n = np.bincount(group, change), np.bincount(group, events)
    pick = np.random.default_rng(seed).integers(0, len(g), (draws, len(g)))
    ratio = g[pick].sum(axis=1) / np.maximum(n[pick].sum(axis=1), 1)
    return [round(float(v), 4) for v in np.percentile(ratio, [2.5, 97.5])]


def run_part(job):
    name, horizon, events_csv, dense_root, store = job
    data = fields(name, events_csv, dense_root, store, horizon)
    results = {v: (rolling_mixture if v == "fixed" or v in MIXED else rolling_forecast)(data, v, horizon) for v in VARIANTS}
    entry = {"windows": len(data["anchors"]), "small_events": data["used"], "targets": {}}
    for target, observed, scale in (("M2.5+", data["observed"], 1.0), ("M3+", data["observed_m3"], data["fraction"])):
        value = {v: cell_log_score(observed, mean * scale, shape[:, None]).sum(axis=1)
                 for v, (mean, shape, _) in results.items()}
        events = observed.sum(axis=1)
        part = {"events": int(events.sum())}
        for v, (mean, _, path) in results.items():
            change = value[v] - value["fixed"]
            half = np.cumsum(events) <= events.sum() / 2
            part[v] = {"gain_vs_fixed": round(float(change.sum() / events.sum()), 4),
                       "interval": block_interval(change, events, round(14 / horizon)),
                       "first_half_of_events": round(float(change[half].sum() / events[half].sum()), 4),
                       "expected_over_observed": round(float(mean.sum() * scale / events.sum()), 3),
                       "final_s1_shape_s2": [round(q, 3) for q in path[-1]]}
        entry["targets"][target] = part
    return f"{name}_{horizon:g}d", entry


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--events", type=Path, required=True)
    parser.add_argument("--dense-root", type=Path, required=True)
    parser.add_argument("--store", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    jobs = [(n, h, args.events, args.dense_root, args.store) for n in SEQUENCES for h in HORIZONS]
    with ProcessPoolExecutor(len(jobs)) as pool:
        report = dict(pool.map(run_part, jobs))
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    for name, entry in report.items():
        print(f"\n{name}: {entry['windows']} windows, small events {entry['small_events']}")
        for target, part in entry["targets"].items():
            for v in VARIANTS:
                w = part[v]
                print(f"  {target:5s} {part['events']:5d} {v:10s} {w['gain_vs_fixed']:+.4f} {w['interval']} first half "
                      f"{w['first_half_of_events']:+.4f} exp/obs {w['expected_over_observed']} s {w['final_s1_shape_s2']}")


if __name__ == "__main__":
    main()
