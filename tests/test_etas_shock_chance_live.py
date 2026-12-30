"""The live M4+ chance is issued once, before its window, from the past only, and scored near the shock."""

import json
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest import mock

import numpy as np

from elfquake.models import etas_shock_chance as chance
from elfquake.models import etas_shock_chance_live as live
import test_etas_live
from test_etas_after_shock import ROW

SHOCK = datetime(2027, 1, 5, 10, 0, tzinfo=timezone.utc)


def settings():
    weight = np.zeros((len(chance.MULTIPLIERS), len(chance.SHAPES)))
    weight[8, 5] = 1
    part = {"rate": 0.3, "activity": {"centre": [4.3, 4.4, 1.0], "spread": [0.3, 0.3, 1.0], "beta": [-1.0, 0.1, 0.1, 1.0]},
            "etas_weight": weight.tolist()}
    return {"multipliers": chance.MULTIPLIERS.tolist(), "shapes": chance.SHAPES.tolist(), "horizons": {"1": part, "7": part}}


def event(id, hours, size=4.3, lat=42.7, lon=13.2):
    when = SHOCK + timedelta(hours=hours)
    return ROW.format(id=id, time=when.strftime("%Y-%m-%dT%H:%M:%S.500000"), lat=lat, lon=lon, size=size, kind="earthquake")


class ShockChanceLiveTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        test_etas_live.LiveTests.setUpClass()
        cls.setup, cls.model = test_etas_live.LiveTests.setup, test_etas_live.LiveTests.model

    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root, self.pulls, self.asked = Path(folder.name), 0, []
        (self.root / "model.json").write_text(json.dumps(self.model))
        (self.root / "settings.json").write_text(json.dumps(settings()))

    def run_at(self, hours, text):
        now = SHOCK + timedelta(hours=hours)

        def pull(root, when):
            self.pulls += 1
            helper = test_etas_live.LiveTests()
            middle, first = now - timedelta(days=30), now - timedelta(days=385)
            return [helper.pull(self.root, "older", first, middle, [(first + timedelta(days=1), 3.0)]),
                    helper.pull(self.root, "recent", middle, now, [(SHOCK, 4.3), (SHOCK + timedelta(hours=1), 2.7)])]

        def large(when, since):
            self.asked.append(since)
            return text, "test"

        with mock.patch.object(live, "geometry", return_value=self.setup):
            return live.cycle(self.root / "model.json", self.root / "settings.json", self.root / "out",
                              clock=lambda: now, large_from=large, pull_from=pull)

    def saved(self, kind):
        return [json.loads(p.read_text()) for p in sorted((self.root / "out" / kind).glob("*.json"))]

    def test_quiet_early_and_small_earthquakes_leave_nothing(self):
        for hours, text in ((9, ""), (2.9, event("1", 0)), (3.2, event("1", 0, size=3.9))):
            self.assertEqual(self.run_at(hours, text)["issued"], [])
        self.assertEqual(self.pulls, 0)
        self.assertFalse((self.root / "out").exists())

    def test_issued_once_before_the_window(self):
        self.assertEqual(len(self.run_at(3.2, event("1", 0))["issued"]), 2)
        one, seven = self.saved("forecasts")
        self.assertLess(one["issued_utc"], one["start_utc"])
        self.assertEqual((one["nearby_events_7d"], one["largest_nearby_7d"]), (2, 4.3))
        self.assertLess(one["expected_near"], seven["expected_near"])
        self.assertTrue(0 < one["chance"]["etas"] < seven["chance"]["etas"] < 1)
        self.assertEqual(self.run_at(3.7, event("1", 0))["issued"], [])
        self.assertEqual(self.pulls, 1)

    def test_pulls_in_a_sequence_are_spaced(self):
        self.run_at(3.2, event("1", 0))
        both = event("1", 0) + event("2", 0.4)
        self.assertTrue(self.run_at(3.7, both)["waiting_for_pull_gap"])
        self.assertEqual(self.pulls, 1)
        self.assertEqual(len(self.run_at(4.2, both)["issued"]), 2)
        self.assertEqual(self.pulls, 2)

    def test_only_nearby_events_inside_the_window_count(self):
        self.run_at(3.2, event("1", 0))
        far, early = event("2", 9, lat=38.2, lon=15.6), event("3", 3.1)
        self.assertFalse(self.run_at(30, event("1", 0) + far + early)["scored"])
        self.assertTrue(self.run_at(40, event("1", 0) + far + early)["scored"])
        self.assertFalse(self.saved("scores")[0]["another_m4"])
        self.run_at(24 * 7 + 16, event("1", 0) + far + early + event("4", 100))
        seven = self.saved("scores")[1]
        self.assertEqual([e["event_id"] for e in seven["events"]], ["4"])
        self.assertAlmostEqual(seven["log_score"]["rate"], np.log(0.3), places=5)
        summary = json.loads((self.root / "out/summary.json").read_text())
        self.assertEqual((summary["7d"]["windows"], summary["7d"]["with_another_m4"], summary["7d"]["sequences"]), (1, 1, 1))
        # Scoring needs only the small M4+ list.
        self.assertEqual(self.pulls, 1)

    def test_a_long_gap_still_asks_back_to_the_open_window(self):
        self.run_at(3.2, event("1", 0))
        self.run_at(24 * 20, event("1", 0) + event("4", 100))
        self.assertLess(self.asked[-1], SHOCK + timedelta(hours=4))
        self.assertTrue(self.saved("scores")[1]["another_m4"])

    def test_missed_earthquakes_are_listed_once(self):
        for _ in range(2):
            self.run_at(7, event("1", 0))
        summary = json.loads((self.root / "out/summary.json").read_text())
        self.assertEqual([m["horizon_days"] for m in summary["missed"]], [1, 7])

    def test_later_events_do_not_change_a_chance(self):
        cutoff = 7900.0
        past = np.array([[cutoff - 0.2, cutoff - 0.1], [42.7, 42.7], [13.2, 13.2], [4.3, 2.8]])
        future = np.column_stack([past, [cutoff + 0.01, 42.7, 13.2, 5.5]])
        shock = {"latitude": 42.7, "longitude": 13.2, "magnitude": 4.3}
        a, b = (live.chances(self.model, settings(), c, cutoff, cutoff + 0.01, 7, shock, self.setup) for c in (past, future))
        self.assertEqual(a, b)

    def test_frozen_chance_matches_the_tested_formula(self):
        rng = np.random.default_rng(4)
        mean, outcome = rng.random(80), rng.random(80) < 0.3
        got = settings()
        got["horizons"]["7"]["etas_weight"] = chance.grid_weight(mean, outcome).tolist()
        self.assertAlmostEqual(live.etas_chance(got, 7, 0.4), chance.averaged_chance(mean, outcome, 0.4), places=12)


if __name__ == "__main__":
    unittest.main()
