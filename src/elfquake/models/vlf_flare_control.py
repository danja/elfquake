"""Positive control: can natural-noise VLF levels show solar flares?

    python -m elfquake.models.vlf_flare_control --flares <dir> --japan <minutes.npz> --cumiana <image dir> --out <report.json>

Flares ionise the daytime lower ionosphere within minutes, which is a known, dated
cause. The response to a flare is the band level in the 15 minutes from its peak,
minus the level from 15 to 2 minutes before its start, minus the median of the same
clock-time difference over all days. Rules were fixed before any response was seen:

* primary: mean response in 5.5 to 9 kHz at Moshiri to M1+ flares with the sun above
  20 degrees, two-sided;
* null: the whole flare list shifted by 1 to n-1 days, circularly, which keeps clock
  times and clustering;
* dose: rank correlation of response and log flux over C1+ flares in the same sun;
* negative control: M1+ flares with the sun below -10 degrees;
* Cumiana: C1+ flares with the sun above 5 degrees, since nothing stronger occurred.

Added after the main result was seen: `breakdown` (size by sun height, and the main
test without the most active days), to judge what Cumiana could have shown.

Moshiri data: K. Shiokawa and Y. Otsuka, ISEE, Nagoya University (docs/vlf-japan-isee.md).
Nothing here uses earthquake data.
"""

from __future__ import annotations

import argparse
import json
import warnings
from concurrent.futures import ProcessPoolExecutor
from datetime import datetime, timezone
from pathlib import Path

import numpy as np

from elfquake.normalize.goes_flares import load_flares, sun_elevation

DAY = 1440                                   # minutes
BEFORE, AFTER = (-15, -2), (0, 15)           # minutes from flare start, and from flare peak
CURVE = (-30, 90)
MIN_VALID = 0.5
STATIONS = {"moshiri": (44.37, 142.27), "cumiana": (44.95609, 7.42123)}


def minute_grid(seconds, levels):
    """Levels on a gap-free minute grid of whole UTC days, averaging duplicates. Returns (first minute, array)."""
    minute = np.asarray(seconds, dtype=np.int64) // 60
    first = minute.min() // DAY * DAY
    size = (minute.max() // DAY + 1) * DAY - first
    total, count = np.zeros(size), np.zeros(size)
    good = np.isfinite(levels)
    np.add.at(total, minute[good] - first, levels[good])
    np.add.at(count, minute[good] - first, 1)
    return first, np.where(count > 0, total / np.maximum(count, 1), np.nan)


def without_clock_pattern(level):
    """Level minus the median over days at the same minute of the day (smoothed over 31 minutes)."""
    days = level.reshape(-1, DAY)
    with warnings.catch_warnings():
        warnings.simplefilter("ignore", RuntimeWarning)          # minutes missing on every day
        clock = np.nanmedian(days, axis=0)
        clock = np.nanmean(np.stack([np.roll(clock, k) for k in range(-15, 16)]), axis=0)
    return (days - clock).ravel()


def window_mean(level, start, stop):
    """Mean of level[start:stop) per event, NaN when outside the record or mostly missing."""
    good = np.isfinite(level)
    total, count = (np.r_[0, np.cumsum(v)] for v in (np.where(good, level, 0.0), good))
    inside = (start >= 0) & (stop <= len(level))
    a, b = np.clip(start, 0, len(level)), np.clip(stop, 0, len(level))
    n = count[b] - count[a]
    return np.where(inside & (n >= MIN_VALID * (stop - start)), (total[b] - total[a]) / np.maximum(n, 1), np.nan)


def responses(level, start, peak, shift=0):
    """Response per flare, with the list moved `shift` minutes later around the record."""
    size = len(level)
    begin = (start + shift) % size
    top = begin + (peak - start)
    return (window_mean(level, top + AFTER[0], top + AFTER[1]) - window_mean(level, begin + BEFORE[0], begin + BEFORE[1]))


def rank_correlation(a, b):
    from scipy.stats import spearmanr

    good = np.isfinite(a) & np.isfinite(b)
    return float(spearmanr(a[good], b[good])[0]) if good.sum() > 4 else float("nan")


def evaluate(level, start, peak, flux, pick, dose=False):
    """Mean response (or dose correlation) with its day-shift null."""
    start, peak, flux = start[pick], peak[pick], np.log10(flux[pick])
    statistic = (lambda r: rank_correlation(r, flux)) if dose else (lambda r: float(np.nanmean(r)))
    real = responses(level, start, peak)
    null = np.array([statistic(responses(level, start, peak, k * DAY)) for k in range(1, len(level) // DAY)])
    null, value = null[np.isfinite(null)], statistic(real)
    return {"flares": int(np.isfinite(real).sum()), "value": round(value, 4), "null_mean": round(float(null.mean()), 4),
            "null_sd": round(float(null.std()), 4),
            "p_two_sided": round(float((1 + np.sum(np.abs(null - null.mean()) >= abs(value - null.mean()))) / (1 + len(null))), 4),
            **({} if dose else {"smallest_detectable_db": round(float(2.8 * null.std()), 3),
                                "share_same_sign": round(float(np.nanmean(np.sign(real[np.isfinite(real)]) == np.sign(value))), 3)})}


def breakdown(level, start, peak, flux, sun):
    """Response by flare size and sun height, and the main test without the five days with most flares."""
    out = {}
    for low, high in ((5, 22), (22, 90)):
        for name, a, b in (("C1-C3", 1e-6, 3e-6), ("C3-M1", 3e-6, 1e-5), ("M1-M3", 1e-5, 3e-5), ("M3+", 3e-5, 1)):
            pick = (sun > low) & (sun <= high) & (flux >= a) & (flux < b)
            if pick.sum() >= 5:
                out[f"{name}, sun {low}-{high}"] = evaluate(level, start, peak, flux, pick)
    main = (sun > 20) & (flux >= 1e-5)
    days, counts = np.unique(peak[main] // DAY, return_counts=True)
    busy = days[np.argsort(-counts, kind="stable")[:5]]
    out["main without 5 busiest days"] = evaluate(level, start, peak, flux, main & ~np.isin(peak // DAY, busy))
    return out


def curve(level, peak, pick):
    """Mean level around the peak in 5-minute steps, relative to the 15 to 5 minutes before it."""
    rows = [level[p + CURVE[0]:p + CURVE[1]] for p in peak[pick] if p + CURVE[0] >= 0 and p + CURVE[1] <= len(level)]
    mean = np.nanmean(np.array(rows), axis=0)
    mean -= np.nanmean(mean[-CURVE[0] - 15:-CURVE[0] - 5])
    return {str(CURVE[0] + 5 * i): round(float(np.nanmean(mean[5 * i:5 * i + 5])), 3) for i in range(len(mean) // 5)}


def station_report(name, series, flares, daytime, strong, night=None):
    lat, lon = STATIONS[name]
    out = {}
    for band, (seconds, levels) in series.items():
        first, grid = minute_grid(seconds, levels)
        level = without_clock_pattern(grid)
        inside = [f for f in flares if 0 <= f["start"].timestamp() / 60 - first and f["peak"].timestamp() / 60 - first < len(level)]
        start, peak = (np.array([int(f[k].timestamp() // 60 - first) for f in inside]) for k in ("start", "peak"))
        flux = np.array([f["flux"] for f in inside])
        sun = np.array([sun_elevation(f["peak"], lat, lon) for f in inside])
        day = sun > daytime
        part = {"valid_share": round(float(np.isfinite(grid).mean()), 3), "days": len(level) // DAY,
                "main": evaluate(level, start, peak, flux, day & (flux >= strong)),
                "all_c1": evaluate(level, start, peak, flux, day & (flux >= 1e-6)),
                "dose": evaluate(level, start, peak, flux, day & (flux >= 1e-6), dose=True),
                "curve_main_db": curve(level, peak, day & (flux >= strong))}
        if night is not None:
            dark = (sun < night) & (flux >= strong)
            part["breakdown"] = breakdown(level, start, peak, flux, sun)
            part["night"], part["curve_night_db"] = evaluate(level, start, peak, flux, dark), curve(level, peak, dark)
        out[band] = part
    return out


def cumiana_series(images, workers):
    parts = [list(chunk) for chunk in np.array_split(np.array(images, dtype=object), workers * 2) if len(chunk)]
    with ProcessPoolExecutor(workers) as pool:
        results = list(pool.map(_one_part, parts))
    return {band: (np.concatenate([r[0] for r in results]), np.concatenate([r[1][band] for r in results]))
            for band in results[0][1]}


def _one_part(paths):
    from elfquake.features.vlf_ionosphere import build_band_series

    return build_band_series(image_paths=paths)


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--flares", type=Path, required=True)
    parser.add_argument("--japan", type=Path, required=True)
    parser.add_argument("--cumiana", type=Path, required=True)
    parser.add_argument("--cumiana-start", default="2026-12-12T17:45:00+00:00")
    parser.add_argument("--cumiana-end", default="2027-01-15T00:00:00+00:00", help="never past the registered test window")
    parser.add_argument("--workers", type=int, default=8)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    flares = load_flares(args.flares)
    japan = np.load(args.japan)
    moshiri = {str(b): (japan["minute_utc"], japan["level_db"][:, i]) for i, b in enumerate(japan["bands"])}
    report = {"moshiri": station_report("moshiri", moshiri, flares, 20, 1e-5, night=-10)}
    begin, end = (datetime.fromisoformat(v).astimezone(timezone.utc) for v in (args.cumiana_start, args.cumiana_end))
    if end > datetime(2027, 1, 15, tzinfo=timezone.utc):
        raise SystemExit("the registered test window starts on 2027-01-15")
    images = [p for p in sorted(args.cumiana.rglob("last_E_VLF_*.jpg"))
              if begin <= datetime.strptime(p.stem[11:], "%Y-%m-%dT%H-%M-%SZ").replace(tzinfo=timezone.utc) < end]
    report["cumiana"] = station_report("cumiana", cumiana_series(images, args.workers), flares, 5, 1e-6)
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    for station, bands in report.items():
        for band, part in bands.items():
            print(f"\n{station} {band}: {part['days']} days, valid {part['valid_share']}")
            for k in ("main", "all_c1", "dose", "night"):
                if k in part:
                    print(f"  {k:7s} {part[k]}")
            for k, v in part.get("breakdown", {}).items():
                print(f"  {k:28s} n={v['flares']:3d} {v['value']:7.3f} dB, null sd {v['null_sd']}, p {v['p_two_sided']}")
            for k in ("curve_main_db", "curve_night_db"):
                if k in part:
                    print(f"  {k}", {a: b for a, b in part[k].items() if int(a) % 10 == 0})


if __name__ == "__main__":
    main()
