"""Space-time ETAS baseline for fixed-cell count forecasts (option C1).

ETAS (epidemic-type aftershock sequence) is the field-standard model of
earthquake clustering. Any VLF claim must eventually add skill on top of it.
The conditional intensity is the usual Ogata (1998) form:

    lambda(t, x, y) = mu * u(x, y)
                      + sum_{t_i < t} kappa(m_i) g(t - t_i) f(x - x_i, y - y_i | m_i)

    kappa(m) = K exp(alpha (m - m0))                    productivity
    g(t)     = (t + c)^(-p) / Z(c, p, T_max), 0 <= t < T_max   Omori-Utsu, a pdf in t
    f(r | m) = (q - 1) / (pi d(m)) (1 + r^2 / d(m))^(-q),  d(m) = D^2 exp(gamma (m - m0))

with t in days and x, y in km on an equirectangular projection, so the
latitude-longitude cells become exact rectangles. `u` is a background density
from a weighted Gaussian kernel estimate, re-weighted by each event's
background probability (two rounds of stochastic declustering).

Omori is normalized over a finite horizon `OMORI_MAX_DAYS`. Normalizing over
infinite time ties K to p: as p approaches 1 the pdf's mass spreads to
infinity, K must diverge to hold the in-window rate, and the first fit did
exactly that (p = 1.000, K = 1.7e12). With a finite horizon, K is the expected
number of direct offspring within `OMORI_MAX_DAYS` and p is free either side of 1.

Parameters are fitted by maximum likelihood with torch (GPU when present) on
events before a cut-off only, so a forecast never sees its own targets.

Approximations, stated rather than hidden:

* The spatial integral of each triggering kernel over the study region is
  taken as 1, so triggering mass is not truncated at the region edge.
* A forecast for [T, T + H) integrates first-generation triggering from
  events before T, plus background. Events inside the window that trigger
  further events are not cascaded, so forecasts during an active sequence are
  low. This is the usual one-step approximation.
"""

from __future__ import annotations

import csv
import math
from datetime import datetime, timezone
from pathlib import Path

import numpy as np

from elfquake.features.common import parse_utc
from elfquake.models.torch_device import describe_device, select_device

KM_PER_DEG_LAT = 110.57
KM_PER_DEG_LON_EQUATOR = 111.32
BACKGROUND_BANDWIDTH_KM = 15.0
OMORI_MAX_DAYS = 365.0
PARAMETER_NAMES = ("mu", "K", "alpha", "c", "p", "D", "q", "gamma")
# Physically sensible bounds, enforced by a sigmoid transform. Without them a
# catalog with no clustering lets the triggering kernel stretch to mimic the
# background, and the fit runs to infinity (seen on a synthetic test).
# mu is per day over the region; K is direct offspring within OMORI_MAX_DAYS
# at m0; c is days; D is km.
BOUNDS = {
    "mu": (1e-4, 1e3), "K": (1e-4, 5.0), "alpha": (0.05, 4.0), "c": (1e-5, 1.0),
    "p": (0.5, 2.5), "D": (0.05, 50.0), "q": (1.05, 4.0), "gamma": (0.0, 3.0),
}
LOG_SCALED = {"mu", "K", "c", "D"}


class Projection:
    def __init__(self, latitude0: float, longitude0: float) -> None:
        self.latitude0 = latitude0
        self.longitude0 = longitude0
        self.km_per_deg_lon = KM_PER_DEG_LON_EQUATOR * math.cos(math.radians(latitude0))

    def xy(self, latitude, longitude):
        return (
            (np.asarray(longitude) - self.longitude0) * self.km_per_deg_lon,
            (np.asarray(latitude) - self.latitude0) * KM_PER_DEG_LAT,
        )

    def cell_rectangle(self, latitude: float, longitude: float, size: float):
        x0, y0 = self.xy(latitude - size / 2, longitude - size / 2)
        x1, y1 = self.xy(latitude + size / 2, longitude + size / 2)
        return float(x0), float(x1), float(y0), float(y1)


class EtasModel:
    """A fitted ETAS model plus the catalog it conditions on."""

    def __init__(self, *, params, times, x, y, magnitudes, m0, background_weights,
                 projection, fit_start, fit_end, log_likelihood, device):
        self.params = params
        self.times = times
        self.x = x
        self.y = y
        self.magnitudes = magnitudes
        self.m0 = m0
        self.background_weights = background_weights
        self.projection = projection
        self.fit_start = fit_start
        self.fit_end = fit_end
        self.log_likelihood = log_likelihood
        self.device = device

    def summary(self) -> dict[str, object]:
        p = self.params
        return {
            "parameters": {name: round(float(p[name]), 6) for name in PARAMETER_NAMES},
            "branching_ratio": round(float(_branching_ratio(p, self.magnitudes, self.m0)), 4),
            "background_fraction": round(float(self.background_weights.mean()), 4),
            "fit_events": int(((self.times >= self.fit_start) & (self.times < self.fit_end)).sum()),
            "fit_start_day": round(float(self.fit_start), 3),
            "fit_end_day": round(float(self.fit_end), 3),
            "log_likelihood": round(float(self.log_likelihood), 3),
            "m0": self.m0,
            "device": self.device,
        }

    def expected_counts(self, *, anchor_days: np.ndarray, horizon_days: float,
                        rectangles: list[tuple[float, float, float, float]],
                        samples: int = 4000, seed: int = 7, trigger_catalog=None) -> np.ndarray:
        """Expected events in each rectangle over [anchor, anchor + horizon).

        Background plus first-generation triggering from every catalog event
        strictly before the anchor.
        """
        p = self.params
        background = self._background_cell_mass(rectangles)
        # Only triggering sees updates. The fitted background and summary stay fixed.
        if trigger_catalog is None:
            times, x, y, magnitudes = self.times, self.x, self.y, self.magnitudes
        else:
            times, lat, lon, magnitudes = trigger_catalog
            x, y = self.projection.xy(lat, lon)
        spatial = self._trigger_cell_mass(rectangles, samples, seed, x, y, magnitudes)
        kappa = p["K"] * np.exp(p["alpha"] * (magnitudes - self.m0))
        out = np.zeros((len(anchor_days), len(rectangles)))
        for a, start in enumerate(anchor_days):
            before = times < start
            if before.any():
                elapsed = start - times[before]
                mass = _omori_cdf(elapsed + horizon_days, p) - _omori_cdf(elapsed, p)
                out[a] = (kappa[before] * mass) @ spatial[before]
            out[a] += p["mu"] * horizon_days * background
        return out

    def _background_cell_mass(self, rectangles):
        from scipy.special import erf

        weights = self.background_weights / self.background_weights.sum()
        h = BACKGROUND_BANDWIDTH_KM * math.sqrt(2.0)
        mass = []
        for x0, x1, y0, y1 in rectangles:
            px = 0.5 * (erf((x1 - self.x) / h) - erf((x0 - self.x) / h))
            py = 0.5 * (erf((y1 - self.y) / h) - erf((y0 - self.y) / h))
            mass.append(float((weights * px * py).sum()))
        return np.array(mass)

    def _trigger_cell_mass(self, rectangles, samples, seed, x, y, magnitudes):
        """Fraction of each event's spatial kernel inside each rectangle (Monte Carlo)."""
        p = self.params
        rng = np.random.default_rng(seed)
        uniform = rng.random(samples)
        angle = rng.random(samples) * 2 * np.pi
        # Inverse CDF of r for f(r|m): F(r) = 1 - (1 + r^2/d)^(1-q).
        unit_r2 = (1.0 - uniform) ** (1.0 / (1.0 - p["q"])) - 1.0
        out = np.zeros((len(magnitudes), len(rectangles)))
        d = p["D"] ** 2 * np.exp(p["gamma"] * (magnitudes - self.m0))
        for i in range(len(magnitudes)):
            r = np.sqrt(unit_r2 * d[i])
            sx = x[i] + r * np.cos(angle)
            sy = y[i] + r * np.sin(angle)
            for k, (x0, x1, y0, y1) in enumerate(rectangles):
                out[i, k] = np.mean((sx >= x0) & (sx < x1) & (sy >= y0) & (sy < y1))
        return out


def read_catalog(events_csv: Path, *, magnitude_min: float, rectangles_deg, origin_utc: str):
    """Events at or above `magnitude_min` inside any of the (lat, lon, size) cells."""
    origin = parse_utc(origin_utc)
    rows = []
    with events_csv.open(newline="", encoding="utf-8") as handle:
        for event in csv.DictReader(handle):
            try:
                magnitude = float(event["magnitude"])
                latitude, longitude = float(event["latitude"]), float(event["longitude"])
            except (KeyError, TypeError, ValueError):
                continue
            if magnitude < magnitude_min:
                continue
            if not any(abs(latitude - la) <= s / 2 and abs(longitude - lo) <= s / 2
                       for la, lo, s in rectangles_deg):
                continue
            days = (parse_utc(event["event_time_utc"]) - origin).total_seconds() / 86400.0
            rows.append((days, latitude, longitude, magnitude))
    rows.sort()
    array = np.array(rows, dtype=np.float64).reshape(-1, 4)
    return array[:, 0], array[:, 1], array[:, 2], array[:, 3]


def fit_etas(*, times, latitudes, longitudes, magnitudes, m0, fit_start, fit_end,
             projection: Projection, device: str = "auto", steps: int = 600,
             declustering_rounds: int = 2) -> EtasModel:
    """Maximum-likelihood ETAS on events in [fit_start, fit_end) given all earlier history."""
    import torch

    keep = times < fit_end
    times, latitudes, longitudes, magnitudes = (
        times[keep], latitudes[keep], longitudes[keep], magnitudes[keep]
    )
    x, y = projection.xy(latitudes, longitudes)
    run_device = select_device(device)
    weights = np.ones(len(times))
    params = None
    log_likelihood = float("nan")
    for _ in range(declustering_rounds):
        u = _background_density(x, y, weights)
        params, log_likelihood, background_prob = _maximize(
            times, x, y, magnitudes, m0, u, fit_start, fit_end, run_device, steps, params
        )
        weights = background_prob
    return EtasModel(
        params=params, times=times, x=np.asarray(x), y=np.asarray(y), magnitudes=magnitudes,
        m0=m0, background_weights=weights, projection=projection, fit_start=fit_start,
        fit_end=fit_end, log_likelihood=log_likelihood, device=describe_device(run_device),
    )


def _background_density(x, y, weights):
    """Weighted Gaussian kernel density (per km^2) evaluated at each event."""
    dx = x[:, None] - x[None, :]
    dy = y[:, None] - y[None, :]
    h2 = BACKGROUND_BANDWIDTH_KM ** 2
    kernel = np.exp(-(dx ** 2 + dy ** 2) / (2 * h2)) / (2 * np.pi * h2)
    w = weights / weights.sum()
    return kernel @ w


def _maximize(times, x, y, magnitudes, m0, u, fit_start, fit_end, device, steps, start):
    import torch

    dtype = torch.float64
    t = torch.tensor(times, dtype=dtype, device=device)
    m = torch.tensor(magnitudes - m0, dtype=dtype, device=device)
    xs = torch.tensor(x, dtype=dtype, device=device)
    ys = torch.tensor(y, dtype=dtype, device=device)
    u_t = torch.tensor(u, dtype=dtype, device=device)
    target = (t >= fit_start) & (t < fit_end)
    dt = t[:, None] - t[None, :]                     # row j (target), column i (trigger)
    earlier = dt > 0
    r2 = (xs[:, None] - xs[None, :]) ** 2 + (ys[:, None] - ys[None, :]) ** 2
    span = fit_end - fit_start

    initial = start or {"mu": max(1e-3, 0.5 * float(target.sum()) / span), "K": 0.3,
                        "alpha": 1.0, "c": 0.01, "p": 1.1, "D": 2.0, "q": 1.5, "gamma": 0.5}
    raw = torch.tensor(
        [_to_raw(name, initial[name]) for name in PARAMETER_NAMES],
        dtype=dtype, device=device, requires_grad=True,
    )

    def unpack(z):
        return {name: _from_raw(name, z[k]) for k, name in enumerate(PARAMETER_NAMES)}

    def components(z):
        p = unpack(z)
        kappa = p["K"] * torch.exp(p["alpha"] * m)
        lag = dt.clamp_min(0)
        omori = torch.where(
            lag < OMORI_MAX_DAYS,
            (lag + p["c"]) ** (-p["p"]) / _omori_partial_torch(OMORI_MAX_DAYS, p["c"], p["p"]),
            torch.zeros_like(lag),
        )
        d = p["D"] ** 2 * torch.exp(p["gamma"] * m)
        spatial = (p["q"] - 1) / (math.pi * d[None, :]) * (1 + r2 / d[None, :]) ** (-p["q"])
        trigger = torch.where(earlier, kappa[None, :] * omori * spatial, torch.zeros_like(dt))
        background = p["mu"] * u_t
        intensity = background + trigger.sum(dim=1)
        elapsed_end = (fit_end - t).clamp_min(0)
        elapsed_start = (fit_start - t).clamp_min(0)
        total = _omori_partial_torch(OMORI_MAX_DAYS, p["c"], p["p"])
        cdf = lambda s: _omori_partial_torch(s.clamp_max(OMORI_MAX_DAYS), p["c"], p["p"]) / total
        compensator = p["mu"] * span + (kappa * (cdf(elapsed_end) - cdf(elapsed_start))).sum()
        log_likelihood = torch.log(intensity[target]).sum() - compensator
        return log_likelihood, background / intensity

    optimizer = torch.optim.Adam([raw], lr=0.05)
    for step in range(steps):
        optimizer.zero_grad()
        loss = -components(raw)[0]
        loss.backward()
        optimizer.step()
    lbfgs = torch.optim.LBFGS([raw], max_iter=200, line_search_fn="strong_wolfe")

    def closure():
        lbfgs.zero_grad()
        loss = -components(raw)[0]
        loss.backward()
        return loss

    lbfgs.step(closure)
    with torch.no_grad():
        log_likelihood, background_prob = components(raw)
        params = {k: float(v) for k, v in unpack(raw).items()}
    return params, float(log_likelihood), background_prob.cpu().numpy()


def _to_raw(name, value):
    low, high = BOUNDS[name]
    if name in LOG_SCALED:
        low, high, value = math.log(low), math.log(high), math.log(value)
    fraction = min(max((value - low) / (high - low), 1e-4), 1 - 1e-4)
    return math.log(fraction / (1 - fraction))


def _from_raw(name, z):
    import torch

    low, high = BOUNDS[name]
    if name in LOG_SCALED:
        return torch.exp(math.log(low) + (math.log(high) - math.log(low)) * torch.sigmoid(z))
    return low + (high - low) * torch.sigmoid(z)


def _omori_partial_torch(s, c, p):
    """Integral of (t + c)^(-p) over [0, s], stable through p = 1."""
    import torch

    s = torch.as_tensor(s, dtype=c.dtype, device=c.device)
    one_minus = 1.0 - p
    near_one = one_minus.abs() < 1e-6
    safe = torch.where(near_one, torch.full_like(one_minus, 1e-6), one_minus)
    power = ((s + c) ** safe - c ** safe) / safe
    return torch.where(near_one, torch.log((s + c) / c), power)


def _omori_partial(s, c, p):
    s = np.asarray(s, dtype=np.float64)
    if abs(1.0 - p) < 1e-6:
        return np.log((s + c) / c)
    return ((s + c) ** (1.0 - p) - c ** (1.0 - p)) / (1.0 - p)


def _omori_cdf(elapsed, p):
    clipped = np.minimum(np.asarray(elapsed, dtype=np.float64), OMORI_MAX_DAYS)
    return _omori_partial(clipped, p["c"], p["p"]) / _omori_partial(OMORI_MAX_DAYS, p["c"], p["p"])


def _branching_ratio(p, magnitudes, m0):
    """Mean expected direct offspring (within OMORI_MAX_DAYS) per event over the catalog's magnitudes."""
    return float(np.mean(p["K"] * np.exp(p["alpha"] * (magnitudes - m0))))


def days_since(origin_utc: str, stamps: list[str]) -> np.ndarray:
    origin = parse_utc(origin_utc)
    return np.array([(parse_utc(s) - origin).total_seconds() / 86400.0 for s in stamps])


def utc_now() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def cell_indices(lat, lon, cells_deg):
    """Assign shared boundaries to the first matching cell."""
    cell_of = np.full(len(lat), -1)
    for k, (la, lo, size) in enumerate(cells_deg):
        inside = (np.abs(lat - la) <= size / 2) & (np.abs(lon - lo) <= size / 2) & (cell_of < 0)
        cell_of[inside] = k
    return cell_of


def _cell_deviance(observed, mu):
    mu = np.clip(mu, 1e-12, None)
    with np.errstate(divide="ignore", invalid="ignore"):
        term = np.where(observed > 0, observed * np.log(observed / mu), 0.0)
    return 2.0 * (term - (observed - mu))


def daily_deviance(observed, mu):
    return _cell_deviance(observed, mu).mean(axis=1)


def catalog_check(*, events_csv: Path, cells_deg, magnitude_min: float, origin_utc: str,
                  burn_in_days: float, fit_end_utc: str, test_end_utc: str,
                  step_hours: float = 24.0, device: str = "auto",
                  original_cells: int | None = None) -> dict[str, object]:
    """ETAS against stationary per-cell rates on catalog-only 1-day counts.

    Needs no VLF, so it can use months of catalog. Fit on [burn_in, fit_end),
    then forecast daily windows in [fit_end, test_end) with frozen parameters
    and history up to each anchor. `cell_rate` is each cell's mean daily count
    over the fit period. Scored by mean Poisson deviance per cell-day.
    """
    times, lat, lon, mag = read_catalog(
        events_csv, magnitude_min=magnitude_min, rectangles_deg=cells_deg, origin_utc=origin_utc
    )
    projection = Projection(float(np.mean([c[0] for c in cells_deg])),
                            float(np.mean([c[1] for c in cells_deg])))
    fit_end = float(days_since(origin_utc, [fit_end_utc])[0])
    test_end = float(days_since(origin_utc, [test_end_utc])[0])
    model = fit_etas(times=times, latitudes=lat, longitudes=lon, magnitudes=mag, m0=magnitude_min,
                     fit_start=burn_in_days, fit_end=fit_end, projection=projection, device=device)
    rectangles = [projection.cell_rectangle(*cell) for cell in cells_deg]
    anchors = np.arange(fit_end, test_end - 1.0 + 1e-9, step_hours / 24.0)
    expected = model.expected_counts(
        anchor_days=anchors, horizon_days=1.0, rectangles=rectangles,
        trigger_catalog=(times, lat, lon, mag),
    )

    cell_of = cell_indices(lat, lon, cells_deg)
    observed = np.zeros_like(expected)
    for a, start in enumerate(anchors):
        window = (times >= start) & (times < start + 1.0)
        observed[a] = np.bincount(cell_of[window], minlength=len(cells_deg))
    fit_window = (times >= burn_in_days) & (times < fit_end)
    rate = np.bincount(cell_of[fit_window], minlength=len(cells_deg)) / (fit_end - burn_in_days)
    rate = np.maximum(rate, 0.5 / (fit_end - burn_in_days))

    def per_day(mu):
        return daily_deviance(observed, mu)

    def deviance(mu):
        return float(per_day(mu).mean())

    cell_rate = np.broadcast_to(rate[None, :], expected.shape)
    gain = per_day(cell_rate) - per_day(expected)
    rng = np.random.default_rng(11)
    block = 7
    starts = np.arange(0, max(1, len(gain) - block + 1))
    boot = []
    for _ in range(2000):
        picks = rng.choice(starts, size=int(np.ceil(len(gain) / block)))
        boot.append(np.concatenate([gain[i:i + block] for i in picks])[:len(gain)].mean())
    days_with_events = int((observed.sum(axis=1) > 0).sum())
    report = {
        "etas": model.summary(),
        "test_days": int(len(anchors)),
        "test_events": int(observed.sum()),
        "test_cell_days_with_events": int((observed > 0).sum()),
        "days_with_events": days_with_events,
        "deviance": {
            "cell_rate": round(deviance(cell_rate), 6),
            "etas": round(deviance(expected), 6),
        },
        "etas_gain_per_cell_day": {
            "mean": round(float(gain.mean()), 6),
            "ci95_weekly_block_bootstrap": [round(float(np.percentile(boot, 2.5)), 6),
                                            round(float(np.percentile(boot, 97.5)), 6)],
        },
        "mean_daily_total": {
            "observed": round(float(observed.sum(axis=1).mean()), 3),
            "cell_rate": round(float(rate.sum()), 3),
            "etas": round(float(expected.sum(axis=1).mean()), 3),
        },
    }
    if original_cells is not None:
        if not 0 < original_cells < len(cells_deg):
            raise ValueError("need both original and additional cells")
        report["per_cell"] = {
            "events": observed.sum(axis=0).astype(int).tolist(),
            "cell_rate": _cell_deviance(observed, cell_rate).mean(axis=0).tolist(),
            "etas": _cell_deviance(observed, expected).mean(axis=0).tolist(),
        }
        report["groups"] = {}
        for name, group in (("original", slice(None, original_cells)),
                            ("additional", slice(original_cells, None))):
            y = observed[:, group]
            report["groups"][name] = {
                "cells": y.shape[1], "events": int(y.sum()),
                "deviance": {
                    key: float(daily_deviance(y, mu[:, group]).mean())
                    for key, mu in (("cell_rate", cell_rate), ("etas", expected))
                },
            }
    return report
