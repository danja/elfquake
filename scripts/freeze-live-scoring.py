#!/usr/bin/env python3
"""Recompute the frozen scoring settings of the live ETAS series (docs/etas-sequences.md).

    PYTHONPATH=src .venv/bin/python scripts/freeze-live-scoring.py data/derived/reports/etas_simulation/sim.npz

They are written by hand into `etas_live.py` and `etas_after_shock.py` and must not
change during a comparison.
"""

import json
import sys

import numpy as np

from elfquake.models.etas_sequences import HORIZON, expected
from elfquake.models.etas_simulation import SHAPES, fit_range, log_score

store = np.load(sys.argv[1])
sets = {s: {k.split("/")[1]: store[k] for k in store.files if k.startswith(s + "/")} for s in HORIZON}
shapes, ranges = {}, {}
for name in ("daily", "weekly"):
    d = sets[name]
    means = {"recent_smoothed": d["recent_smoothed"], "base": expected(d, "base"), "both": expected(d, "missing", 1.0)}
    shapes[HORIZON[name]] = {
        m: SHAPES[int(np.argmax([log_score(d["all"], mean, mean / r).sum() for r in SHAPES]))]
        for m, mean in means.items()}
for name in ("shock_1d", "shock_7d"):
    d = sets[name]
    mean = expected(d, "missing", 1.0).sum(axis=1)
    ranges[HORIZON[name]] = [*fit_range(d["all"].sum(axis=1), mean), len(mean)]
print(json.dumps({"shapes": shapes, "ranges (multiplier, shape, windows)": ranges}, indent=2))
