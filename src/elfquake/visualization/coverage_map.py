"""Show which Italian land events fall within each seismic grid."""
from elfquake.models.etas import cell_indices
from elfquake.models.seismic_coverage import inside_land, italy_polygons, window_events


def render(events, report, output):
    import matplotlib.pyplot as plt
    from matplotlib.patches import Rectangle, PathPatch

    start, end = report["fit_end"], report["test_end"]
    polygons = italy_polygons()
    lat, lon = window_events(events, start, end)
    land = inside_land(polygons, lat, lon)
    lat, lon = lat[land], lon[land]
    old = report["original_count"]
    cells = report["cells"]
    ink, teal, orange = "#122e41", "#006d72", "#bc4429"
    fig = plt.figure(figsize=(13, 9), facecolor="#fcfbf7")
    fig.text(.055, .94, "ELFQUAKE    /    ITALY      •      SEISMIC COVERAGE", color=teal,
             fontsize=12, weight="bold")
    fig.text(.055, .876, "Which earthquakes fall inside the grid?", color=ink,
             fontsize=24, weight="bold")
    fig.text(.055, .832, f"{start[:10]} to {end[:10]} (end excluded, UTC)    /    "
             f"{len(lat):,} INGV events of M ≥ 1.5 inside the Italian land outline",
             color=ink, fontsize=12)
    for x, grid, label in ((.055, cells[:old], "Center on land"),
                           (.525, cells, "Any overlap with land")):
        ax = fig.add_axes([x, .12, .42, .61], facecolor="#edf2f3")
        ax.set(xlim=(5.4, 19.1), ylim=(34.9, 48.6), aspect=1.31, xticks=[], yticks=[])
        for sp in ax.spines.values():
            sp.set_visible(False)
        for outer, *holes in polygons:
            ax.add_patch(PathPatch(outer, facecolor="white", edgecolor="#506877", lw=.65))
            for hole in holes:
                ax.add_patch(PathPatch(hole, facecolor="#edf2f3", lw=.4))
        for i, (la, lo, size) in enumerate(grid):
            ax.add_patch(Rectangle((lo-size/2, la-size/2), size, size, lw=.7,
                                   ec="#548889", fc="#308c9133" if i < old else "#92be5944"))
        covered = cell_indices(lat, lon, grid) >= 0
        for mask, color in ((covered, teal), (~covered, orange)):
            ax.scatter(lon[mask], lat[mask], c=color, s=9, linewidths=0, alpha=.78, zorder=4)
        ax.set_title(f"{label}   /   {len(grid)} cells", fontsize=15, color=ink, weight="bold", pad=28)
        ax.text(.5, 1.017, f"{covered.sum()} covered    •    {(~covered).sum()} missed",
                transform=ax.transAxes, ha="center", color=ink, fontsize=12)
    fig.text(.055, .067, "●  Inside grid", color=teal, weight="bold", fontsize=12)
    fig.text(.21, .067, "●  Outside grid", color=orange, weight="bold", fontsize=12)
    fig.text(.39, .067, "Green squares mark extra cells. Nearby events may overlap.",
             color=ink, fontsize=12)
    fig.text(.055, .024, "INGV FDSN   /   Natural Earth 1:10m   •   Coverage only. Forecast accuracy is assessed separately.",
             color="#496577", fontsize=10)
    output.parent.mkdir(exist_ok=True, parents=True)
    fig.savefig(output, dpi=160)
    plt.close(fig)
