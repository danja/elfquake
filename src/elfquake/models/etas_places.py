"""Older earthquakes used only to place the ETAS background (docs/etas-places.md).

    python -m elfquake.models.etas_places --events <csv> --counts <a.npz ...> --chances <y.npz ...> --out <report.json>

The live model `both` learns everything from events since May 2005. Here its background map
is partly replaced by M3+ sequence starts, which can go back to 1985. The rate of the
background, the triggering and all other settings stay as fitted. Only the places change.

* `both`: the live model.
* `placed`: a share of the background follows M3+ starts from 1985 to the end of the year
  before, smoothed by 20 km, with 1% spread evenly.
* `recent`: the same with starts from May 2005 only. It shows whether a gain comes from the
  older years or from giving larger earthquakes more weight.

The share is 0, 0.25, 0.5 or 0.75: the best on daily M2.5+ counts of earlier test years, and
0.5 in the first. Scores are those of the live series: negative binomial, shape 0.1.

Fixed before scoring. `placed` passes only if, against `both` for 2009 to 2026,
1. its weekly M4+ gain per event has a 95% interval above zero (resampling 30-day blocks);
2. that gain is above zero in 2009 to 2016 and in 2017 to 2026;
3. its daily M2.5+ gain and its gain in the chance of another M4+ (1 and 7 days) are not
   below zero.
The older years matter only if `placed` over `recent` also has a weekly M4+ interval above zero.
The idea came from a map comparison on these same years (finding 152), so a pass is not
independent evidence. It would justify a new live series, not a change to the present one.

Outcome: failed. The rule set the share to 0 from 2011. `fixed_shares` was added afterwards
and is not part of the test. It holds the share fixed in every year.
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path

import numpy as np

from elfquake.models.etas import cell_indices, days_since
from elfquake.models.etas_dense import block_interval
from elfquake.models.etas_depth import read_sets
from elfquake.models.etas_live import WIDE_SHAPE
from elfquake.models.etas_long import load_catalog
from elfquake.models.etas_neural import cell_log_score
from elfquake.models.etas_rolling import M0, START, caught
from elfquake.models.etas_sequences import HORIZON, WEEK, expected
from elfquake.models.etas_shock_chance import (
    EARLY, SHRINKAGE, averaged_chance, geometry, interval, local_expected, log_score, prepared, sequences,
)
from elfquake.models.start_places import SMALL, smooth, start_flags

SMOOTH_KM, EVEN = 20.0, 0.01
SHARES = (0.0, 0.25, 0.5, 0.75)
FIRST_SHARE = 0.5
BLOCK_DAYS = 30
MINIMUM = 40
HALVES = {"2009-2016": (2009, 2016), "2017-2026": (2017, 2026)}
SINCE = {"placed": EARLY, "recent": START}


def place_layers(events_csv, years):
    """{model: {year: share of each cell}} from M3+ starts before each year."""
    region, projection, grid, _ = geometry()
    t, lat, lon, magnitudes = load_catalog(events_csv, magnitude_min=M0, start_utc=EARLY)
    keep = cell_indices(lat, lon, region) >= 0
    t, magnitudes = t[keep], magnitudes[keep]
    x, y = projection.xy(lat[keep], lon[keep])
    first = start_flags(t, x, y, magnitudes, SMALL)
    out = {}
    for model, since in SINCE.items():
        low = float(days_since(EARLY, [since])[0])
        out[model] = {}
        for k in years:
            use = first & (t >= low) & (t < float(days_since(EARLY, [f"{k}-01-01T00:00:00Z"])[0]))
            out[model][int(k)] = (1 - EVEN) * smooth(grid, x[use], y[use], SMOOTH_KM) + EVEN / grid.active.sum()
    return out


def replaced(data, layer, share, horizon, touching):
    """The stored forecast with `share[year]` of its background moved to `layer[year]`."""
    old, new = data["missing_background"], data["missing_background"].copy()
    for k, a in share.items():
        use = data["year"] == k
        new[use] = (1 - a) * old[use] + a * old[use].sum(axis=1, keepdims=True) * layer[k]
    return {**data, "missing_background": new, "missing_week": data["missing_week"] + WEEK / horizon * (new - old) @ touching}


def choose_shares(daily, layer, touching):
    """For each year, the share with the best daily M2.5+ score over earlier test years."""
    years = [int(k) for k in np.unique(daily["year"])]
    shape = WIDE_SHAPE[1]["both"]
    value = np.array([[cell_log_score(daily["all"], expected(replaced(daily, layer, dict.fromkeys(years, a), 1, touching), "missing", SHRINKAGE), shape)
                       .sum(axis=1)[daily["year"] == k].sum() for a in SHARES] for k in years])
    before = np.cumsum(value, axis=0) - value
    return {k: FIRST_SHARE if i == 0 else SHARES[int(before[i].argmax())] for i, k in enumerate(years)}


def compare(name, means, data):
    """Gains per event between the models on the same windows."""
    shape, year, out = WIDE_SHAPE[HORIZON[name]]["both"], data["year"], {}
    for target, key, scale in (("M2.5+", "all", 1.0), ("M4+", "large", data["fraction"][:, None])):
        observed = data[key]
        events = observed.sum(axis=1)
        value = {m: cell_log_score(observed, v * scale, shape).sum(axis=1) for m, v in means.items()}
        entry = {"windows": len(events), "events": int(events.sum()),
                 "caught_in_top_5_percent": {m: round(caught(observed, v, 0.05), 3) for m, v in means.items()},
                 "expected_over_observed": {m: round(float((v * scale).sum() / events.sum()), 3) for m, v in means.items()}}
        for a, b in (("placed", "both"), ("recent", "both"), ("placed", "recent")):
            change = value[a] - value[b]
            rate = lambda use: round(float(change[use].sum() / max(events[use].sum(), 1)), 5)
            entry[f"{a} over {b}"] = {
                "gain_per_event": rate(np.ones(len(events), bool)), "interval": block_interval(change, events, BLOCK_DAYS // HORIZON[name]),
                **{k: rate((year >= low) & (year <= high)) for k, (low, high) in HALVES.items()},
                "years_better": int(sum(change[year == k].sum() > 0 for k in np.unique(year)))}
        out[target] = entry
    return out


def compare_chances(events_csv, stores, layers, shares, touching):
    """Gain in the chance of another M4+ from 2009, with earlier windows left as they were."""
    out = {}
    for horizon, (data, found, mean) in prepared(events_csv, stores).items():
        anchors, outcome, means = data["anchor"], found["M4+"], {"both": mean["M4+"]}
        for model in SINCE:
            new = replaced(data, layers[model], shares[model], horizon, touching)
            means[model] = local_expected(new, found["cell"], touching)["M4+"]
        use = np.flatnonzero(data["year"] >= 2009)
        value = {m: [] for m in means}
        for i in use:
            closed = anchors + horizon <= anchors[i]
            if closed.sum() < MINIMUM:
                raise ValueError("too few closed windows")
            for m, v in means.items():
                value[m].append(float(log_score(averaged_chance(v[closed], outcome[closed], v[i]), outcome[i])))
        value = {m: np.array(v) for m, v in value.items()}
        label = np.unique(sequences(anchors, found["x"], found["y"])[use], return_inverse=True)[1]
        out[f"{horizon}d"] = {"windows": len(use), **{f"{a} over {b}": {"gain_per_window": round(float((value[a] - value[b]).mean()), 5),
                                                                        "interval": interval(value[a] - value[b], label)}
                                                      for a, b in (("placed", "both"), ("recent", "both"), ("placed", "recent"))}}
    return out


def fixed_shares(data, layers, touching):
    """Chosen after scoring: weekly gain over `both` with one share for all years."""
    part, out = data["weekly"], {}
    shape, scale, year = WIDE_SHAPE[7]["both"], part["fraction"][:, None], part["year"]
    base = expected(part, "missing", SHRINKAGE)
    for model in SINCE:
        for a in SHARES[1:]:
            mean = expected(replaced(part, layers[model], dict.fromkeys(layers[model], a), 7, touching), "missing", SHRINKAGE)
            for target, key, factor in (("M2.5+", "all", 1.0), ("M4+", "large", scale), ("M4+ starts", "isolated", scale)):
                events = part[key].sum(axis=1)
                if target == "M4+ starts":           # where they fall, given that one occurs
                    change = (part[key] * np.log(mean / base * (base.sum(axis=1) / mean.sum(axis=1))[:, None])).sum(axis=1)
                else:
                    change = (cell_log_score(part[key], mean * factor, shape) - cell_log_score(part[key], base * factor, shape)).sum(axis=1)
                out[f"{model}, {a:.0%}, {target}"] = {
                    "events": int(events.sum()), "gain_per_event": round(float(change.sum() / events.sum()), 5),
                    "interval": block_interval(change, events, BLOCK_DAYS // 7),
                    **{k: round(float(change[(year >= low) & (year <= high)].sum() / events[(year >= low) & (year <= high)].sum()), 5)
                       for k, (low, high) in HALVES.items()}}
    return out


def score(events_csv, count_stores, chance_stores):
    touching = geometry()[3].astype(float)
    data = read_sets(count_stores, ("daily", "weekly"))
    layers = place_layers(events_csv, np.unique(data["daily"]["year"]))
    shares = {m: choose_shares(data["daily"], layers[m], touching) for m in SINCE}
    report = {"shares": shares}
    for name, part in data.items():
        means = {"both": expected(part, "missing", SHRINKAGE),
                 **{m: expected(replaced(part, layers[m], shares[m], HORIZON[name], touching), "missing", SHRINKAGE) for m in SINCE}}
        report[name] = compare(name, means, part)
    report["chance"] = compare_chances(events_csv, chance_stores, layers, shares, touching)
    report["fixed_shares"] = fixed_shares(data, layers, touching)
    main, daily = report["weekly"]["M4+"]["placed over both"], report["daily"]["M2.5+"]["placed over both"]
    checks = {"weekly_m4_interval_above_zero": main["interval"][0] > 0, "better_in_both_halves": all(main[k] > 0 for k in HALVES),
              "daily_not_worse": daily["gain_per_event"] >= 0,
              "chances_not_worse": all(v["placed over both"]["gain_per_window"] >= 0 for v in report["chance"].values())}
    report["pass"] = {**checks, "all": all(checks.values()),
                      "older_years_matter": report["weekly"]["M4+"]["placed over recent"]["interval"][0] > 0}
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--events", type=Path, required=True)
    parser.add_argument("--counts", type=Path, nargs="+", required=True)
    parser.add_argument("--chances", type=Path, nargs="+", required=True)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    report = score(args.events, args.counts, args.chances)
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    for name in ("daily", "weekly"):
        for target, entry in report[name].items():
            print(name, target)
            for k, v in entry.items():
                print("   ", k, v)
    print("after the test, weekly gain over both with a fixed share")
    for k, v in report["fixed_shares"].items():
        print("   ", k, v)
    for name in ("shares", "chance", "pass"):
        print(name, json.dumps(report[name]))


if __name__ == "__main__":
    main()
