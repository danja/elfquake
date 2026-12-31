"""ETAS in which deep earthquakes trigger less (docs/etas-ideas.md).

    python -m elfquake.models.etas_depth factor --events <csv> --out <factor.json>
    python -m elfquake.models.etas_depth run --years 2009 2010 --events <csv> --factor <factor.json> --starts <...> --store <a.npz>
    python -m elfquake.models.etas_depth score --events <csv> --stores <depth...> --counts <a.npz ...> --chances <y.npz ...> --out <report.json>

The corrected model `both` treats every earthquake as an equal trigger for its magnitude.
Here the triggering of an earthquake at 70 km or deeper is multiplied by one factor and
the model is refitted. 70 km is the usual upper limit of intermediate-depth earthquakes.

Fixed before scoring. The factor is the one with the highest likelihood on events before
2009 and is held for every test year. Both models use the frozen live scoring: negative
binomial per cell with shape 0.1. `depth` passes only if
1. its daily M2.5+ gain over `both`, 2009 to 2026, has a 95% interval above zero
   (resampling 30-day blocks);
2. that gain is above zero in at least 12 of the 18 years;
3. its weekly M4+ gain and its gain in the chance of another M4+ (1 and 7 days,
   `etas_shock_chance`) are not below zero.
Counts of aftershocks by depth over all years were seen before this was fixed. They show
none after M4+ earthquakes deeper than 150 km, so the direction was known.

Outcome: factor 0. Conditions 1 and 2 were met, 3 was not (1-day chance). Not adopted.
"""

from __future__ import annotations

import argparse
import csv
import json
from pathlib import Path

import numpy as np

from elfquake.features.common import parse_utc
from elfquake.models.etas import cell_indices, days_since
from elfquake.models.etas_dense import block_interval
from elfquake.models.etas_live import WIDE_SHAPE
from elfquake.models.etas_long import fit_etas_sparse, load_catalog
from elfquake.models.etas_neural import cell_log_score
from elfquake.models.etas_rolling import BURN_IN_DAYS, M0, START
from elfquake.models.etas_sequences import (
    CATALOG_MIN, HORIZON, SETS, blackouts, expected, fit_detection, missing_events, run, shock_threshold,
)
from elfquake.models.etas_shock_chance import (
    EARLY, ERAS, all_large, averaged_chance, geometry, interval, load, local_expected, log_score, prepared, sequences,
)

DEEP_KM = 70.0
FACTORS = (0.0, 0.03, 0.1, 0.3, 1.0)
FACTOR_END = "2009-01-01T00:00:00Z"
BLOCK_DAYS = 30
YEARS_NEEDED = 12
SHRINKAGE = 1.0


def load_depths(path, magnitude_min, since):
    """Depth of each event of `load_catalog`, in the same order."""
    origin, rows = parse_utc(since), []
    with Path(path).open(newline="", encoding="utf-8") as handle:
        for row in csv.DictReader(handle):
            if row["event_type"] != "earthquake" or not row["magnitude"]:
                continue
            days, size = (parse_utc(row["event_time_utc"]) - origin).total_seconds() / 86400, float(row["magnitude"])
            if days >= 0 and size >= magnitude_min - 1e-9:
                rows.append((days, float(row["latitude"]), float(row["longitude"]), size, float(row["depth_km"] or 0)))
    return np.array(sorted(rows)).T


def weaken(deep, factor, magnitudes, missing):
    """`missing` changed so that deep events trigger `factor` times as much.

    The model adds count * exp(alpha * excess) to exp(alpha * (m - M0)), so a negative
    count at the event's own excess takes that share away. Deep events then stand for no
    unrecorded ones. Also returns magnitudes that carry the factor, for the cascade.
    """
    count = np.where(deep, factor - 1.0, missing[0])
    excess = np.where(deep, magnitudes - M0, missing[1])

    def effective(alpha):
        with np.errstate(divide="ignore"):
            return np.where(deep, magnitudes + np.log(factor) / alpha, magnitudes)
    return (count, excess), effective


def deep_events(events_csv, since):
    """Deep flags for the M0+ events that `etas_sequences.run` uses."""
    region = geometry()[0]
    t, lat, lon, mag, depth = load_depths(events_csv, CATALOG_MIN, since)
    if not np.array_equal(np.stack([t, lat, lon, mag]), load_catalog(events_csv, magnitude_min=CATALOG_MIN, start_utc=since)):
        raise ValueError("depths are not aligned with the catalog")
    return (depth >= DEEP_KM)[(cell_indices(lat, lon, region) >= 0) & (mag >= M0 - 1e-9)]


def choose_factor(events_csv, device="auto"):
    """Training log-likelihood of each factor on events before 2009."""
    region, projection, _, _ = geometry()
    t, lat, lon, mag = load_catalog(events_csv, magnitude_min=CATALOG_MIN, start_utc=START)
    end = float(days_since(START, [FACTOR_END])[0])
    keep = (cell_indices(lat, lon, region) >= 0) & (t < end)
    t, lat, lon, mag = (v[keep] for v in (t, lat, lon, mag))
    x, y = projection.xy(lat, lon)
    curve, main = fit_detection(t, x, y, mag), mag >= M0 - 1e-9
    t, lat, lon, mag, x, y = (v[main] for v in (t, lat, lon, mag, x, y))
    deep = deep_events(events_csv, START)[:len(t)]
    missing = missing_events(shock_threshold(t, x, y, mag, curve), curve)
    out, start = [], None
    for factor in reversed(FACTORS):
        model = fit_etas_sparse(times=t, latitudes=lat, longitudes=lon, magnitudes=mag, m0=M0, fit_start=BURN_IN_DAYS, fit_end=end,
                                projection=projection, device=device, start=start,
                                missing=weaken(deep, factor, mag, missing)[0], excluded=blackouts(t, mag, curve))
        start = model.params
        out.append({"factor": factor, "log_likelihood": round(model.log_likelihood, 3), "parameters": model.params})
        print(factor, round(model.log_likelihood, 2), flush=True)
    best = max(out, key=lambda v: v["log_likelihood"])
    return {"deep_km": DEEP_KM, "events": len(t), "deep_events": int(deep.sum()), "factor": best["factor"], "tried": out}


def read_sets(paths, names):
    stores = [np.load(p) for p in paths]
    out = {}
    for name in names:
        have = sorted((s for s in stores if f"{name}/anchor" in s.files), key=lambda s: s[f"{name}/anchor"][0])
        keys = set.intersection(*({k for k in s.files if k.startswith(name + "/")} for s in have))
        out[name] = {k.split("/")[1]: np.concatenate([s[k] for s in have]) for k in keys}
    return out


def compare_counts(name, ours, theirs):
    """Wide log score of `depth` against `both` on the same windows."""
    if not (np.allclose(ours["anchor"], theirs["anchor"]) and np.array_equal(ours["all"], theirs["all"])):
        raise ValueError("the stores hold different windows")
    shape, year, out = WIDE_SHAPE[HORIZON[name]]["both"], ours["year"], {}
    a, b = expected(ours, "depth", SHRINKAGE), expected(theirs, "missing", SHRINKAGE)
    for target, key, scale in (("M2.5+", "all", 1.0), ("M4+", "large", ours["fraction"][:, None])):
        observed = ours[key]
        cell = cell_log_score(observed, a * scale, shape) - cell_log_score(observed, b * scale, shape)
        change, events = cell.sum(axis=1), observed.sum(axis=1)
        years = {int(k): round(float(change[year == k].sum() / max(events[year == k].sum(), 1)), 5) for k in np.unique(year)}
        out[target] = {"windows": len(change), "events": int(events.sum()), "gain_per_event": round(float(change.sum() / events.sum()), 5),
                       "interval": block_interval(change, events, max(1, BLOCK_DAYS // HORIZON[name])),
                       "years_better": sum(v > 0 for v in years.values()), "by_year": years,
                       "expected_over_observed": {m: round(float((v * scale).sum() / events.sum()), 3) for m, v in (("depth", a), ("both", b))}}
    return out


def compare_chances(events_csv, depth_stores, chance_stores, deep_by_window):
    out, touching = {}, geometry()[3]
    for horizon, (data, found, mean) in prepared(events_csv, chance_stores).items():
        ours = load(depth_stores, f"shock_{horizon}d")
        if not np.allclose(ours["anchor"], data["anchor"]):
            raise ValueError("the stores hold different windows")
        new = local_expected({**ours, **{f"missing_{k}": ours[f"depth_{k}"] for k in ("background", "ahead", "week", "cascade")}},
                             found["cell"], touching)["M4+"]
        outcome, anchors = found["M4+"], data["anchor"]
        chance = np.full((2, len(anchors)), np.nan)
        for i, a in enumerate(anchors):
            closed = anchors + horizon <= a
            if closed.sum() >= 40:
                chance[:, i] = [averaged_chance(m[closed], outcome[closed], m[i]) for m in (new, mean["M4+"])]
        ok = np.isfinite(chance[0])
        gain = (log_score(chance[0], outcome) - log_score(chance[1], outcome))[ok]
        label = np.unique(sequences(anchors, found["x"], found["y"])[ok], return_inverse=True)[1]
        deep, year = deep_by_window(anchors)[ok], data["year"][ok]
        entry = {"windows": int(ok.sum()), "gain_per_window": round(float(gain.mean()), 5), "interval": interval(gain, label),
                 "by_era": {k: round(float(gain[(year >= a) & (year <= b)].mean()), 5) for k, (a, b) in ERAS.items()}}
        for kind, use in (("deep", deep), ("shallower", ~deep)):
            entry[kind] = {"windows": int(use.sum()), "yes": int(outcome[ok][use].sum()),
                           **{f"expected_{m}": round(float(chance[j][ok][use].sum()), 2) for j, m in enumerate(("depth", "both"))},
                           "gain_per_window": round(float(gain[use].mean()), 5)}
        out[f"{horizon}d"] = entry
    return out


def score(events_csv, depth_stores, count_stores, chance_stores):
    recent = [p for p in depth_stores if str(np.load(p)["since"]) == START]
    ours, theirs = read_sets(recent, ("daily", "weekly")), read_sets(count_stores, ("daily", "weekly"))
    report = {name: compare_counts(name, ours[name], theirs[name]) for name in ours}
    t, *_, depth = load_depths(events_csv, M0, EARLY)
    report["chance"] = compare_chances(events_csv, depth_stores, chance_stores, lambda anchors: np.array(
        [depth[np.argmin(np.abs(t + 0.125 - a))] >= DEEP_KM for a in anchors]))
    daily, weekly = report["daily"]["M2.5+"], report["weekly"]["M4+"]
    checks = {"daily_interval_above_zero": daily["interval"][0] > 0, "enough_years_better": daily["years_better"] >= YEARS_NEEDED,
              "weekly_m4_not_worse": weekly["gain_per_event"] >= 0,
              "chances_not_worse": all(v["gain_per_window"] >= 0 for v in report["chance"].values())}
    report["pass"] = {**checks, "all": all(checks.values())}
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    commands = parser.add_subparsers(dest="command", required=True)
    pick = commands.add_parser("factor")
    build = commands.add_parser("run")
    test = commands.add_parser("score")
    for command in (pick, build, test):
        command.add_argument("--events", type=Path, required=True)
    for command in (pick, build):
        command.add_argument("--device", default="auto")
    for command in (pick, test):
        command.add_argument("--out", type=Path, required=True)
    build.add_argument("--years", type=int, nargs=2, required=True)
    build.add_argument("--data-end", default="2026-12-30T00:00:00Z")
    build.add_argument("--factor", type=Path, required=True)
    build.add_argument("--starts", type=Path, required=True, help="JSON of year -> parameters of `both`, to start the search from")
    build.add_argument("--store", type=Path, required=True)
    for name in ("stores", "counts", "chances"):
        test.add_argument(f"--{name}", type=Path, nargs="+", required=True)
    args = parser.parse_args()
    if args.command == "factor":
        result = choose_factor(args.events, args.device)
    elif args.command == "score":
        result = score(args.events, args.stores, args.counts, args.chances)
    else:
        since = EARLY if args.years[0] < 2009 else START
        if args.years[0] < 2009 <= args.years[1]:
            raise SystemExit("run years before and from 2009 apart: they use different catalog starts")
        factor, deep = json.loads(args.factor.read_text())["factor"], deep_events(args.events, since)
        starts = {int(k): v for k, v in json.loads(args.starts.read_text()).items()}
        store, _ = run(args.events, *args.years, args.data_end, args.device, starts, since=since,
                       sets=SETS if since == START else ("shock_1d", "shock_7d"), choose=all_large,
                       variant=("depth", lambda year, mag, missing: weaken(deep, factor, mag, missing)))
        args.store.parent.mkdir(parents=True, exist_ok=True)
        np.savez_compressed(args.store, since=since, **store)
        return
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({k: v for k, v in result.items() if k != "tried"}, indent=1))


if __name__ == "__main__":
    main()
