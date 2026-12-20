"""Natural-noise ionospheric observables from Cumiana spectrograms (option B2).

The observables the VLF-precursor literature reports (terminator-time shift,
night-time amplitude and fluctuation) are measured on a named
transmitter-to-receiver path. **The Cumiana E-field panel covers 1-15 kHz and
contains no transmitter**: every MSK station is above 15 kHz, and none of the
other vlf.it products is a transmitter monitor (log item 122). This module
measures the closest available analogue: the same quantities on the natural
sferic background received at Cumiana. They are a local, not path-specific,
proxy for the state of the lower ionosphere.

Pipeline:

1. Decode each capture's panel to dB through its own colourbar, average rows
   into bands, and place each column at its absolute time. The panel scale is
   40.0 s per column: the 2-hour tick lines are exactly 180 px apart, and the
   right edge sits at the capture time (`PANEL_RIGHT_X`). Overlapping captures
   are combined by median per 40-s bin.
2. Per UTC day and band: dawn and dusk shifts, plus night-time median level and
   night-time fluctuation (SD of detrended 10-minute medians). A shift is the
   lag (10-min steps, within +-90 min) that best aligns that day's window
   (+-3 h around computed ground sunrise or sunset at Cumiana, offset removed)
   with the median curve of the reference days, in sun-relative time. A
   half-level crossing was tried first and failed: the night level is not a
   plateau, and the crossings landed at the window edges (log item 122).

`INTERFERENCE_KHZ` (a steady line near 4.75-5.0 kHz) is excluded from every
band. Nothing here uses earthquake data.
"""

from __future__ import annotations

import csv
import math
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

import numpy as np

from elfquake.features.vlf_palette import (
    DEFAULT_RESIDUAL_LIMIT,
    PANEL_Y0,
    PANEL_Y1,
    _decode_panel_db,
    _load_pixels,
    _read_capture_palette,
)
from elfquake.features.vlf_tiles import cumiana_row_khz

COLUMN_SECONDS_MEASURED = 40.0
PANEL_RIGHT_X = 697.5
PANEL_USED_COLUMNS = 240        # newest ~2.7 h of each capture; captures are 30 min apart
CUMIANA_LAT, CUMIANA_LON = 44.95609, 7.42123
# 1.5-4.5 kHz was dropped: its diurnal range is one colour step (~1 dB).
BANDS_KHZ = {"b5_5_9": (5.5, 9.0), "b9_14": (9.0, 14.0)}
INTERFERENCE_KHZ = (4.5, 5.5)
TRANSITION_WINDOW_H = 3.0
MAX_LAG_MINUTES = 90
SMOOTH_MINUTES = 10

DAILY_FIELDS = ["date_utc", "band", "sunrise_utc", "sunset_utc", "dawn_shift_min", "dusk_shift_min", "night_level_db", "night_fluct_db",
                "day_level_db", "night_coverage", "status"]


def build_band_series(*, image_paths: list[Path], era_start_utc: str = "",
                      residual_limit: float = DEFAULT_RESIDUAL_LIMIT) -> tuple[np.ndarray, dict[str, np.ndarray]]:
    """Absolute 40-s bin start times (epoch seconds) and per-band dB series."""
    khz = cumiana_row_khz()
    band_rows = {
        name: (khz >= low) & (khz < high) & ~((khz >= INTERFERENCE_KHZ[0]) & (khz < INTERFERENCE_KHZ[1]))
        for name, (low, high) in BANDS_KHZ.items()
    }
    samples: dict[int, dict[str, list[float]]] = {}
    for image_path in sorted(image_paths):
        record = _read_capture_palette(image_path)
        if record is None or (era_start_utc and str(record["captured_at_utc"]) < era_start_utc):
            continue
        pixels = _load_pixels(image_path)
        if pixels is None:
            continue
        x1 = int(PANEL_RIGHT_X)
        x0 = x1 - PANEL_USED_COLUMNS
        decoded = _decode_panel_db(
            panel=pixels[PANEL_Y0:PANEL_Y1, x0:x1], palette=record["palette"],
            black_end=record["black_end_px"], red_start=record["red_start_px"],
            residual_limit=residual_limit,
        )["db"]
        captured = datetime.strptime(str(record["captured_at_utc"]), "%Y-%m-%dT%H:%M:%SZ")
        captured = captured.replace(tzinfo=timezone.utc).timestamp()
        for column in range(decoded.shape[1]):
            x = x0 + column + 0.5
            t = captured - (PANEL_RIGHT_X - x) * COLUMN_SECONDS_MEASURED
            key = int(t // COLUMN_SECONDS_MEASURED)
            slot = samples.setdefault(key, {name: [] for name in BANDS_KHZ})
            for name, rows in band_rows.items():
                values = decoded[rows, column]
                values = values[np.isfinite(values)]
                if values.size >= 0.5 * rows.sum():
                    slot[name].append(float(np.median(values)))
    keys = np.array(sorted(samples), dtype=np.int64)
    times = keys * COLUMN_SECONDS_MEASURED
    series = {
        name: np.array([np.median(samples[k][name]) if samples[k][name] else np.nan for k in keys])
        for name in BANDS_KHZ
    }
    return times, series


def daily_observables(times: np.ndarray, series: dict[str, np.ndarray],
                      reference_end_utc: str = "") -> list[dict[str, object]]:
    """Dawn/dusk shifts and night level/fluctuation, per UTC day and band.

    Templates use days ending at or before `reference_end_utc` (all days when
    empty), so a caller can keep held-out days out of the template.
    """
    if times.size == 0:
        return []
    first = datetime.fromtimestamp(times[0], tz=timezone.utc).date()
    last = datetime.fromtimestamp(times[-1], tz=timezone.utc).date()
    days = [first + timedelta(days=i) for i in range((last - first).days + 1)]
    smoothed = {name: _smooth(times, values) for name, values in series.items()}
    rows = []
    for name, (smooth_t, smooth_v) in smoothed.items():
        windows = {kind: {} for kind in ("dawn", "dusk")}
        for day in days:
            sunrise, sunset = sun_times(day, CUMIANA_LAT, CUMIANA_LON)
            windows["dawn"][day] = _window(smooth_t, smooth_v, sunrise)
            windows["dusk"][day] = _window(smooth_t, smooth_v, sunset)
        reference = [d for d in days if not reference_end_utc or d.isoformat() < reference_end_utc[:10]]
        templates = {kind: _template([windows[kind][d] for d in reference]) for kind in windows}
        for day in days:
            row = _levels(day, name, smooth_t, smooth_v)
            for kind in ("dawn", "dusk"):
                shift = _best_lag(windows[kind][day], templates[kind])
                row[f"{kind}_shift_min"] = "" if shift is None else shift
            rows.append(row)
    return sorted(rows, key=lambda r: (r["date_utc"], r["band"]))


def _window(t, v, centre):
    """Smoothed values on a fixed sun-relative grid, +-(window + max lag)."""
    step = SMOOTH_MINUTES * 60
    half = int((TRANSITION_WINDOW_H * 3600 + MAX_LAG_MINUTES * 60) // step)
    grid = centre + np.arange(-half, half + 1) * step
    out = np.full(grid.size, np.nan)
    index = np.searchsorted(t, grid)
    for i, (g, j) in enumerate(zip(grid, index)):
        for k in (j - 1, j):
            if 0 <= k < t.size and abs(t[k] - g) <= step / 2:
                out[i] = v[k]
    return out


def _template(stack):
    stack = [w for w in stack if np.isfinite(w).mean() > 0.6]
    if len(stack) < 3:
        return None
    centred = np.array([w - np.nanmean(w) for w in stack])
    return np.nanmedian(centred, axis=0)


def _best_lag(window, template):
    """Lag in minutes; positive means this day's transition came later."""
    if template is None or np.isfinite(window).mean() < 0.6:
        return None
    lag_steps = MAX_LAG_MINUTES // SMOOTH_MINUTES
    core = slice(lag_steps, window.size - lag_steps)
    reference = template[core]
    best, best_err = None, np.inf
    for lag in range(-lag_steps, lag_steps + 1):
        segment = window[lag_steps + lag: window.size - lag_steps + lag]
        mask = np.isfinite(segment) & np.isfinite(reference)
        if mask.sum() < 0.6 * reference.size:
            continue
        diff = segment[mask] - reference[mask]
        err = float(np.mean((diff - diff.mean()) ** 2))
        if err < best_err:
            best, best_err = lag * SMOOTH_MINUTES, err
    return best


def _levels(day, band, smooth_t, smooth_v):
    sunrise, sunset = sun_times(day, CUMIANA_LAT, CUMIANA_LON)
    prev_sunset = sun_times(day - timedelta(days=1), CUMIANA_LAT, CUMIANA_LON)[1]
    night = (smooth_t >= prev_sunset + 2 * 3600) & (smooth_t < sunrise - 2 * 3600)
    day_mask = (smooth_t >= sunrise + 2 * 3600) & (smooth_t < sunset - 2 * 3600)
    expected_night = max(1, int((sunrise - prev_sunset - 4 * 3600) / (SMOOTH_MINUTES * 60)))
    row = {"date_utc": day.isoformat(), "band": band,
           "sunrise_utc": _fmt(sunrise), "sunset_utc": _fmt(sunset),
           "night_coverage": round(float(np.isfinite(smooth_v[night]).sum()) / expected_night, 3)}
    night_v = smooth_v[night][np.isfinite(smooth_v[night])]
    day_v = smooth_v[day_mask][np.isfinite(smooth_v[day_mask])]
    if night_v.size < 6 or day_v.size < 6:
        return {**row, "status": "insufficient_coverage"}
    x = np.arange(night_v.size)
    detrended = night_v - np.polyval(np.polyfit(x, night_v, 1), x)
    night_level, day_level = float(np.median(night_v)), float(np.median(day_v))
    return {**row, "night_level_db": round(night_level, 3),
            "night_fluct_db": round(float(np.std(detrended)), 3),
            "day_level_db": round(day_level, 3),
            "status": "ok" if abs(night_level - day_level) >= 1.0 else "low_day_night_contrast"}


def _smooth(times, values):
    """Median per SMOOTH_MINUTES bin."""
    step = SMOOTH_MINUTES * 60
    keys = np.floor(times / step).astype(np.int64)
    out_t, out_v = [], []
    for key in np.unique(keys):
        block = values[keys == key]
        block = block[np.isfinite(block)]
        out_t.append((key + 0.5) * step)
        out_v.append(float(np.median(block)) if block.size >= 3 else np.nan)
    return np.array(out_t), np.array(out_v)


def sun_times(day: date, latitude: float, longitude: float, zenith_deg: float = 90.833) -> tuple[float, float]:
    """Ground sunrise and sunset (epoch seconds, UTC) by the NOAA solar equations."""
    midnight = datetime(day.year, day.month, day.day, tzinfo=timezone.utc)
    n = (midnight - datetime(2000, 1, 1, 12, tzinfo=timezone.utc)).total_seconds() / 86400 + 0.5
    mean_anomaly = math.radians((357.5291 + 0.98560028 * n) % 360)
    center = 1.9148 * math.sin(mean_anomaly) + 0.02 * math.sin(2 * mean_anomaly) + 0.0003 * math.sin(3 * mean_anomaly)
    ecliptic = math.radians((math.degrees(mean_anomaly) + center + 180 + 102.9372) % 360)
    transit = 2451545.0 + n - longitude / 360 + 0.0053 * math.sin(mean_anomaly) - 0.0069 * math.sin(2 * ecliptic)
    declination = math.asin(math.sin(ecliptic) * math.sin(math.radians(23.4397)))
    lat = math.radians(latitude)
    cos_hour = (math.cos(math.radians(zenith_deg)) - math.sin(lat) * math.sin(declination)) / (
        math.cos(lat) * math.cos(declination))
    hour_angle = math.degrees(math.acos(max(-1.0, min(1.0, cos_hour))))

    def to_epoch(julian):
        return (julian - 2440587.5) * 86400.0

    return to_epoch(transit - hour_angle / 360), to_epoch(transit + hour_angle / 360)


def write_daily(rows: list[dict[str, object]], out_path: Path) -> None:
    out_path.parent.mkdir(parents=True, exist_ok=True)
    with out_path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=DAILY_FIELDS, lineterminator="\n")
        writer.writeheader()
        for row in rows:
            writer.writerow({field: row.get(field, "") for field in DAILY_FIELDS})


def write_series(times: np.ndarray, series: dict[str, np.ndarray], out_path: Path) -> None:
    out_path.parent.mkdir(parents=True, exist_ok=True)
    with out_path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.writer(handle, lineterminator="\n")
        writer.writerow(["time_utc", *series])
        for i, t in enumerate(times):
            writer.writerow([_fmt(t)] + ["" if not np.isfinite(series[n][i]) else f"{series[n][i]:.2f}" for n in series])


def _fmt(epoch: float) -> str:
    return datetime.fromtimestamp(epoch, tz=timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
