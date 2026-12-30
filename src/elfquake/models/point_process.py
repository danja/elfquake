"""Event-level point-process scoring of VLF (option A4).

The unit of evidence is the earthquake, not the label transition. ETAS
(`etas.py`) is fitted on events before the holdout and frozen. Its background
is then modulated in time:

    lambda(t, x) = mu u(x) exp(theta . w(t)) + triggering(t, x)

* Baseline: `w(t)` = [1, hour harmonics]. Detection of small events varies with
  time of day, and VLF must not be credited with that.
* VLF model: `w(t)` adds the VLF features, the same anchor-level matrix the
  count target uses, optionally B1-residualized.

`w` is a step function on 30-minute bins. A bin takes the latest anchor at or
before its start, within an hour; otherwise it takes the training mean. `theta`
is fitted by penalized maximum likelihood on events in [era start, holdout
start). The score is the held-out log-likelihood gain per event. The triggering
compensator is identical in both models, so it cancels. Nulls circularly shift
the VLF bin sequence, by any offset and by whole days, and refit each time.

Exploratory: the pre-registered test (docs/pre-registration.md) is the count
target, and this module must not be run on anchors in its test window before
the registered run.
"""

from __future__ import annotations

import json
import math
from bisect import bisect_right
from datetime import timedelta
from pathlib import Path

import numpy as np

from elfquake.features.common import parse_utc
from elfquake.features.vlf_credits import embedding_credits

BIN_MINUTES = 30
HOUR_HARMONICS = 2


def evaluate_point_process(
    *,
    labeled_csv: Path,
    events_csv: Path,
    out_path: Path,
    era_start_utc: str,
    holdout_start_utc: str = "",
    holdout_end_utc: str = "",
    train_fraction: float = 0.8,
    magnitude_min: float = 1.5,
    vlf_source: str = "embeddings",
    embeddings_csv: Path | None = None,
    embedding_components: int = 8,
    residualize: bool = True,
    ridge: float = 1.0,
    shifts: int = 200,
    seed: int = 42,
    device: str = "auto",
) -> dict[str, object]:
    from elfquake.models import count_target as ct
    from elfquake.models.etas import Projection, _omori_partial, days_since, fit_etas, read_catalog

    rows = [
        row for row in ct._read_csv(labeled_csv)
        if row.get("target_status") == "labeled" and row["window_start_utc"] >= era_start_utc
        and (not holdout_end_utc or row["target_start_utc"] < holdout_end_utc)
    ]
    anchors = sorted({row["target_start_utc"] for row in rows})
    anchor_index = {a: i for i, a in enumerate(anchors)}
    cells = {}
    for row in rows:
        cells[row["target_cell_id"]] = (
            float(row["target_cell_latitude"]), float(row["target_cell_longitude"]),
            float(row["target_cell_degrees"]),
        )
    rectangles_deg = list(cells.values())

    # Bin grid over the era (or up to the holdout end).
    era_start = parse_utc(era_start_utc)
    # The record ends at the last labelled anchor's target window, or earlier.
    end = parse_utc(max(row["target_end_utc"] for row in rows))
    if holdout_end_utc:
        end = min(end, parse_utc(holdout_end_utc))
    n_bins = int((end - era_start).total_seconds() // (BIN_MINUTES * 60))
    bin_starts = [era_start + timedelta(minutes=BIN_MINUTES * k) for k in range(n_bins)]
    if holdout_start_utc:
        holdout_time = parse_utc(holdout_start_utc)
    else:
        holdout_time = era_start + (end - era_start) * train_fraction
    train_bin = np.array([b + timedelta(minutes=BIN_MINUTES) <= holdout_time for b in bin_starts])
    holdout_bin = np.array([b >= holdout_time for b in bin_starts])

    # VLF per anchor, through the count target's own feature code.
    train_anchor = np.array([a < holdout_time.strftime("%Y-%m-%dT%H:%M:%SZ") for a in anchors])
    vlf_raw, vlf_names, transform = ct._vlf_features(
        rows, anchors, anchor_index, vlf_source, embeddings_csv, embedding_components, train_anchor)
    anchor_seconds = [parse_utc(a).timestamp() for a in anchors]
    bin_anchor = np.full(n_bins, -1)
    for k, b in enumerate(bin_starts):
        position = bisect_right(anchor_seconds, b.timestamp()) - 1
        if position >= 0 and b.timestamp() - anchor_seconds[position] <= 3600:
            bin_anchor[k] = position

    def prepare(raw):
        """Anchor features -> standardized bin features, every fit on training
        rows redone for each null shift (log item 138)."""
        features = transform(raw)
        if residualize and features.size:
            features, _ = ct._residualize_vlf(features, rows, anchors, anchor_index,
                                              train_anchor, ridge, "all")
        z = np.full((n_bins, features.shape[1]), np.nan)
        z[bin_anchor >= 0] = features[bin_anchor[bin_anchor >= 0]]
        z = ct._impute(z, train_bin)
        mean, scale = z[train_bin].mean(axis=0), z[train_bin].std(axis=0)
        return np.clip((z - mean) / np.where(scale > 1e-9, scale, 1.0), -5, 5)

    z = prepare(vlf_raw)
    residual_report = None
    if residualize and z.size:
        _, residual_report = ct._residualize_vlf(transform(vlf_raw), rows, anchors, anchor_index,
                                                 train_anchor, ridge, "all")

    hours = np.array([b.hour + b.minute / 60 + BIN_MINUTES / 120 for b in bin_starts])
    base = [np.ones(n_bins)]
    for k in range(1, HOUR_HARMONICS + 1):
        base += [np.sin(2 * np.pi * k * hours / 24), np.cos(2 * np.pi * k * hours / 24)]
    base = np.stack(base, axis=1)

    # Frozen ETAS: background density and triggering intensity at each event.
    latitudes = [c[0] for c in rectangles_deg]
    longitudes = [c[1] for c in rectangles_deg]
    projection = Projection(float(np.mean(latitudes)), float(np.mean(longitudes)))
    times, lat, lon, mag = read_catalog(events_csv, magnitude_min=magnitude_min,
                                        rectangles_deg=rectangles_deg, origin_utc=ct.ETAS_ORIGIN_UTC)
    origin_day = float(days_since(ct.ETAS_ORIGIN_UTC, [era_start_utc])[0])
    fit_end = float(days_since(ct.ETAS_ORIGIN_UTC, [holdout_time.strftime("%Y-%m-%dT%H:%M:%SZ")])[0])
    model = fit_etas(times=times, latitudes=lat, longitudes=lon, magnitudes=mag, m0=magnitude_min,
                     fit_start=ct.ETAS_BURN_IN_DAYS, fit_end=fit_end, projection=projection,
                     device=device)
    p = model.params
    x, y = projection.xy(lat, lon)
    end_day = origin_day + n_bins * BIN_MINUTES / 1440
    in_era = (times >= origin_day) & (times < end_day)
    event_bin = np.floor((times[in_era] - origin_day) * 1440 / BIN_MINUTES).astype(int)
    fitted_x, fitted_y, weights = model.x, model.y, model.background_weights
    h2 = 15.0 ** 2
    u = np.array([
        float((weights * np.exp(-((xe - fitted_x) ** 2 + (ye - fitted_y) ** 2) / (2 * h2))).sum()
              / weights.sum() / (2 * np.pi * h2))
        for xe, ye in zip(x[in_era], y[in_era])
    ])
    background = p["mu"] * u
    trigger = _triggering(times, x, y, mag, magnitude_min, p, np.where(in_era)[0], _omori_partial)
    event_train = train_bin[event_bin]
    event_holdout = holdout_bin[event_bin]
    if not event_holdout.any() or not event_train.any():
        raise ValueError(f"need events on both sides of {holdout_time:%Y-%m-%dT%H:%M:%SZ}: "
                         f"train {int(event_train.sum())}, held out {int(event_holdout.sum())}")
    bin_days = BIN_MINUTES / 1440

    def fit_and_score(design):
        theta = _fit_theta(design, event_bin, background, trigger, event_train, train_bin,
                           p["mu"] * bin_days, ridge)
        return _log_likelihood(theta, design, event_bin, background, trigger, event_holdout,
                               holdout_bin, p["mu"] * bin_days), theta

    base_ll, base_theta = fit_and_score(base)
    report = {
        "data_credits": embedding_credits(vlf_source, embeddings_csv),
        "era_start_utc": era_start_utc,
        "holdout_start_utc": holdout_time.strftime("%Y-%m-%dT%H:%M:%SZ"),
        "holdout_end_utc": end.strftime("%Y-%m-%dT%H:%M:%SZ"),
        "train_events": int(event_train.sum()),
        "holdout_events": int(event_holdout.sum()),
        "etas": model.summary(),
        "baseline_terms": ["level"] + [f"hour_{f}{k}" for k in range(1, HOUR_HARMONICS + 1) for f in ("sin", "cos")],
        "baseline_holdout_ll_per_event": round(base_ll / event_holdout.sum(), 5),
        "baseline_theta": [round(float(v), 4) for v in base_theta],
        "vlf_source": vlf_source,
        "vlf_features": vlf_names,
        "vlf_residualized": residual_report,
    }
    if z.size:
        def increment(zz):
            ll, theta = fit_and_score(np.hstack([base, zz]))
            return (ll - base_ll) / event_holdout.sum(), theta

        real, theta = increment(z)
        rng = np.random.default_rng(seed)
        low = max(1, len(anchors) // 10)
        offsets = rng.integers(low, len(anchors) - low, size=shifts)
        any_offset = [increment(prepare(np.roll(vlf_raw, int(k), axis=0)))[0] for k in offsets]
        day_aligned = [increment(prepare(shifted))[0] for shifted in ct._day_shifted(vlf_raw, anchors)]
        report.update({
            "vlf_increment_nats_per_event": round(float(real), 5),
            "vlf_theta": [round(float(v), 4) for v in theta[base.shape[1]:]],
            "vlf_null_any_offset": ct._null_summary(any_offset, real),
            "vlf_null_day_aligned": ct._null_summary(day_aligned, real),
        })
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    return report


def _triggering(times, x, y, magnitudes, m0, p, targets, omori_partial):
    """ETAS triggering intensity at each target event from all earlier events."""
    from elfquake.models.etas import OMORI_MAX_DAYS

    total = omori_partial(OMORI_MAX_DAYS, p["c"], p["p"])
    out = np.zeros(len(targets))
    for n, j in enumerate(targets):
        earlier = times < times[j]
        lag = times[j] - times[earlier]
        live = lag < OMORI_MAX_DAYS
        m = magnitudes[earlier][live] - m0
        kappa = p["K"] * np.exp(p["alpha"] * m)
        g = (lag[live] + p["c"]) ** (-p["p"]) / total
        d = p["D"] ** 2 * np.exp(p["gamma"] * m)
        r2 = (x[j] - x[earlier][live]) ** 2 + (y[j] - y[earlier][live]) ** 2
        f = (p["q"] - 1) / (math.pi * d) * (1 + r2 / d) ** (-p["q"])
        out[n] = float((kappa * g * f).sum())
    return out


def _log_likelihood(theta, design, event_bin, background, trigger, event_mask, bin_mask, mu_dt):
    eta_events = design[event_bin[event_mask]] @ theta
    intensity = background[event_mask] * np.exp(eta_events) + trigger[event_mask]
    compensator = mu_dt * np.exp(design[bin_mask] @ theta).sum()
    return float(np.log(np.maximum(intensity, 1e-300)).sum() - compensator)


def _fit_theta(design, event_bin, background, trigger, event_mask, bin_mask, mu_dt, ridge):
    from scipy.optimize import minimize

    penalty = np.full(design.shape[1], ridge)
    penalty[0] = 0.0
    d_events = design[event_bin[event_mask]]
    b, g = background[event_mask], trigger[event_mask]
    d_bins = design[bin_mask]

    def objective(theta):
        e = np.exp(np.clip(d_events @ theta, -30, 30))
        lam = b * e + g
        w = np.exp(np.clip(d_bins @ theta, -30, 30))
        value = -(np.log(np.maximum(lam, 1e-300)).sum() - mu_dt * w.sum()) + 0.5 * (penalty * theta ** 2).sum()
        grad = -(((b * e / lam)[:, None] * d_events).sum(axis=0) - mu_dt * (w[:, None] * d_bins).sum(axis=0))
        return value, grad + penalty * theta

    result = minimize(objective, np.zeros(design.shape[1]), jac=True, method="L-BFGS-B")
    return result.x
