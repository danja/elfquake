"""Replay frozen MAE training and evaluate only later Cumiana captures."""
import argparse
import hashlib
import json
from datetime import datetime
from pathlib import Path

import numpy as np

from elfquake.models import vlf_tile_mae as mae
from elfquake.models.vlf_tile_comparison import interval, steps


def extension(old, new, after=None):
    boundary = max(row["end_utc"] for row in old)
    if after is not None:
        boundary = max(boundary, after)
    if new[:len(old)] != old or len(new) <= len(old):
        raise ValueError("expected an extension of the frozen Cumiana index")
    if any((row["source"], row["era"]) != ("cumiana", old[0]["era"]) for row in new):
        raise ValueError("expected a single Cumiana era")
    ids = [i for i, row in enumerate(new) if row["start_utc"] >= boundary]
    if len(ids) < 4:
        raise ValueError("too few fresh captures")
    return ids


def replay(report, fresh, out, device, after):
    import torch

    cfg = report["config"]
    tiles, index = mae._load_all(list(map(Path, report["tile_prefixes"])))
    train, test = mae._time_split(index, cfg["train_fraction"], cfg["train_end_utc"])
    if mae._count_by_source(index, train, test) != report["tiles_by_source"]:
        raise ValueError("frozen split changed")
    old = [i for i, row in enumerate(index) if row["source"] == "cumiana"]
    block, rows = mae.load_tiles(fresh)
    ids = extension([index[i] for i in old], rows, after)
    np.testing.assert_array_equal(tiles[old], block[:len(old)])
    later = np.arange(len(index), len(index) + len(ids))
    index.extend(rows[i] for i in ids)
    values, valid, stats = mae._normalize_per_source(np.concatenate([tiles, block[ids]]), index, train)
    if stats != report["normalization"] or mae.tile_credits(index) != report["data_credits"]:
        raise ValueError("normalization or credit changed")
    fit = np.intersect1d(train, old)
    check = np.intersect1d(test, old)
    subset = np.r_[fit, later]
    x, m = values[subset], valid[subset]
    spectrum = (x * m).sum(axis=2) / np.maximum(m.sum(axis=2), 1)
    for run in report["runs"]:
        seed = run["seed"]
        torch.manual_seed(seed)
        np.random.seed(seed)
        model = mae.TileMaskedEncoder(**{k: cfg[k] for k in ("width", "depth", "heads", "position")}).to(device)
        kwargs = dict(device=device, seed=seed, mask_ratio=cfg["mask_ratio"])
        mae._train(model, values, valid, train, epochs=cfg["epochs"], batch_size=cfg["batch_size"],
                   learning_rate=cfg["learning_rate"], **kwargs)
        control = mae._evaluate_holdout(model, values, valid, check, **kwargs)
        previous = run["holdout"]["by_source"]["cumiana"]
        score = mae._evaluate_holdout(model, values, valid, later, **kwargs)
        pooled, freq = mae._embed(model, x, m, device=device)
        np.savez(out / f'{seed}.npz', spectrum=spectrum, pooled=pooled, freq=freq,
                 starts=[index[i]["start_utc"] for i in subset],
                 ends=[index[i]["end_utc"] for i in subset], ntrain=len(fit),
                 credits=report["data_credits"], score=json.dumps(score),
                 replay_delta=control["model_mse"] - previous["model_mse"])
        print(out, seed, len(ids), control["model_mse"], previous["model_mse"], flush=True)


ALPHAS = (0.1, 1, 10, 100, 1000, 10000)


def folds(starts, ends):
    """Expand within the original Cumiana training period, purging overlap."""
    n = len(starts)
    for left, right in ((.55, .70), (.70, .85), (.85, 1.0)):
        cut = int(n * left)
        train = np.arange(cut)
        test = np.arange(cut, int(n * right))
        test = test[starts[test] >= max(ends[:cut])]
        if len(test) < 2:
            raise ValueError("insufficient validation tiles")
        yield train, test


def tune(features, target, splits):
    scores = []
    for alpha in ALPHAS:
        scores.append(np.mean([mae._ridge_r2(features, target, tr, va, alpha)
                               for tr, va in splits]))
    return ALPHAS[int(np.argmax(scores))], list(scores)


def probe(data):
    n = int(data["ntrain"])
    starts, ends = data["starts"], data["ends"]
    splits = list(folds(starts[:n], ends[:n]))
    target = mae._hour_target(np.array([mae._utc_hour(a, b) for a, b in zip(starts, ends)]))
    train, test = np.arange(n), np.arange(n, len(starts))
    results = {}
    for key, default in (("freq", 10), ("pooled", 1), ("spectrum", 1)):
        features = data[key]
        alpha, scores = tune(features[:n], target[:n], splits)
        results[key] = dict(alpha=alpha, validation_r2=scores,
                            fixed=mae._ridge_r2(features, target, train, test, default),
                            tuned=mae._ridge_r2(features, target, train, test, alpha))
    return results


def analyze(out, joint, local, fresh, device):
    runs = {}
    summary = {}
    reference = None
    for name, report in [("local", local), ("joint", joint)]:
        scores = []
        runs[name] = []
        for seed in report["seeds"]:
            with np.load(out / name / f"{seed}.npz") as data:
                n = int(data["ntrain"])
                inputs = (data["starts"], data["ends"], data["spectrum"], n)
                if reference is None:
                    reference = inputs
                for a, b in zip(reference, inputs):
                    np.testing.assert_array_equal(a, b)
                if data["credits"].tolist() != report["data_credits"]:
                    raise ValueError("missing source credit")
                holdout = json.loads(str(data["score"]))
                hour = probe(data)
                runs[name].append(dict(seed=seed, replay_mse_delta=float(data["replay_delta"]),
                                       holdout=holdout, hour=hour))
                score = dict(skill=holdout["skill_vs_best_cheap"])
                for key in hour:
                    for method in ("fixed", "tuned"):
                        score[f"{key}_{method}"] = hour[key][method]
                score["freq_minus_spectrum"] = score["freq_tuned"] - score["spectrum_tuned"]
                scores.append(score)
        summary[name] = {key: interval([s[key] for s in scores]) for key in scores[0]}
    differences = []
    for a, b in zip(runs["joint"], runs["local"]):
        if a["holdout"]["best_cheap_mse"] != b["holdout"]["best_cheap_mse"]:
            raise ValueError("unmatched masks")
        differences.append(a["holdout"]["skill_vs_best_cheap"] - b["holdout"]["skill_vs_best_cheap"])
    starts, ends, _, n = reference
    files = [Path(str(prefix) + ext) for prefix in [*joint["tile_prefixes"], fresh]
             for ext in (".index.csv", ".npz")]
    result = dict(schema="elfquake.vlf_tile_followup.v1", device=mae.describe_device(device),
                  input_sha256={str(p): hashlib.sha256(p.read_bytes()).hexdigest() for p in files},
                  config={"joint": joint["config"], "local": local["config"]},
                  note="Cumiana only. Intervals describe seed variation on one split. No earthquake labels.",
                  data_credits=joint["data_credits"], fresh_prefix=str(fresh),
                  training_prefixes={"joint": joint["tile_prefixes"], "local": local["tile_prefixes"]},
                  steps=steps(joint), alphas=ALPHAS, train=n, fresh=len(starts)-n,
                  first_start=starts[n], last_end=ends[-1], runs=runs, summary=summary,
                  joint_minus_local_skill=interval(differences))
    (out / "followup.json").write_text(json.dumps(result, indent=2, allow_nan=False) + "\n")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("joint", type=Path)
    parser.add_argument("local", type=Path)
    parser.add_argument("fresh", type=Path)
    parser.add_argument("out", type=Path)
    parser.add_argument("--device", default="auto")
    parser.add_argument("--after", help="Earliest allowed tile start in UTC, e.g. 2026-12-30T08:15:00Z")
    args = parser.parse_args()
    if args.after:
        args.after = datetime.strptime(args.after, "%Y-%m-%dT%H:%M:%SZ").strftime("%Y-%m-%dT%H:%M:%SZ")
    joint, local = [json.loads(p.read_text()) for p in (args.joint, args.local)]
    seeds = joint["seeds"]
    if (len(set(seeds)) < 2 or len(set(seeds)) != len(seeds)
            or any([run["seed"] for run in r["runs"]] != seeds for r in (joint, local))
            or joint["config"] | {"epochs": 0} != local["config"] | {"epochs": 0}
            or set(joint["tiles_by_source"]) != {"cumiana", "isee_japan"}
            or steps(joint) != steps(local) or joint["seeds"] != local["seeds"]
            or joint["tile_prefixes"][:1] != local["tile_prefixes"] or not joint["data_credits"]):
        raise ValueError("need matched credited reports")
    device = mae.select_device(args.device)
    for name, report in [("local", local), ("joint", joint)]:
        out = args.out / name
        out.mkdir(parents=True, exist_ok=True)
        replay(report, args.fresh, out, device, args.after)
    analyze(args.out, joint, local, args.fresh, device)


if __name__ == "__main__":
    main()
