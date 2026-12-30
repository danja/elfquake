"""ETAS on a long catalog: sparse fit and rolling yearly tests (experiment 1).

`etas.fit_etas` holds every event pair, which limits it to a few thousand
events. The Omori kernel is zero beyond `OMORI_MAX_DAYS`, so summing only the
pairs within that lag gives the same likelihood. Pairs are processed in blocks
of targets, with gradients accumulated, so memory stays bounded.

`etas.py` is left unchanged because the registered VLF test uses it.
"""

from __future__ import annotations

import csv
import math
from pathlib import Path

import numpy as np

from elfquake.features.common import parse_utc
from elfquake.models.etas import (
    BACKGROUND_BANDWIDTH_KM, OMORI_MAX_DAYS, PARAMETER_NAMES, EtasModel, Projection,
    _from_raw, _omori_cdf, _omori_partial_torch, _to_raw,
)
from elfquake.models.torch_device import describe_device, select_device


def load_catalog(path: Path, *, magnitude_min: float, start_utc: str):
    """Natural earthquakes as (days since start, lat, lon, magnitude), time-ordered."""
    origin = parse_utc(start_utc)
    rows = []
    with path.open(newline="", encoding="utf-8") as handle:
        for row in csv.DictReader(handle):
            if row["event_type"] != "earthquake" or not row["magnitude"]:
                continue
            days = (parse_utc(row["event_time_utc"]) - origin).total_seconds() / 86400
            magnitude = float(row["magnitude"])
            if days >= 0 and magnitude >= magnitude_min - 1e-9:
                rows.append((days, float(row["latitude"]), float(row["longitude"]), magnitude))
    return np.array(sorted(rows)).T


def target_blocks(times, fit_start, fit_end, max_pairs):
    """Slices of target indices, each with at most `max_pairs` pairs (or one target)."""
    first = np.searchsorted(times, times - OMORI_MAX_DAYS, side="right")
    last = np.searchsorted(times, times, side="left")       # strictly earlier events
    low, high = np.searchsorted(times, [fit_start, fit_end], side="left")
    blocks, begin, total = [], low, 0
    for j in range(low, high):
        size = last[j] - first[j]
        if j > begin and total + size > max_pairs:
            blocks.append((begin, j))
            begin, total = j, 0
        total += size
    if high > begin:
        blocks.append((begin, high))
    return blocks, first, last


def kernel_density(x, y, weights, device, block=2048):
    """Weighted Gaussian density per km^2 at each event, as in etas._background_density."""
    import torch

    xs, ys, w = (torch.tensor(v, dtype=torch.float64, device=device) for v in (x, y, weights))
    h2 = BACKGROUND_BANDWIDTH_KM ** 2
    out = [torch.exp(-((xs[i:i + block, None] - xs) ** 2 + (ys[i:i + block, None] - ys) ** 2) / (2 * h2)) @ w
           for i in range(0, len(xs), block)]
    return (torch.cat(out) / (2 * math.pi * h2 * w.sum())).cpu().numpy()


def fit_etas_sparse(*, times, latitudes, longitudes, magnitudes, m0, fit_start, fit_end, projection,
                    device="auto", adam_steps=600, declustering_rounds=2, start=None,
                    start_weights=None, max_pairs=4_000_000, missing=None, excluded=()) -> EtasModel:
    """Same model, bounds and objective as `etas.fit_etas`. `start` warm-starts the search.

    `missing` is (count, magnitude excess over m0) of unrecorded events that each
    event stands for as a trigger. `excluded` lists disjoint (start, end) times
    left out of the likelihood, both as targets and in the integral.
    """
    import torch

    keep = times < fit_end
    times, magnitudes = times[keep], magnitudes[keep]
    x, y = projection.xy(latitudes[keep], longitudes[keep])
    run_device = select_device(device)

    def tensor(values):
        return torch.tensor(np.asarray(values), dtype=torch.float64, device=run_device)

    t, m, xs, ys = tensor(times), tensor(magnitudes - m0), tensor(x), tensor(y)
    blocks, first, last = target_blocks(times, fit_start, fit_end, max_pairs)
    burn_in_blocks = target_blocks(times, 0.0, fit_start, max_pairs)[0]

    def pair_block(begin, end):
        sizes = last[begin:end] - first[begin:end]
        row = np.repeat(np.arange(end - begin), sizes)
        offsets = np.arange(sizes.sum()) - np.repeat(np.cumsum(sizes) - sizes, sizes)
        source = torch.tensor(np.repeat(first[begin:end], sizes) + offsets, device=run_device)
        row = torch.tensor(row, device=run_device)
        lag = t[begin:end][row] - t[source]
        r2 = (xs[begin:end][row] - xs[source]) ** 2 + (ys[begin:end][row] - ys[source]) ** 2
        return begin, end, row, source, lag, r2

    pairs = [pair_block(*block) for block in blocks]
    gaps = [(max(a, fit_start), min(b, fit_end)) for a, b in excluded if b > fit_start and a < fit_end]
    span = fit_end - fit_start - sum(b - a for a, b in gaps)
    signed = [(fit_end, 1.0), (fit_start, -1.0)] + [v for a, b in gaps for v in ((b, -1.0), (a, 1.0))]
    counted = torch.ones(len(t), dtype=torch.bool, device=run_device)
    for a, b in gaps:
        counted &= ~((t >= a) & (t < b))
    if missing is not None:
        missing_count, missing_excess = tensor(missing[0])[keep], tensor(missing[1])[keep]

    def productivity(p):
        kappa = torch.exp(p["alpha"] * m)
        if missing is not None:
            kappa = kappa + missing_count * torch.exp(p["alpha"] * missing_excess)
        return p["K"] * kappa

    def unpack(raw):
        return {name: _from_raw(name, raw[k]) for k, name in enumerate(PARAMETER_NAMES)}

    def block_intensity(p, u, block):
        begin, end, row, source, lag, r2 = block
        total = _omori_partial_torch(OMORI_MAX_DAYS, p["c"], p["p"])
        d = p["D"] ** 2 * torch.exp(p["gamma"] * m[source])
        rate = (productivity(p)[source] * (lag + p["c"]) ** (-p["p"]) / total
                * (p["q"] - 1) / (math.pi * d) * (1 + r2 / d) ** (-p["q"]))
        background = p["mu"] * u[begin:end]
        return background, background + torch.zeros_like(background).index_add(0, row, rate)

    def compensator(p):
        total = _omori_partial_torch(OMORI_MAX_DAYS, p["c"], p["p"])
        mass = sum(sign * _omori_partial_torch((edge - t).clamp(0, OMORI_MAX_DAYS), p["c"], p["p"])
                   for edge, sign in signed) / total
        return p["mu"] * span + (productivity(p) * mass).sum()

    def loss_and_gradient(raw, u):
        """Negative log-likelihood; accumulates its gradient into raw.grad block by block."""
        loss = compensator(unpack(raw))
        loss.backward()
        value = loss.detach()
        for block in pairs:
            part = -torch.log(block_intensity(unpack(raw), u, block)[1])[counted[block[0]:block[1]]].sum()
            part.backward()
            value = value + part.detach()
        return value

    weights = np.ones(len(times)) if start_weights is None else np.asarray(start_weights)
    params, log_likelihood = start, float("nan")
    for _ in range(declustering_rounds):
        u = tensor(kernel_density(x, y, weights, run_device))
        initial = params or {
            "mu": max(1e-3, 0.5 * sum(e - b for b, e in blocks) / span), "K": 0.3, "alpha": 1.0,
            "c": 0.01, "p": 1.1, "D": 2.0, "q": 1.5, "gamma": 0.5}
        raw = torch.tensor([_to_raw(name, initial[name]) for name in PARAMETER_NAMES],
                           dtype=torch.float64, device=run_device, requires_grad=True)
        if params is None:
            adam = torch.optim.Adam([raw], lr=0.05)
            for _ in range(adam_steps):
                adam.zero_grad()
                loss_and_gradient(raw, u)
                adam.step()
        lbfgs = torch.optim.LBFGS([raw], max_iter=200, line_search_fn="strong_wolfe")

        def closure():
            lbfgs.zero_grad()
            return loss_and_gradient(raw, u)

        lbfgs.step(closure)
        with torch.no_grad():
            p = unpack(raw)
            # Burn-in events also shape the background map, so they are weighted too.
            probability = np.empty(len(times))
            log_likelihood = -float(compensator(p))
            for block in pairs:
                background, intensity = block_intensity(p, u, block)
                probability[block[0]:block[1]] = (background / intensity).cpu().numpy()
                log_likelihood += float(torch.log(intensity)[counted[block[0]:block[1]]].sum())
            for block in burn_in_blocks:
                background, intensity = block_intensity(p, u, pair_block(*block))
                probability[block[0]:block[1]] = (background / intensity).cpu().numpy()
            params = {k: float(v) for k, v in p.items()}
        weights = probability
    return EtasModel(params=params, times=times, x=np.asarray(x), y=np.asarray(y), magnitudes=magnitudes,
                     m0=m0, background_weights=weights, projection=projection, fit_start=fit_start,
                     fit_end=fit_end, log_likelihood=log_likelihood, device=describe_device(run_device))


class Grid:
    """Regular latitude-longitude cells. `active` marks the cells that are scored."""

    def __init__(self, south, west, rows, columns, size, active, projection):
        self.rows, self.columns, self.size, self.active = rows, columns, size, active
        self.lat_edges = south + size * np.arange(rows + 1)
        self.lon_edges = west + size * np.arange(columns + 1)
        self.x_edges = projection.xy(np.zeros(columns + 1), self.lon_edges)[0]
        self.y_edges = projection.xy(self.lat_edges, np.zeros(rows + 1))[1]

    def index(self, x, y):
        """Position among active cells, or -1."""
        column = np.searchsorted(self.x_edges, x, side="right") - 1
        row = np.searchsorted(self.y_edges, y, side="right") - 1
        inside = (column >= 0) & (column < self.columns) & (row >= 0) & (row < self.rows)
        flat = np.where(inside, row * self.columns + column, 0)
        lookup = np.where(self.active, np.cumsum(self.active) - 1, -1)
        return np.where(inside, lookup[flat], -1)

    def density_mass(self, x, y, weights):
        """Share of the weighted Gaussian background in each active cell."""
        from scipy.special import erf

        scale = BACKGROUND_BANDWIDTH_KM * math.sqrt(2)
        px = np.diff(erf((self.x_edges[None] - x[:, None]) / scale), axis=1) / 2
        py = np.diff(erf((self.y_edges[None] - y[:, None]) / scale), axis=1) / 2
        return ((py * (weights / weights.sum())[:, None]).T @ px).ravel()[self.active]

    def trigger_mass(self, params, m0, x, y, magnitudes, samples=512, seed=7):
        """Share of each event's spatial kernel in each active cell (quasi Monte Carlo)."""
        from scipy.stats import qmc

        points = qmc.Sobol(2, seed=seed).random(samples)
        unit = np.sqrt((1 - points[:, 0]) ** (1 / (1 - params["q"])) - 1)
        reach = params["D"] * np.exp(params["gamma"] * (magnitudes - m0) / 2)
        cells = int(self.active.sum())
        out = np.zeros((len(x), cells + 1), dtype=np.float32)
        for k in range(samples):
            angle = 2 * math.pi * points[k, 1]
            cell = self.index(x + reach * unit[k] * math.cos(angle), y + reach * unit[k] * math.sin(angle))
            out[np.arange(len(x)), cell] += 1      # misses fall in the last column
        return out[:, :cells] / samples


def cascade_factor(params, magnitudes, m0, horizon):
    """Growth of the forecast from triggering by events inside the window itself.

    Events spread evenly over the window each trigger, on average, `n` times the
    share of Omori mass left before the window ends. Later generations repeat
    this. It assumes offspring stay in the cell, and is a mean correction only.
    """
    branching = float(np.mean(params["K"] * np.exp(params["alpha"] * (magnitudes - m0))))
    share = float(_omori_cdf(np.linspace(0, horizon, 2001), params).mean())
    return 1 / (1 - min(branching * share, 0.95))


def forecast(model: EtasModel, grid: Grid, catalog, anchors, horizon):
    """First-generation expected counts per anchor and active cell."""
    times, lat, lon, magnitudes = catalog
    x, y = model.projection.xy(lat, lon)
    p = model.params
    used = (times >= anchors[0] - OMORI_MAX_DAYS) & (times < anchors[-1])
    t, kappa = times[used], p["K"] * np.exp(p["alpha"] * (magnitudes[used] - model.m0))
    mass = grid.trigger_mass(p, model.m0, x[used], y[used], magnitudes[used])
    background = p["mu"] * horizon * grid.density_mass(model.x, model.y, model.background_weights)
    out = np.empty((len(anchors), mass.shape[1]))
    for a, anchor in enumerate(anchors):
        past = t < anchor
        elapsed = anchor - t[past]
        share = _omori_cdf(elapsed + horizon, p) - _omori_cdf(elapsed, p)
        out[a] = background + (kappa[past] * share) @ mass[past]
    return out
