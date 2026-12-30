"""One-minute band levels from the Moshiri CDF spectra (K. Shiokawa and Y. Otsuka, ISEE, Nagoya University).

    python -m elfquake.features.japan_minutes --root data/raw/vlf/japan --out <minutes.npz>

Power is the sum of the two crossed loops. Values are stored in steps of 1e-10
V^2/Hz, and above about 9.5 kHz most of them sit at zero or one step, so only bands
below that are used as levels. The top of the range is kept as a mean spectrum, to
look for transmitters. Credit and contact terms: docs/vlf-japan-isee.md.
"""

from __future__ import annotations

import argparse
import re
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import numpy as np

BANDS_KHZ = {"b4_5_5": (4.0, 5.5), "b5_5_9": (5.5, 9.0)}
TOP_KHZ = (15.0, 20.0)
MIN_SPECTRA = 60                             # of about 144 in a full minute


def reduce_minutes(seconds, frequency_khz, power):
    """(minute start, band levels in dB, mean top spectrum) from spectra at `seconds` since 1970."""
    minute = np.floor(seconds / 60).astype(np.int64)
    first = np.flatnonzero(np.r_[True, np.diff(minute) != 0])
    edges = np.r_[first, len(minute)]
    levels = np.full((len(first), len(BANDS_KHZ)), np.nan)
    top = (frequency_khz >= TOP_KHZ[0]) & (frequency_khz < TOP_KHZ[1])
    spectrum = np.full((len(first), int(top.sum())), np.nan, dtype=np.float32)
    bands = [power[:, (frequency_khz >= a) & (frequency_khz < b)].mean(axis=1) for a, b in BANDS_KHZ.values()]
    for i, (a, b) in enumerate(zip(edges, edges[1:])):
        if b - a < MIN_SPECTRA:
            continue
        # The median over the minute resists single lightning strokes.
        with np.errstate(divide="ignore"):
            levels[i] = [10 * np.log10(np.median(v[a:b])) for v in bands]
        spectrum[i] = power[a:b][:, top].mean(axis=0)
    levels[~np.isfinite(levels)] = np.nan
    return minute[first] * 60, levels, spectrum


def read_file(path):
    import cdflib

    data = cdflib.CDF(path)
    epoch = data.varget("epoch_vlf")
    seconds = cdflib.cdfepoch.unixtime(epoch)
    power = np.zeros((len(epoch), data.varget("ch1").shape[1]), dtype=np.float64)
    for channel in ("ch1", "ch2"):
        values = data.varget(channel).astype(np.float64)
        power += np.where(values >= 0, values, np.nan)          # fill values are negative
    return (*reduce_minutes(np.asarray(seconds), data.varget("freq_vlf").ravel() / 1000, power),
            data.varget("freq_vlf").ravel() / 1000)


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--root", type=Path, required=True)
    parser.add_argument("--months", nargs="+", default=["202606", "202607"])
    parser.add_argument("--workers", type=int, default=12)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    paths = [p for p in sorted(args.root.glob("isee_vlf_mos_*.cdf")) if re.search(r"mos_(\d{6})", p.name)[1] in args.months]
    with ProcessPoolExecutor(args.workers) as pool:
        parts = list(pool.map(read_file, paths, chunksize=8))
    khz = parts[0][3]
    args.out.parent.mkdir(parents=True, exist_ok=True)
    np.savez_compressed(args.out, minute_utc=np.concatenate([p[0] for p in parts]), bands=list(BANDS_KHZ),
                        level_db=np.concatenate([p[1] for p in parts]),
                        # Hourly means are enough to find and follow a transmitter line.
                        top_hour_utc=[p[0][0] for p in parts], top_khz=khz[(khz >= TOP_KHZ[0]) & (khz < TOP_KHZ[1])],
                        top_power=np.stack([np.nanmean(p[2], axis=0) if np.isfinite(p[2]).any() else np.full(p[2].shape[1], np.nan)
                                            for p in parts]))
    print(f"files: {len(paths)}, minutes: {sum(len(p[0]) for p in parts)}")


if __name__ == "__main__":
    main()
