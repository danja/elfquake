"""Fixed-grid VLF spectrogram tiles for label-free encoder pretraining.

Cumiana JPG captures and ISEE Japan CDF spectra are resampled onto one grid so
a single encoder can be pretrained on both (next-actions, GPU work items 2-3):

* frequency: `TILE_FREQ_BINS` linear bins from `FREQ_LOW_KHZ` to `FREQ_HIGH_KHZ`,
  the band both receivers resolve;
* time: `TILE_TIME_BINS` columns of `COLUMN_SECONDS`, the width of one Cumiana
  panel column (an 8-hour panel drawn over 699 columns);
* value: dB, NaN where the source has no reading (Cumiana censored or
  unmatched pixels, Japan zero-filled or missing spectra).

The dB values are not on a common absolute scale across sources: Cumiana is
palette-inverted display dB and Japan is `10*log10(V^2/Hz)`. Normalization is
per source, at training time, from training tiles only. A tile records its
source, station, era and time span so provenance survives into embeddings.

Nothing in this module uses earthquake labels.
"""

from __future__ import annotations

import csv
import re
from datetime import datetime, timedelta, timezone
from pathlib import Path

import numpy as np

from elfquake.features.vlf_palette import (
    DEFAULT_RESIDUAL_LIMIT,
    PANEL_X1,
    PANEL_Y0,
    PANEL_Y1,
    PX_PER_KHZ,
    TICK_Y_AT_14KHZ,
    _decode_panel_db,
    _load_pixels,
    _read_capture_palette,
)

TILE_FREQ_BINS = 64
TILE_TIME_BINS = 64
FREQ_LOW_KHZ = 1.0
FREQ_HIGH_KHZ = 14.0
PANEL_COLUMNS = 699
# Measured: the 2-hour tick lines are 180 px apart, so 40.0 s per column and
# the panel spans 7.77 h, not the 8 h assumed before (log item 138).
COLUMN_SECONDS = 40.0
PANEL_HOURS = PANEL_COLUMNS * COLUMN_SECONDS / 3600.0
MIN_VALID_FRACTION = 0.5

INDEX_FIELDS = [
    "tile_index",
    "source",
    "station",
    "era",
    "start_utc",
    "end_utc",
    "valid_fraction",
    "source_file",
]

FREQ_EDGES_KHZ = np.linspace(FREQ_LOW_KHZ, FREQ_HIGH_KHZ, TILE_FREQ_BINS + 1)


def cumiana_row_khz() -> np.ndarray:
    """Frequency in kHz of each Cumiana panel row, from the tick calibration."""
    rows = np.arange(PANEL_Y0, PANEL_Y1, dtype=np.float64)
    return 14.0 - (rows - TICK_Y_AT_14KHZ) / PX_PER_KHZ


def bin_frequency_axis(values: np.ndarray, khz: np.ndarray) -> np.ndarray:
    """Average rows of a (freq, time) array into the tile frequency bins.

    Output row 0 is the lowest frequency. Bins with no source row are NaN.
    """
    out = np.full((TILE_FREQ_BINS, values.shape[1]), np.nan, dtype=np.float64)
    bins = np.digitize(khz, FREQ_EDGES_KHZ) - 1
    for index in range(TILE_FREQ_BINS):
        rows = values[bins == index]
        if rows.shape[0] == 0:
            continue
        with np.errstate(invalid="ignore"):
            counts = np.isfinite(rows).sum(axis=0)
            sums = np.nansum(rows, axis=0)
        out[index] = np.where(counts > 0, sums / np.maximum(counts, 1), np.nan)
    return out


def build_cumiana_tiles(
    *,
    image_paths: list[Path],
    out_prefix: Path,
    era: str,
    era_start_utc: str = "",
    residual_limit: float = DEFAULT_RESIDUAL_LIMIT,
) -> dict[str, object]:
    """One tile per capture: the newest `TILE_TIME_BINS` panel columns.

    Consecutive 30-minute captures overlap by about 14 minutes inside a tile;
    the index records each span so a split can avoid straddling.
    """
    khz = cumiana_row_khz()
    tiles: list[np.ndarray] = []
    index_rows: list[dict[str, object]] = []
    skipped = 0
    for image_path in sorted(image_paths):
        record = _read_capture_palette(image_path)
        if record is None:
            skipped += 1
            continue
        if era_start_utc and str(record["captured_at_utc"]) < era_start_utc:
            continue
        pixels = _load_pixels(image_path)
        if pixels is None:
            skipped += 1
            continue
        panel = pixels[PANEL_Y0:PANEL_Y1, PANEL_X1 - TILE_TIME_BINS:PANEL_X1]
        decoded = _decode_panel_db(
            panel=panel,
            palette=record["palette"],
            black_end=record["black_end_px"],
            red_start=record["red_start_px"],
            residual_limit=residual_limit,
        )
        tile = bin_frequency_axis(decoded["db"], khz)
        valid = float(np.isfinite(tile).mean())
        if valid < MIN_VALID_FRACTION:
            skipped += 1
            continue
        end = _parse_utc(str(record["captured_at_utc"]))
        start = end - timedelta(seconds=COLUMN_SECONDS * TILE_TIME_BINS)
        index_rows.append({
            "source": "cumiana",
            "station": "cumiana",
            "era": era,
            "start_utc": _format_utc(start),
            "end_utc": _format_utc(end),
            "valid_fraction": round(valid, 4),
            "source_file": str(image_path),
        })
        tiles.append(tile)
    return _write_tiles(tiles, index_rows, out_prefix, skipped)


def build_japan_tiles(
    *,
    cdf_paths: list[Path],
    out_prefix: Path,
    station: str = "mos",
    era: str = "isee",
) -> dict[str, object]:
    """Non-overlapping tiles from a continuous ISEE series.

    Total horizontal power `ch1 + ch2` (both V^2/Hz) is averaged into
    `COLUMN_SECONDS` columns aligned to the UTC epoch; zero or fill values are
    missing, not quiet. Columns from consecutive hourly files join into one
    series, and a tile is kept when at least `MIN_VALID_FRACTION` is finite.
    """
    try:
        import cdflib
    except ImportError as error:  # pragma: no cover - optional dependency
        raise RuntimeError("cdflib is required; install requirements-optional.txt") from error

    columns: dict[int, np.ndarray] = {}
    sources: dict[int, str] = {}
    skipped = 0
    for path in sorted(cdf_paths):
        try:
            cdf = cdflib.CDF(str(path))
            epochs = cdf.varget("epoch_vlf")
            freq_khz = np.asarray(cdf.varget("freq_vlf"), dtype=np.float64).reshape(-1) / 1000.0
            power = np.asarray(cdf.varget("ch1"), dtype=np.float64)
            power = power + np.asarray(cdf.varget("ch2"), dtype=np.float64)
        except (OSError, ValueError, KeyError):
            skipped += 1
            continue
        power[~np.isfinite(power) | (power <= 0) | (power > 1e20)] = np.nan
        seconds = cdflib.cdfepoch.to_datetime(epochs).astype("datetime64[ns]").astype(np.int64) / 1e9
        column_ids = np.floor(seconds / COLUMN_SECONDS).astype(np.int64)
        for column_id in np.unique(column_ids):
            block = power[column_ids == column_id]
            with np.errstate(invalid="ignore"), _quiet_nanmean():
                mean_power = np.nanmean(block, axis=0)
            with np.errstate(divide="ignore", invalid="ignore"):
                db = 10.0 * np.log10(mean_power)
            binned = bin_frequency_axis(db[:, None], freq_khz)[:, 0]
            columns[int(column_id)] = binned
            sources[int(column_id)] = path.name

    tiles: list[np.ndarray] = []
    index_rows: list[dict[str, object]] = []
    if columns:
        first, last = min(columns), max(columns)
        start_id = first - (first % TILE_TIME_BINS)
        for tile_start in range(start_id, last + 1, TILE_TIME_BINS):
            ids = range(tile_start, tile_start + TILE_TIME_BINS)
            present = [column_id for column_id in ids if column_id in columns]
            if not present:
                continue
            tile = np.full((TILE_FREQ_BINS, TILE_TIME_BINS), np.nan)
            for offset, column_id in enumerate(ids):
                if column_id in columns:
                    tile[:, offset] = columns[column_id]
            valid = float(np.isfinite(tile).mean())
            if valid < MIN_VALID_FRACTION:
                continue
            start = datetime.fromtimestamp(tile_start * COLUMN_SECONDS, tz=timezone.utc)
            end = start + timedelta(seconds=COLUMN_SECONDS * TILE_TIME_BINS)
            index_rows.append({
                "source": "isee_japan",
                "station": station,
                "era": era,
                "start_utc": _format_utc(start),
                "end_utc": _format_utc(end),
                "valid_fraction": round(valid, 4),
                "source_file": sources[present[0]],
            })
            tiles.append(tile)
    return _write_tiles(tiles, index_rows, out_prefix, skipped)


def load_tiles(prefix: Path) -> tuple[np.ndarray, list[dict[str, str]]]:
    """Read a tile set written by `build_*_tiles`: (N, F, T) float32 and its index."""
    with np.load(prefix.with_suffix(".npz")) as archive:
        tiles = archive["tiles"].astype(np.float32)
    with prefix.with_suffix(".index.csv").open(newline="", encoding="utf-8") as handle:
        rows = list(csv.DictReader(handle))
    if len(rows) != tiles.shape[0]:
        raise ValueError(f"{prefix}: {tiles.shape[0]} tiles but {len(rows)} index rows")
    return tiles, rows


def _write_tiles(
    tiles: list[np.ndarray],
    index_rows: list[dict[str, object]],
    out_prefix: Path,
    skipped: int,
) -> dict[str, object]:
    out_prefix.parent.mkdir(parents=True, exist_ok=True)
    order = sorted(range(len(index_rows)), key=lambda i: index_rows[i]["start_utc"])
    stack = (
        np.stack([tiles[i] for i in order]).astype(np.float16)
        if order
        else np.zeros((0, TILE_FREQ_BINS, TILE_TIME_BINS), dtype=np.float16)
    )
    np.savez_compressed(out_prefix.with_suffix(".npz"), tiles=stack)
    with out_prefix.with_suffix(".index.csv").open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=INDEX_FIELDS, lineterminator="\n")
        writer.writeheader()
        for position, i in enumerate(order):
            writer.writerow({"tile_index": position, **index_rows[i]})
    return {
        "tiles": len(order),
        "skipped": skipped,
        "first_utc": index_rows[order[0]]["start_utc"] if order else "",
        "last_utc": index_rows[order[-1]]["end_utc"] if order else "",
        "out": str(out_prefix.with_suffix(".npz")),
    }


class _quiet_nanmean:
    """Silence the all-NaN-slice warning; an empty column is simply missing."""

    def __enter__(self) -> None:
        import warnings

        self._context = warnings.catch_warnings()
        self._context.__enter__()
        warnings.simplefilter("ignore", category=RuntimeWarning)

    def __exit__(self, *exc: object) -> None:
        self._context.__exit__(*exc)


_UTC_PATTERN = re.compile(r"^(\d{4}-\d{2}-\d{2})T(\d{2}):(\d{2}):(\d{2})Z$")


def _parse_utc(value: str) -> datetime:
    match = _UTC_PATTERN.match(value)
    if match is None:
        raise ValueError(f"not a UTC timestamp: {value}")
    return datetime.strptime(value, "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=timezone.utc)


def _format_utc(value: datetime) -> str:
    return value.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
