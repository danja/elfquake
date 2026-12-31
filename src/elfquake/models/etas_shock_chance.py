"""The chance of at least one more M4+ near an M4+ earthquake (docs/etas-shock-chance.md).

    python -m elfquake.models.etas_shock_chance run --years 1990 1997 --events <csv> --store <a.npz>
    python -m elfquake.models.etas_shock_chance score --events <csv> --stores <a.npz> ... --out <report.json>

Every M4+ in a scored cell opens a 1-day and a 7-day window 3 hours later. The outcome is
at least one M4+ in its 0.5 degree cell or a cell touching it. Four forecasts, each
learned only from windows closed at issue, every window counting equally:

* `rate`: share of earlier windows with another M4+.
* `size`: logistic in the magnitude of the earthquake that opened the window.
* `activity`: logistic in that magnitude, the largest nearby magnitude and the number of
  nearby M2.5+ events in the 7 days before issue.
* `etas`: the local count expected by `both`, turned into a chance with a negative
  binomial. Its multiplier and shape are averaged over a grid, weighted by how well each
  explains earlier outcomes.

Fixed before scoring: all of the above, the grids, and the pass mark. For each window
length `etas` passes only if, for M4+:
1. its gain in log score over `size` has a 95% interval above zero (resampling sequences);
2. its gain over `activity` is above zero in both eras, 1990 to 2008 and 2009 to 2026;
3. windows expected with an M4+ are within 0.75 to 1.33 times those observed, in both eras.
M5+ outcomes come from too few sequences to test, so they are only described.

Outcome: passed for 1 and 7 days. `follow_up` was added after that and is not part of the
test. It shows that the gain over `activity` comes from inside large sequences.
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path

import numpy as np

from elfquake.models.etas import Projection, cell_indices, days_since
from elfquake.models.etas_long import load_catalog
from elfquake.models.etas_rolling import M0, START, TARGET_LARGE, scoring_grid
from elfquake.models.etas_sequences import HORIZON, ISSUE_DELAY, SHOCK, WEEK, expected, neighbours, run
from elfquake.models.etas_shock_range import MULTIPLIERS, SHAPES
from elfquake.models.seismic_coverage import grids, italy_polygons

EARLY = "1985-01-01T00:00:00Z"               # catalog start for test years before 2009
SHRINKAGE = 1.0                              # the frozen live value
MINIMUM = 40                                 # closed windows needed before the first forecast
LINK_DAYS, LINK_KM = 90.0, 100.0             # windows closer than this share a sequence
RIDGE = 1.0
MODELS = ("rate", "size", "activity", "etas")
ERAS = {"1990-2008": (1990, 2008), "2009-2026": (2009, 2026)}
BANDS = (0, 0.05, 0.1, 0.2, 0.4, 0.6, 1.0)
CALIBRATION = (0.75, 1.33)


def all_large(t, magnitudes, cells):
    return np.flatnonzero((magnitudes >= TARGET_LARGE - 1e-9) & (cells >= 0))


def geometry():
    polygons = italy_polygons()
    region = grids(polygons)[1]
    projection = Projection(*np.mean(region, axis=0)[:2])
    grid = scoring_grid(projection, polygons)
    return region, projection, grid, neighbours(grid) > 0


def windows(anchors, horizon, catalog, touching):
    """Outcomes, simple features and place for each window. Features use events before issue."""
    t, x, y, cells, magnitudes = catalog
    opener = np.array([np.argmin(np.abs(t + ISSUE_DELAY - a)) for a in anchors])
    if np.abs(t[opener] + ISSUE_DELAY - anchors).max() > 1e-6:
        raise ValueError("a window has no matching earthquake in the catalog")
    out = {"x": x[opener], "y": y[opener], "cell": cells[opener], "M4+": [], "M5+": [], "features": []}
    for i, a in zip(opener, anchors):
        near = (cells >= 0) & touching[cells[i]][cells]
        ahead = magnitudes[near & (t >= a) & (t < a + horizon)]
        past = magnitudes[near & (t >= a - WEEK) & (t < a)]
        out["M4+"].append((ahead >= TARGET_LARGE - 1e-9).any())
        out["M5+"].append((ahead >= SHOCK - 1e-9).any())
        out["features"].append((magnitudes[i], past.max(), np.log(len(past))))
    return {k: np.array(v) for k, v in out.items()}


def local_expected(data, cell, touching):
    """Expected M4+ and M5+ near each shock, from the per-cell forecast of `both`."""
    total = (expected(data, "missing", SHRINKAGE) * touching[cell]).sum(axis=1)
    b = -np.log10(data["fraction"]) / (TARGET_LARGE - M0)
    return {"M4+": total * data["fraction"], "M5+": total * 10 ** (-b * (SHOCK - M0))}


def sequences(times, x, y):
    """Single-link groups in time and distance."""
    label = np.arange(len(times))
    for i in range(len(times)):
        near = (np.abs(times[:i] - times[i]) <= LINK_DAYS) & (np.hypot(x[:i] - x[i], y[:i] - y[i]) <= LINK_KM)
        joined = np.unique(label[:i][near])
        label[np.isin(label, joined)] = label[i]
    return np.unique(label, return_inverse=True)[1]


def fit_logistic(features, outcome, weight=None):
    """Ridge logistic fit as (centre, spread, coefficients). The intercept is not shrunk."""
    weight = np.ones(len(outcome)) if weight is None else weight
    centre, spread = features.mean(axis=0), np.maximum(features.std(axis=0), 1e-6)
    design = np.c_[np.ones(len(features)), (features - centre) / spread]
    penalty = RIDGE * np.diag(np.r_[1e-3, np.ones(features.shape[1])])
    beta = np.zeros(design.shape[1])
    for _ in range(50):
        p = 1 / (1 + np.exp(-np.clip(design @ beta, -30, 30)))
        step = np.linalg.solve((design.T * (weight * p * (1 - p))) @ design + penalty,
                               design.T @ (weight * (outcome - p)) - penalty @ beta)
        beta += step * min(1.0, 2 / max(np.abs(step).max(), 1e-12))
        if np.abs(step).max() < 1e-8:
            break
    return centre, spread, beta


def apply_logistic(fit, new):
    centre, spread, beta = fit
    return float(1 / (1 + np.exp(-np.clip(np.r_[1.0, (new - centre) / spread] @ beta, -30, 30))))


def logistic(features, outcome, new):
    return apply_logistic(fit_logistic(features, outcome), new)


def grid_chance(mean):
    """Chance of at least one event for each (multiplier, shape, window)."""
    r = SHAPES[None, :, None]
    return -np.expm1(-r * np.log1p(MULTIPLIERS[:, None, None] * np.asarray(mean) / r))


def grid_weight(mean, outcome, weight=1.0):
    """Weight of each (multiplier, shape) given earlier outcomes."""
    p = np.clip(grid_chance(mean), 1e-12, 1 - 1e-12)
    value = (np.where(outcome, np.log(p), np.log1p(-p)) * weight).sum(axis=2)
    share = np.exp(value - value.max())
    return share / share.sum()


def averaged_chance(mean, outcome, new):
    return float((grid_weight(mean, outcome) * grid_chance([new])[:, :, 0]).sum())


def rolling(anchors, horizon, outcome, features, mean):
    out = {m: np.full(len(anchors), np.nan) for m in MODELS}
    for i, a in enumerate(anchors):
        closed = anchors + horizon <= a
        if closed.sum() < MINIMUM:
            continue
        past = outcome[closed].astype(float)
        out["rate"][i] = (past.sum() + 0.5) / (len(past) + 1)
        out["size"][i] = logistic(features[closed][:, :1], past, features[i, :1])
        out["activity"][i] = logistic(features[closed], past, features[i])
        out["etas"][i] = averaged_chance(mean[closed], outcome[closed], mean[i])
    return out


def log_score(p, outcome):
    p = np.clip(p, 1e-4, 1 - 1e-4)
    return np.where(outcome, np.log(p), np.log1p(-p))


def interval(gain, label, seed=11, draws=4000, weight=None):
    """95% interval of the mean gain per window, resampling whole sequences."""
    weight = np.ones(len(gain)) if weight is None else weight
    total, size = np.bincount(label, gain * weight), np.bincount(label, weight)
    picks = np.random.default_rng(seed).integers(0, len(total), (draws, len(total)))
    return [round(float(v), 4) for v in np.percentile(total[picks].sum(axis=1) / size[picks].sum(axis=1), [2.5, 97.5])]


def compare(chance, outcome, label, year):
    value = {m: log_score(p, outcome) for m, p in chance.items()}
    out = {"windows": len(outcome), "sequences": len(np.unique(label)), "yes": int(outcome.sum()),
           "sequences_with_yes": len(np.unique(label[outcome])), "models": {}, "etas_gain_over": {}}
    parts = {k: (year >= a) & (year <= b) for k, (a, b) in ERAS.items()}
    for m, p in chance.items():
        bands = []
        for low, high in zip(BANDS, BANDS[1:]):
            use = (p >= low) & (p < high if high < 1 else p <= 1)
            if use.any():
                bands.append({"band": [low, high], "windows": int(use.sum()), "sequences": len(np.unique(label[use])),
                              "mean_chance": round(float(p[use].mean()), 3), "observed": round(float(outcome[use].mean()), 3)})
        out["models"][m] = {"log_score": round(float(value[m].mean()), 4), "brier": round(float(((p - outcome) ** 2).mean()), 4),
                            "expected_over_observed": {k: round(float(p[u].sum() / max(outcome[u].sum(), 1)), 3) for k, u in parts.items()},
                            "bands": bands}
    for m in MODELS[:-1]:
        gain = value["etas"] - value[m]
        out["etas_gain_over"][m] = {"mean": round(float(gain.mean()), 4), "interval": interval(gain, label),
                                    **{k: round(float(gain[u].mean()), 4) for k, u in parts.items()}}
    return out


def passes(entry):
    ratio = entry["models"]["etas"]["expected_over_observed"]
    gain = entry["etas_gain_over"]
    return {"interval_over_size_above_zero": gain["size"]["interval"][0] > 0,
            "beats_activity_in_both_eras": all(gain["activity"][k] > 0 for k in ERAS),
            "calibrated_in_both_eras": all(CALIBRATION[0] <= ratio[k] <= CALIBRATION[1] for k in ERAS)}


def follow_up(chance, outcome, label):
    """Checks chosen after the test was scored: does the gain rest on a few large sequences?"""
    size = np.bincount(label)
    largest = np.argsort(-size, kind="stable")[:3]
    first = np.r_[True, [label[i] not in label[:i] for i in range(1, len(label))]]
    out = {}
    for name, use, weight in (("each_sequence_counts_once", np.ones(len(label), bool), 1 / size[label]),
                              ("without_three_largest", ~np.isin(label, largest), np.ones(len(label))),
                              ("first_window", first, np.ones(len(label))), ("later_windows", ~first, np.ones(len(label)))):
        groups = np.unique(label[use], return_inverse=True)[1]
        entry = {"windows": int(use.sum()), "sequences": int(groups.max() + 1), "yes": int(outcome[use].sum()),
                 "expected": round(float(chance["etas"][use].sum()), 1)}
        for m in MODELS[:-1]:
            gain = (log_score(chance["etas"], outcome) - log_score(chance[m], outcome))[use]
            entry[f"gain_over_{m}"] = [round(float((gain * weight[use]).sum() / weight[use].sum()), 4),
                                       *interval(gain, groups, weight=weight[use])]
        out[name] = entry
    return out


def load(paths, name):
    """One time-ordered set from stores that count days from different starts."""
    parts = []
    for path in paths:
        store = np.load(path)
        shift = float(days_since(EARLY, [str(store["since"])])[0])
        data = {k.split("/")[1]: store[k] for k in store.files if k.startswith(name + "/")}
        parts.append({**data, "anchor": data["anchor"] + shift})
    parts.sort(key=lambda p: p["anchor"][0])
    return {k: np.concatenate([p[k] for p in parts]) for k in parts[0]}


def prepared(events_csv, stores):
    """Per window length: (stored data, outcomes and features, local expected counts)."""
    region, projection, grid, touching = geometry()
    t, lat, lon, magnitudes = load_catalog(events_csv, magnitude_min=M0, start_utc=EARLY)
    keep = cell_indices(lat, lon, region) >= 0
    t, lat, lon, magnitudes = (v[keep] for v in (t, lat, lon, magnitudes))
    x, y = projection.xy(lat, lon)
    catalog = (t, x, y, grid.index(x, y), magnitudes)
    out = {}
    for name in ("shock_1d", "shock_7d"):
        data = load(stores, name)
        found = windows(data["anchor"], HORIZON[name], catalog, touching)
        out[HORIZON[name]] = data, found, local_expected(data, found["cell"], touching)
    return out


def score(events_csv, stores):
    report = {}
    for horizon, (data, found, mean) in prepared(events_csv, stores).items():
        label = sequences(data["anchor"], found["x"], found["y"])
        for target in ("M4+", "M5+"):
            chance = rolling(data["anchor"], horizon, found[target], found["features"], mean[target])
            ok = np.isfinite(chance["etas"])
            entry = compare({m: p[ok] for m, p in chance.items()}, found[target][ok], label[ok], data["year"][ok])
            if target == "M4+":
                checks = passes(entry)
                entry["pass"] = {**checks, "all": all(checks.values())}
                entry["follow_up"] = follow_up({m: p[ok] for m, p in chance.items()}, found[target][ok],
                                               np.unique(label[ok], return_inverse=True)[1])
            entry["rows"] = [{"anchor_days_since_1985": round(float(data["anchor"][i]), 3), "sequence": int(label[i]),
                              "magnitude": float(found["features"][i][0]), "yes": bool(found[target][i]),
                              **{m: round(float(chance[m][i]), 4) for m in MODELS}} for i in np.flatnonzero(ok)]
            report[f"{horizon}d {target}"] = entry
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    commands = parser.add_subparsers(dest="command", required=True)
    build = commands.add_parser("run")
    build.add_argument("--years", type=int, nargs=2, required=True)
    build.add_argument("--data-end", default="2026-12-30T00:00:00Z")
    build.add_argument("--device", default="auto")
    build.add_argument("--store", type=Path, required=True)
    test = commands.add_parser("score")
    test.add_argument("--stores", type=Path, nargs="+", required=True)
    test.add_argument("--out", type=Path, required=True)
    for command in (build, test):
        command.add_argument("--events", type=Path, required=True)
    args = parser.parse_args()
    if args.command == "run":
        if args.years[0] < 2009 <= args.years[1]:
            raise SystemExit("run years before and from 2009 apart: they use different catalog starts")
        since = EARLY if args.years[0] < 2009 else START
        store, _ = run(args.events, *args.years, args.data_end, args.device, since=since,
                       sets=("shock_1d", "shock_7d"), choose=all_large)
        args.store.parent.mkdir(parents=True, exist_ok=True)
        np.savez_compressed(args.store, since=since, **store)
        return
    report = score(args.events, args.stores)
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    for name, entry in report.items():
        print(f"\n{name}: {entry['windows']} windows ({entry['yes']} yes), {entry['sequences']} sequences "
              f"({entry['sequences_with_yes']} with a yes)")
        for m, v in entry["models"].items():
            print(f"  {m:9s} log {v['log_score']} brier {v['brier']} exp/obs {v['expected_over_observed']}")
        for m, v in entry["etas_gain_over"].items():
            print(f"  etas over {m:9s} {v}")
        for band in entry["models"]["etas"]["bands"]:
            print("   ", band)
        print("  pass:", entry.get("pass", "not tested"))
        for name, v in entry.get("follow_up", {}).items():
            print(f"  after the test, {name}: {v}")


if __name__ == "__main__":
    main()
