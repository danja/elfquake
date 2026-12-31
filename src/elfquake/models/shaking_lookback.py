"""What acting on the weekly shaking chance would have meant (docs/shaking-lookback.md).

    python -m elfquake.models.shaking_lookback --inputs <weekly_shaking/y*.npz> --events <csv> --records <csv> --out <report.json>

Looks back at every known station-week of 2010 to 2025 with the chances of `weekly_shaking`,
corrected for deep earthquakes, each made from earlier years only. A place is flagged when its
chance is at or above a level. Two rules that need no model are flagged for comparison:

* `after an M4+`: one came within 50 km in the 7 days before the week.
* `recent`: the simple forecast of `weekly_shaking`, a fit to recent activity and history.

Fixed before running, but after seeing the bands of finding 154.
A. A level (1, 3, 10 or 30%) can be stated to people if, in 2010 to 2016 and in 2017 to 2025,
   shaking followed at least half as often as the mean chance of the flagged places, and the
   flagged places with shaking come from at least 5 half-years.
B. The model is worth using over the plain rule if, with the same number of flagged
   station-weeks, it catches more of the shaking than `after an M4+`, with a 95% interval above
   zero (resampling half-years) and more in both periods.
The rest is description: how the chance stood before each case of shaking, how much of it came
without any M4+ nearby in the 7 days before the earthquake itself, how strong it was, and the
value for someone who acts when the chance exceeds the cost of acting divided by the loss
avoided.

Outcome: 1% passed A, by a small margin since 2017. 3, 10 and 30% did not. B was not met.
`follow_up` was added afterwards and is not part of the test. It counts each week with shaking
once, however many stations it reached, and leaves out the half-year with the most shaking.
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path

import numpy as np

from elfquake.models.etas_sequences import WEEK
from elfquake.models.shaking_chance import Stations, load_large, load_records
from elfquake.models.weekly_shaking import FIRST_SCORED, HALVES, LEVEL, NEAR_KM, geometry, half_year, load_inputs, rolling

LEVELS = (0.01, 0.03, 0.1, 0.3)
RELIABLE, HALF_YEARS = 0.5, 5
STRONG = (50.0, 100.0)                       # cm/s^2, about 5% and 10% of gravity
COSTS = (0.001, 0.003, 0.01, 0.03, 0.1, 0.3)


def near_large(x, y, when, large, days, chunk=20000):
    """True where an M4+ came within 50 km in the `days` before `when`. `large` is (t, x, y), sorted by time."""
    t, lx, ly = large
    out = np.zeros(len(x), bool)
    for first in range(0, len(x), chunk):
        part = slice(first, first + chunk)
        use = np.arange(np.searchsorted(t, when[part].min() - days), np.searchsorted(t, when[part].max()))
        age = when[part][:, None] - t[use]
        out[part] = ((np.hypot(x[part][:, None] - lx[use], y[part][:, None] - ly[use]) <= NEAR_KM) & (age > 0) & (age <= days)).any(axis=1)
    return out


def causes(d, stations, large):
    """For each station-week with shaking: time of the first earthquake that reached the level, and the strongest shaking."""
    ids, t, *_ = large
    first, top = np.full(len(d["site"]), np.nan), np.zeros(len(d["site"]))
    for k in np.flatnonzero(d["outcome"] == 1):
        for j in range(np.searchsorted(t, d["anchor"][k]), np.searchsorted(t, d["anchor"][k] + WEEK)):
            value = stations.pga.get((ids[j], d["site"][k]), 0.0)
            if value >= LEVEL and np.isnan(first[k]):
                first[k] = t[j]
            top[k] = max(top[k], value)
    return first, top


def same_number(score, count):
    """The `count` rows with the highest score. Ties go to the earlier row."""
    out = np.zeros(len(score), bool)
    out[np.argsort(-score, kind="stable")[:count]] = True
    return out


def share_interval(a, b, yes, block, seed=11, draws=4000):
    """95% interval of the difference in the share of shaking caught, resampling half-years."""
    label = np.unique(block, return_inverse=True)[1]
    gain, total = np.bincount(label, (a.astype(float) - b) * yes), np.bincount(label, yes)
    pick = np.random.default_rng(seed).integers(0, len(total), (draws, len(total)))
    return [round(float(v), 4) for v in np.percentile(gain[pick].sum(axis=1) / np.maximum(total[pick].sum(axis=1), 1), [2.5, 97.5])]


def value_of_acting(flag, yes, cost):
    """Saving relative to the better of always and never acting. 1 is perfect knowledge, 0 is no use."""
    always_or_never, perfect = min(cost, yes.mean()), cost * yes.mean()
    spent = cost * flag.mean() + (yes & ~flag).mean()
    return float((always_or_never - spent) / (always_or_never - perfect))


def describe(flag, d, yes, chance=None):
    out = {"flagged": int(flag.sum()), "share_of_all": float(f"{flag.mean():.3g}"), "followed_by_shaking": int((flag & yes).sum()),
           "share_right": round(float(yes[flag].mean()), 4) if flag.any() else None, "share_caught": round(float((flag & yes).sum() / yes.sum()), 4),
           "stations": len(np.unique(d["site"][flag])), "half_years_with_shaking": len(np.unique(d["block"][flag & yes]))}
    if chance is not None and flag.any():
        out["mean_chance"] = round(float(chance[flag].mean()), 4)
        out["halves"] = {k: {"flagged": int(u.sum()), "mean_chance": round(float(chance[u].mean()), 4) if u.any() else None,
                             "share_right": round(float(yes[u].mean()), 4) if u.any() else None}
                         for k, (a, b) in HALVES.items() for u in [flag & (d["year"] >= a) & (d["year"] <= b)]}
    return out


def look_back(d, stations, large):
    d = {k: v[d["outcome"] >= 0] for k, v in d.items()}
    chances = rolling({**d, "mean": d["shallow"]})
    use = d["year"] >= FIRST_SCORED
    chance, recent = chances["shaking"][use], chances["recent"][use]
    d = {k: v[use] for k, v in d.items()}
    d["block"] = half_year(d["year"], d["anchor"])
    yes, order = d["outcome"] == 1, np.argsort(large[1], kind="stable")
    large = [v[order] for v in large]
    where = stations.x[d["site"]], stations.y[d["site"]]
    plain = near_large(*where, d["anchor"], large[1:4], WEEK)
    model, other = same_number(chance, plain.sum()), same_number(recent, plain.sum())
    periods = {k: (d["year"] >= a) & (d["year"] <= b) for k, (a, b) in HALVES.items()}
    caught = lambda f, u=slice(None): round(float((f & yes)[u].sum() / yes[u].sum()), 4)
    levels = {str(v): describe(chance >= v, d, yes, chance) for v in LEVELS}
    for entry in levels.values():
        halves = entry.get("halves", {}).values()
        entry["can_be_stated"] = entry["half_years_with_shaking"] >= HALF_YEARS and len(halves) == 2 and all(
            h["flagged"] and h["share_right"] >= RELIABLE * h["mean_chance"] for h in halves)
    versus = {"after an M4+": describe(plain, d, yes), "model": describe(model, d, yes), "recent": describe(other, d, yes),
              "threshold_of_model": float(f"{chance[model].min():.3g}")}
    for name, rule in (("after an M4+", plain), ("recent", other)):
        versus[f"model minus {name}"] = {"share_caught": round(caught(model) - caught(rule), 4), "interval": share_interval(model, rule, yes, d["block"]),
                                         **{k: round(caught(model, u) - caught(rule, u), 4) for k, u in periods.items()}}
    main = versus["model minus after an M4+"]
    first, top = causes(d, stations, large)
    blue = ~near_large(where[0][yes], where[1][yes], first[yes], large[1:4], WEEK)
    before = {}
    for name, cases in (("all", np.ones(yes.sum(), bool)), ("no M4+ nearby in the 7 days before the earthquake", blue),
                        ("after an M4+ nearby", ~blue), *((f"at least {v:g} cm/s2", top[yes] >= v) for v in STRONG)):
        p = chance[yes][cases]
        before[name] = {"station_weeks": int(cases.sum()), "half_years": len(np.unique(d["block"][yes][cases])),
                        "chance_percentiles_10_50_90": [float(f"{v:.3g}") for v in np.percentile(p, [10, 50, 90])] if len(p) else None,
                        "share_at_or_above": {str(v): round(float((p >= v).mean()), 3) for v in LEVELS} if len(p) else None}
    value = {str(c): {"model": round(value_of_acting(chance >= c, yes, c), 3), "recent": round(value_of_acting(recent >= c, yes, c), 3),
                      "after an M4+": round(value_of_acting(plain, yes, c), 3)} for c in COSTS}
    return {"station_weeks": len(yes), "with_shaking": int(yes.sum()), "stations": len(np.unique(d["site"])), "levels": levels,
            "same_number_flagged": versus, "chance_before_shaking": before, "value_by_cost_over_loss": value,
            "follow_up": follow_up(d, yes, chance, plain, model, top[yes]),
            "pass": {"A": {k: v["can_be_stated"] for k, v in levels.items()},
                     "B": bool(main["interval"][0] > 0 and all(main[k] > 0 for k in HALVES))}}


def follow_up(d, yes, chance, plain, model, top):
    """Chosen after the run: does the picture rest on one sequence with many stations?"""
    weeks, out = d["anchor"][yes], {}
    for name, cases in (("all", top > 0), *((f"at least {v:g} cm/s2", top >= v) for v in STRONG)):
        middle = np.array([np.median(chance[yes][cases & (weeks == w)]) for w in np.unique(weeks[cases])])
        out[f"each week once, {name}"] = {"weeks": len(middle), "median_chance": float(f"{np.median(middle):.3g}") if len(middle) else None,
                                          "weeks_at_or_above": {str(v): int((middle >= v).sum()) for v in LEVELS}}
    names, counts = np.unique(d["block"][yes], return_counts=True)
    rest = d["block"] != names[counts.argmax()]
    out["without the largest half-year"] = {
        "left_out": f"{names[counts.argmax()] // 2} {'second' if names[counts.argmax()] % 2 else 'first'} half", "station_weeks_with_shaking": int(yes[rest].sum()),
        **{f"at or above {v}": {"flagged": int((u := rest & (chance >= v)).sum()), "share_right": round(float(yes[u].mean()), 4) if u.any() else None,
                                "share_caught": round(float(yes[u].sum() / yes[rest].sum()), 4)} for v in LEVELS},
        **{f"share caught, {k}": round(float((f & yes & rest).sum() / yes[rest].sum()), 4) for k, f in (("after an M4+", plain), ("model", model))}}
    strong = rest[yes] & (top >= STRONG[1])
    out["without the largest half-year"]["at least 100 cm/s2"] = {"station_weeks": int(strong.sum()),
        "median_chance": float(f"{np.median(chance[yes][strong]):.3g}") if strong.any() else None,
        "share_at_or_above_1_percent": round(float((chance[yes][strong] >= 0.01).mean()), 3) if strong.any() else None}
    return out


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--inputs", type=Path, nargs="+", required=True)
    for name in ("events", "records", "out"):
        parser.add_argument(f"--{name}", type=Path, required=True)
    args = parser.parse_args()
    projection = geometry()[1]
    ids, t, lat, lon, _ = load_large(args.events)
    report = look_back(load_inputs(args.inputs), Stations(load_records(args.records), projection), (ids, t, *projection.xy(lat, lon)))
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    for name, entry in report.items():
        print(name, "" if isinstance(entry, dict) else entry)
        for k, v in (entry.items() if isinstance(entry, dict) else ()):
            print("   ", k, json.dumps(v))


if __name__ == "__main__":
    main()
