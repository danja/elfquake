"""Paired Cumiana diagnostics for fixed-epoch and fixed-step pretraining controls."""
import argparse
import hashlib
import json
import math
from pathlib import Path

import numpy as np
from scipy.stats import t


def interval(values):
    """Student interval across seeds, conditional on one held-out time series."""
    values = np.asarray(values, dtype=float)
    if len(values) < 2 or not np.isfinite(values).all():
        raise ValueError("need multiple finite seed scores")
    mean = float(values.mean())
    half = float(t.ppf(.975, len(values)-1) * values.std(ddof=1) / math.sqrt(len(values)))
    return dict(mean=mean, ci95=[mean-half, mean+half])


def steps(report):
    cfg = report["config"]
    return cfg["epochs"] * math.ceil(report["tiles"]["train"] / cfg["batch_size"])


def compare(joint, same_epochs, same_steps):
    reports = {"joint": joint, "same_epochs": same_epochs, "same_steps": same_steps}
    seeds = sorted(joint["seeds"])
    if len(set(seeds)) != len(seeds) or len(seeds) < 2:
        raise ValueError("need distinct paired seeds")
    if set(joint["tiles_by_source"]) != {"cumiana", "isee_japan"} or not joint["data_credits"]:
        raise ValueError("need a credited joint report")
    if same_epochs["config"] != joint["config"] or steps(same_steps) != steps(joint):
        raise ValueError("unmatched epochs or optimizer steps")
    scores = {}
    reference = {}
    for name, report in reports.items():
        runs = {run["seed"]: run for run in report["runs"]}
        if (sorted(runs) != seeds or len(report["runs"]) != len(seeds)
                or sorted(report["seeds"]) != seeds):
            raise ValueError("unmatched seeds")
        if name != "joint" and (set(report["tiles_by_source"]) != {"cumiana"}
                                or report["tile_prefixes"] != joint["tile_prefixes"][:1]):
            raise ValueError("need the same frozen Cumiana prefix")
        if (report["config"] | {"epochs": 0} != joint["config"] | {"epochs": 0}
                or report["normalization"]["cumiana"] != joint["normalization"]["cumiana"]
                or report["tiles_by_source"]["cumiana"] != joint["tiles_by_source"]["cumiana"]):
            raise ValueError("unmatched model or Cumiana split")
        metrics = {}
        for seed in seeds:
            holdout = runs[seed]["holdout"]["by_source"]["cumiana"]
            probe = runs[seed]["diurnal_probe"]["by_source"]["cumiana"]
            checks = {k: v for k, v in holdout.items() if k.endswith("_mse") and k != "model_mse"}
            checks["spectrum"] = probe["tile_spectrum_r2"]
            if checks != reference.setdefault(seed, checks):
                raise ValueError(f"unmatched Cumiana holdout or mask for seed {seed}")
            for key, value in (("skill", holdout["skill_vs_best_cheap"]),
                               ("mse", holdout["model_mse"]),
                               ("hour_r2", probe["freq_row_embedding_r2"]),
                               ("spectrum_r2", probe["tile_spectrum_r2"])):
                metrics.setdefault(key, []).append(value)
        scores[name] = metrics
    return dict(
        seeds=seeds, data_credits=joint["data_credits"],
        cumiana=joint["tiles_by_source"]["cumiana"],
        updates={name: steps(report) for name, report in reports.items()},
        scores={name: {key: interval(v) for key, v in metrics.items()} for name, metrics in scores.items()},
        joint_minus_control={
            name: {key: interval(np.subtract(values, scores[name][key]))
                   for key, values in scores["joint"].items()}
            for name in ("same_epochs", "same_steps")},
        note="Cumiana only. Intervals describe seed variation on one split. No earthquake labels.")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("joint", type=Path)
    parser.add_argument("same_epochs", type=Path)
    parser.add_argument("same_steps", type=Path)
    parser.add_argument("out", type=Path)
    args = parser.parse_args()
    paths = [args.joint, args.same_epochs, args.same_steps]
    reports = [json.loads(path.read_text()) for path in paths]
    result = compare(*reports)
    inputs = paths + [Path(prefix + suffix) for prefix in reports[0]["tile_prefixes"]
                      for suffix in (".index.csv", ".npz")]
    result["input_sha256"] = {str(path): hashlib.sha256(path.read_bytes()).hexdigest() for path in inputs}
    args.out.write_text(json.dumps(result, indent=2, allow_nan=False) + "\n")
    print(args.out)


if __name__ == "__main__":
    main()
