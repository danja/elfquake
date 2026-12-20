# ETAS Baseline (Option C1)

Code: `src/elfquake/models/etas.py`. Catalog check:
`python -m elfquake.cli check-etas-catalog --events <M≥1.5 catalog> --fit-end <utc> --test-end <utc> --out <json>`.

## Model

A space–time ETAS model in the Ogata (1998) form, fitted by maximum likelihood
with torch (GPU when present) on the `M≥1.5` catalog inside the 19 fixed cells:

* background `μ·u(x, y)`, where `u` is a Gaussian kernel density (15 km),
  re-weighted by each event's background probability (two declustering rounds);
* productivity `K·exp(α(m − m0))`;
* Omori–Utsu decay `(t + c)^−p`, **normalized over 365 days**. With the usual
  infinite-time normalization, `p` ran to 1 and `K` to 10¹² on the first fit,
  because the two are not separately identifiable as `p → 1`;
* power-law spatial kernel `(1 + r²/d(m))^−q`, `d(m) = D²·exp(γ(m − m0))`;
* all parameters bounded by sigmoid transforms. On a catalog with no clustering,
  the unbounded fit diverged.

Forecasts for `[T, T + 1 day)` are background plus first-generation triggering
from all events before `T`. Aftershocks of aftershocks inside the window are not
cascaded, so forecasts run about 20% low overall and lower during active
sequences.

## Is it a valid baseline? Catalog-only check

No VLF is involved, so the check can use months of catalog. Fit on 2026-07-13
(after 14 days of burn-in) to the fit end; forecast every day after that up to
2026-12-20; compare with each cell's stationary mean daily rate over the fit
period. Values are mean Poisson deviance per cell-day:

| Fit end | Test days / events | Cell rate | ETAS | ETAS gain, 95% weekly block bootstrap |
| --- | --- | --- | --- | --- |
| 2026-10-01 | 80 / 703 | 1.152 | 1.037 | **0.115** [0.041, 0.184] |
| 2026-11-01 | 49 / 416 | 1.106 | 1.000 | **0.106** [0.042, 0.156] |

Fitted on data to 2026-10-01: branching ratio 0.50, background fraction about
0.58, `p = 0.94`, `c ≈ 3 min`, `α = 0.92` per magnitude unit (natural log).

## Use in the count target

`evaluate-count-target --baseline` takes `clustering` (recent cell counts and
hour of day), `etas` (ETAS forecast as the offset, plus hour), or
`clustering_etas` (the clustering terms plus log ETAS forecast as a covariate,
on the cell-mean offset). `clustering_etas` is the default in
`scripts/evaluate-italy-count-target.sh`. On a single week, ETAS alone loses to
the cell mean: the cell mean is learned from the current era, ETAS from months,
and an active sequence in one cell is underpredicted. As a covariate, it lets
each source contribute what it knows ([log item 119](findings-log.md)).
