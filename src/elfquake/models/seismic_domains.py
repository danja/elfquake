"""Exploratory land and sea counts over the expanded Italy grid."""
from pathlib import Path

import numpy as np
import shapely
from scipy.stats import qmc

from elfquake.models import etas
from elfquake.models.seismic_coverage import SIZE, grids, italy_polygons
from elfquake.models.seismic_cycle import BURN, M0, ORIGIN, recent_rates, snapshot, write_json
from elfquake.visualization.event_map import DEFAULT_BASEMAP_GEOJSON

OCEAN = DEFAULT_BASEMAP_GEOJSON.with_name("italy-ocean-10m.geojson")
DOMAINS = ("italian_land", "sea")


class Regions:
    """Assign the same cell/domain codes to observations and kernel samples."""

    def __init__(self):
        self.original, self.cells = grids(italy_polygons())
        self.shapes = [shapely.from_geojson(path.read_text())
                       for path in (DEFAULT_BASEMAP_GEOJSON, OCEAN)]
        self.n = len(self.cells)
        self.active = np.zeros(2 * self.n, dtype=bool)
        for k, shape in enumerate(self.shapes):
            shapely.prepare(shape)
            for i, (lat, lon, size) in enumerate(self.cells):
                h = size / 2
                box = shapely.box(lon-h, lat-h, lon+h, lat+h)
                self.active[k*self.n+i] = shape.intersection(box).area > 0

    def codes(self, lat, lon):
        ids = etas.cell_indices(lat, lon, self.cells)
        codes = np.full(len(lat), -1)
        for k, shape in enumerate(self.shapes):
            match = (ids >= 0) & (codes < 0) & shapely.intersects_xy(shape, lon, lat)
            codes[match] = ids[match] + k * self.n
        return codes


def kernel_mass(regions, projection, x, y, scales, radial, angle):
    """Unconditional mass per parent. Samples outside the domain are discarded."""
    dx, dy = radial * np.cos(angle), radial * np.sin(angle)
    n = len(dx)
    bins = regions.n * 2
    result = np.empty((len(x), bins))
    for start in range(0, len(x), 32):
        rows = slice(start, start+32)
        sx = x[rows, None] + scales[rows, None] * dx
        sy = y[rows, None] + scales[rows, None] * dy
        lon = projection.longitude0 + sx.ravel() / projection.km_per_deg_lon
        lat = projection.latitude0 + sy.ravel() / etas.KM_PER_DEG_LAT
        ids = regions.codes(lat, lon).reshape(-1, n)
        ids += np.arange(len(ids))[:, None] * (bins+1) + 1
        counts = np.bincount(ids.ravel(), minlength=len(ids)*(bins+1))
        result[rows] = counts.reshape(-1, bins+1)[:, 1:] / n
    return result


def spatial_mass(model, regions, catalog, power, seed):
    times, lat, lon, mag = catalog
    u, v = qmc.Sobol(2, seed=seed).random_base2(power).T
    angle = 2*np.pi*v
    p = model.params
    bg = kernel_mass(regions, model.projection, model.x, model.y,
                     np.full(len(model.times), etas.BACKGROUND_BANDWIDTH_KM),
                     np.sqrt(-2*np.log1p(-u)), angle)
    background = p["mu"] * np.average(bg, axis=0, weights=model.background_weights)
    scale = p["D"] * np.exp(.5*p["gamma"]*(mag-model.m0))
    radius = np.sqrt(np.expm1(np.log1p(-u)/(1-p["q"])))
    triggers = kernel_mass(regions, model.projection, *model.projection.xy(lat, lon),
                           scale, radius, angle)
    return background, triggers


def forecast(model, times, magnitudes, anchors, mass, lead_hours=0):
    """Integrate one day from each anchor using only events known by the cutoff."""
    background, triggers = mass
    p = model.params
    age = anchors[:, None] - times
    known = age > lead_hours / 24
    age = np.maximum(age, 0)
    temporal = etas._omori_cdf(age+1, p) - etas._omori_cdf(age, p)
    productivity = p["K"] * np.exp(p["alpha"] * (magnitudes-model.m0))
    return background + (known * temporal * productivity) @ triggers


def targets(times, codes, anchors, fit_end, bins):
    def counts(mask):
        return np.bincount(codes[mask & (codes >= 0)], minlength=bins)

    history = counts((times >= BURN) & (times < fit_end))
    rate = np.maximum(history, .5) / (fit_end - BURN)
    observed = np.array([counts((times >= t) & (times < t+1)) for t in anchors])
    return rate, observed


def gain_interval(gain):
    # Resample entire days in contiguous blocks, retaining dependence across cells.
    rng = np.random.default_rng(11)
    block = min(7, len(gain))
    starts = rng.integers(len(gain)-block+1, size=(2000, (len(gain)+block-1)//block))
    idx = (starts[:, :, None] + np.arange(block)).reshape(len(starts), -1)[:, :len(gain)]
    return np.percentile(gain[idx].mean(axis=1), [2.5, 97.5]).tolist()


def summarize(y, rate, predicted):
    base = etas.daily_deviance(y, rate)
    fitted = etas.daily_deviance(y, predicted)
    gain = base - fitted
    return dict(cells=y.shape[1], days=len(y), events=int(y.sum()),
                expected=float(predicted.sum()), historical_total=float(rate.sum()*len(y)),
                historical_deviance=float(base.mean()), etas_deviance=float(fitted.mean()),
                gain=float(gain.mean()), ci95=gain_interval(gain))


def evaluate(regions, observed, rate, predicted, recent=None):
    result = {}
    for i, domain in enumerate(DOMAINS):
        selected = regions.active & (np.arange(len(rate)) // regions.n == i)
        for name, mask in (("all", selected),
                           ("added", selected & (np.arange(len(rate)) % regions.n >= len(regions.original)))):
            y = observed[:, mask]
            mu = predicted[:, mask]
            summary = summarize(y, rate[mask], mu)
            if recent is not None:
                baseline = etas.daily_deviance(y, recent[:, mask])
                gain = baseline - etas.daily_deviance(y, mu)
                summary["recent_deviance"] = float(baseline.mean())
                summary["gain_over_recent"] = float(gain.mean())
                summary["ci95_over_recent"] = gain_interval(gain)
            # Identify dominance without moving the test boundary or refitting.
            busiest = int(y.sum(axis=0).argmax())
            keep = np.arange(y.shape[1]) != busiest
            summary["busiest_cell"] = regions.cells[np.flatnonzero(mask)[busiest] % regions.n]
            summary["without_busiest"] = summarize(y[:, keep], rate[mask][keep], mu[:, keep])
            result[f"{domain}_{name}"] = summary
    return result


def run(events, fit_end, test_end, fit=etas.fit_etas):
    source = snapshot(events)
    start, stop, coverage = etas.days_since(ORIGIN, [fit_end, test_end, source["coverage_end_utc"]])
    if not BURN < start < stop <= coverage or stop-start < 14 or (stop-start) % 1:
        raise ValueError("need at least 14 complete test days after fitting within coverage")
    regions = Regions()
    catalog = etas.read_catalog(events, magnitude_min=M0, rectangles_deg=regions.cells, origin_utc=ORIGIN)
    catalog = tuple(a[catalog[0] < stop] for a in catalog)
    times, lat, lon, mag = catalog
    model = fit(times=times, latitudes=lat, longitudes=lon, magnitudes=mag, m0=M0,
                fit_start=BURN, fit_end=start, projection=etas.Projection(*np.mean(regions.cells, axis=0)[:2]))
    anchors = np.arange(start, stop)
    codes = regions.codes(lat, lon)
    rate, y = targets(times, codes, anchors, start, 2*regions.n)
    if y[:, ~regions.active].sum():
        raise ValueError("observations outside active mask")
    report = dict(source=source, fit=model.summary(), fit_end=fit_end, test_end=test_end,
                  excluded_events=int(((codes < 0) & (times >= start)).sum()),
                  cells=regions.cells, active=regions.active.tolist(),
                  observed=y.tolist(), cell_rate=rate.tolist())
    for power, seed in ((11, 31), (13, 7)):
        mass = spatial_mass(model, regions, catalog, power, seed)
        predicted = forecast(model, times, mag, anchors, mass)
        report[f"samples_{2**power}"] = evaluate(regions, y, rate, predicted)
    report["expected"] = predicted.tolist()
    # Omit the first day for both lead comparisons: its earlier cutoff is before fit end.
    earlier = forecast(model, times, mag, anchors[1:], mass, lead_hours=10)
    report["expected_10h"] = earlier.tolist()
    for hours, mu in ((0, predicted[1:]), (10, earlier)):
        recent = recent_rates(times, codes, anchors[1:], rate, hours)
        report[f"matched_{hours}h"] = evaluate(regions, y[1:], rate, mu, recent)
    return report


def main():
    import argparse
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("events", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--fit-end", default="2026-10-01T00:00:00Z")
    parser.add_argument("--test-end", default="2026-12-20T00:00:00Z")
    args = parser.parse_args()
    report = run(args.events, args.fit_end, args.test_end)
    write_json(args.output, report)
    for name, summary in report["samples_8192"].items():
        print(name, summary["events"], summary["gain"], summary["ci95"])


if __name__ == "__main__":
    main()
