"""The companion reproduces, binds to and never changes the frozen series."""

import hashlib
import json
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest import mock

import numpy as np

import test_etas_live as base
from elfquake.models import etas_live as live
from elfquake.models import etas_live_small as small


class CompanionTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        base.LiveTests.setUpClass()

    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        self.out = self.root / "out"
        (self.root / "model.json").write_text(json.dumps(base.LiveTests.model))

    def run_both(self, now, events, original=True):
        middle, first = now - timedelta(days=30), now - timedelta(days=385)
        helper = base.LiveTests()
        pulls = [helper.pull(self.root, "older", first, middle, [(first + timedelta(days=1), 3.0)]),
                 helper.pull(self.root, "recent", middle, now, events)]
        with mock.patch.object(live, "geometry", return_value=base.LiveTests.setup), \
                mock.patch.object(small, "geometry", return_value=base.LiveTests.setup):
            if original:
                live.cycle(self.root / "model.json", pulls, self.out, now=now)
            before = self.frozen_files()
            result = small.cycle(self.root / "model.json", pulls, self.out, now=now)
            self.assertEqual(before, self.frozen_files())
        return result

    def frozen_files(self):
        return {p: hashlib.sha256(p.read_bytes()).hexdigest() for p in self.out.rglob("*.json") if "small" not in p.parts}

    def test_issue_score_and_summary(self):
        quake = [(base.NOW - timedelta(days=1), 5.0)] + [(base.NOW - timedelta(hours=h), 2.2) for h in range(1, 9)]
        first = self.run_both(base.NOW, quake)
        self.assertEqual(first["issued"], ["2027-01-06_1d"])
        self.assertIsNone(first["gain_per_event_small_vs_both"])
        path = self.out / "small/forecasts/2027-01-06_1d.json"
        content = path.read_bytes()
        again = self.run_both(base.NOW + timedelta(hours=1), quake)
        self.assertEqual((again["issued"], path.read_bytes()), ([], content))
        report = json.loads(content)
        report["expected_small"][0] = 0.0            # as saved before the correction of 2027-01-01
        path.write_text(json.dumps(report))
        target = (datetime(2027, 1, 6, 5, tzinfo=timezone.utc), 3.1)
        done = self.run_both(datetime(2027, 1, 7, 13, tzinfo=timezone.utc), [*quake, target])
        self.assertEqual((done["days"], done["events"]), (1, 1))
        self.assertTrue(np.isfinite(done["gain_per_event_small_vs_both"]))

    def test_small_events_raise_the_forecast_nearby_and_later_ones_do_not(self):
        start = 8000.0
        shock = np.array([[start - 2, 42.7, 13.2, 4.5]])
        burst = np.array([[start - 0.5 - i / 100, 42.7, 13.2, 2.3] for i in range(30)])
        late = np.array([[start - 0.2, 42.7, 13.2, 2.4]] * 30)
        def run(*rows):
            catalog = np.concatenate(rows).T
            return small.companion(base.LiveTests.model, catalog[:, np.argsort(catalog[0])], start - 0.4, start,
                                   base.LiveTests.setup)
        quiet, busy, with_late = run(shock), run(shock, burst), run(shock, burst, late)
        np.testing.assert_allclose(quiet[0], busy[0])
        self.assertGreater(busy[1].sum(), quiet[1].sum())
        np.testing.assert_array_equal(busy[1], with_late[1])

    def test_a_forecast_from_another_pull_gets_no_companion(self):
        self.run_both(base.NOW, [(base.NOW - timedelta(days=1), 5.0)])
        (self.out / "small/forecasts/2027-01-06_1d.json").unlink()
        self.assertEqual(self.run_both(base.NOW + timedelta(hours=1), [(base.NOW, 4.0)])["issued"], [])

    def test_a_changed_original_is_refused(self):
        quake = [(base.NOW - timedelta(days=1), 5.0)]
        self.run_both(base.NOW, quake)
        path = self.out / "small/forecasts/2027-01-06_1d.json"
        report = json.loads(path.read_text())
        path.write_text(json.dumps({**report, "forecast_sha256": "0"}))
        with self.assertRaisesRegex(ValueError, "changed"):
            self.run_both(datetime(2027, 1, 7, 13, tzinfo=timezone.utc), quake)


if __name__ == "__main__":
    unittest.main()
