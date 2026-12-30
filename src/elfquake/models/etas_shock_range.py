"""A better 95% range for counts after an M5+ (docs/etas-after-shock.md).

    python -m elfquake.models.etas_shock_range run --set old --years 1990 1996 --events <csv> --store <a.npz>
    python -m elfquake.models.etas_shock_range score --seen <sim.npz> --old <...> --smaller <...> --out <report.json>

`current` is the frozen method of `etas_simulation.learned_range`. It fits a multiplier
and a negative binomial shape to earlier M2.5+ counts and uses them for M4+ as if they
were exact. `direct` fits them to the target's own counts. `averaged` also averages
over every multiplier and shape, weighted by how well each explains earlier windows.
Windows of one sequence overlap, so together they count as one.

Fixed before either unseen set was scored: the grids, equal prior weight on each grid
point, `averaged` as the candidate, the 7-day M4+ count as the target, and the pass mark:
at least 90% inside on both unseen sets, by window and by sequence. The three misses that
prompted this were known, so the 2009 to 2026 windows after an M5+ cannot confirm it.

Unseen sets: `old`, M5+ from 1990 to 2004, and `smaller`, M4.5 to 4.9 since 2009 with no
M5+ in the 30 days before.

Outcome: passed, but so did `current`, and the ranges are too wide to use. Not adopted.
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path

import numpy as np

from elfquake.models.etas_sequences import HORIZON, SHOCK, expected, run
from elfquake.models.etas_simulation import RANGE_MINIMUM, fit_range

MULTIPLIERS = np.geomspace(0.25, 8, 21)
SHAPES = np.geomspace(0.3, 30, 15)
SEQUENCE_GAP = 30.0                          # days between windows of different sequences
PASS = 0.90
METHODS = ("current", "direct", "averaged")
SINCE = {"old": "1985-01-01T00:00:00Z", "smaller": "2005-05-01T00:00:00Z"}


def smaller_shocks(t, magnitudes, cells):
    """M4.5 to 4.9 in the scored cells with no M5+ in the 30 days before. Uses the past only."""
    big = t[magnitudes >= SHOCK - 1e-9]
    last = np.searchsorted(big, t) - 1
    quiet = (last < 0) | (t - big[np.maximum(last, 0)] > SEQUENCE_GAP)
    return np.flatnonzero((magnitudes >= 4.5 - 1e-9) & (magnitudes < SHOCK - 1e-9) & (cells >= 0) & quiet)


def sequence_labels(anchors):
    return np.cumsum(np.r_[0, np.diff(anchors) > SEQUENCE_GAP])


def sequence_weights(anchors):
    """Weights that add to one within each sequence."""
    label = sequence_labels(anchors)
    return 1.0 / np.bincount(label)[label]


def posterior(observed, mean, weights):
    """Weight of each (multiplier, shape) given earlier windows."""
    from scipy.stats import nbinom

    r, centre = SHAPES[None, :, None], MULTIPLIERS[:, None, None] * mean
    value = (weights * nbinom.logpmf(observed, r, r / (r + centre))).sum(axis=2)
    value = np.exp(value - value.max())
    return value / value.sum()


def mixture(weight, mean):
    """Probability of each count from 0, long enough for the upper 97.5% point."""
    from scipy.stats import nbinom

    r, centre = SHAPES[None, :, None], MULTIPLIERS[:, None, None] * mean
    top = 64
    while True:
        probability = np.tensordot(weight, nbinom.pmf(np.arange(top), r, r / (r + centre)), axes=2)
        if probability.sum() > 0.99:
            return probability
        top *= 2


def limits(probability):
    total = np.cumsum(probability)
    return int(np.searchsorted(total, 0.025)), int(np.searchsorted(total, 0.975))


def ranges(anchors, horizon, observed, mean, all_observed, all_mean):
    """Per method: (low, high, log probability) for each window, learned from windows closed at issue."""
    from scipy.stats import nbinom

    out = {m: np.full((len(anchors), 3), np.nan) for m in METHODS}
    for i, anchor in enumerate(anchors):
        closed = anchors + horizon <= anchor
        if closed.sum() < RANGE_MINIMUM:
            continue
        for name, past, centre in (("current", all_observed, all_mean), ("direct", observed, mean)):
            q, r = fit_range(past[closed], centre[closed])
            p = r / (r + q * mean[i])
            out[name][i] = *nbinom.ppf([0.025, 0.975], r, p), nbinom.logpmf(observed[i], r, p)
        probability = mixture(posterior(observed[closed], mean[closed], sequence_weights(anchors[closed])), mean[i])
        value = probability[observed[i]] if observed[i] < len(probability) else 1e-12
        out["averaged"][i] = *limits(probability), np.log(max(value, 1e-12))
    return out


def summarise(anchors, observed, result):
    issued = np.isfinite(result["averaged"][:, 0])
    weight, out = sequence_weights(anchors[issued]), {}
    for name, rows in result.items():
        low, high, log_probability = rows[issued].T
        value = observed[issued]
        inside = (value >= low) & (value <= high)
        out[name] = {"windows": int(issued.sum()), "sequences": int(round(weight.sum())), "inside": int(inside.sum()),
                     "above": int((value > high).sum()), "below": int((value < low).sum()),
                     "inside_share": round(float(inside.mean()), 3),
                     "inside_share_by_sequence": round(float((weight * inside).sum() / weight.sum()), 3),
                     "median_width": float(np.median(high - low)),
                     "mean_log_probability": round(float(log_probability.mean()), 3)}
    return out


def evaluate(sets):
    """`sets` maps a set name to {"shock_1d": data, "shock_7d": data}."""
    report = {}
    for name, parts in sets.items():
        for part, data in parts.items():
            mean = expected(data, "missing", 1.0).sum(axis=1)
            for target, key, share in (("M2.5+", "all", 1.0), ("M4+", "large", data["fraction"])):
                observed = data[key].sum(axis=1)
                result = ranges(data["anchor"], HORIZON[part], observed, mean * share, data["all"].sum(axis=1), mean)
                entry = summarise(data["anchor"], observed, result)
                entry["observed_over_expected"] = round(float(observed.sum() / (mean * share).sum()), 2)
                entry["rows"] = [{"anchor_days": round(float(a), 2), "year": int(y), "observed": int(o), "expected": round(float(e), 2),
                                  **{m: [int(v) for v in result[m][i][:2]] for m in METHODS}}
                                 for i, (a, y, o, e) in enumerate(zip(data["anchor"], data["year"], observed, mean * share))
                                 if np.isfinite(result["averaged"][i][0])]
                report[f"{name} {HORIZON[part]}d {target}"] = entry
    unseen = [report[f"{s} 7d M4+"]["averaged"] for s in ("old", "smaller") if s in sets]
    report["candidate_passes"] = bool(len(unseen) == 2 and all(
        min(u["inside_share"], u["inside_share_by_sequence"]) >= PASS for u in unseen))
    return report


def load(paths):
    stores = [np.load(p) for p in paths]
    out = {}
    for part in ("shock_1d", "shock_7d"):
        have = [s for s in stores if f"{part}/anchor" in s.files]
        keys = [k.split("/")[1] for k in have[0].files if k.startswith(part + "/") and "/sim" not in k]
        out[part] = {k: np.concatenate([s[f"{part}/{k}"] for s in have]) for k in keys}
    return out


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    commands = parser.add_subparsers(dest="command", required=True)
    build = commands.add_parser("run")
    build.add_argument("--set", choices=list(SINCE), required=True)
    build.add_argument("--events", type=Path, required=True)
    build.add_argument("--years", type=int, nargs=2, required=True)
    build.add_argument("--data-end", default="2026-12-30T00:00:00Z")
    build.add_argument("--device", default="auto")
    build.add_argument("--store", type=Path, required=True)
    test = commands.add_parser("score")
    for name in ("seen", "old", "smaller"):
        test.add_argument(f"--{name}", type=Path, nargs="+", required=True)
    test.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    if args.command == "run":
        store, _ = run(args.events, *args.years, args.data_end, args.device, since=SINCE[args.set],
                       sets=("shock_1d", "shock_7d"), choose=smaller_shocks if args.set == "smaller" else None)
        args.store.parent.mkdir(parents=True, exist_ok=True)
        np.savez_compressed(args.store, **store)
        return
    report = evaluate({name: load(getattr(args, name)) for name in ("seen", "old", "smaller")})
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    for name, entry in report.items():
        if name == "candidate_passes":
            print(name, entry)
            continue
        print(f"\n{name}: observed/expected {entry['observed_over_expected']}")
        for m in METHODS:
            print(f"  {m:9s} {entry[m]}")


if __name__ == "__main__":
    main()
