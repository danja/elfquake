"""Count-target evaluation for the fixed-cell design (option A3).

The binary target carries evidence only when a cell's label flips, which on
the current record is tens of transitions (`docs/target-design.md`). Under a
count target every change in the number of events inside a cell's horizon is
informative, so the evidence unit becomes the **count change** rather than the
label flip. This module scores nested Poisson models on held-out rows:

1. `cell_mean`: each cell's training mean count. The base-rate control: any
   model that only learns which cells are busy reduces to this.
2. `clustering`: `cell_mean` as an offset plus the cell's own recent counts
   (past 1, 7, 30 days). Aftershock clustering is most of what makes counts
   predictable; anything claimed for VLF must be on top of it (cf. C1).
3. `clustering_vlf`: `clustering` plus VLF features.

The score is mean Poisson deviance on held-out rows. Gains are reported
relative to `cell_mean`.

**Controls.** Hour of day (sin, cos of the anchor's UTC hour) sits in the
baseline by default. The tile embeddings encode the hour (log item 117), and
on the first `era_4` run, hour accounted for two-thirds of what VLF appeared to
add (log item 118). A linear trend is available but not default: extrapolated
into the held-out period, it degrades the baseline, and VLF then appears to
rescue it.

**The VLF null.** VLF features are one series per anchor, shared by all cells.
The null circularly shifts that series in time against everything else, which
keeps its autocorrelation and its marginal distribution and breaks only its
alignment with the targets. The VLF increment (`clustering` deviance minus
`clustering_vlf` deviance) is compared against the increments under many
shifts. An increment inside the null distribution is not evidence.

A second null shifts by whole days only, so every anchor keeps VLF from the
same time of day; a diurnal artifact survives it and a precursor does not. A
record of D days allows only D-1 such shifts, so the smallest attainable
p-value is 1/D. Below about 20 days this null cannot reject anything.

Training rows are kept only when their target window ends before the first
held-out anchor, so no training label overlaps the held-out period.
"""

from __future__ import annotations

import csv
import json
import math
from bisect import bisect_left
from collections import defaultdict
from datetime import datetime, timedelta, timezone
from pathlib import Path

import numpy as np

from elfquake.features.common import parse_utc

RECENT_DAYS = (1, 7, 30)
# ETAS is fitted on the whole M>=1.5 catalog (from its first day), with the
# first two weeks as burn-in history that triggers but is not scored.
ETAS_ORIGIN_UTC = "2026-06-29T00:00:00Z"
ETAS_BURN_IN_DAYS = 14.0
IMAGE_PREFIX = "vlf_image_"
# Columns about files rather than spectrogram content (log item 110).
IMAGE_BOOKKEEPING = {"vlf_image_source_file", "vlf_image_captured_at_utc", "vlf_image_feature_count"}


def evaluate_count_target(
    *,
    labeled_csv: Path,
    events_csv: Path,
    out_path: Path,
    era_start_utc: str = "",
    train_fraction: float = 0.8,
    target_magnitude_min: float = 1.5,
    vlf_source: str = "image",
    embeddings_csv: Path | None = None,
    embedding_components: int = 8,
    shifts: int = 200,
    ridge: float = 1.0,
    seed: int = 42,
    controls: tuple[str, ...] = ("hour",),
    baseline: str = "clustering",
    etas_device: str = "auto",
    residualize: bool = False,
    residual_drivers: str = "all",
    holdout_start_utc: str = "",
    holdout_end_utc: str = "",
    target_scope: str = "cell",
) -> dict[str, object]:
    """Fit on early anchors, score on later ones.

    `target_scope="regional"` scores the total count over all cells instead of
    each cell. One VLF series with one coefficient can only speak to regional
    activity: a planted feature carrying the next day's regional count is
    invisible per cell and is found regionally (log item 125).

    By default the last `1 - train_fraction` of anchors are held out. With
    `holdout_start_utc` (and optionally `holdout_end_utc`), anchors in
    [start, end) are held out and anchors at or after the end are dropped
    entirely: the fixed split used by the pre-registered test.
    """
    rows = [
        row for row in _read_csv(labeled_csv)
        if row.get("target_status") == "labeled" and row["window_start_utc"] >= era_start_utc
        and (not holdout_end_utc or row["target_start_utc"] < holdout_end_utc)
    ]
    if not rows:
        raise ValueError(f"no labeled rows at or after {era_start_utc or 'start of record'}")

    anchors = sorted({row["target_start_utc"] for row in rows})
    cells = sorted({row["target_cell_id"] for row in rows})
    anchor_index = {anchor: i for i, anchor in enumerate(anchors)}
    cell_index = {cell: j for j, cell in enumerate(cells)}
    counts = np.full((len(anchors), len(cells)), np.nan)
    target_end = {}
    cell_centre = {}
    for row in rows:
        i, j = anchor_index[row["target_start_utc"]], cell_index[row["target_cell_id"]]
        counts[i, j] = float(row["target_event_count"])
        target_end[i] = row["target_end_utc"]
        cell_centre[j] = (
            float(row["target_cell_latitude"]), float(row["target_cell_longitude"]),
            float(row["target_cell_degrees"]),
        )

    if holdout_start_utc:
        cut = bisect_left(anchors, holdout_start_utc)
        if cut >= len(anchors):
            raise ValueError(f"no labeled anchors at or after {holdout_start_utc}")
    else:
        cut = int(len(anchors) * train_fraction)
    holdout_start = anchors[cut]
    train_anchor = np.array([target_end[i] <= holdout_start for i in range(len(anchors))])
    train_anchor[cut:] = False
    holdout_anchor = np.zeros(len(anchors), dtype=bool)
    holdout_anchor[cut:] = True

    evidence = _evidence(counts, holdout_anchor, anchors, cells, cell_centre, events_csv,
                         target_magnitude_min, holdout_start)

    recent = _recent_counts(anchors, cells, cell_centre, events_csv, target_magnitude_min)
    if target_scope not in ("cell", "regional"):
        raise ValueError(f"target_scope must be 'cell' or 'regional', not {target_scope!r}")
    regional = target_scope == "regional"
    if regional:
        if np.isnan(counts).any():
            raise ValueError("regional scope needs every cell labelled at every anchor")
        evidence["holdout_regional_count_changes"] = int(
            (np.diff(counts[holdout_anchor].sum(axis=1)) != 0).sum())
        counts = counts.sum(axis=1, keepdims=True)
        recent = np.log1p(np.expm1(recent).sum(axis=1, keepdims=True))
    vlf_raw, vlf_names, transform = _vlf_features(
        rows, anchors, anchor_index, vlf_source, embeddings_csv, embedding_components, train_anchor
    )

    # Every step fitted on training rows (PCA, driver removal) is refitted
    # inside each null shift. Fitting it once on the real alignment makes the
    # real series special, and the nulls then reject pure noise 16-18% of the
    # time at p <= 0.05 (log item 125).
    def prepare(raw):
        features = transform(raw)
        if residualize and features.size:
            features, _ = _residualize_vlf(
                features, rows, anchors, anchor_index, train_anchor, ridge, residual_drivers
            )
        return features

    vlf = prepare(vlf_raw)
    residual_report = None
    if residualize and vlf.size:
        _, residual_report = _residualize_vlf(
            transform(vlf_raw), rows, anchors, anchor_index, train_anchor, ridge, residual_drivers
        )

    control_x, control_names = _controls(anchors, controls)
    control_cells = np.broadcast_to(control_x[:, None, :], (len(anchors), counts.shape[1], control_x.shape[1]))
    clustering_x = np.concatenate([recent, control_cells], axis=2)
    comparison = {"clustering": _fit_and_score(counts, clustering_x, vlf, train_anchor, holdout_anchor, ridge)}

    expected = None
    etas_summary = None
    if baseline in ("etas", "clustering_etas"):
        etas_counts, etas_summary = _etas_expected(
            anchors, cells, cell_centre, events_csv, target_magnitude_min, holdout_start, etas_device
        )
        if regional:
            etas_counts = etas_counts.sum(axis=1, keepdims=True)
        comparison["etas"] = _fit_and_score(
            counts, np.ascontiguousarray(control_cells), vlf, train_anchor, holdout_anchor, ridge,
            name="etas", expected=etas_counts,
        )
        # ETAS as a covariate on top of the cell-mean offset and recent counts.
        # ETAS alone is calibrated on months of catalog; the cell mean on the
        # current era. The covariate form lets each contribute what it knows.
        etas_feature = np.log(np.clip(etas_counts, 1e-6, None))[..., None]
        clustering_etas_x = np.concatenate([clustering_x, etas_feature], axis=2)
        comparison["clustering_etas"] = _fit_and_score(
            counts, clustering_etas_x, vlf, train_anchor, holdout_anchor, ridge, name="clustering_etas",
        )
        if baseline == "etas":
            base_x, name, expected = np.ascontiguousarray(control_cells), "etas", etas_counts
        else:
            base_x, name = clustering_etas_x, "clustering_etas"
    elif baseline == "clustering":
        base_x, name = clustering_x, "clustering"
    else:
        raise ValueError(f"unknown baseline {baseline!r}")

    def score(features):
        return _fit_and_score(
            counts, base_x, features, train_anchor, holdout_anchor, ridge, name=name, expected=expected
        )["vlf_increment"]

    real = comparison[name]
    real_increment = real["vlf_increment"]

    # Null 1: circular shift by any offset of at least 10% of the record.
    rng = np.random.default_rng(seed)
    low = max(1, int(0.1 * len(anchors)))
    any_offset = []
    for _ in range(shifts):
        offset = int(rng.integers(low, len(anchors) - low)) if len(anchors) > 2 * low else 1
        any_offset.append(score(prepare(np.roll(vlf_raw, offset, axis=0))))

    # Null 2: shift by whole days only, so each anchor keeps VLF from the same
    # time of day. A diurnal artifact survives this null; a precursor does not.
    day_aligned = [score(prepare(shifted)) for shifted in _day_shifted(vlf_raw, anchors)]
    report = {
        "schema": "elfquake.count_target.v1",
        "generated_at_utc": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "labeled_csv": str(labeled_csv),
        "events_csv": str(events_csv),
        "era_start_utc": era_start_utc,
        "target_magnitude_min": target_magnitude_min,
        "anchors": len(anchors),
        "cells": len(cells),
        "target_scope": target_scope,
        "holdout_start_utc": holdout_start,
        "last_anchor_utc": anchors[-1],
        "train_anchors": int(train_anchor.sum()),
        "holdout_anchors": int(holdout_anchor.sum()),
        "evidence": evidence,
        "split": {"holdout_start_utc": holdout_start, "holdout_end_utc": holdout_end_utc,
                  "train_anchors": int(train_anchor.sum()), "holdout_anchors": int(holdout_anchor.sum())},
        "vlf_source": vlf_source,
        "vlf_features": vlf_names,
        "vlf_residualized": residual_report,
        "baseline": name,
        "deviance": real["deviance"],
        "gain_vs_cell_mean": real["gain_vs_cell_mean"],
        "baseline_comparison": {key: value["deviance"] for key, value in comparison.items()},
        "etas": etas_summary,
        "controls": control_names,
        "vlf_increment": round(real_increment, 6),
        "vlf_null_any_offset": _null_summary(any_offset, real_increment),
        "vlf_null_day_aligned": _null_summary(day_aligned, real_increment),
        "note": (
            "Deviance gains are per held-out row. Rows overlap in time; read the "
            "evidence counts, not the row count, as the sample size."
        ),
    }
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    return report


DRIVER_COLUMNS = ("astro_kp", "astro_kp_max", "astro_dst_nt", "astro_dst_min_nt", "astro_f107")
HOUR_HARMONICS = 3


def driver_matrix(rows, anchors, anchor_index, which: str = "all"):
    """Known VLF drivers per anchor: hour harmonics plus space weather.

    Space-weather values come from the table's `astro_*` columns, already
    aligned to each anchor without look-ahead (`docs/astronomy-alignment.md`).
    """
    hours = np.array([int(a[11:13]) + int(a[14:16]) / 60 for a in anchors])
    columns, names = [], []
    for k in range(1, HOUR_HARMONICS + 1):
        columns += [np.sin(2 * np.pi * k * hours / 24), np.cos(2 * np.pi * k * hours / 24)]
        names += [f"hour_sin{k}", f"hour_cos{k}"]
    if which == "hour":
        return np.stack(columns, axis=1), names
    if which != "all":
        raise ValueError(f"residual drivers must be 'hour' or 'all', not {which!r}")
    space = np.full((len(anchors), len(DRIVER_COLUMNS)), np.nan)
    for row in rows:
        i = anchor_index[row["target_start_utc"]]
        for k, name in enumerate(DRIVER_COLUMNS):
            try:
                space[i, k] = float(row.get(name, ""))
            except (TypeError, ValueError):
                pass
    for k, name in enumerate(DRIVER_COLUMNS):
        if np.isfinite(space[:, k]).mean() > 0.5:
            columns.append(space[:, k])
            names.append(name)
    return np.stack(columns, axis=1), names


def _residualize_vlf(vlf, rows, anchors, anchor_index, train_anchor, ridge, which="all"):
    """B1: VLF minus its ridge fit on known drivers, fitted on training anchors only."""
    drivers, names = driver_matrix(rows, anchors, anchor_index, which)
    drivers = _impute(drivers, train_anchor)
    d_train, d_all = _standardize(drivers[train_anchor], drivers)
    design_train = np.hstack([np.ones((d_train.shape[0], 1)), d_train])
    design_all = np.hstack([np.ones((d_all.shape[0], 1)), d_all])
    penalty = ridge * np.eye(design_train.shape[1])
    penalty[0, 0] = 0.0
    coefficients = np.linalg.solve(
        design_train.T @ design_train + penalty, design_train.T @ vlf[train_anchor]
    )
    fitted = design_all @ coefficients
    residual = vlf - fitted
    holdout = ~train_anchor

    def r2(mask):
        total = ((vlf[mask] - vlf[mask].mean(axis=0)) ** 2).sum(axis=0)
        resid = ((vlf[mask] - fitted[mask]) ** 2).sum(axis=0)
        return np.where(total > 0, 1 - resid / np.maximum(total, 1e-12), np.nan)

    return residual, {
        "drivers": names,
        "driver_r2_train": [round(float(v), 4) for v in r2(train_anchor)],
        "driver_r2_holdout": [round(float(v), 4) for v in r2(holdout)],
    }


def _etas_expected(anchors, cells, cell_centre, events_csv, magnitude_min, holdout_start, device):
    """ETAS fitted on events before the holdout; expected 1-day counts per anchor and cell."""
    from elfquake.models.etas import Projection, days_since, fit_etas, read_catalog

    rectangles_deg = [cell_centre[j] for j in range(len(cells))]
    latitudes = [c[0] for c in rectangles_deg]
    longitudes = [c[1] for c in rectangles_deg]
    projection = Projection(float(np.mean(latitudes)), float(np.mean(longitudes)))
    times, lat, lon, mag = read_catalog(
        events_csv, magnitude_min=magnitude_min, rectangles_deg=rectangles_deg,
        origin_utc=ETAS_ORIGIN_UTC,
    )
    fit_end = float(days_since(ETAS_ORIGIN_UTC, [holdout_start])[0])
    model = fit_etas(
        times=times, latitudes=lat, longitudes=lon, magnitudes=mag, m0=magnitude_min,
        fit_start=ETAS_BURN_IN_DAYS, fit_end=fit_end, projection=projection, device=device,
    )
    # Forecasts condition on the whole catalog up to each anchor, not only on
    # events before the fit cut-off: parameters are frozen, history is not.
    model.times, model.x, model.y, model.magnitudes = (
        times, *projection.xy(lat, lon), mag
    )
    model.background_weights = _extend_weights(model.background_weights, len(times))
    rectangles = [projection.cell_rectangle(*cell) for cell in rectangles_deg]
    expected = model.expected_counts(
        anchor_days=days_since(ETAS_ORIGIN_UTC, anchors), horizon_days=1.0, rectangles=rectangles
    )
    return expected, model.summary()


def _extend_weights(weights, length):
    """Background weights for events after the fit cut-off: the fitted mean."""
    if len(weights) >= length:
        return weights[:length]
    return np.concatenate([weights, np.full(length - len(weights), float(weights.mean()))])


def _null_summary(values, real):
    if not values:
        return {"shifts": 0}
    null = np.array(values)
    return {
        "shifts": len(values),
        "mean": round(float(null.mean()), 6),
        "max": round(float(null.max()), 6),
        "p95": round(float(np.percentile(null, 95)), 6),
        "fraction_at_or_above_real": round(float((null >= real).mean()), 4),
        # Permutation p-value counting the real alignment as one draw.
        "p_value": round(float(((null >= real).sum() + 1) / (len(values) + 1)), 4),
    }


def _controls(anchors, controls):
    """Anchor-level nuisance terms placed in the baseline, not credited to VLF."""
    times = [parse_utc(anchor) for anchor in anchors]
    first = times[0]
    columns, names = [], []
    for control in controls:
        if control == "hour":
            hours = np.array([t.hour + t.minute / 60 for t in times])
            columns += [np.sin(2 * np.pi * hours / 24), np.cos(2 * np.pi * hours / 24)]
            names += ["hour_sin", "hour_cos"]
        elif control == "trend":
            columns.append(np.array([(t - first).total_seconds() / 86400 for t in times]))
            names.append("days_since_start")
        else:
            raise ValueError(f"unknown control {control!r}")
    if not columns:
        return np.zeros((len(anchors), 0)), []
    return np.stack(columns, axis=1), names


def _day_shifted(vlf, anchors):
    """VLF moved by whole days, wrapping, matched to the nearest anchor in time."""
    times = np.array([parse_utc(a).timestamp() for a in anchors])
    start = times[0]
    span_days = int(math.ceil((times[-1] - start) / 86400)) or 1
    span = span_days * 86400
    out = []
    for k in range(1, span_days):
        source = start + (times - start - k * 86400) % span
        nearest = np.clip(np.searchsorted(times, source), 1, len(times) - 1)
        left_closer = (source - times[nearest - 1]) < (times[nearest] - source)
        out.append(vlf[np.where(left_closer, nearest - 1, nearest)])
    return out


def _fit_and_score(counts, base_x, vlf, train_anchor, holdout_anchor, ridge, name="clustering",
                   expected=None):
    """Score `cell_mean`, `<name>` and `<name>_vlf` on held-out rows.

    Without `expected`, `<name>` is the cell-mean offset plus `base_x`. With
    `expected` (ETAS expected counts), the offset is log(expected) instead,
    `base_x` holds only controls, and `<name>_raw` scores ETAS as it stands.
    """
    anchors, cells = counts.shape
    observed = np.isfinite(counts)
    train = observed & train_anchor[:, None]
    holdout = observed & holdout_anchor[:, None]

    cell_rate = np.array([
        (counts[train[:, j], j].sum() + 0.5) / (train[:, j].sum() + 1.0) for j in range(cells)
    ])
    cell_offset = np.broadcast_to(np.log(cell_rate)[None, :], counts.shape)
    offset = cell_offset if expected is None else np.log(np.clip(expected, 1e-6, None))

    vlf_x = np.broadcast_to(vlf[:, None, :], (anchors, cells, vlf.shape[1])) if vlf.size else None
    full_x = np.concatenate([base_x, vlf_x], axis=2) if vlf_x is not None else base_x

    y_train, y_hold = counts[train], counts[holdout]
    deviance = {"cell_mean": _poisson_deviance(y_hold, np.exp(cell_offset[holdout]))}
    if expected is not None:
        deviance[f"{name}_raw"] = _poisson_deviance(y_hold, np.exp(offset[holdout]))
    for label, x in ((name, base_x), (f"{name}_vlf", full_x)):
        if x.shape[2] == 0:
            weights = _fit_poisson(np.zeros((y_train.size, 0)), y_train, offset[train], ridge)
            deviance[label] = _poisson_deviance(y_hold, np.exp(offset[holdout] + weights[0]))
            continue
        x_train, x_hold = _standardize(x[train], x[holdout])
        weights = _fit_poisson(x_train, y_train, offset[train], ridge)
        deviance[label] = _poisson_deviance(y_hold, np.exp(offset[holdout] + x_hold @ weights[1:] + weights[0]))
    base = deviance["cell_mean"]
    return {
        "deviance": {k: round(v, 6) for k, v in deviance.items()},
        "gain_vs_cell_mean": {k: round(base - v, 6) for k, v in deviance.items() if k != "cell_mean"},
        "vlf_increment": deviance[name] - deviance[f"{name}_vlf"],
    }


def _fit_poisson(x, y, offset, ridge, iterations: int = 50):
    """Ridge-penalized Poisson regression with an offset, by Newton's method."""
    design = np.hstack([np.ones((x.shape[0], 1)), x])
    weights = np.zeros(design.shape[1])
    penalty = ridge * np.eye(design.shape[1])
    penalty[0, 0] = 0.0
    for _ in range(iterations):
        eta = np.clip(offset + design @ weights, -30, 30)
        mu = np.exp(eta)
        gradient = design.T @ (y - mu) - penalty @ weights
        hessian = design.T @ (design * mu[:, None]) + penalty
        step = np.linalg.solve(hessian, gradient)
        weights += step
        if np.max(np.abs(step)) < 1e-8:
            break
    return weights


def _poisson_deviance(y, mu):
    mu = np.clip(mu, 1e-12, None)
    with np.errstate(divide="ignore", invalid="ignore"):
        term = np.where(y > 0, y * np.log(y / mu), 0.0)
    return float(np.mean(2.0 * (term - (y - mu))))


def _standardize(train, holdout):
    mean = train.mean(axis=0)
    scale = train.std(axis=0)
    scale = np.where(scale > 1e-9, scale, 1.0)
    # Clip so a held-out value far outside the training range cannot dominate
    # exp(eta); without this, one shifted image feature sent deviance to ~40.
    return np.clip((train - mean) / scale, -5, 5), np.clip((holdout - mean) / scale, -5, 5)


def _recent_counts(anchors, cells, cell_centre, events_csv, magnitude_min):
    """log1p of each cell's event count in the 1, 7 and 30 days before each anchor."""
    times_by_cell = _event_times_by_cell(cells, cell_centre, events_csv, magnitude_min)
    out = np.zeros((len(anchors), len(cells), len(RECENT_DAYS)))
    anchor_times = [parse_utc(anchor) for anchor in anchors]
    for j in range(len(cells)):
        times = times_by_cell[j]
        for i, anchor in enumerate(anchor_times):
            end = bisect_left(times, anchor)
            for k, days in enumerate(RECENT_DAYS):
                start = bisect_left(times, anchor - timedelta(days=days))
                out[i, j, k] = math.log1p(end - start)
    return out


def _event_times_by_cell(cells, cell_centre, events_csv, magnitude_min):
    times = defaultdict(list)
    for event in _read_csv(events_csv):
        try:
            magnitude = float(event.get("magnitude") or "nan")
            latitude, longitude = float(event["latitude"]), float(event["longitude"])
        except (TypeError, ValueError):
            continue
        if not magnitude >= magnitude_min:
            continue
        for j in range(len(cells)):
            lat, lon, size = cell_centre[j]
            if abs(latitude - lat) <= size / 2 and abs(longitude - lon) <= size / 2:
                times[j].append(parse_utc(event["event_time_utc"]))
    return {j: sorted(times[j]) for j in range(len(cells))}


def _evidence(counts, holdout_anchor, anchors, cells, cell_centre, events_csv, magnitude_min, holdout_start):
    """The sample-size numbers to print before any score."""
    def changes(values):
        values = values[np.isfinite(values)]
        return int((np.diff(values) != 0).sum())

    held = counts[holdout_anchor]
    binary = (counts > 0).astype(float)
    binary[~np.isfinite(counts)] = np.nan
    held_binary = binary[holdout_anchor]
    times_by_cell = _event_times_by_cell(cells, cell_centre, events_csv, magnitude_min)
    start = parse_utc(holdout_start)
    end = parse_utc(anchors[-1]) + timedelta(days=1)
    held_events = sum(1 for j in times_by_cell for t in times_by_cell[j] if start <= t < end)
    return {
        "full_record_count_changes": int(sum(changes(counts[:, j]) for j in range(counts.shape[1]))),
        "holdout_count_changes": int(sum(changes(held[:, j]) for j in range(held.shape[1]))),
        "full_record_binary_transitions": int(sum(changes(binary[:, j]) for j in range(binary.shape[1]))),
        "holdout_binary_transitions": int(sum(changes(held_binary[:, j]) for j in range(held.shape[1]))),
        "holdout_events_in_cells": int(held_events),
        "holdout_cells_with_events": int((np.nansum(held, axis=0) > 0).sum()),
    }


def _identity(values):
    return values


def _vlf_features(rows, anchors, anchor_index, source, embeddings_csv, components, train_anchor):
    """(raw matrix, feature names, transform). `transform(raw)` gives the model
    features, refitting anything fitted (PCA) on the training rows of `raw`."""
    if source == "none":
        return np.zeros((len(anchors), 0)), [], _identity
    if source == "image":
        names = sorted(
            name for name in rows[0]
            if name.startswith(IMAGE_PREFIX) and name not in IMAGE_BOOKKEEPING
        )
        values = np.full((len(anchors), len(names)), np.nan)
        for row in rows:
            i = anchor_index[row["target_start_utc"]]
            for k, name in enumerate(names):
                try:
                    values[i, k] = float(row[name])
                except (TypeError, ValueError):
                    pass
        keep = np.isfinite(values).mean(axis=0) > 0.5
        values, names = values[:, keep], [n for n, k in zip(names, keep) if k]
        return _impute(values, train_anchor), names, _identity
    if source == "embeddings":
        if embeddings_csv is None:
            raise ValueError("vlf_source 'embeddings' needs embeddings_csv")
        return _embedding_features(anchors, embeddings_csv, components, train_anchor)
    if source == "ionosphere":
        if embeddings_csv is None:
            raise ValueError("vlf_source 'ionosphere' needs the daily observables CSV")
        values, names = _ionosphere_features(anchors, embeddings_csv, train_anchor)
        return values, names, _identity
    raise ValueError(f"unknown vlf_source {source!r}")


def _embedding_features(anchors, embeddings_csv, components, train_anchor):
    """Most recent Cumiana tile ending at or before each anchor, reduced by PCA on training anchors."""
    tiles = [row for row in _read_csv(embeddings_csv) if row["source"] == "cumiana"]
    tiles.sort(key=lambda row: row["end_utc"])
    ends = [row["end_utc"] for row in tiles]
    columns = [name for name in tiles[0] if name.startswith("vlf_tile_emb_")]
    matrix = np.array([[float(row[name]) for name in columns] for row in tiles])
    values = np.full((len(anchors), len(columns)), np.nan)
    for i, anchor in enumerate(anchors):
        position = bisect_left(ends, anchor + "~") - 1  # last end <= anchor
        if position >= 0 and parse_utc(anchor) - parse_utc(ends[position]) <= timedelta(hours=1):
            values[i] = matrix[position]
    values = _impute(values, train_anchor)
    k = min(components, int(train_anchor.sum()), values.shape[1])

    def pca(raw):
        fit = raw[train_anchor]
        mean = fit.mean(axis=0)
        _, _, vt = np.linalg.svd(fit - mean, full_matrices=False)
        return (raw - mean) @ vt[:k].T

    names = [f"vlf_tile_pc{index:02d}" for index in range(k)]
    return values, names, pca


IONOSPHERE_FIELDS = ("dawn_shift_min", "dusk_shift_min", "night_level_db", "night_fluct_db")
IONOSPHERE_READY_HOURS = 4.5  # dusk window: sunset + 3 h + 90 min of lag search


def _ionosphere_features(anchors, daily_csv, train_anchor):
    """B2: the latest UTC day's natural-noise observables, averaged over bands.

    A day is usable only after its dusk window has closed (sunset +
    `IONOSPHERE_READY_HOURS`), so no anchor sees a value measured after it.
    """
    by_day: dict[str, dict[str, list[float]]] = {}
    ready: dict[str, str] = {}
    for row in _read_csv(daily_csv):
        if row.get("status") != "ok":
            continue
        day = row["date_utc"]
        ready[day] = (parse_utc(row["sunset_utc"]) + timedelta(hours=IONOSPHERE_READY_HOURS)).strftime(
            "%Y-%m-%dT%H:%M:%SZ")
        slot = by_day.setdefault(day, {name: [] for name in IONOSPHERE_FIELDS})
        for name in IONOSPHERE_FIELDS:
            try:
                slot[name].append(float(row[name]))
            except (TypeError, ValueError):
                pass
    days = sorted(by_day, key=lambda d: ready[d])
    ready_times = [ready[d] for d in days]
    values = np.full((len(anchors), len(IONOSPHERE_FIELDS)), np.nan)
    for i, anchor in enumerate(anchors):
        position = bisect_left(ready_times, anchor + "~") - 1
        if position < 0:
            continue
        slot = by_day[days[position]]
        values[i] = [np.mean(slot[n]) if slot[n] else np.nan for n in IONOSPHERE_FIELDS]
    names = [f"vlf_iono_{name}" for name in IONOSPHERE_FIELDS]
    return _impute(values, train_anchor), names


def _impute(values, train_anchor):
    means = np.nanmean(np.where(train_anchor[:, None], values, np.nan), axis=0)
    means = np.nan_to_num(means)
    return np.where(np.isfinite(values), values, means[None, :])


def _read_csv(path: Path) -> list[dict[str, str]]:
    with path.open(newline="", encoding="utf-8") as handle:
        return list(csv.DictReader(handle))
