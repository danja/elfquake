"""Reduce the ESM25 measurements table to the columns used here, one row per station and event.

    python -m elfquake.normalize.strong_motion --raw <metadata_good.csv.gz> --out <records.csv>

Keeps records inside the Italian query box with a horizontal PGA. When a station has
several sensors for one event, the row with the largest PGA is kept.
Source: ESM25, INGV, https://doi.org/10.13127/ai/esm25 (CC BY 4.0).
"""

from __future__ import annotations

import argparse
import csv
import gzip
from pathlib import Path

BOX = (35.0, 48.0, 6.0, 19.0)
FIELDS = ("esm_id", "ingv_id", "event_time_utc", "event_latitude", "event_longitude", "depth_km", "magnitude",
          "magnitude_type", "station", "station_latitude", "station_longitude", "vs30", "epicentral_km",
          "joyner_boore_km", "pga_cm_s2", "raw_file")


def reduce_row(row, raw_file):
    """One output row, or None when the record is outside the box or has no PGA."""
    lat, lon = float(row["station_latitude_deg"]), float(row["station_longitude_deg"])
    pga = row["trace_rotd50_pga_cps2"]
    if not (BOX[0] <= lat <= BOX[1] and BOX[2] <= lon <= BOX[3]) or not pga:
        return None
    kind = next((k for k in ("mw", "ml", "ms", "mb", "md", "m") if row[f"source_magnitude_{k}"]), None)
    ingv = row["source_ingv_id"]
    when = row["source_esm_origin_time"]
    return {"esm_id": row["source_esm_id"], "ingv_id": str(int(float(ingv))) if ingv else "",
            "event_time_utc": when if when.endswith("Z") else when + "Z",
            "event_latitude": row["source_latitude_deg"], "event_longitude": row["source_longitude_deg"],
            "depth_km": row["source_depth_km"], "magnitude": row[f"source_magnitude_{kind}"] if kind else "",
            "magnitude_type": kind or "", "station": f"{row['station_network_code']}.{row['station_code']}",
            "station_latitude": lat, "station_longitude": lon,
            "vs30": row["station_preferred_vs30_mps"], "epicentral_km": row["path_epi_dist_km"],
            "joyner_boore_km": row["path_jb_dist_km"], "pga_cm_s2": abs(float(pga)), "raw_file": raw_file}


def normalize(raw, out):
    best, read = {}, 0
    with gzip.open(raw, "rt", encoding="utf-8", errors="replace", newline="") as handle:
        for row in csv.DictReader(handle):
            read += 1
            reduced = reduce_row(row, str(raw))
            if reduced is None:
                continue
            key = reduced["esm_id"], reduced["station"]
            if key not in best or reduced["pga_cm_s2"] > best[key]["pga_cm_s2"]:
                best[key] = reduced
    rows = sorted(best.values(), key=lambda r: (r["event_time_utc"], r["station"]))
    out.parent.mkdir(parents=True, exist_ok=True)
    with out.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, FIELDS)
        writer.writeheader()
        writer.writerows(rows)
    return read, len(rows)


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--raw", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    read, kept = normalize(args.raw, args.out)
    print(f"read {read} records, kept {kept}: {args.out}")


if __name__ == "__main__":
    main()
