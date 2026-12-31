"""Starts need a quiet month, and features never see events after the issue time."""

import unittest

import numpy as np

from elfquake.models import sequence_start as start

TOUCHING = np.array([[True, True, False], [True, True, True], [False, True, True]])


def catalog(rows):
    """Rows of (day, cell, magnitude, depth)."""
    t, cells, magnitudes, depth = (np.array(v, dtype=float) for v in zip(*rows))
    return t, 40.0 * cells, np.zeros(len(t)), cells.astype(int), magnitudes, depth


class SequenceStartTests(unittest.TestCase):
    def test_start_needs_a_quiet_month_nearby(self):
        t, _, _, cells, m, _ = catalog([(1, 0, 3.2, 5), (10, 1, 3.5, 5), (12, 2, 3.1, 5), (50, 0, 2.9, 5), (55, 0, 3.0, 5), (56, -1, 4.0, 5)])
        self.assertEqual(start.starts(t, m, cells, TOUCHING).tolist(), [0, 4])

    def test_later_events_change_only_the_outcome(self):
        rows = [(90, 0, 2.6, 5), (100, 0, 3.2, 5), (100.05, 1, 2.2, 5), (100.1, 0, 3.4, 5), (100.11, 2, 5.0, 5)]
        anchor = np.array([100.125])
        quiet = start.describe(anchor, catalog(rows), TOUCHING)
        busy = start.describe(anchor, catalog(rows + [(101, 1, 3.4, 5), (102, 0, 2.7, 5)]), TOUCHING)
        np.testing.assert_array_equal(quiet["features"], busy["features"])
        self.assertEqual((quiet["yes"][0], busy["yes"][0], quiet["largest"][0]), (False, True, 3.4))
        got = dict(zip(start.FEATURES, quiet["features"][0]))
        self.assertAlmostEqual(got["log_small_3h"], np.log(2))
        self.assertAlmostEqual(got["late_against_early"], 0)
        self.assertAlmostEqual(got["gap"], 0.2)
        self.assertAlmostEqual(got["hours_since_last"], 0.6)
        self.assertEqual((got["opener_exceeded"], got["deep"]), (1, 0))

    def test_smaller_or_late_events_do_not_count(self):
        rows = [(100, 0, 3.2, 5), (101, 0, 3.1, 5), (107.2, 0, 4.0, 5), (103, 2, 4.0, 5)]
        self.assertFalse(start.describe(np.array([100.125]), catalog(sorted(rows)), TOUCHING)["yes"][0])

    def test_forecasts_use_closed_windows_only(self):
        rng = np.random.default_rng(3)
        n = 160
        anchors, features = np.cumsum(rng.uniform(1, 5, n)), rng.normal(size=(n, len(start.FEATURES)))
        yes, mean = rng.random(n) < 0.3, rng.uniform(0.01, 1, n)
        place = start.place_share(anchors, np.zeros(n), np.zeros(n), yes)
        before = start.rolling(anchors, yes, features, mean)
        i = 140
        changed = yes.copy()
        changed[anchors + start.HORIZON > anchors[i]] ^= True
        after = start.rolling(anchors, changed, features, mean)
        for m in start.MODELS:
            self.assertEqual(before[m][i], after[m][i])
        self.assertEqual(place[i], start.place_share(anchors, np.zeros(n), np.zeros(n), changed)[i])


if __name__ == "__main__":
    unittest.main()
