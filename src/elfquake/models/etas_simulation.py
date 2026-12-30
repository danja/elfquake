"""Simulated aftershock cascades for the corrected ETAS model of `etas_sequences`.

    python -m elfquake.models.etas_simulation run --events <M2 catalog.csv> --store <a.npz> ... --out <sim.npz>
    python -m elfquake.models.etas_simulation score --simulated <sim.npz> --out <report.json>

`both`, the corrected model, multiplies the forecast by one constant for events
triggered inside the window, and is scored as Poisson. Here each window is
simulated many times instead, which gives a mean and a spread. Four variants:

* `sim`: later generations use the fitted productivity.
* `sim_scaled`: they also use the sequence scale of their parent's cell.
* `sim_varied`: as `sim_scaled`, with the scale drawn from its gamma posterior
  and an exponential productivity multiplier for each new event.
* `sim_spread`: as `sim_varied`, but the scale applies only to offspring of past
  events, so new events keep the fitted productivity on average. Added after nine
  trial windows showed the two scaled variants running away.

`both_wide` is the control: the mean of `both` with one negative binomial shape,
chosen on earlier test years. A simulation must beat it to be worth running.

`learned_range` is the simple alternative for forecasts issued after an M5+: a
negative binomial for the national count, with a multiplier and shape fitted to
earlier post-shock forecasts whose windows had closed. It was added after the
simulated ranges had been scored.
"""

from __future__ import annotations

import argparse
import json
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import numpy as np

from elfquake.models.etas import OMORI_MAX_DAYS, Projection, _omori_cdf, _omori_partial, cell_indices
from elfquake.models.etas_long import load_catalog
from elfquake.models.etas_rolling import M0, SEQUENCE_YEARS, START, TARGET_LARGE, interval, scoring_grid
from elfquake.models.etas_sequences import (
    HORIZON, SETS, expected, missing_events, shock_threshold,
)
from elfquake.models.seismic_coverage import grids, italy_polygons

VARIANTS = ("sim", "sim_scaled", "sim_varied", "sim_spread")
MODELS = ("both", "both_wide", *VARIANTS)
SHRINKAGE = 1.0
MAX_MAGNITUDE = 7.5
MAX_EVENTS = 5000            # per simulated window; reaching it is counted
SHAPES = (0.03, 0.1, 0.3, 1.0, 3.0, 10.0)
FIRST_SHAPE = 0.3
RANGE_SHAPES = (0.3, 0.5, 0.7, 1.0, 1.5, 2.0, 3.0, 5.0, 10.0, 30.0)
RANGE_MULTIPLIERS = (0.7, 1.0, 1.4, 2.0, 2.8)
RANGE_MINIMUM = 3            # closed post-shock windows needed before issuing a range
POOL = 0.05                  # expected events of national dispersion added to each cell


def omori_delay(u, start, stop, p):
    """Delays in [start, stop) with Omori density, from uniform `u`."""
    low, high = (_omori_partial(np.minimum(v, OMORI_MAX_DAYS), p["c"], p["p"]) for v in (start, stop))
    value = low + u * (high - low)
    return np.maximum((p["c"] ** (1 - p["p"]) - value * (p["p"] - 1)) ** (1 / (1 - p["p"])) - p["c"], start)


def displace(x, y, magnitudes, p, rng):
    reach = p["D"] * np.exp(p["gamma"] * (magnitudes - M0) / 2)
    radius = reach * np.sqrt((1 - rng.random(len(x))) ** (1 / (1 - p["q"])) - 1)
    angle = 2 * np.pi * rng.random(len(x))
    return x + radius * np.cos(angle), y + radius * np.sin(angle)


def draw_magnitudes(n, b, rng):
    return np.minimum(np.round(M0 - 0.05 + rng.exponential(1 / (b * np.log(10)), n), 1), MAX_MAGNITUDE)


def simulate(p, b, grid, history, background, scale_shape, scale_rate, horizon, draws, rng, variant):
    """(events per draw and cell in the first generation, in later ones, M4+ per draw, capped draws).

    `history` is (elapsed days, x, y, magnitude, productivity) of past events.
    `background` is the expected count per cell in the window.
    """
    cells = len(background)
    varied, scaled = variant in ("sim_varied", "sim_spread"), variant in ("sim_scaled", "sim_varied")
    mean_scale = scale_shape / scale_rate
    # Outside the scored cells the scale is 1 (last column).
    factor = np.ones((draws if varied else 1, cells + 1))
    factor[:, :cells] = rng.gamma(scale_shape, 1 / scale_rate, (draws, cells)) if varied else mean_scale
    top = np.broadcast_to(factor.max(axis=1), draws)
    row = (lambda d: d) if varied else (lambda d: np.zeros_like(d))

    # First generation: background, then offspring of past events thinned to the cell scale.
    n = rng.poisson(background.sum() * np.ones(draws))
    draw0 = np.repeat(np.arange(draws), n)
    cell0 = rng.choice(cells, n.sum(), p=background / background.sum())
    r, c = np.divmod(np.flatnonzero(grid.active)[cell0], grid.columns)
    x0 = grid.x_edges[c] + rng.random(len(c)) * (grid.x_edges[c + 1] - grid.x_edges[c])
    y0 = grid.y_edges[r] + rng.random(len(c)) * (grid.y_edges[r + 1] - grid.y_edges[r])
    t0 = horizon * rng.random(len(c))
    elapsed, hx, hy, hm, kappa = history
    weight = np.cumsum(kappa * (_omori_cdf(elapsed + horizon, p) - _omori_cdf(elapsed, p)))
    n = rng.poisson(top * (weight[-1] if len(weight) else 0.0))
    draw1 = np.repeat(np.arange(draws), n)
    source = np.minimum(np.searchsorted(weight, rng.random(len(draw1)) * (weight[-1] if len(weight) else 0)),
                        max(len(weight) - 1, 0))
    x1, y1 = displace(hx[source], hy[source], hm[source], p, rng)
    cell1 = grid.index(x1, y1)
    keep = rng.random(len(draw1)) * top[draw1] < factor[row(draw1), cell1]
    draw1, source, x1, y1, cell1 = (v[keep] for v in (draw1, source, x1, y1, cell1))
    t1 = omori_delay(rng.random(len(draw1)), elapsed[source], elapsed[source] + horizon, p) - elapsed[source]

    draw, x, y, t, cell = (np.concatenate(v) for v in
                           ((draw0, draw1), (x0, x1), (y0, y1), (t0, t1), (cell0, cell1)))
    count = [np.zeros((draws, cells)), np.zeros((draws, cells))]
    large, total = np.zeros(draws), np.zeros(draws)
    generation = 0
    while len(draw):
        magnitude = draw_magnitudes(len(draw), b, rng)
        inside = cell >= 0
        np.add.at(count[min(generation, 1)], (draw[inside], cell[inside]), 1)
        large += np.bincount(draw[inside & (magnitude >= TARGET_LARGE - 1e-9)], minlength=draws)
        total += np.bincount(draw, minlength=draws)
        rate = p["K"] * np.exp(p["alpha"] * (magnitude - M0)) * _omori_cdf(horizon - t, p)
        if scaled:
            rate = rate * factor[row(draw), cell]
        if varied:
            rate = rate * rng.exponential(1, len(rate))
        rate[total[draw] >= MAX_EVENTS] = 0
        parent = np.repeat(np.arange(len(draw)), rng.poisson(rate))
        x, y = displace(x[parent], y[parent], magnitude[parent], p, rng)
        t = t[parent] + omori_delay(rng.random(len(parent)), np.zeros(len(parent)), horizon - t[parent], p)
        draw, cell = draw[parent], grid.index(x, y)
        generation += 1
    return count[0], count[1], large, int((total >= MAX_EVENTS).sum())


def summarise(first, later, exact_first):
    """Mean uses the exact first generation; dispersion index is pooled toward the national one."""
    everything = first + later
    mean = exact_first + later.mean(axis=0)
    excess = np.maximum(everything.var(axis=0) - everything.mean(axis=0), 0)
    national = excess.sum() / max(mean.sum(), 1e-12)
    return mean, (excess + POOL * national) / (mean + POOL)


def run_part(job):
    events_csv, store, name, year, draws, seed = job
    data = {k.split("/")[1]: store[k] for k in store if k.startswith(name + "/")}
    fit = store["fits"][str(year)]
    p, b, curve = fit["missing"], fit["b_value"], tuple(fit["detection_curve"])
    polygons = italy_polygons()
    region = grids(polygons)[1]
    projection = Projection(*np.mean(region, axis=0)[:2])
    grid = scoring_grid(projection, polygons)
    t, lat, lon, mag = load_catalog(events_csv, magnitude_min=M0, start_utc=START)
    keep = cell_indices(lat, lon, region) >= 0
    t, mag = t[keep], mag[keep]
    x, y = projection.xy(lat[keep], lon[keep])
    lost, excess = missing_events(shock_threshold(t, x, y, mag, curve), curve)
    kappa = p["K"] * (np.exp(p["alpha"] * (mag - M0)) + lost * np.exp(p["alpha"] * excess))
    horizon, out = HORIZON[name], {}
    for i, anchor in enumerate(data["anchor"]):
        past = (t < anchor) & (t >= anchor - OMORI_MAX_DAYS)
        history = (anchor - t[past], x[past], y[past], mag[past], kappa[past])
        shape = SHRINKAGE + data["week_observed"][i]
        rate = SHRINKAGE + data["missing_week"][i]
        background = data["missing_background"][i]
        exact = background + shape / rate * data["missing_ahead"][i]
        for v, variant in enumerate(VARIANTS):
            rng = np.random.default_rng([seed, SETS.index(name), int(round(anchor * 1000)), v])
            first, later, large, capped = simulate(p, b, grid, history, background, shape, rate, horizon,
                                                   draws, rng, variant)
            mean, dispersion = summarise(first, later, exact)
            for key, value in (("mean", mean), ("dispersion", dispersion), ("capped", capped),
                               ("total", (first + later).sum(axis=1).astype(np.int32)),
                               ("total_large", large.astype(np.int32)),
                               ("first_check", [first.mean(axis=0).sum(), exact.sum()])):
                out.setdefault(f"{name}/{variant}_{key}", []).append(value)
    return {k: np.array(v) for k, v in out.items()}


def run(events_csv, stores, draws, workers, seed=1):
    parts = [dict(np.load(path)) for path in stores]
    fits = {k: v for part in parts for k, v in json.loads(str(part.pop("fits"))).items()}
    wanted = ("anchor", "year", "all", "large", "fraction", "week_observed", "missing_background",
              "missing_ahead", "missing_week", "missing_cascade", "recent_smoothed", "base_background",
              "base_ahead", "base_cascade")
    merged = {f"{s}/{k}": np.concatenate([q[f"{s}/{k}"] for q in parts if f"{s}/{k}" in q])
              for s in SETS for k in wanted}
    jobs = []
    for name in SETS:
        years = merged[f"{name}/year"]
        for year in np.unique(years):
            pick = np.flatnonzero(years == year)
            for chunk in np.array_split(pick, max(1, len(pick) // 60)):
                part = {k: v[chunk] for k, v in merged.items() if k.startswith(name + "/")}
                jobs.append((events_csv, {**part, "fits": fits}, name, int(year), draws, seed))
    with ProcessPoolExecutor(workers) as pool:
        results = list(pool.map(run_part, jobs))
    keys = sorted(set().union(*results))
    return {**merged, **{k: np.concatenate([r[k] for r in results if k in r]) for k in keys}}


def log_score(observed, mean, dispersion=None):
    """Log probability per window, cells independent. Negative binomial where variance = mean * (1 + d)."""
    from scipy.special import gammaln

    if dispersion is None:
        return (observed * np.log(mean) - mean - gammaln(observed + 1)).sum(axis=1)
    d = np.maximum(dispersion, 1e-6)
    r = mean / d
    return (gammaln(observed + r) - gammaln(r) - gammaln(observed + 1)
            - r * np.log1p(d) + observed * (np.log(d) - np.log1p(d))).sum(axis=1)


def crps(samples, value):
    """Continuous ranked probability score of integer samples; lower is better."""
    s = np.sort(samples, axis=1).astype(float)
    n = s.shape[1]
    spread = (s * (2 * np.arange(1, n + 1) - n - 1)).sum(axis=1) / n ** 2
    return np.abs(s - value[:, None]).mean(axis=1) - spread


def choose_shape(observed, mean, years):
    labels = np.unique(years)
    value = np.array([[log_score(observed, mean, mean / r)[years == k].sum() for r in SHAPES] for k in labels])
    before = np.cumsum(value, axis=0) - value
    return {int(k): FIRST_SHAPE if i == 0 else SHAPES[int(before[i].argmax())] for i, k in enumerate(labels)}


def fit_range(observed, mean):
    """(multiplier, shape) of the most likely negative binomial for past national counts."""
    from scipy.stats import nbinom

    value = [[nbinom.logpmf(observed, r, r / (r + q * mean)).sum() for r in RANGE_SHAPES] for q in RANGE_MULTIPLIERS]
    q, r = np.unravel_index(np.argmax(value), (len(RANGE_MULTIPLIERS), len(RANGE_SHAPES)))
    return RANGE_MULTIPLIERS[q], RANGE_SHAPES[r]


def learned_range(anchors, horizon, observed, mean, fraction, large):
    """95% ranges for post-shock counts, each fitted only on windows closed at its issue time."""
    from scipy.stats import nbinom

    rows = []
    for i, anchor in enumerate(anchors):
        closed = anchors + horizon <= anchor
        if closed.sum() < RANGE_MINIMUM:
            continue
        q, r = fit_range(observed[closed], mean[closed])
        row = {"anchor_days": round(float(anchor), 3), "multiplier": q, "shape": r}
        for target, value, centre in (("M2.5+", observed[i], q * mean[i]), ("M4+", large[i], q * mean[i] * fraction[i])):
            low, high = nbinom.ppf([0.025, 0.975], r, r / (r + centre))
            row[target] = {"observed": int(value), "expected": round(float(centre), 2), "range": [int(low), int(high)]}
        rows.append(row)
    return rows


def compare_models(sets):
    """Do the gains of finding 142 survive a score that allows clustering? Own shape per model."""
    out = {}
    for name in ("daily", "weekly"):
        d = sets[name]
        years = d["year"]
        means = {"recent_smoothed": d["recent_smoothed"], "base": expected(d, "base"),
                 "both": expected(d, "missing", SHRINKAGE)}
        for target in ("all", "large"):
            scale = d["fraction"][:, None] if target == "large" else 1.0
            observed, value = d[target], {}
            for m, mean in means.items():
                chosen = choose_shape(d["all"], mean, years)
                r = np.array([chosen[int(k)] for k in years])[:, None]
                value[m] = log_score(observed, mean * scale, mean * scale / r)
            events = observed.sum(axis=1)
            out[f"{name}_M{M0 if target == 'all' else TARGET_LARGE:g}+"] = {
                f"both_vs_{m}": [round(float((value["both"] - value[m]).sum() / events.sum()), 4),
                                 interval(value["both"] - value[m], events, years)] for m in ("recent_smoothed", "base")}
    return out


def score(store, seed=5):
    sets = {s: {k.split("/")[1]: v for k, v in store.items() if k.startswith(s + "/")} for s in SETS}
    mean_both = {s: expected(d, "missing", SHRINKAGE) for s, d in sets.items()}
    shapes = {HORIZON[s]: choose_shape(sets[s]["all"], mean_both[s], sets[s]["year"]) for s in ("daily", "weekly")}
    rng = np.random.default_rng(seed)
    report = {"wide_shape": shapes, "finding_142_with_wide_score": compare_models(sets), "scores": {},
              "learned_range": {s: learned_range(
                  sets[s]["anchor"], HORIZON[s], sets[s]["all"].sum(axis=1), mean_both[s].sum(axis=1),
                  sets[s]["fraction"], sets[s]["large"].sum(axis=1)) for s in ("shock_1d", "shock_7d")}}
    for name, d in sets.items():
        years, draws = d["year"], d["sim_total"].shape[1]
        shape = np.array([shapes[HORIZON[name]][int(k)] for k in years])[:, None]
        for target in ("all", "large"):
            scale = d["fraction"][:, None] if target == "large" else 1.0
            observed = d[target]
            total, events = observed.sum(axis=1), observed.sum(axis=1)
            means = {m: mean_both[name] if m.startswith("both") else d[f"{m}_mean"] for m in MODELS}
            # Thinning to large events scales the excess variance by the kept fraction.
            spread = {"both": None, "both_wide": means["both"] / shape * scale,
                      **{v: d[f"{v}_dispersion"] * scale for v in VARIANTS}}
            suffix = "total" if target == "all" else "total_large"
            national = (means["both"] * scale).sum(axis=1)
            samples = {v: d[f"{v}_{suffix}"] for v in VARIANTS}
            samples["both"] = rng.poisson(national[:, None], (len(years), draws))
            cellwise = means["both"][:, None, :]
            wide = np.empty((len(years), draws), dtype=np.int64)
            for i in range(len(years)):
                rates = rng.gamma(shape[i], cellwise[i] / shape[i], (draws, cellwise.shape[2])).sum(axis=1)
                wide[i] = rng.poisson(rates * (scale[i] if target == "large" else 1.0))
            samples["both_wide"] = wide
            logs = {m: log_score(observed, means[m] * scale, spread[m]) for m in MODELS}
            poisson = {m: log_score(observed, means[m] * scale) for m in MODELS}
            ranks = {m: crps(samples[m], total) for m in MODELS}
            n = events.sum()
            entry = {"windows": len(years), "events": int(n)}
            for m in MODELS:
                low, high = np.percentile(samples[m], [2.5, 97.5], axis=1)
                busy = total >= 10 if target == "all" else total >= 1
                entry[m] = {
                    "expected_over_observed": round(float((means[m] * scale).sum() / n), 3),
                    "mean_only_gain": round(float((poisson[m] - poisson["both"]).sum() / n), 4),
                    "log_gain_vs_both": round(float((logs[m] - logs["both"]).sum() / n), 4),
                    "log_gain_vs_wide": round(float((logs[m] - logs["both_wide"]).sum() / n), 4),
                    "log_gain_vs_wide_interval": interval(logs[m] - logs["both_wide"], events, years),
                    "log_gain_vs_wide_sequence_years": round(float(
                        (logs[m] - logs["both_wide"])[np.isin(years, SEQUENCE_YEARS)].sum()
                        / events[np.isin(years, SEQUENCE_YEARS)].sum()), 4),
                    "crps_mean": round(float(ranks[m].mean()), 4),
                    "above_95_range": round(float((total > high).mean()), 4),
                    "below_95_range": round(float((total < low).mean()), 4),
                    "above_95_range_busy": round(float((total > high)[busy].mean()), 4)}
                if m in VARIANTS:
                    entry[m]["capped_draws"] = int(d[f"{m}_capped"].sum())
            report["scores"][f"{name}_M{M0 if target == 'all' else TARGET_LARGE:g}+"] = entry
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    commands = parser.add_subparsers(dest="command", required=True)
    make = commands.add_parser("run")
    make.add_argument("--events", type=Path, required=True)
    make.add_argument("--store", type=Path, nargs="+", required=True)
    make.add_argument("--draws", type=int, default=1000)
    make.add_argument("--workers", type=int, default=12)
    make.add_argument("--out", type=Path, required=True)
    read = commands.add_parser("score")
    read.add_argument("--simulated", type=Path, required=True)
    read.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    if args.command == "run":
        result = run(args.events, args.store, args.draws, args.workers)
        args.out.parent.mkdir(parents=True, exist_ok=True)
        np.savez_compressed(args.out, **result)
        return
    report = score(dict(np.load(args.simulated)))
    args.out.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print("wide shape", report["wide_shape"])
    for name, entry in report["finding_142_with_wide_score"].items():
        print(name, entry)
    for name, rows in report["learned_range"].items():
        for target in ("M2.5+", "M4+"):
            v = [row[target] for row in rows]
            print(f"learned range {name} {target}: {len(v)} forecasts, "
                  f"{sum(x['observed'] > x['range'][1] for x in v)} above, "
                  f"{sum(x['observed'] < x['range'][0] for x in v)} below, "
                  f"expected {sum(x['expected'] for x in v):.0f} observed {sum(x['observed'] for x in v)}")
        print("  last", rows[-1])
    for name, entry in report["scores"].items():
        print(f"\n{name}: {entry['windows']} windows, {entry['events']} events")
        for m in MODELS:
            v = entry[m]
            print(f"  {m:10s} exp/obs {v['expected_over_observed']:.2f} mean {v['mean_only_gain']:+.3f} | log vs both "
                  f"{v['log_gain_vs_both']:+.3f} vs wide {v['log_gain_vs_wide']:+.3f} {v['log_gain_vs_wide_interval']} "
                  f"seq {v['log_gain_vs_wide_sequence_years']:+.3f} | crps {v['crps_mean']} above {v['above_95_range']} "
                  f"below {v['below_95_range']} busy {v['above_95_range_busy']} cap {v.get('capped_draws', '')}")


if __name__ == "__main__":
    main()
