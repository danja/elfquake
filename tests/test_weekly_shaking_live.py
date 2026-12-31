"""The weekly shaking companion is for Mondays only, comes before its week, and is scored once from real records."""

import csv
import json
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

import numpy as np

from elfquake.models import etas_live
from elfquake.models import weekly_shaking_live as live
import test_etas_live as helper
from test_shaking_live import STATION, XML

SUNDAY = datetime(2027, 1, 3, 14, 0, tzinfo=timezone.utc)
MONDAY = datetime(2027, 1, 4, tzinfo=timezone.utc)
LATER = MONDAY + timedelta(days=38)


def settings(model, cells):
    fit = lambda n, level: {"centre": [0.0] * n, "spread": [1.0] * n, "beta": [level] + [0.0] * n}
    place = lambda name, lat, **more: {"name": name, "latitude": lat, "longitude": 13.2, **more}
    return {"model_sha256": live.digest(model), "multipliers": [1.0], "shapes": [1.0], "shaking_weight": [[1.0]], "shallow_share": [1.0] * cells,
            "rivals": {name: {"quiet": fit(n, -6.0), "active": fit(n, -3.0)} for name, n in (("history", 3), ("recent", 8))},
            "stations": [place(f"IV.{n}", 42.7 + d, vs30=600.0, history=[0.0] * 3) for n, d in (("NEAR", 0.02), ("QUIET", 0.03), ("OFF", 0.05), ("FAR", 2.0))],
            "towns": [place("Far", 44.5, population=2000), place("Close", 42.7, population=2000)]}


class WeeklyShakingLiveTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        helper.LiveTests.setUpClass()
        cls.setup, cls.etas = helper.LiveTests.setup, helper.LiveTests.model

    def setUp(self):
        self.folder = tempfile.TemporaryDirectory()
        self.addCleanup(self.folder.cleanup)
        self.root = Path(self.folder.name)
        self.model, self.settings, self.out = self.root / "model.json", self.root / "settings.json", self.root / "out"
        self.model.write_text(json.dumps(self.etas))
        self.settings.write_text(json.dumps(settings(self.model, len(self.etas["cells"]))))

    def forecast(self, now, events=((3.0, 4.6), (2.0, 3.1))):
        """The daily ETAS cycle at `now`, with (days ago, magnitude) events in its pull."""
        tool, folder = helper.LiveTests(), self.out / "pulls" / f"{now:%Y-%m-%dT%H-%M-%SZ}"
        folder.mkdir(parents=True)
        middle, first = now - timedelta(days=30), now - timedelta(days=385)
        pulls = [tool.pull(folder, "older", first, middle, [(first + timedelta(days=1), 3.0)]),
                 tool.pull(folder, "recent", middle, now, [(now - timedelta(days=a), m) for a, m in events])]
        for path in pulls:
            rows = [{**r, "depth_km": "10"} for r in csv.DictReader(path.open(newline=""))]
            with path.open("w", newline="") as handle:
                writer = csv.DictWriter(handle, rows[0])
                writer.writeheader()
                writer.writerows(rows)
        with mock.patch.object(etas_live, "geometry", return_value=self.setup):
            etas_live.cycle(self.model, pulls, self.out, now=now)

    def cycle(self, now, text="", bodies=None):
        with mock.patch.object(live, "geometry", return_value=self.setup):
            return live.cycle(self.model, self.settings, self.out, clock=lambda: now, events_from=lambda *_: text,
                              records_from=lambda event: (bodies or {}).get(event, b""))

    def read(self, kind):
        return json.loads(next((self.out / "shaking" / kind).glob("*.json")).read_text())

    def test_only_the_week_from_monday_and_only_once(self):
        self.forecast(SUNDAY - timedelta(days=1))
        self.assertEqual(self.cycle(SUNDAY - timedelta(days=1)), {"issued": [], "scored": []})
        self.forecast(SUNDAY)
        self.assertEqual(self.cycle(SUNDAY)["issued"], ["2027-01-04_7d"])
        self.assertEqual(self.cycle(SUNDAY)["issued"], [])
        self.assertEqual(json.loads((self.out / "shaking/summary.json").read_text())["pending"], ["2027-01-04_7d"])

    def test_never_after_the_week_has_opened(self):
        self.forecast(SUNDAY)
        self.assertEqual(self.cycle(MONDAY + timedelta(seconds=1))["issued"], [])
        times = iter([SUNDAY, MONDAY])
        with mock.patch.object(live, "geometry", return_value=self.setup), self.assertRaisesRegex(ValueError, "too late"):
            live.cycle(self.model, self.settings, self.out, clock=lambda: next(times))

    def test_places_near_a_recent_m4_are_active_and_likelier(self):
        self.forecast(SUNDAY)
        self.cycle(SUNDAY)
        report = self.read("forecasts")
        self.assertEqual(report["stations"]["quiet"], [0, 0, 0, 1])
        self.assertEqual([t["name"] for t in report["highest_towns"]], ["Close", "Far"])
        near, far = (report["stations"]["chance"]["shaking"][k] for k in (0, 3))
        self.assertGreater(near, 3 * far)
        self.assertGreater(report["stations"]["chance"]["history"][0], report["stations"]["chance"]["history"][3])

    def test_deep_earthquakes_do_not_count(self):
        self.forecast(SUNDAY)
        every = json.loads(self.settings.read_text())
        report = json.loads((self.out / "forecasts/2027-01-04_7d.json").read_text())
        found = live.pull_for(self.out, report)
        chance = [live.week_chances(self.etas, {**every, "shallow_share": [v] * len(self.etas["cells"])}, report, *found, self.setup)[0]["shaking"]
                  for v in (1.0, 0.5, 0.0)]
        self.assertTrue((chance[0] > chance[1]).all() and (chance[1] > 0).all())
        np.testing.assert_array_equal(chance[2], 0)

    def test_the_map_keeps_the_totals_of_the_frozen_forecast(self):
        self.forecast(SUNDAY)
        report = json.loads((self.out / "forecasts/2027-01-04_7d.json").read_text())
        _, projection, grid = self.setup
        # A level that every earthquake reaches at a distance of up to 120 km turns the sum into a count.
        with mock.patch("elfquake.models.weekly_shaking.reach_table", return_value=(np.array([0.0, 500.0]), np.ones(2))):
            x, y = projection.xy(np.array([42.7]), np.array([13.2]))
            t = live.days_since(live.START, ["2026-12-31T14:00:00Z"])
            begin = float(live.days_since(live.START, ["2027-01-04T00:00:00Z"])[0])
            total = live.expected_shaking(self.etas["models"]["both"], tuple(self.etas["detection_curve"]), 1.0, report["expected"]["both"],
                                          (t, x, y, np.array([4.6])), begin, SimpleNamespace(x=x, y=y, vs30=np.array([600.0])), grid, np.ones(len(grid.active.ravel().nonzero()[0])))[0]
        centre_x, centre_y = (grid.x_edges[:-1] + grid.x_edges[1:]) / 2, (grid.y_edges[:-1] + grid.y_edges[1:]) / 2
        row, column = np.divmod(np.flatnonzero(grid.active), grid.columns)
        far = np.hypot(centre_x[column] - x[0], centre_y[row] - y[0])
        expected, size = np.array(report["expected"]["both"]), np.hypot(*(np.diff(e).max() for e in (grid.x_edges, grid.y_edges))) / 2
        self.assertGreater(total, expected[far <= 120 - size].sum() * 0.999)
        self.assertLess(total, expected[far <= 120 + size].sum() * 1.001)

    def test_scored_once_after_the_wait_and_unknown_left_out(self):
        self.forecast(SUNDAY)
        self.cycle(SUNDAY)
        text = "#h\n1|2027-01-05T10:00:00.0|42.7|13.2|8|a|INGV|b|c|ML|4.8|d|Place|earthquake\n"
        body = XML.format(STATION.format(code="NEAR", a=3, b=3, flag=0) + STATION.format(code="QUIET", a=0.1, b=0.1, flag=0)).encode()
        self.assertEqual(self.cycle(LATER - timedelta(days=2), text, {"1": body})["scored"], [])
        self.assertEqual(self.cycle(LATER, text, {"1": body})["scored"], ["2027-01-04_7d"])
        self.assertEqual(self.cycle(LATER, text, {"1": body})["scored"], [])
        result, summary = self.read("scores"), json.loads((self.out / "shaking/summary.json").read_text())
        self.assertEqual((result["reached"], result["unknown"]), (["IV.NEAR"], ["IV.OFF"]))
        self.assertEqual([result["score"][k]["stations"] for k in ("all", "quiet")], [3, 1])
        self.assertEqual((summary["all"]["weeks_with_shaking"], summary["quiet"]["weeks_with_shaking"], summary["pending"]), (1, 0, []))
        self.assertIsNone(summary["quiet"]["gain_of_shaking"])
        self.assertEqual(len(list((self.out / "shaking/raw/2027-01-04_7d").iterdir())), 2)

    def test_changed_settings_or_model_are_refused(self):
        self.forecast(SUNDAY)
        self.cycle(SUNDAY)
        self.settings.write_text(self.settings.read_text() + " ")
        with self.assertRaisesRegex(ValueError, "other settings"):
            self.cycle(LATER)
        self.model.write_text(self.model.read_text() + " ")
        next((self.out / "shaking/forecasts").glob("*.json")).unlink()
        with self.assertRaisesRegex(ValueError, "another model"):
            self.cycle(SUNDAY)


if __name__ == "__main__":
    unittest.main()
