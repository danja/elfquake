"""Count-target evaluation (option A3): controls, nulls and leakage guards."""

from __future__ import annotations

import csv
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path

import numpy as np

from elfquake.models.count_target import _day_shifted, _fit_poisson, evaluate_count_target

FMT = "%Y-%m-%dT%H:%M:%SZ"


def _write_fixture(tmp: Path, *, vlf_leads: bool) -> tuple[Path, Path]:
    """Two cells, 30-minute anchors over 12 days, 1-day horizon.

    Events in cell A follow a slow random schedule. With `vlf_leads`, the VLF
    feature at each anchor equals the cell-A event count in the next day, so a
    real precursor exists; otherwise the feature is noise.
    """
    rng = np.random.default_rng(3)
    start = datetime(2026, 1, 1, tzinfo=timezone.utc)
    event_times = sorted(start + timedelta(hours=float(h)) for h in rng.uniform(0, 13 * 24, 60))
    events = tmp / "events.csv"
    with events.open("w", newline="") as handle:
        writer = csv.writer(handle)
        writer.writerow(["event_time_utc", "latitude", "longitude", "magnitude"])
        for t in event_times:
            writer.writerow([t.strftime(FMT), 42.0, 12.0, 2.0])
    labeled = tmp / "labeled.csv"
    fields = ["window_start_utc", "target_start_utc", "target_end_utc", "target_status",
              "target_event_count", "target_cell_id", "target_cell_latitude",
              "target_cell_longitude", "target_cell_degrees", "vlf_image_band_0_mean_latest",
              "vlf_image_feature_count"]
    with labeled.open("w", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fields)
        writer.writeheader()
        for step in range(12 * 48):
            anchor = start + timedelta(minutes=30 * step)
            end = anchor + timedelta(days=1)
            count_a = sum(1 for t in event_times if anchor <= t < end)
            feature = count_a + rng.normal(0, 0.3) if vlf_leads else rng.normal()
            for cell, lat, count in (("cell_a", 42.0, count_a), ("cell_b", 45.0, 0)):
                writer.writerow({
                    "window_start_utc": (anchor - timedelta(days=1)).strftime(FMT),
                    "target_start_utc": anchor.strftime(FMT), "target_end_utc": end.strftime(FMT),
                    "target_status": "labeled", "target_event_count": count,
                    "target_cell_id": cell, "target_cell_latitude": lat,
                    "target_cell_longitude": 12.0, "target_cell_degrees": 1.5,
                    "vlf_image_band_0_mean_latest": feature, "vlf_image_feature_count": 48,
                })
    return labeled, events


class CountTargetTests(unittest.TestCase):
    def _run(self, vlf_leads: bool) -> dict:
        with tempfile.TemporaryDirectory() as tmp:
            labeled, events = _write_fixture(Path(tmp), vlf_leads=vlf_leads)
            return evaluate_count_target(
                labeled_csv=labeled, events_csv=events, out_path=Path(tmp) / "r.json",
                vlf_source="image", shifts=40,
            )

    def test_a_real_precursor_clears_both_nulls(self) -> None:
        report = self._run(vlf_leads=True)
        self.assertGreater(report["vlf_increment"], 0)
        self.assertEqual(report["vlf_null_any_offset"]["fraction_at_or_above_real"], 0.0)
        self.assertEqual(report["vlf_null_day_aligned"]["fraction_at_or_above_real"], 0.0)

    def test_noise_does_not_clear_the_null(self) -> None:
        report = self._run(vlf_leads=False)
        self.assertGreater(report["vlf_null_any_offset"]["fraction_at_or_above_real"], 0.05)

    def test_bookkeeping_column_is_not_a_feature(self) -> None:
        report = self._run(vlf_leads=False)
        self.assertEqual(report["vlf_features"], ["vlf_image_band_0_mean_latest"])

    def test_evidence_counts_and_no_training_label_overlaps_holdout(self) -> None:
        report = self._run(vlf_leads=False)
        evidence = report["evidence"]
        self.assertGreaterEqual(evidence["holdout_count_changes"], evidence["holdout_binary_transitions"])
        # 1-day horizon at 30-minute anchors. Windows are half-open, so one ending
        # exactly at the first held-out anchor does not overlap it: 47 are dropped.
        self.assertEqual(report["train_anchors"], int(12 * 48 * 0.8) - 47)

    def test_null_shifts_refit_the_residualization(self) -> None:
        """Log item 138: residualizing once, on the real alignment only, made the
        nulls reject pure noise 16-18% of the time. Every shift must refit it."""
        from unittest import mock

        import elfquake.models.count_target as ct

        calls = []
        original = ct._residualize_vlf

        def counting(*args, **kwargs):
            calls.append(1)
            return original(*args, **kwargs)

        with tempfile.TemporaryDirectory() as tmp, mock.patch.object(ct, "_residualize_vlf", counting):
            labeled, events = _write_fixture(Path(tmp), vlf_leads=False)
            report = evaluate_count_target(
                labeled_csv=labeled, events_csv=events, out_path=Path(tmp) / "r.json",
                vlf_source="image", shifts=10, residualize=True, residual_drivers="hour",
            )
        day_shifts = report["vlf_null_day_aligned"]["shifts"]
        # real features + report + every any-offset and day-aligned shift
        self.assertEqual(len(calls), 2 + 10 + day_shifts)
        self.assertIn("p_value", report["vlf_null_any_offset"])

    def test_regional_scope_sums_cells(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            labeled, events = _write_fixture(Path(tmp), vlf_leads=True)
            report = evaluate_count_target(
                labeled_csv=labeled, events_csv=events, out_path=Path(tmp) / "r.json",
                vlf_source="image", shifts=20, target_scope="regional",
            )
        self.assertEqual(report["target_scope"], "regional")
        self.assertIn("holdout_regional_count_changes", report["evidence"])
        self.assertGreater(report["vlf_increment"], 0)

    def test_residualizing_removes_a_purely_diurnal_feature(self) -> None:
        from elfquake.models.count_target import _residualize_vlf

        start = datetime(2026, 1, 1, tzinfo=timezone.utc)
        anchors = [(start + timedelta(minutes=30 * i)).strftime(FMT) for i in range(6 * 48)]
        index = {a: i for i, a in enumerate(anchors)}
        rows = [{"target_start_utc": a} for a in anchors]
        hours = np.array([int(a[11:13]) + int(a[14:16]) / 60 for a in anchors])
        rng = np.random.default_rng(1)
        diurnal = 3 * np.sin(2 * np.pi * hours / 24)
        noise = rng.normal(size=len(anchors))
        vlf = np.stack([diurnal, noise], axis=1)
        train = np.arange(len(anchors)) < 4 * 48
        residual, report = _residualize_vlf(vlf, rows, anchors, index, train, 1e-6, "hour")
        self.assertLess(np.abs(residual[:, 0]).max(), 1e-3)
        self.assertGreater(report["driver_r2_holdout"][0], 0.99)
        self.assertLess(abs(report["driver_r2_train"][1]), 0.1)

    def test_day_shift_keeps_time_of_day(self) -> None:
        start = datetime(2026, 1, 1, tzinfo=timezone.utc)
        anchors = [(start + timedelta(minutes=30 * i)).strftime(FMT) for i in range(4 * 48)]
        hour = np.array([[int(a[11:13])] for a in anchors], dtype=float)
        shifted = _day_shifted(hour, anchors)
        self.assertEqual(len(shifted), 3)
        for block in shifted:
            self.assertTrue(np.array_equal(block, hour))

    def test_poisson_fit_recovers_a_known_coefficient(self) -> None:
        rng = np.random.default_rng(0)
        x = rng.normal(size=(4000, 1))
        y = rng.poisson(np.exp(0.2 + 0.5 * x[:, 0]))
        weights = _fit_poisson(x, y.astype(float), np.zeros(4000), ridge=0.0)
        self.assertAlmostEqual(weights[1], 0.5, delta=0.05)


if __name__ == "__main__":
    unittest.main()
