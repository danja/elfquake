"""Fixed-grid VLF tiles and label-free tile pretraining."""

from __future__ import annotations

import csv
import importlib.util
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path

import numpy as np

from elfquake.features.vlf_tiles import (
    FREQ_HIGH_KHZ,
    FREQ_LOW_KHZ,
    INDEX_FIELDS,
    TILE_FREQ_BINS,
    TILE_TIME_BINS,
    _write_tiles,
    bin_frequency_axis,
    cumiana_row_khz,
    load_tiles,
)

HAS_TORCH = importlib.util.find_spec("torch") is not None


def _synthetic_tiles(prefix: Path, source: str, count: int, start: datetime) -> None:
    """Diurnal-modulated tiles with a frequency profile, one per 44 minutes."""
    rng = np.random.default_rng(7)
    tiles, rows = [], []
    span = timedelta(minutes=44)
    profile = np.linspace(-90.0, -60.0, TILE_FREQ_BINS)[:, None]
    for index in range(count):
        t0 = start + span * index
        phase = 2 * np.pi * (t0.hour + t0.minute / 60) / 24
        # Low band follows sin(hour), high band cos(hour), so both are recoverable.
        diurnal = np.where(np.arange(TILE_FREQ_BINS) < TILE_FREQ_BINS // 2, np.sin(phase), np.cos(phase))
        tile = profile + 8 * diurnal[:, None] + rng.normal(0, 1, (TILE_FREQ_BINS, TILE_TIME_BINS))
        tile[rng.random(tile.shape) < 0.05] = np.nan
        tiles.append(tile)
        rows.append({
            "source": source, "station": source, "era": "test",
            "start_utc": t0.strftime("%Y-%m-%dT%H:%M:%SZ"),
            "end_utc": (t0 + span).strftime("%Y-%m-%dT%H:%M:%SZ"),
            "valid_fraction": 0.95, "source_file": f"{source}_{index}",
        })
    _write_tiles(tiles, rows, prefix, skipped=0)


class TileGridTests(unittest.TestCase):
    def test_cumiana_rows_follow_the_tick_calibration(self) -> None:
        khz = cumiana_row_khz()
        self.assertTrue(np.all(np.diff(khz) < 0), "frequency must fall down the panel")
        self.assertLess(khz[-1], FREQ_LOW_KHZ)
        self.assertGreater(khz[0], FREQ_HIGH_KHZ)

    def test_frequency_binning_averages_and_orders_low_to_high(self) -> None:
        khz = np.linspace(14.5, 0.0, 400)
        values = np.repeat(khz[:, None], 3, axis=1)
        binned = bin_frequency_axis(values, khz)
        self.assertEqual(binned.shape, (TILE_FREQ_BINS, 3))
        self.assertTrue(np.all(np.diff(binned[:, 0]) > 0))
        self.assertAlmostEqual(binned[0, 0], FREQ_LOW_KHZ + 0.1, delta=0.15)

    def test_nan_is_missing_not_zero(self) -> None:
        khz = np.linspace(1.0, 14.0, 640)
        values = np.full((640, 2), -70.0)
        values[:, 1] = np.nan
        values[::2, 0] = np.nan
        binned = bin_frequency_axis(values, khz)
        self.assertTrue(np.allclose(binned[:, 0], -70.0))
        self.assertTrue(np.all(np.isnan(binned[:, 1])))

    def test_tiles_round_trip_sorted_by_time(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            prefix = Path(tmp) / "t"
            tiles = [np.full((TILE_FREQ_BINS, TILE_TIME_BINS), float(i)) for i in range(3)]
            rows = [
                {"source": "s", "station": "s", "era": "e", "start_utc": f"2026-12-1{9 - i}T00:00:00Z",
                 "end_utc": f"2026-12-1{9 - i}T00:44:00Z", "valid_fraction": 1.0, "source_file": str(i)}
                for i in range(3)
            ]
            _write_tiles(tiles, rows, prefix, skipped=0)
            loaded, index = load_tiles(prefix)
            self.assertEqual(loaded.shape, (3, TILE_FREQ_BINS, TILE_TIME_BINS))
            self.assertEqual([row["source_file"] for row in index], ["2", "1", "0"])
            self.assertEqual(float(loaded[0, 0, 0]), 2.0)
            with prefix.with_suffix(".index.csv").open() as handle:
                self.assertEqual(next(csv.reader(handle)), INDEX_FIELDS)


@unittest.skipUnless(HAS_TORCH, "torch not installed")
class TileMaeTests(unittest.TestCase):
    def test_split_is_per_source_and_time_ordered(self) -> None:
        from elfquake.models.vlf_tile_mae import _time_split

        with tempfile.TemporaryDirectory() as tmp:
            a, b = Path(tmp) / "a", Path(tmp) / "b"
            _synthetic_tiles(a, "a", 20, datetime(2026, 1, 1, tzinfo=timezone.utc))
            _synthetic_tiles(b, "b", 10, datetime(2026, 6, 1, tzinfo=timezone.utc))
            index = load_tiles(a)[1] + load_tiles(b)[1]
        train, holdout = _time_split(index, 0.8)
        for source in ("a", "b"):
            latest_train = max(index[i]["end_utc"] for i in train if index[i]["source"] == source)
            earliest_holdout = min(index[i]["start_utc"] for i in holdout if index[i]["source"] == source)
            self.assertLessEqual(latest_train, earliest_holdout)

    def test_cpu_smoke_reports_baselines_and_probe(self) -> None:
        from elfquake.models.vlf_tile_mae import pretrain_vlf_tile_mae

        with tempfile.TemporaryDirectory() as tmp:
            prefix = Path(tmp) / "tiles"
            _synthetic_tiles(prefix, "synthetic", 60, datetime(2026, 1, 1, tzinfo=timezone.utc))
            embeddings = Path(tmp) / "emb.csv"
            report = pretrain_vlf_tile_mae(
                tile_prefixes=[prefix], out_path=Path(tmp) / "report.json",
                embeddings_out=embeddings, epochs=2, width=32, depth=1, heads=2,
                batch_size=16, seeds=[1, 2], device="cpu",
            )
            self.assertEqual(report["device"], "cpu")
            self.assertEqual(len(report["runs"]), 2)
            holdout = report["runs"][0]["holdout"]
            for key in ("model_mse", "zero_mse", "row_mean_mse", "time_interp_mse", "freq_interp_mse", "skill_vs_best_cheap"):
                self.assertIn(key, holdout)
            self.assertIn("embedding_r2", report["runs"][0]["diurnal_probe"])
            # The synthetic diurnal term is strong, so tile spectra recover the hour.
            self.assertGreater(report["runs"][0]["diurnal_probe"]["tile_spectrum_r2"], 0.5)
            with embeddings.open() as handle:
                rows = list(csv.DictReader(handle))
            self.assertEqual(len(rows), 60)
            self.assertEqual({row["split"] for row in rows}, {"train", "holdout"})

    def test_moshiri_credit_follows_joint_encoder(self):
        import torch
        from elfquake.features.vlf_credits import MOSHIRI_CREDIT, embedding_credits
        from elfquake.models.vlf_tile_mae import pretrain_vlf_tile_mae

        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            prefixes = [root / "italy", root / "japan"]
            for prefix, source in zip(prefixes, ("cumiana", "isee_japan")):
                _synthetic_tiles(prefix, source, 24, datetime(2026, 1, 1, tzinfo=timezone.utc))
            index = prefixes[1].with_suffix(".index.csv")
            index.write_text(index.read_text().replace(",isee_japan,isee_japan,", ",isee_japan,mos,"))
            csv_path, checkpoint = root / "emb.csv", root / "model.pt"
            report = pretrain_vlf_tile_mae(
                tile_prefixes=prefixes, out_path=root / "report.json", embeddings_out=csv_path,
                checkpoint_out=checkpoint, epochs=1, width=32, depth=1, heads=2, device="cpu")
            self.assertEqual(report["data_credits"], [MOSHIRI_CREDIT])
            self.assertEqual(torch.load(checkpoint, weights_only=True)["data_credits"], [MOSHIRI_CREDIT])
            with csv_path.open() as handle:
                rows = list(csv.DictReader(handle))
            self.assertEqual({r["source"] for r in rows}, {"cumiana", "isee_japan"})
            self.assertTrue(all(r["encoder_data_credit"] == MOSHIRI_CREDIT for r in rows))
            self.assertEqual(embedding_credits("embeddings", csv_path), [MOSHIRI_CREDIT])
            self.assertEqual(embedding_credits("embeddings", index), [MOSHIRI_CREDIT])
            self.assertEqual(embedding_credits("ionosphere", csv_path), [])
            self.assertEqual(embedding_credits("embeddings", prefixes[0].with_suffix(".index.csv")), [])

    def test_rope_scores_depend_only_on_relative_offset(self) -> None:
        import torch

        from elfquake.models.vlf_tile_mae import _apply_axial_rope, _axial_rope_tables

        cos, sin = _axial_rope_tables(8, 8, 16)
        q = torch.randn(1, 1, 1, 16).expand(1, 1, 64, 16)
        k = torch.randn(1, 1, 1, 16).expand(1, 1, 64, 16)
        rq, rk = _apply_axial_rope(q, cos, sin), _apply_axial_rope(k, cos, sin)
        score = lambda a, b: float((rq[0, 0, a] * rk[0, 0, b]).sum())
        # Same (freq, time) offset of (+1, +2) at two different places on the grid.
        self.assertAlmostEqual(score(0 * 8 + 0, 1 * 8 + 2), score(4 * 8 + 3, 5 * 8 + 5), places=4)
        # Rotation preserves norms.
        self.assertTrue(torch.allclose(rq.norm(dim=-1), q.norm(dim=-1), atol=1e-5))

    def test_rope_cpu_smoke(self) -> None:
        from elfquake.models.vlf_tile_mae import pretrain_vlf_tile_mae

        with tempfile.TemporaryDirectory() as tmp:
            prefix = Path(tmp) / "tiles"
            _synthetic_tiles(prefix, "synthetic", 40, datetime(2026, 1, 1, tzinfo=timezone.utc))
            report = pretrain_vlf_tile_mae(
                tile_prefixes=[prefix], out_path=Path(tmp) / "report.json",
                epochs=1, width=32, depth=1, heads=2, batch_size=16, seeds=[1],
                device="cpu", position="rope",
            )
            self.assertEqual(report["config"]["position"], "rope")
            self.assertIsNotNone(report["runs"][0]["holdout"]["model_mse"])

class TimeSplitByDateTest(unittest.TestCase):
    def test_train_end_splits_by_date_without_overlap(self) -> None:
        from elfquake.models.vlf_tile_mae import _time_split

        index = [
            {"source": "a", "start_utc": "2027-01-14T23:00:00Z", "end_utc": "2027-01-14T23:40:00Z"},
            {"source": "a", "start_utc": "2027-01-14T23:40:00Z", "end_utc": "2027-01-15T00:20:00Z"},
            {"source": "a", "start_utc": "2027-01-15T00:20:00Z", "end_utc": "2027-01-15T01:00:00Z"},
        ]
        train, holdout = _time_split(index, 0.8, "2027-01-15T00:00:00Z")
        self.assertEqual(train.tolist(), [0])
        self.assertEqual(holdout.tolist(), [2])  # the straddling tile is in neither



if __name__ == "__main__":
    unittest.main()
