"""GOES X-ray flares from the files of `scripts/fetch-goes-flares.sh`."""

from __future__ import annotations

import json
from datetime import datetime, timedelta, timezone
from pathlib import Path

import numpy as np

EPOCH = datetime(2000, 1, 1, 12, tzinfo=timezone.utc)
SAME_PEAK = timedelta(minutes=5)


def load_flares(root: Path) -> list[dict]:
    """Flares with a peak, by peak time. The NCEI archive wins over the SWPC list for the same flare."""
    import netCDF4

    events: dict[int, dict] = {}
    for path in sorted(root.glob("sci_xrsf-l2-flsum_*.nc")):
        with netCDF4.Dataset(path) as data:
            for i, seconds in enumerate(data["time"][:]):
                flare = events.setdefault(int(data["flare_id"][i]), {"source": "ncei"})
                when, status = EPOCH + timedelta(seconds=float(seconds)), str(data["status"][i])
                if status == "EVENT_START":
                    flare["start"] = when
                elif status == "EVENT_PEAK":
                    flare.update(peak=when, flux=float(data["xrsb_flux"][i]), flare_class=str(data["flare_class"][i]))
                elif status == "EVENT_END":
                    flare["end"] = when
    flares = [f for f in events.values() if "peak" in f and "start" in f]
    for path in sorted(p for p in root.glob("swpc_flares_7d_*.json") if not p.name.endswith(".metadata.json")):
        for row in json.loads(path.read_text()):
            if not row.get("max_xrlong") or "T" not in (row.get("max_time") or "") or "T" not in (row.get("begin_time") or ""):
                continue
            parse = lambda value: datetime.fromisoformat(value.replace("Z", "+00:00"))
            peak = parse(row["max_time"])
            if all(abs(peak - f["peak"]) > SAME_PEAK for f in flares):
                flares.append({"source": "swpc", "start": parse(row["begin_time"]), "peak": peak,
                               "flux": float(row["max_xrlong"]), "flare_class": row["max_class"]})
    return sorted(flares, key=lambda f: f["peak"])


def sun_elevation(when: datetime, latitude: float, longitude: float) -> float:
    """Degrees above the horizon, without refraction (low-precision solar position, within 0.1 degree)."""
    n = (when - EPOCH).total_seconds() / 86400
    anomaly = np.radians((357.528 + 0.9856003 * n) % 360)
    ecliptic = np.radians((280.46 + 0.9856474 * n) % 360 + 1.915 * np.sin(anomaly) + 0.02 * np.sin(2 * anomaly))
    tilt = np.radians(23.439)
    declination = np.arcsin(np.sin(tilt) * np.sin(ecliptic))
    right_ascension = np.arctan2(np.cos(tilt) * np.sin(ecliptic), np.cos(ecliptic))
    hour = np.radians((280.46062 + 360.98564737 * n + longitude) % 360) - right_ascension
    phi = np.radians(latitude)
    return float(np.degrees(np.arcsin(np.sin(phi) * np.sin(declination)
                                      + np.cos(phi) * np.cos(declination) * np.cos(hour))))
