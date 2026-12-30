"""Neural correction to the corrected ETAS model, with its forecast as the offset.

    python -m elfquake.models.etas_neural run --events <M2 catalog.csv> --simulated <sim.npz> --out <dir>
    python -m elfquake.models.etas_neural score --store <dir>/*.npz --simulated <sim.npz> --out <report.json>

One-day M2.5+ counts per 0.5 degree cell. Each model outputs a multiplier on the
mean of `both` and a negative binomial shape per cell and day:

* `both_wide`: no network. One shape chosen on earlier test years. The reference.
* `recalibrated`: a network that sees only quantities ETAS already uses. The control.
* `linear`: a linear map of all inputs.
* `network`: the same network as `recalibrated`, with the extra catalog inputs.
* `placebo`: as `network`, with the extra inputs taken from other dates.

Added after those were scored, to see what the control had learned:

* `shape_only`: no network. log shape = a + b log(mean), with the mean unchanged.
* `level`: as `shape_only`, and log multiplier = c + d log(mean).

The question is whether `network` beats `recalibrated`. Settings were fixed before
any score was seen. For each test year, training uses earlier years only, and the
ETAS offsets of those years were themselves out of sample.
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path

import numpy as np

from elfquake.models.etas import Projection, cell_indices, select_device
from elfquake.models.etas_long import load_catalog
from elfquake.models.etas_rolling import M0, SEQUENCE_YEARS, START, TARGET_LARGE, interval, scoring_grid
from elfquake.models.etas_sequences import CATALOG_MIN, expected, neighbours
from elfquake.models.etas_simulation import choose_shape, log_score
from elfquake.models.seismic_coverage import grids, italy_polygons

FIRST_TEST = 2013            # at least four training years, with L'Aquila and Emilia
TRAINED = ("recalibrated", "linear", "network", "placebo")
FORMULAS = ("shape_only", "level")
MODELS = ("both_wide", *TRAINED, *FORMULAS)
SEEDS, STEPS, DAYS_PER_STEP, WIDTH, RATE, DECAY = 5, 1500, 128, 64, 2e-3, 1e-2
PLACEBO_SHIFT = 500          # days
START_SHAPE = 0.1


def windowed(t, cells, values, anchors, length, size, how):
    """Per anchor and cell: count or maximum of `values` over the `length` days before the anchor."""
    out = np.zeros((len(anchors), size), dtype=np.float32)
    first, last = np.searchsorted(t, anchors - length), np.searchsorted(t, anchors)
    for i, (a, b) in enumerate(zip(first, last)):
        if how == "count":
            out[i] = np.bincount(cells[a:b], minlength=size)
        else:
            np.maximum.at(out[i], cells[a:b], values[a:b])
    return out


def etas_inputs(daily):
    scaled = (1 + daily["week_observed"]) / (1 + daily["missing_week"])
    return np.stack([np.log(daily["missing_background"]), np.log(daily["missing_ahead"] + 1e-6), np.log(scaled),
                     np.log1p(daily["week_observed"]), np.log(daily["missing_week"] + 1e-6)], axis=-1)


def extra_inputs(t, cells, magnitudes, anchors, touching):
    """Catalog summaries that ETAS does not use, from events strictly before each anchor."""
    size = len(touching)
    small, main = magnitudes < M0 - 1e-9, magnitudes >= M0 - 1e-9
    count = lambda pick, days: windowed(t[pick], cells[pick], None, anchors, days, size, "count")
    top = lambda days: windowed(t, cells, magnitudes - CATALOG_MIN + 0.1, anchors, days, size, "max")
    columns = []
    for days in (1, 7, 30, 365):
        small_count, main_count = count(small, days), count(main, days)
        columns += [np.log1p(small_count), np.log1p(main_count), np.log1p(small_count @ touching), top(days)]
        national = np.log1p(np.stack([small_count.sum(axis=1), main_count.sum(axis=1)], axis=1))
        columns += [np.repeat(v[:, None], size, axis=1) for v in national.T]
    # Mean magnitude excess nearby over 30 and 365 days, shrunk to the usual 0.4: a b-value measure.
    for days in (30, 365):
        first, last = np.searchsorted(t, anchors - days), np.searchsorted(t, anchors)
        total = np.stack([np.bincount(cells[a:b], magnitudes[a:b] - CATALOG_MIN, size) for a, b in zip(first, last)])
        number = count(np.ones(len(t), dtype=bool), days)
        columns.append((total @ touching + 0.4 * 10) / (number @ touching + 10))
    # Days since the last M4+ in the cell or beside it.
    since = np.full((len(anchors), size), 3000.0)
    for i, anchor in enumerate(anchors):
        past = (t < anchor) & (magnitudes >= TARGET_LARGE - 1e-9)
        latest = np.full(size, -np.inf)
        np.maximum.at(latest, cells[past], t[past])
        since[i] = np.minimum(anchor - np.where(touching > 0, latest, -np.inf).max(axis=1), 3000.0)
    columns.append(np.log(since + 0.1))
    return np.stack(columns, axis=-1).astype(np.float32)


def fit_predict(inputs, offset, observed, train, test, *, hidden, device, seeds=SEEDS, steps=STEPS):
    """Per seed, (log multiplier, log shape) for the test days. Starts at the offset itself."""
    import torch

    run_device = select_device(device)
    flat = inputs[train].reshape(-1, inputs.shape[-1])
    centre, scale = flat.mean(axis=0), flat.std(axis=0) + 1e-6
    tensor = lambda v: torch.tensor(np.asarray(v), dtype=torch.float32, device=run_device)
    x = tensor(np.clip((inputs - centre) / scale, -8, 8))
    logs, y = tensor(np.log(offset)), tensor(observed)
    days = torch.tensor(np.flatnonzero(train), device=run_device)
    generator = torch.Generator(device="cpu").manual_seed(20261230)
    sizes = [x.shape[-1], WIDTH, WIDTH, 2] if hidden else [x.shape[-1], 2]
    weights, biases = [], []
    for i, (a, b) in enumerate(zip(sizes, sizes[1:])):
        last = i == len(sizes) - 2
        w = torch.zeros(seeds, a, b) if last else torch.randn(seeds, a, b, generator=generator) / a ** 0.5
        weights.append(w.to(run_device).requires_grad_())
        biases.append(torch.zeros(seeds, 1, b, device=run_device, requires_grad=True))

    def forward(pick):
        h = x[pick].reshape(1 if pick.dim() == 1 else seeds, -1, x.shape[-1])
        for i, (w, b) in enumerate(zip(weights, biases)):
            h = h @ w + b
            if i < len(weights) - 1:
                h = torch.nn.functional.silu(h)
        shape = (seeds, pick.shape[-1], x.shape[1])
        return (3 * torch.tanh(h[..., 0] / 3)).reshape(shape), (np.log(START_SHAPE) + 4 * torch.tanh(h[..., 1] / 4)).reshape(shape)

    def loss(pick):
        multiplier, log_r = forward(pick)
        m, r, n = logs[pick] + multiplier, torch.exp(log_r), y[pick]
        total = torch.logaddexp(m, log_r)
        value = torch.lgamma(n + r) - torch.lgamma(r) + r * (log_r - total) + n * (m - total)
        return -value.sum(dim=(1, 2)).mean() / pick.shape[-1]

    optimiser = torch.optim.AdamW([{"params": weights, "weight_decay": DECAY}, {"params": biases, "weight_decay": 0.0}],
                                  lr=RATE)
    schedule = torch.optim.lr_scheduler.CosineAnnealingLR(optimiser, steps)
    for _ in range(steps):
        pick = days[torch.randint(len(days), (seeds, DAYS_PER_STEP), generator=generator).to(run_device)]
        optimiser.zero_grad()
        loss(pick).backward()
        torch.nn.utils.clip_grad_norm_(weights + biases, 5.0)
        optimiser.step()
        schedule.step()
    with torch.no_grad():
        wanted = torch.tensor(np.flatnonzero(test), device=run_device)
        parts = [forward(chunk) for chunk in wanted.split(200)]
    return tuple(torch.cat([p[k] for p in parts], dim=1).cpu().numpy() for k in (0, 1))


def fit_formula(offset, observed, train, *, change_mean, device="auto"):
    """(a, b, c, d) of `level`, or (a, b, 0, 0) of `shape_only`, by maximum likelihood."""
    import torch

    tensor = lambda v: torch.tensor(np.asarray(v), dtype=torch.float64, device=select_device(device))
    logs, n = tensor(np.log(offset[train])), tensor(observed[train])
    free = tensor([np.log(START_SHAPE), 0.0, 0.0, 0.0]).requires_grad_()
    mask = tensor([1.0, 1.0, 1.0, 1.0] if change_mean else [1.0, 1.0, 0.0, 0.0])
    search = torch.optim.LBFGS([free], max_iter=100, line_search_fn="strong_wolfe")

    def closure():
        search.zero_grad()
        a, b, c, d = free * mask
        log_r, m = a + b * logs, logs + c + d * logs
        rate, total = torch.exp(log_r), torch.logaddexp(m, log_r)
        value = -(torch.lgamma(n + rate) - torch.lgamma(rate) + rate * (log_r - total) + n * (m - total)).sum() / n.sum()
        value.backward()
        return value

    search.step(closure)
    return (free * mask).detach().cpu().numpy()


def load(events_csv, simulated):
    store = np.load(simulated)
    wanted = ("anchor", "year", "all", "large", "fraction", "week_observed", "missing_background", "missing_ahead",
              "missing_week", "missing_cascade")
    daily = {k: store[f"daily/{k}"] for k in wanted}
    polygons = italy_polygons()
    region = grids(polygons)[1]
    projection = Projection(*np.mean(region, axis=0)[:2])
    grid = scoring_grid(projection, polygons)
    t, lat, lon, mag = load_catalog(events_csv, magnitude_min=CATALOG_MIN, start_utc=START)
    keep = cell_indices(lat, lon, region) >= 0
    cells = grid.index(*projection.xy(lat[keep], lon[keep]))
    inside = cells >= 0
    extra = extra_inputs(t[keep][inside], cells[inside], mag[keep][inside], daily["anchor"], neighbours(grid))
    return daily, etas_inputs(daily).astype(np.float32), extra


def run(events_csv, simulated, years, out_dir, device="auto"):
    """Writes one file per test year, and skips years already written."""
    daily, own, extra = load(events_csv, simulated)
    offset = expected(daily, "missing", 1.0)
    everything = np.concatenate([own, extra], axis=-1)
    for year in years:
        path, out = out_dir / f"{year}.npz", {}
        if path.exists():
            continue
        train, test = daily["year"] < year, daily["year"] == year
        shifted = extra.copy()
        for part in (train, test):
            # Roll inside each part, so the placebo never carries later data into training.
            rows = np.flatnonzero(part)
            shifted[rows] = extra[np.roll(rows, PLACEBO_SHIFT % len(rows))]
        chosen = {"recalibrated": (own, True), "linear": (everything, False), "network": (everything, True),
                  "placebo": (np.concatenate([own, shifted], axis=-1), True)}
        for name, (inputs, hidden) in chosen.items():
            multiplier, log_r = fit_predict(inputs, offset, daily["all"], train, test, hidden=hidden, device=device)
            out[f"{year}/{name}_multiplier"], out[f"{year}/{name}_log_shape"] = multiplier, log_r
        np.savez_compressed(path, **out)
        print(year, flush=True)


def cell_log_score(observed, mean, shape):
    """Negative binomial log probability per day and cell."""
    from scipy.special import gammaln

    return (gammaln(observed + shape) - gammaln(shape) - gammaln(observed + 1)
            + shape * np.log(shape / (shape + mean)) + observed * np.log(mean / (shape + mean)))


def score(store, daily):
    offset = expected(daily, "missing", 1.0)
    shapes = choose_shape(daily["all"], offset, daily["year"])
    years = sorted({int(k.split("/")[0]) for k in store})
    pick = np.isin(daily["year"], years)
    label = daily["year"][pick]
    formulas = {name: {y: fit_formula(offset, daily["all"], daily["year"] < y, change_mean=name == "level").tolist()
                       for y in years} for name in FORMULAS}
    report = {"test_years": years, "days": int(pick.sum()), "formulas": formulas, "scores": {}}
    for target in ("all", "large"):
        observed = daily[target][pick]
        fraction = daily["fraction"][pick][:, None] if target == "large" else np.ones((pick.sum(), 1))
        mean = offset[pick] * fraction
        r = np.array([shapes[int(k)] for k in label])[:, None]
        value, seeds, count = {"both_wide": log_score(observed, mean, mean / r)}, {}, {"both_wide": mean.sum()}
        for name in TRAINED:
            multiplier = np.concatenate([store[f"{y}/{name}_multiplier"] for y in years], axis=1)
            shape = np.exp(np.concatenate([store[f"{y}/{name}_log_shape"] for y in years], axis=1))
            each = np.stack([cell_log_score(observed, mean * np.exp(m), s) for m, s in zip(multiplier, shape)])
            seeds[name] = each.sum(axis=2)
            # The forecast is the equal mixture of the seeds.
            value[name] = (np.logaddexp.reduce(each, axis=0) - np.log(len(each))).sum(axis=1)
            count[name] = (mean * np.exp(multiplier).mean(axis=0)).sum()
        for name in FORMULAS:
            log_offset = np.log(offset[pick])
            a, b, c, d = np.array([formulas[name][int(k)] for k in label]).T[:, :, None]
            m = mean * np.exp(c + d * log_offset)
            value[name], count[name] = cell_log_score(observed, m, np.exp(a + b * log_offset)).sum(axis=1), m.sum()
        events = observed.sum(axis=1)
        entry = {"events": int(events.sum())}
        for name in MODELS:
            entry[name] = {"expected_over_observed": round(float(count[name] / events.sum()), 3)}
            for other in ("both_wide", "recalibrated"):
                change = value[name] - value[other]
                busy = np.isin(label, SEQUENCE_YEARS)
                entry[name][f"vs_{other}"] = {
                    "gain": round(float(change.sum() / events.sum()), 4), "interval": interval(change, events, label),
                    "sequence_years": round(float(change[busy].sum() / events[busy].sum()), 4),
                    "other_years": round(float(change[~busy].sum() / events[~busy].sum()), 4),
                    "years_better": int(sum(change[label == k].sum() > 0 for k in years)),
                    **({"seeds": [round(float((s - value[other]).sum() / events.sum()), 4) for s in seeds[name]]}
                       if name in seeds else {})}
        report["scores"][f"1d_M{M0 if target == 'all' else TARGET_LARGE:g}+"] = entry
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    commands = parser.add_subparsers(dest="command", required=True)
    for name in ("run", "score"):
        command = commands.add_parser(name)
        command.add_argument("--simulated", type=Path, required=True)
        command.add_argument("--out", type=Path, required=True)
        if name == "run":
            command.add_argument("--events", type=Path, required=True)
            command.add_argument("--years", type=int, nargs=2, default=(FIRST_TEST, 2026))
            command.add_argument("--device", default="auto")
        else:
            command.add_argument("--store", type=Path, nargs="+", required=True)
    args = parser.parse_args()
    args.out.parent.mkdir(parents=True, exist_ok=True)
    if args.command == "run":
        args.out.mkdir(parents=True, exist_ok=True)
        run(args.events, args.simulated, range(args.years[0], args.years[1] + 1), args.out, args.device)
        return
    source = np.load(args.simulated)
    daily = {k.split("/")[1]: source[k] for k in source.files if k.startswith("daily/") and "sim" not in k}
    report = score({k: v for path in args.store for k, v in np.load(path).items()}, daily)
    args.out.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    for target, entry in report["scores"].items():
        print(f"\n{target}: {report['days']} days, {entry['events']} events")
        for name in MODELS:
            v = entry[name]
            for other in ("vs_both_wide", "vs_recalibrated"):
                w = v[other]
                print(f"  {name:12s} {other:15s} {w['gain']:+.4f} {w['interval']} seq {w['sequence_years']:+.3f} other "
                      f"{w['other_years']:+.3f} years {w['years_better']} exp/obs {v['expected_over_observed']} "
                      f"{w.get('seeds', '')}")


if __name__ == "__main__":
    main()
