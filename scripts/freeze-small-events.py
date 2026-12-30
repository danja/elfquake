#!/usr/bin/env python3
"""Recompute the frozen settings of the live small-events companion (docs/etas-small-events.md).

    PYTHONPATH=src .venv/bin/python scripts/freeze-small-events.py <M2 catalog.csv> <etas_sequences .npz> ...

They are written by hand into `etas_live_small.py` and must not change during a comparison.
"""

import json
import sys
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import numpy as np

from elfquake.models.etas_neural import cell_log_score, fit_formula
from elfquake.models.etas_small import WEIGHTS, blended, small_fields

events, parts = Path(sys.argv[1]), [dict(np.load(path)) for path in sys.argv[2:]]
fits = {k: v for part in parts for k, v in json.loads(str(part.pop("fits"))).items()}
daily = {k: np.concatenate([part[f"daily/{k}"] for part in parts]) for k in (
    "anchor", "year", "all", "week_observed", "missing_background", "missing_ahead", "missing_week", "missing_cascade")}
jobs = [(events, fits[str(y)]["missing"], "daily", daily["anchor"][daily["year"] == y]) for y in np.unique(daily["year"])]
with ProcessPoolExecutor(8) as pool:
    field = np.concatenate([now for now, _ in pool.map(small_fields, jobs)])
ratio = daily["missing_ahead"].sum() / field.sum()
every = np.ones(len(field), dtype=bool)
a, b, _, _ = fit_formula(blended(daily, field, 0.0, ratio), daily["all"], every, change_mean=False, device="cpu")
score = {float(w): float(cell_log_score(daily["all"], m, np.exp(a + b * np.log(m))).sum() / daily["all"].sum())
         for w in WEIGHTS for m in [blended(daily, field, w, ratio)]}
print(json.dumps({"years": [int(daily["year"].min()), int(daily["year"].max())], "share": max(score, key=score.get),
                  "ratio": round(float(ratio), 4), "shape_a": round(float(a), 4), "shape_b": round(float(b), 4),
                  "score_by_share": {k: round(v - score[0.0], 4) for k, v in score.items()}}, indent=2))
