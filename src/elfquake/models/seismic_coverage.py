"""Exploratory Italy grid coverage. Keep the registered cells first and unchanged."""
import json

import numpy as np

from elfquake.models import etas
from elfquake.models.real_transfer_trial import ITALY_LAT, ITALY_LON, _cells, _steps
from elfquake.visualization.event_map import DEFAULT_BASEMAP_GEOJSON

SIZE = 1.5


def italy_polygons():
    from matplotlib.path import Path

    geometry = json.loads(DEFAULT_BASEMAP_GEOJSON.read_text())["features"][0]["geometry"]
    return [[Path(ring, closed=True) for ring in polygon] for polygon in geometry["coordinates"]]


def intersects_land(polygons, lat, lon, size):
    from matplotlib.transforms import Bbox

    box = Bbox.from_bounds(lon - size / 2, lat - size / 2, size, size)
    return any(outer.intersects_bbox(box, filled=True) for outer, *_ in polygons)


def grids(polygons):
    original = [(lat, lon, SIZE) for lat, lon in _cells(SIZE)]
    extra = []
    for south in _steps(*ITALY_LAT, SIZE):
        for west in _steps(*ITALY_LON, SIZE):
            cell = (south + SIZE / 2, west + SIZE / 2, SIZE)
            if cell not in original and intersects_land(polygons, *cell):
                extra.append(cell)
    return original, original + extra


def inside_land(polygons, lat, lon):
    points = np.column_stack((lon, lat))
    land = np.zeros(len(points), dtype=bool)
    for outer, *holes in polygons:
        inside = outer.contains_points(points)
        for hole in holes:
            inside &= ~hole.contains_points(points)
        land |= inside
    return land


def window_events(events, start, end):
    from elfquake.models.seismic_cycle import M0

    # Include the entire INGV Italy query box in the denominator.
    times, lat, lon, _ = etas.read_catalog(events, magnitude_min=M0,
                                            rectangles_deg=[(41.5, 12.5, 13)], origin_utc=start)
    mask = (times >= 0) & (times < etas.days_since(start, [end])[0])
    return lat[mask], lon[mask]


def coverage(events, polygons, original, expanded, start, end):
    lat, lon = window_events(events, start, end)
    land = inside_land(polygons, lat, lon)
    result = {}
    for key, selected in (("query_box", np.ones(len(lat), dtype=bool)), ("italian_land", land)):
        result[key] = {"events": int(selected.sum())}
        for name, grid in (("original", original), ("expanded", expanded)):
            ids = etas.cell_indices(lat[selected], lon[selected], grid)
            result[key][name] = int((ids >= 0).sum())
    return result


def sensitivity(per_cell, original_count):
    """Descriptive only. Drop each extra cell from scoring without refitting."""
    counts = np.asarray(per_cell["events"][original_count:])
    if len(counts) < 2:
        raise ValueError("need at least two additional cells")
    rates = np.asarray(per_cell["cell_rate"][original_count:])
    model = np.asarray(per_cell["etas"][original_count:])
    busiest = int(counts.argmax())
    gain = rates - model
    remaining = (gain.sum() - gain) / (len(counts) - 1)
    return dict(busiest_index=original_count + busiest, busiest_events=int(counts[busiest]),
                remaining_events=int(counts.sum() - counts[busiest]),
                remaining_cell_rate=float(np.delete(rates, busiest).mean()),
                remaining_etas=float(np.delete(model, busiest).mean()),
                remaining_gain=float(remaining[busiest]),
                gain_range=[float(remaining.min()), float(remaining.max())])


def main():
    import argparse
    from pathlib import Path
    from elfquake.features.common import parse_utc
    from elfquake.models.seismic_cycle import ORIGIN, BURN, M0, snapshot, write_json

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("events", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--fit-end", default="2026-10-01T00:00:00Z")
    parser.add_argument("--test-end", default="2026-12-20T00:00:00Z")
    parser.add_argument("--map", type=Path, help="optional on-land coverage comparison PNG")
    args = parser.parse_args()
    source = snapshot(args.events)
    start, end = parse_utc(args.fit_end), parse_utc(args.test_end)
    if (etas.days_since(ORIGIN, [args.fit_end])[0] <= BURN
            or end <= start or (end - start).total_seconds() % 86400
            or end > parse_utc(source["coverage_end_utc"])):
        parser.error("need complete test days after fitting and within coverage")
    polygons = italy_polygons()
    original, expanded = grids(polygons)
    report = dict(source=source, fit_end=args.fit_end, test_end=args.test_end,
                  cells=expanded, original_count=len(original))
    report["expanded"] = etas.catalog_check(
        events_csv=args.events, cells_deg=expanded, magnitude_min=M0, origin_utc=ORIGIN,
        burn_in_days=BURN, fit_end_utc=args.fit_end, test_end_utc=args.test_end,
        original_cells=len(original))
    report["sensitivity"] = sensitivity(report["expanded"]["per_cell"], len(original))
    report["original"] = etas.catalog_check(
        events_csv=args.events, cells_deg=original, magnitude_min=M0, origin_utc=ORIGIN,
        burn_in_days=BURN, fit_end_utc=args.fit_end, test_end_utc=args.test_end)
    report["coverage"] = coverage(args.events, polygons, original, expanded, args.fit_end, args.test_end)
    write_json(args.output, report)
    if args.map:
        from elfquake.visualization.coverage_map import render
        render(args.events, report, args.map)
    print(report["coverage"], report["expanded"]["groups"])


if __name__ == "__main__":
    main()
