"""Timing, once-only and scoring rules of the after-shock forecasts."""

import json
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest import mock

from elfquake.models import etas_after_shock as after
from elfquake.models import etas_live as live
import test_etas_live

SHOCK = datetime(2027, 1, 5, 10, 0, tzinfo=timezone.utc)
ROW = "{id}|{time}|{lat}|{lon}|10|x||||Mw|{size}|--|Place|{kind}\n"


def rows(**changes):
    values = {"id": "77", "time": "2027-01-05T10:00:00.120000", "lat": 42.7, "lon": 13.2, "size": 5.4,
              "kind": "earthquake", **changes}
    return "#EventID|Time\n" + ROW.format(**values)


class AfterShockTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        test_etas_live.LiveTests.setUpClass()
        cls.setup = test_etas_live.LiveTests.setup

    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        self.pulls = 0
        (self.root / "model.json").write_text(json.dumps(test_etas_live.LiveTests.model))

    def run_at(self, now, text=None, events=()):
        def pull(root, when):
            self.pulls += 1
            helper = test_etas_live.LiveTests()
            middle, first = now - timedelta(days=30), now - timedelta(days=385)
            return [helper.pull(self.root, "older", first, middle, [(first + timedelta(days=1), 3.0)]),
                    helper.pull(self.root, "recent", middle, now, [(SHOCK, 5.4), *events])]
        shocks = after.parse_shocks(text if text is not None else rows(), self.setup)
        with mock.patch.object(after, "geometry", return_value=self.setup):
            return after.run(self.root / "model.json", self.root / "out", clock=lambda: now,
                             shocks_from=lambda *_: shocks, pull_from=pull)

    def forecasts(self):
        return sorted((self.root / "out/forecasts").glob("*.json"))

    def test_only_large_earthquakes_in_the_scored_cells_count(self):
        self.assertEqual(len(after.parse_shocks(rows(size=5.0), self.setup)), 1)
        for change in ({"size": 4.9}, {"kind": "explosion"}, {"lat": 36.0, "lon": 6.5}):
            self.assertEqual(after.parse_shocks(rows(**change), self.setup), [])
        self.assertEqual(after.parse_shocks("", self.setup), [])

    def test_quiet_and_early_checks_pull_nothing(self):
        self.assertEqual(self.run_at(SHOCK + timedelta(hours=9), text="")["issued"], [])
        self.assertEqual(self.run_at(SHOCK + timedelta(hours=2, minutes=59))["issued"], [])
        self.assertEqual(self.pulls, 0)
        self.assertFalse((self.root / "out").exists())

    def test_issues_once_before_the_window_with_the_allowed_ranges(self):
        now = SHOCK + timedelta(hours=3, minutes=10)
        self.assertEqual(len(self.run_at(now)["issued"]), 2)
        one, seven = (json.loads(p.read_text()) for p in self.forecasts())
        self.assertLess(one["issued_utc"], one["start_utc"])
        self.assertLessEqual(one["hours_after_shock"], 3.3)
        self.assertEqual(set(one["range_95"]), {"M2.5+", "M4+"})
        self.assertEqual(set(seven["range_95"]), {"M2.5+"})
        self.assertLess(one["range_95"]["M2.5+"]["low"], one["range_95"]["M2.5+"]["high"])
        before = [p.read_bytes() for p in self.forecasts()]
        # A revised origin time keeps the same event id, so nothing is issued again.
        again = self.run_at(now + timedelta(minutes=30), text=rows(time="2027-01-05T10:00:41.000000"))
        self.assertEqual((again["issued"], self.pulls), ([], 1))
        self.assertEqual([p.read_bytes() for p in self.forecasts()], before)

    def test_late_discovery_is_recorded_not_forecast(self):
        self.assertEqual(self.run_at(SHOCK + timedelta(hours=6, minutes=1))["missed"], 2)
        self.assertEqual(self.pulls, 0)
        summary = json.loads((self.root / "out/summary.json").read_text())
        self.assertEqual([m["event_id"] for m in summary["missed"]], ["77", "77"])

    def test_a_later_miss_is_added_to_an_existing_summary(self):
        self.run_at(SHOCK + timedelta(hours=7))
        text = rows() + ROW.format(id="78", time="2027-01-05T11:00:00", lat=42.7, lon=13.2, size=5.1, kind="earthquake")
        for _ in range(2):
            self.run_at(SHOCK + timedelta(hours=8), text=text)
        summary = json.loads((self.root / "out/summary.json").read_text())
        self.assertEqual([m["event_id"] for m in summary["missed"]], ["77", "77", "78", "78"])

    def test_scored_once_after_the_delay_and_retries_are_spaced(self):
        self.run_at(SHOCK + timedelta(hours=3, minutes=10))
        inside = (SHOCK + timedelta(hours=8), 4.1)
        self.assertFalse(self.run_at(SHOCK + timedelta(hours=30))["scored"])
        done = SHOCK + timedelta(hours=40)
        self.assertTrue(self.run_at(done, events=[inside])["scored"])
        summary = json.loads((self.root / "out/summary.json").read_text())
        self.assertEqual((summary["1d_M4+"]["windows"], summary["1d_M4+"]["events"]), (1, 1))
        self.assertEqual(summary["7d_M4+"]["windows"], 0)
        self.assertIn("inside_95_range", summary["1d_M4+"])
        self.assertEqual(self.pulls, 2)
        self.assertFalse(self.run_at(done + timedelta(minutes=30))["scored"])
        self.assertEqual(self.pulls, 2)

    def test_failed_scoring_waits_before_trying_again(self):
        self.run_at(SHOCK + timedelta(hours=3, minutes=10))
        now = SHOCK + timedelta(hours=40)
        with mock.patch.object(after, "checked_pull", side_effect=ValueError("bad pull")):
            with self.assertRaises(ValueError):
                self.run_at(now)
        self.assertFalse(self.run_at(now + timedelta(minutes=30))["scored"])
        self.assertTrue(self.run_at(now + timedelta(hours=6))["scored"])

    def test_wide_score_uses_the_frozen_shapes(self):
        self.assertEqual(set(live.WIDE_SHAPE), set(live.HORIZONS))
        for shapes in live.WIDE_SHAPE.values():
            self.assertEqual(set(shapes), set(live.MODELS))


if __name__ == "__main__":
    unittest.main()
