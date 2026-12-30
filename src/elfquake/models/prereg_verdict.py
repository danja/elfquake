"""Decision rule of pre-registration v2 (docs/pre-registration-v2.md).

    python -m elfquake.models.prereg_verdict --reports <dir> --palette <report.json> \
      --seeds 1 2 3 4 5 --era-start <utc> --test-end <utc> --out <result.json>

Reads the count-target reports `primary_seed<N>.json` and writes one verdict.
"""

from __future__ import annotations

import argparse
import json
from datetime import timedelta
from pathlib import Path

from elfquake.features.common import parse_utc

MIN_COUNT_CHANGES = 50
MIN_DAY_SHIFTS = 19
MAX_P = 0.05
MIN_POSITIVE_SEEDS = 4
COMPARISON_MODELS = ("cell_mean", "clustering", "etas_raw", "clustering_etas")


def comparison_deviances(report: dict) -> dict[str, float]:
    """Held-out deviance of each model the primary VLF model must beat."""
    nested = report["baseline_comparison"]
    return {
        "cell_mean": nested["etas"]["cell_mean"],
        "clustering": nested["clustering"]["clustering"],
        "etas_raw": nested["etas"]["etas_raw"],
        "clustering_etas": nested["clustering_etas"]["clustering_etas"],
    }


def palette_variants_in_window(palette: dict, era_start: str, test_end: str) -> int:
    return sum(
        str(variant["last_capture_utc"]) >= era_start and str(variant["first_capture_utc"]) < test_end
        for variant in palette["palette_variants"]
    )


def decide(primary_by_seed: dict[str, dict], palette: dict, *, era_start: str, test_end: str) -> dict:
    """Apply the registered rule. The first seed is the primary one."""
    seeds = list(primary_by_seed)
    primary = primary_by_seed[seeds[0]]
    for seed, report in primary_by_seed.items():
        if report["baseline"] != "etas" or not report["vlf_residualized"]:
            raise ValueError(f"seed {seed}: the registered model is residualized VLF over the etas baseline")
    evidence = primary["evidence"]
    day, offset = primary["vlf_null_day_aligned"], primary["vlf_null_any_offset"]
    increments = [primary_by_seed[seed]["vlf_increment"] for seed in seeds]
    variants = palette_variants_in_window(palette, era_start, test_end)
    vlf_deviance = primary["deviance"]["etas_vlf"]
    others = comparison_deviances(primary)
    covered = parse_utc(primary["last_anchor_utc"]) >= parse_utc(test_end) - timedelta(hours=2)

    preconditions = {
        "single_palette_variant": variants == 1,
        f"held_out_count_changes>={MIN_COUNT_CHANGES}": evidence["holdout_count_changes"] >= MIN_COUNT_CHANGES,
        f"day_aligned_shifts>={MIN_DAY_SHIFTS}": day["shifts"] >= MIN_DAY_SHIFTS,
    }
    conditions = {
        "1_increment_positive": primary["vlf_increment"] > 0,
        "2_any_offset_p<=0.05": offset.get("p_value", 1.0) <= MAX_P,
        "3_day_aligned_p<=0.05": day.get("p_value", 1.0) <= MAX_P,
        "4_seeds_positive>=4": sum(value > 0 for value in increments) >= MIN_POSITIVE_SEEDS,
        "5_beats_every_comparison_model": all(vlf_deviance < value for value in others.values()),
    }
    if not covered:
        verdict = "NOT RUN: labelled anchors stop before the test end; refresh labels and rerun"
    elif not all(preconditions.values()):
        verdict = "VOID: preconditions failed; no result in either direction"
    elif all(conditions.values()):
        verdict = "PASS: VLF adds held-out skill over ETAS on era_4 (this test only; not a prediction claim)"
    else:
        verdict = ("FAIL: no evidence that VLF adds held-out skill on era_4. "
                   "This does not rule out a weak link (see the power table)")
    return {
        "verdict": verdict, "labels_cover_test_window": covered, "preconditions": preconditions,
        "conditions": conditions, "evidence": evidence, "palette_variants": variants,
        "primary_increment": primary["vlf_increment"], "p_any_offset": offset.get("p_value"),
        "p_day_aligned": day.get("p_value"), "seed_increments": dict(zip(seeds, increments)),
        "primary_vlf_deviance": vlf_deviance, "comparison_deviances": others,
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--reports", type=Path, required=True)
    parser.add_argument("--palette", type=Path, required=True)
    parser.add_argument("--seeds", nargs="+", required=True)
    parser.add_argument("--era-start", required=True)
    parser.add_argument("--test-end", required=True)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()

    def load(path):
        return json.loads(path.read_text(encoding="utf-8"))

    primary = {seed: load(args.reports / f"primary_seed{seed}.json") for seed in args.seeds}
    result = decide(primary, load(args.palette), era_start=args.era_start, test_end=args.test_end)
    result["secondary_exploratory"] = {
        path.stem: load(path)["vlf_increment"] for path in sorted(args.reports.glob("secondary_*.json"))
    }
    args.out.write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
