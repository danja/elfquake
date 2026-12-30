import unittest

import numpy as np

from elfquake.models.seismic_cycle import reconcile, score, validate_forecast, write_json


class CycleTests(unittest.TestCase):
    def test_wait_for_coverage_then_score_half_open_day(self):
        report = dict(start_utc="2026-06-30T00:00:00Z", end_utc="2026-07-01T00:00:00Z",
                      cells_lat_lon_size=[[42, 12, 1.5], [42, 13.5, 1.5]],
                      expected=dict(etas=[1, 0], cell_rate=[1, 1]))
        catalog = (np.array([0.9, 1, 2]), np.full(3, 42), np.full(3, 12.75), np.full(3, 2))
        with self.assertRaisesRegex(ValueError, "still open"):
            score(report, dict(coverage_end_utc="2026-06-30T23:59:59Z"), catalog)
        result = score(report, dict(coverage_end_utc=report["end_utc"]), catalog)
        self.assertEqual(result["observed"], [1, 0])
        self.assertAlmostEqual(result["deviance"]["etas"], 0)
        self.assertAlmostEqual(result["deviance"]["cell_rate"], 1)


class DailyTests(unittest.TestCase):
    def setUp(self):
        from tempfile import TemporaryDirectory
        from pathlib import Path

        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.cells = [[42, 12, 1.5]]
        self.catalog = (np.array([1.5, 2.5]), np.full(2, 42), np.full(2, 12), np.full(2, 2))
        self.report = dict(start_utc="2026-06-30T00:00:00Z", end_utc="2026-07-01T00:00:00Z",
                           issued_utc="2026-06-29T14:01:00Z", fit=dict(m0=1.5),
                           source=dict(coverage_end_utc="2026-06-29T14:00:00Z",
                                       captured_at_utc="2026-06-29T14:00:10Z"),
                           cells_lat_lon_size=self.cells,
                           expected=dict(etas=[1], uniform=[2], cell_rate=[2]))
        self.path = self.root / "2026-06-30.json"

    def test_wait_catch_up_and_keep_first_score(self):
        write_json(self.path, self.report)
        with self.assertRaises(FileExistsError):
            write_json(self.path, {})
        second = dict(self.report, start_utc=self.report["end_utc"], end_utc="2026-07-02T00:00:00Z")
        write_json(self.root / "2026-07-01.json", second)
        early = dict(coverage_end_utc="2026-07-01T11:59:59Z")
        first = reconcile(self.root, early, self.cells, self.catalog)
        self.assertEqual(first["pending"], ["2026-06-30", "2026-07-01"])
        mature = dict(coverage_end_utc="2026-07-02T12:00:00Z")
        summary = reconcile(self.root, mature, self.cells, self.catalog)
        self.assertEqual(summary["scored_days"], 2)
        self.assertEqual(summary["events"], 2)
        self.assertEqual(summary["models"]["etas"]["mean_deviance"], 0)
        empty = tuple(a[:0] for a in self.catalog)
        self.assertEqual(reconcile(self.root, mature, self.cells, empty), summary)
        write_json(self.path, dict(self.report, issued_utc="2026-06-29T14:02:00Z"), replace=True)
        with self.assertRaisesRegex(ValueError, "changed"):
            reconcile(self.root, mature, self.cells, empty)

    def test_reject_replay_late_issue_and_incompatible_grid(self):
        for changes in (dict(mode="retrospective"), dict(issued_utc=self.report["start_utc"]),
                        dict(cells_lat_lon_size=[]), dict(expected={"etas": [1]})):
            with self.subTest(changes=changes), self.assertRaises(ValueError):
                validate_forecast(dict(self.report, **changes), self.cells)

    def test_replay_uses_only_archived_input_for_fit(self):
        from unittest.mock import patch
        from elfquake.models.seismic_cycle import replay

        early = self.report["source"]
        late = dict(coverage_end_utc=self.report["end_utc"])
        training = tuple(a[:0] for a in self.catalog)
        with patch("elfquake.models.seismic_cycle.issue", return_value=self.report) as fit:
            result = replay(early, self.cells, training, late, self.catalog)
            fit.assert_called_once_with(early, self.cells, training, self.report["start_utc"])
            self.assertEqual(result["observed"], [1])
            self.assertEqual(result["forecast"]["mode"], "retrospective")
            unavailable = dict(early, captured_at_utc=self.report["start_utc"])
            with self.assertRaisesRegex(ValueError, "unavailable"):
                replay(unavailable, self.cells, training, late, self.catalog)
            fit.assert_called_once()

    def test_summary_rejects_older_snapshots(self):
        write_json(self.path, self.report)
        reconcile(self.root, dict(coverage_end_utc="2026-07-01T12:00:00Z"), self.cells, self.catalog)
        with self.assertRaisesRegex(ValueError, "backwards"):
            reconcile(self.root, self.report["source"], self.cells, self.catalog)

    def test_companion_baseline_requires_identical_input_and_timely_issue(self):
        from datetime import datetime
        from unittest.mock import patch
        from elfquake.models.seismic_cycle import freeze_recent

        source = self.report["source"]
        write_json(self.path, self.report)
        original = self.path.read_bytes()
        with self.assertRaisesRegex(ValueError, "original training"):
            freeze_recent(self.path, self.report, {}, self.catalog)
        with patch("elfquake.models.seismic_cycle.datetime") as clock:
            clock.now.return_value = datetime.fromisoformat("2026-06-30T00:00:00+00:00")
            with self.assertRaisesRegex(ValueError, "before the forecast"):
                freeze_recent(self.path, self.report, source, self.catalog)
            clock.now.return_value = datetime.fromisoformat("2026-06-29T15:00:00+00:00")
            freeze_recent(self.path, self.report, source, self.catalog)
        self.assertEqual(self.path.read_bytes(), original)
        from elfquake.visualization.seismic_day import panels
        _, pending = panels(self.path)
        self.assertEqual([name for name, _ in pending], ["Historical rate", "Recent activity", "ETAS"])
        result = reconcile(self.root, dict(coverage_end_utc="2026-07-01T12:00:00Z"), self.cells, self.catalog)
        self.assertEqual(result["paired_recent"]["dates"], ["2026-06-30"])
        self.assertEqual(result["paired_recent"]["mean_deviance"]["recent"], 0.)
        _, complete = panels(self.path)
        self.assertEqual(complete[-1], ("Observed", [1]))
        self.path.write_bytes(original + b" ")
        with self.assertRaisesRegex(ValueError, "unmatched companion"):
            panels(self.path)

    def test_preview_does_not_change_frozen_panels(self):
        from elfquake.visualization.seismic_day import panels
        write_json(self.path, self.report)
        preview = self.root / "early.score.json"
        write_json(preview, dict(forecast=self.report, observed=[1]))
        self.assertEqual(panels(self.path, preview)[1][-1], ("Observed", [1]))
        self.assertEqual(panels(self.path)[1][-1][0], "ETAS")
        write_json(preview, dict(forecast={}, observed=[1]), replace=True)
        with self.assertRaisesRegex(ValueError, "unmatched"):
            panels(self.path, preview)
