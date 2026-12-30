# Visualization Assets

`italy-natural-earth-10m.geojson` is an Italy-only extract from Natural Earth 1:10m Admin-0 country vector data.

Natural Earth states that its raster and vector map data are public domain. The file is used only as an offline line basemap for local sanity-check plots.

`italy-ocean-10m.geojson` is the [Natural Earth 1:10m ocean
polygon](https://www.naturalearthdata.com/downloads/10m-physical-vectors/10m-ocean/)
clipped to the INGV Italy query box, 6–19° E and 35–48° N. It is a geographic
mask for the experiment, with no maritime jurisdiction implied.

To regenerate, download the [versioned GeoJSON](https://raw.githubusercontent.com/nvkelso/natural-earth-vector/v5.1.2/geojson/ne_10m_ocean.geojson)
to a temporary file. The source SHA-256 is
`f9696a1337c746a0f6c8c13bc60d0f230d2ef8d105198d5657726c8f8e763fc2`.
Run this in the project venv with Shapely 2.2.0 from the asset directory.

```python
from pathlib import Path
import shapely as s

ocean = s.from_geojson(Path("/tmp/elfquake-ne-ocean.geojson").read_text())
box = s.box(6, 35, 19, 48)
mask = s.union_all([s.intersection(s.make_valid(p), box)
                    for p in ocean.geoms if s.intersects(p, box)])
Path("italy-ocean-10m.geojson").write_text(s.to_geojson(mask) + "\n")
```
