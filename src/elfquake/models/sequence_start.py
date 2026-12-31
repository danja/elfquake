"""At the start of a sequence, will something as large or larger follow? (docs/sequence-start.md)

    python -m elfquake.models.sequence_start run --years 2009 2009 --events <csv> --starts <starts.json> --store <y2009.npz>
    python -m elfquake.models.sequence_start score --events <csv> --stores <y*.npz> --out <report.json>

A start is an M3+ in a scored 0.5 degree cell, with no M3+ in that cell or a cell touching
it in the 30 days before. The forecast is issued 3 hours later and covers 7 days. The
outcome is at least one earthquake nearby that is as large as the largest one so far.

* `rate`: share of earlier starts with a yes.
* `activity`: logistic in the largest magnitude so far and the number of M2.5+ events nearby in 7 days.
* `etas`: count of such earthquakes expected by the corrected ETAS model, turned into a
  chance as in `etas_shock_chance`.
* `context`: logistic in the inputs of `activity`, the log of the ETAS count, the number of
  M2+ events nearby in the 30 days before the start, the share of earlier starts within
  75 km with a yes, and whether the start is 70 km deep or more.
* `early`: `context` plus five numbers from the first 3 hours: M2.0 to 2.4 events, M2+ events
  in the second half against the first, magnitude gap between the two largest, hours since
  the latest event, and whether something larger than the opening earthquake has occurred.

Every forecast learns only from starts whose window had closed. Fixed before scoring, after
seeing only the number of starts and outcomes:
A. The first hours add information if the gain in log score of `early` over `context` has a
   95% interval above zero (resampling sequences) and is above zero in both eras.
B. `early` is a better forecast if its gains over `activity` and over `etas` both have an
   interval above zero, and expected over observed is 0.75 to 1.33 in both eras.

Outcome: neither was met. `follow_up` was added afterwards and is not part of the test.
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path

import numpy as np

from elfquake.models.etas import cell_indices, days_since
from elfquake.models.etas_depth import DEEP_KM, load_depths
from elfquake.models.etas_rolling import M0, START, TARGET_LARGE
from elfquake.models.etas_sequences import CATALOG_MIN, ISSUE_DELAY, WEEK, expected, run
from elfquake.models.etas_shock_chance import (
    CALIBRATION, EARLY, ERAS, SHRINKAGE, apply_logistic, fit_logistic, geometry, grid_chance, interval, load, log_score, sequences,
)

OPENER = 3.0
QUIET_DAYS = 30.0
HORIZON = 7
PLACE_KM, PLACE_PRIOR = 75.0, 5.0
MINIMUM = 100                                # closed windows needed before the first forecast
ACTIVITY, CONTEXT = 2, 6                     # leading feature columns that each model uses
RELAXED, SHUFFLES = 1e3, 499                 # makes the ridge negligible; shuffles for the follow-up
MODELS = ("rate", "activity", "etas", "context", "early")
BANDS = (0, 0.03, 0.06, 0.1, 0.2, 0.4, 1.0)
FEATURES = ("largest", "log_count_7d", "log_etas", "log_before_30d", "place_share", "deep",
            "log_small_3h", "late_against_early", "gap", "hours_since_last", "opener_exceeded")


def starts(t, magnitudes, cells, touching):
    """Indices of M3+ events in scored cells with no M3+ nearby in the 30 days before."""
    large = np.flatnonzero((magnitudes >= OPENER - 1e-9) & (cells >= 0))
    keep = []
    for k, i in enumerate(large):
        past = large[:k][(t[large[:k]] >= t[i] - QUIET_DAYS)]
        if not touching[cells[i]][cells[past]].any():
            keep.append(i)
    return np.array(keep, dtype=int)


def describe(anchors, catalog, touching):
    """Outcome and catalog features of each start. Only the outcome uses events after issue."""
    t, x, y, cells, magnitudes, depth = catalog
    out = {k: [] for k in ("x", "y", "cell", "yes", "largest", "features")}
    for a in anchors:
        opens = np.flatnonzero((np.abs(t + ISSUE_DELAY - a) < 1e-6) & (magnitudes >= OPENER - 1e-9) & (cells >= 0))
        if len(opens) != 1:
            raise ValueError("a window has no single matching earthquake in the catalog")
        i = opens[0]
        near = (cells >= 0) & touching[cells[i]][cells]
        hours = near & (t >= t[i]) & (t < a)
        sizes = np.sort(magnitudes[hours])[::-1]
        largest = sizes[0]
        after = near & (t > t[i]) & (t < a)
        half = t[i] + ISSUE_DELAY / 2
        out["x"].append(x[i])
        out["y"].append(y[i])
        out["cell"].append(cells[i])
        out["largest"].append(largest)
        out["yes"].append((magnitudes[near & (t >= a) & (t < a + HORIZON)] >= largest - 1e-9).any())
        out["features"].append((
            largest, np.log((near & (t >= a - WEEK) & (t < a) & (magnitudes >= M0 - 1e-9)).sum()), np.nan,
            np.log1p((near & (t >= t[i] - QUIET_DAYS) & (t < t[i])).sum()), np.nan, float(depth[i] >= DEEP_KM),
            np.log1p((after & (magnitudes < M0 - 1e-9)).sum()),
            np.log1p((after & (t >= half)).sum()) - np.log1p((after & (t < half)).sum()),
            largest - (sizes[1] if len(sizes) > 1 else CATALOG_MIN), 24 * (a - t[hours].max()), float(largest > magnitudes[i] + 1e-9)))
    return {k: np.array(v) for k, v in out.items()}


def etas_mean(data, cell, largest, touching):
    """Expected nearby events as large as the largest so far, from the per-cell forecast."""
    total = (expected(data, "missing", SHRINKAGE) * touching[cell]).sum(axis=1)
    b = -np.log10(data["fraction"]) / (TARGET_LARGE - M0)
    return total * 10 ** (-b * (largest - M0))


def place_share(anchors, x, y, yes):
    """Share of earlier closed starts within 75 km with a yes, drawn towards the overall share."""
    out = np.zeros(len(anchors))
    for i, a in enumerate(anchors):
        closed = anchors + HORIZON <= a
        overall = (yes[closed].sum() + 0.5) / (closed.sum() + 1)
        near = closed & (np.hypot(x - x[i], y - y[i]) <= PLACE_KM)
        out[i] = np.log((yes[near].sum() + PLACE_PRIOR * overall) / (near.sum() + PLACE_PRIOR))
    return out


def rolling(anchors, yes, features, mean):
    out = {m: np.full(len(anchors), np.nan) for m in MODELS}
    p = np.clip(grid_chance(mean), 1e-12, 1 - 1e-12)
    support = np.cumsum(np.where(yes, np.log(p), np.log1p(-p)), axis=2)
    for i, a in enumerate(anchors):
        n = int(np.searchsorted(anchors + HORIZON, a, side="right"))
        if n < MINIMUM:
            continue
        past = yes[:n].astype(float)
        out["rate"][i] = (past.sum() + 0.5) / (n + 1)
        weight = np.exp(support[:, :, n - 1] - support[:, :, n - 1].max())
        out["etas"][i] = (weight * p[:, :, i]).sum() / weight.sum()
        for model, use in (("activity", ACTIVITY), ("context", CONTEXT), ("early", features.shape[1])):
            out[model][i] = apply_logistic(fit_logistic(features[:n, :use], past), features[i, :use])
    return out


def compare(chance, yes, label, year):
    value = {m: log_score(p, yes) for m, p in chance.items()}
    parts = {k: (year >= a) & (year <= b) for k, (a, b) in ERAS.items()}
    out = {"starts": len(yes), "yes": int(yes.sum()), "sequences": len(np.unique(label)),
           "sequences_with_yes": len(np.unique(label[yes])), "models": {}, "gain": {}}
    for m, p in chance.items():
        order, bands = np.argsort(-p, kind="stable"), []
        for low, high in zip(BANDS, BANDS[1:]):
            use = (p >= low) & (p < high)
            if use.any():
                bands.append({"band": [low, high], "starts": int(use.sum()), "mean_chance": round(float(p[use].mean()), 3),
                              "observed": round(float(yes[use].mean()), 3)})
        out["models"][m] = {
            "log_score": round(float(value[m].mean()), 5),
            "expected_over_observed": {k: round(float(p[u].sum() / max(yes[u].sum(), 1)), 3) for k, u in parts.items()},
            "yes_in_top_tenth": round(float(yes[order[:len(yes) // 10]].sum() / yes.sum()), 3), "bands": bands}
    for a, b in (("early", "context"), ("early", "activity"), ("early", "etas"), ("early", "rate"),
                 ("context", "activity"), ("context", "etas"), ("etas", "activity"), ("activity", "rate")):
        gain = value[a] - value[b]
        out["gain"][f"{a} over {b}"] = {"mean": round(float(gain.mean()), 5), "interval": interval(gain, label),
                                        **{k: round(float(gain[u].mean()), 5) for k, u in parts.items()}}
    return out


def passes(entry):
    gain, ratio = entry["gain"], entry["models"]["early"]["expected_over_observed"]
    first = gain["early over context"]
    return {"A_first_hours_add": first["interval"][0] > 0 and all(first[k] > 0 for k in ERAS),
            "B_better_forecast": all(gain[f"early over {m}"]["interval"][0] > 0 for m in ("activity", "etas"))
            and all(CALIBRATION[0] <= ratio[k] <= CALIBRATION[1] for k in ERAS)}


def log_likelihood(features, yes):
    """In-sample fit of a barely penalised logistic, scaled as in `fit_logistic`."""
    centre, spread, beta = fit_logistic(features, yes.astype(float), RELAXED * np.ones(len(yes)))
    p = 1 / (1 + np.exp(-(np.c_[np.ones(len(yes)), (features - centre) / spread] @ beta)))
    return float(np.where(yes, np.log(p), np.log1p(-p)).sum())


def follow_up(anchors, found, label, year, chance):
    """Checks chosen after scoring: is a real signal hidden by the cost of fitting more inputs?"""
    features, yes = found["features"], found["yes"]
    ok, out = np.isfinite(chance["early"]), {"in_sample": {}, "etas_plus_one": {}, "etas_over_rate": {}, "by_small_events": []}
    rng = np.random.default_rng(5)
    for name, use in (("all", np.ones(len(yes), bool)), ("2009-2026", year >= 2009), ("largest M3.5+", features[:, 0] >= 3.5 - 1e-9)):
        f, o = features[use], yes[use]
        base = log_likelihood(f[:, :CONTEXT], o)
        real = 2 * (log_likelihood(f, o) - base)
        mixed = [2 * (log_likelihood(np.c_[f[:, :CONTEXT], f[rng.permutation(len(o)), CONTEXT:]], o) - base) for _ in range(SHUFFLES)]
        out["in_sample"][name] = {"starts": len(o), "yes": int(o.sum()), "first_hours_statistic": round(real, 2),
                                  "shuffled_95th": round(float(np.percentile(mixed, 95)), 2),
                                  "p": round((1 + sum(v >= real for v in mixed)) / (SHUFFLES + 1), 4)}
    planted = np.where(rng.random(len(yes)) < 0.35, yes, rng.random(len(yes)) < yes.mean()).astype(float)
    for name, column in (*((FEATURES[k], features[:, k]) for k in range(CONTEXT, features.shape[1])), ("planted signal", planted)):
        pair = np.c_[features[:, 2], column]
        gain = np.full(len(yes), np.nan)
        for i in np.flatnonzero(ok):
            n = int(np.searchsorted(anchors + HORIZON, anchors[i], side="right"))
            p, q = (apply_logistic(fit_logistic(v[:n], yes[:n].astype(float)), v[i]) for v in (pair, pair[:, :1]))
            gain[i] = float(log_score(p, yes[i]) - log_score(q, yes[i]))
        out["etas_plus_one"][name] = [round(float(gain[ok].mean()), 5), *interval(gain[ok], np.unique(label[ok], return_inverse=True)[1])]
    gain = (log_score(chance["etas"], yes) - log_score(chance["rate"], yes))
    parts = {"all": ok, **{k: ok & (year >= a) & (year <= b) for k, (a, b) in ERAS.items()}}
    for name, use in parts.items():
        out["etas_over_rate"][name] = [round(float(gain[use].mean()), 5), *interval(gain[use], np.unique(label[use], return_inverse=True)[1])]
    p = chance["etas"]
    out["etas_bands"] = [{"band": [a, b], "starts": int(u.sum()), "mean_chance": round(float(p[u].mean()), 3), "observed": round(float(yes[u].mean()), 3)}
                         for a, b in zip(BANDS, BANDS[1:]) for u in [ok & (p >= a) & (p < b)] if u.any()]
    small = np.rint(np.expm1(features[:, CONTEXT])).astype(int)
    for low, high in ((0, 0), (1, 2), (3, 5), (6, 999)):
        use = (small >= low) & (small <= high)
        out["by_small_events"].append({"small_events_3h": [low, high], "starts": int(use.sum()), "yes": int(yes[use].sum()),
                                       "observed": round(float(yes[use].mean()), 3), "etas_mean": round(float(p[use & ok].mean()), 3)})
    return out


def prepared(events_csv, stores):
    region, projection, grid, touching = geometry()
    t, lat, lon, magnitudes, depth = load_depths(events_csv, CATALOG_MIN, EARLY)
    keep = cell_indices(lat, lon, region) >= 0
    t, lat, lon, magnitudes, depth = (v[keep] for v in (t, lat, lon, magnitudes, depth))
    x, y = projection.xy(lat, lon)
    data = load(stores, "shock_7d")
    if (np.diff(data["anchor"]) < 0).any():
        raise ValueError("the stores are not in time order")
    found = describe(data["anchor"], (t, x, y, grid.index(x, y), magnitudes, depth), touching)
    mean = etas_mean(data, found["cell"], found["largest"], touching)
    found["features"][:, 2] = np.log(mean)
    found["features"][:, 4] = place_share(data["anchor"], found["x"], found["y"], found["yes"])
    return data, found, mean


def score(events_csv, stores):
    data, found, mean = prepared(events_csv, stores)
    label = sequences(data["anchor"], found["x"], found["y"])
    chance = rolling(data["anchor"], found["yes"], found["features"], mean)
    ok = np.isfinite(chance["early"])
    entry = compare({m: p[ok] for m, p in chance.items()}, found["yes"][ok], np.unique(label[ok], return_inverse=True)[1], data["year"][ok])
    entry["pass"] = passes(entry)
    entry["follow_up"] = follow_up(data["anchor"], found, label, data["year"], chance)
    entry["early_coefficients"] = dict(zip(FEATURES, np.round(fit_logistic(found["features"], found["yes"].astype(float))[2][1:], 3).tolist()))
    entry["rows"] = [{"anchor_days_since_1985": round(float(data["anchor"][i]), 4), "largest": float(found["largest"][i]),
                      "yes": bool(found["yes"][i]), **{m: round(float(chance[m][i]), 4) for m in MODELS}} for i in np.flatnonzero(ok)]
    return entry


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    commands = parser.add_subparsers(dest="command", required=True)
    build = commands.add_parser("run")
    build.add_argument("--years", type=int, nargs=2, required=True)
    build.add_argument("--starts", type=Path, required=True)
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
        since, touching = EARLY if args.years[0] < 2009 else START, geometry()[3]
        begin = {int(k): v for k, v in json.loads(args.starts.read_text()).items()}
        store, _ = run(args.events, *args.years, args.data_end, args.device, begin, since=since, sets=("shock_7d",),
                       choose=lambda t, magnitudes, cells: starts(t, magnitudes, cells, touching),
                       variant=("missing", lambda year, magnitudes, missing: (missing, None)))
        args.store.parent.mkdir(parents=True, exist_ok=True)
        np.savez_compressed(args.store, since=since, **store)
        return
    report = score(args.events, args.stores)
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print({k: report[k] for k in ("starts", "yes", "sequences", "sequences_with_yes", "pass", "early_coefficients")})
    for m, v in report["models"].items():
        print(f"  {m:9s} log {v['log_score']} exp/obs {v['expected_over_observed']} yes in top tenth {v['yes_in_top_tenth']}")
    for name, v in report["gain"].items():
        print(f"  {name:24s} {v}")
    for band in report["models"]["early"]["bands"]:
        print("   ", band)
    for name, v in report["follow_up"].items():
        print("  after the test:", name)
        for item in (v.items() if isinstance(v, dict) else v):
            print("   ", item)


if __name__ == "__main__":
    main()
