"""Moving the background keeps its total, and shares are chosen from earlier years only."""

import unittest

import numpy as np

from elfquake.models import etas_places as places

TOUCHING = np.array([[1.0, 1, 0], [1, 1, 1], [0, 1, 1]])


def stored(years, days=20, seed=1):
    rng = np.random.default_rng(seed)
    year = np.repeat(years, days)
    background = np.tile([0.3, 0.2, 0.1], (len(year), 1))
    return {"year": year, "missing_background": background, "missing_ahead": rng.uniform(0, 0.1, (len(year), 3)),
            "missing_week": (7 * background + 0.5) @ TOUCHING, "missing_cascade": np.ones(len(year)),
            "week_observed": rng.poisson(2, (len(year), 3)).astype(float), "all": rng.poisson(0.3, (len(year), 3)).astype(float)}


class EtasPlacesTests(unittest.TestCase):
    def test_no_share_changes_nothing(self):
        data = stored([2009])
        same = places.replaced(data, {2009: np.array([0.0, 0, 1])}, {2009: 0.0}, 1, TOUCHING)
        for k in data:
            np.testing.assert_allclose(same[k], data[k])

    def test_total_is_kept_and_the_past_week_follows(self):
        data = stored([2009])
        for horizon in (1, 7):
            old = {**data, "missing_background": data["missing_background"] * horizon}
            new = places.replaced(old, {2009: np.array([0.0, 0, 1])}, {2009: 0.5}, horizon, TOUCHING)
            np.testing.assert_allclose(new["missing_background"].sum(axis=1), 0.6 * horizon)
            np.testing.assert_allclose(new["missing_background"][0], np.array([0.15, 0.1, 0.35]) * horizon)
            np.testing.assert_allclose(new["missing_week"], (7 * new["missing_background"] / horizon + 0.5) @ TOUCHING)

    def test_shares_do_not_see_their_own_or_later_years(self):
        data, layer = stored([2009, 2010, 2011]), dict.fromkeys((2009, 2010, 2011), np.array([0.1, 0.1, 0.8]))
        before = places.choose_shares(data, layer, TOUCHING)
        changed = {**data, "all": np.where(data["year"][:, None] >= 2011, 9.0, data["all"])}
        self.assertEqual(before, places.choose_shares(changed, layer, TOUCHING))
        self.assertEqual(before[2009], places.FIRST_SHARE)


if __name__ == "__main__":
    unittest.main()
