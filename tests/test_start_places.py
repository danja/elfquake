"""Maps add up to 1, use only earlier years, and extra layers are learned from the past."""

import unittest

import numpy as np

from elfquake.models import start_places as places


class StartPlacesTests(unittest.TestCase):
    def test_start_needs_ninety_quiet_days_for_its_size(self):
        t = np.array([0.0, 10, 20, 30, 200])
        x = np.array([0.0, 5, 5, 300, 0])
        m = np.array([4.2, 4.0, 4.5, 4.0, 4.0])
        self.assertEqual(places.start_flags(t, x, np.zeros(5), m, 4.0).tolist(), [True, False, True, True, True])

    def test_inside_follows_the_outline(self):
        square = np.array([[0, 0], [2, 0], [2, 2], [0, 2], [0, 0]], dtype=float)
        got = places.inside(square, np.array([1.0, 3.0, -1.0, 1.0]), np.array([1.0, 1.0, 1.0, 3.0]))
        self.assertEqual(got.tolist(), [True, False, False, False])

    def test_layers_add_up_and_fault_cover_is_in_the_right_cell(self):
        _, projection, grid, _ = places.geometry()
        flat = np.flatnonzero(grid.active)[40]
        south, west = grid.lat_edges[flat // grid.columns], grid.lon_edges[flat % grid.columns]
        box = np.array([[west, south], [west + 0.5, south], [west + 0.5, south + 0.5], [west, south + 0.5], [west, south]])
        fault = places.fault_layer(grid, [box])
        self.assertAlmostEqual(fault.sum(), 1)
        self.assertAlmostEqual(fault[40], 1)
        x, y = projection.xy(np.array([south + 0.25]), np.array([west + 0.25]))
        near = places.smooth(grid, x, y, 5.0)
        self.assertAlmostEqual(near.sum(), 1)
        self.assertEqual(near.argmax(), 40)

    def test_weights_find_a_useful_layer_and_ignore_a_useless_one(self):
        rng = np.random.default_rng(2)
        first, second = rng.dirichlet(np.ones(50) * 0.5, 2) + 1e-4
        cells = rng.choice(50, 400, p=second / second.sum())
        self.assertGreater(places.learn(np.c_[first[cells], second[cells]])[1], 0.8)
        cells = rng.choice(50, 400, p=first / first.sum())
        self.assertLess(places.learn(np.c_[first[cells], second[cells]])[1], 0.2)

    def test_later_starts_do_not_change_earlier_scores(self):
        rng = np.random.default_rng(4)
        years = np.arange(places.FIRST_YEAR, places.LAST_YEAR + 1)
        names = places.LAYERS["all"]
        maps = {int(k): {n: rng.dirichlet(np.ones(30)) for n in names} for k in years}
        year, size = np.repeat(years, 5), rng.choice([3.5, 4.0], 5 * len(years))
        cell = rng.integers(0, 30, len(year))
        moved = np.where(year >= 2010, (cell + 7) % 30, cell)
        a, _ = places.forecasts(maps, (year, cell, size))
        b, _ = places.forecasts(maps, (year, moved, size))
        early = (year >= places.SCORE_FROM) & (year < 2010)
        for m in places.LAYERS:
            np.testing.assert_array_equal(a[m][early], b[m][early])


if __name__ == "__main__":
    unittest.main()
