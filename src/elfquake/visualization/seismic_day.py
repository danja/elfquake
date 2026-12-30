"""Render issued counts and, after scoring, observed counts for the same cells."""
import argparse
import hashlib
import json
from pathlib import Path

from elfquake.visualization.event_map import DEFAULT_BASEMAP_GEOJSON, _load_geojson_rings


def panels(path, preview=None):
    report = json.loads(path.read_text())
    values = report["expected"]
    series = [("Historical rate", values["cell_rate"])]
    recent = path.parent / "recent" / path.name
    scored = preview or path.parent / "scores" / path.name
    if recent.exists():
        extra = json.loads(recent.read_text())
        if extra["forecast_sha256"] != hashlib.sha256(path.read_bytes()).hexdigest():
            raise ValueError("unmatched companion")
        series.append(("Recent activity", extra["expected"]))
    series.append(("ETAS", values["etas"]))
    if preview is not None or scored.exists():
        result = json.loads(scored.read_text())
        if result["forecast"] != report:
            raise ValueError("unmatched score")
        series.append(("Observed", result["observed"]))
    return report, series


def render(path, output, preview=None):
    import matplotlib.pyplot as plt
    from matplotlib.patches import Polygon, Rectangle

    report, series = panels(path, preview)
    cells = report["cells_lat_lon_size"]
    rings = _load_geojson_rings(DEFAULT_BASEMAP_GEOJSON, lon_min=5, lon_max=20,
                               lat_min=35, lat_max=48)
    count = len(series)
    ink, gray = "#122e41", "#476372"
    fig = plt.figure(figsize=(5 * count, 8), facecolor="#fcfbf7")
    fig.text(.04, .94, "ELFQUAKE    /    ITALY      •      RESEARCH ONLY",
             color="#006d72", weight="bold", fontsize=12)
    start = report["start_utc"][:10]
    fig.text(.04, .865, f"Daily earthquake counts   /   {start} UTC", color=ink,
             fontsize=21, weight="bold")
    cutoff = report["source"]["coverage_end_utc"].replace("T", " ")[:16]
    fig.text(.04, .814, f'INGV M ≥ {report["fit"]["m0"]}    •    {len(cells)} fixed cells'
             f'    •    Training catalog through {cutoff} UTC', color=gray, fontsize=12)
    maximum = max(max(values) for _, values in series) or 1
    for i, (name, values) in enumerate(series):
        ax = fig.add_axes([.025+i*.95/count, .153, .95/count-.012, .54])
        ax.set(xlim=(6, 19.2), ylim=(36, 47.6), aspect=1.31, xticks=[], yticks=[],
               facecolor="#eaf2f4")
        for sp in ax.spines.values():
            sp.set_visible(False)
        for ring in rings:
            ax.add_patch(Polygon(ring, fc="white", ec="#728893", lw=.65))
        for (lat, lon, size), value in zip(cells, values, strict=True):
            fraction = value/maximum
            ax.add_patch(Rectangle((lon-size/2, lat-size/2), size, size, lw=.65,
                                   ec="#207572", fc=plt.cm.GnBu(.13+.84*fraction), alpha=.85))
            label = str(value) if name == "Observed" else f"{value:.2f}"
            ax.text(lon, lat, label, ha="center", va="center", fontsize=9, weight="bold",
                    color="white" if fraction > .68 else ink)
        ax.set_title(name, fontsize=16, color=ink, weight="bold", pad=27)
        total = str(sum(values)) if name == "Observed" else f"{sum(values):.2f}"
        ax.text(.5, 1.02, f"{total} across the grid", transform=ax.transAxes,
                ha="center", color=gray, fontsize=12)
    fig.text(.04, .09, "Darker squares indicate higher counts on a shared scale. "
             "Unshaded areas are outside the model.", fontsize=11, color=ink)
    status = "Observed counts from the first scoring snapshot." if series[-1][0] == "Observed" else "Observations pending."
    if preview is not None:
        stamp = json.loads(preview.read_text())["source"]["coverage_end_utc"]
        status = f"Preliminary counts through {stamp}."
    fig.text(.04, .043, f"Natural Earth   /   INGV FDSN    •    {status} "
             "Experimental estimates only.", fontsize=10, color=gray)
    output.parent.mkdir(exist_ok=True, parents=True)
    fig.savefig(output, dpi=160)
    plt.close(fig)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("forecast", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--preview", type=Path, help="separate early score, marked preliminary")
    args = parser.parse_args()
    render(args.forecast, args.output, args.preview)
