"""Weekly shaking chances use only earlier years, rank by expected shaking and count blocks as units."""

import tempfile
import unittest
from pathlib import Path

import numpy as np

from elfquake.models import weekly_shaking as weekly


class Catalog:
    x, y, vs30 = np.array([0.0, 200.0]), np.zeros(2), np.full(2, 600.0)


def sample(seed=5, sites=40, useful=True):
    """Weeks of 2009 to 2025 in which the level follows `mean`, or only the long-term feature."""
    rng = np.random.default_rng(seed)
    year = np.repeat(np.arange(2009, 2026), 52 * sites)
    week = np.repeat(np.arange(17 * 52), sites)
    burst = np.repeat(np.where(rng.random(17 * 52) < 0.1, 0.05, 0.001), sites)
    place = np.tile(rng.normal(0, 1, sites), 17 * 52)
    truth = burst if useful else 0.004 * np.exp(place)
    y = rng.random(len(year)) < truth
    features = np.c_[place, rng.normal(size=(len(year), 7))]
    start = weekly.days_since(weekly.START, ["2009-01-01T00:00:00Z"])[0]
    return {"anchor": start + 7.0 * week, "year": year, "site": np.tile(np.arange(sites), 17 * 52), "outcome": y.astype(int),
            "quiet": np.ones(len(year), bool), "mean": burst, "features": features}


class WeeklyShakingTests(unittest.TestCase):
    def test_recent_activity_counts_only_the_past_and_nearby(self):
        catalog = tuple(np.array(v, float) for v in ([1, 50, 98, 101], [0, 0, 10, 0], [0, 0, 0, 0], [3.0, 4.0, 3.5, 6.0]))
        near, far = weekly.recent_features(Catalog, np.arange(2), catalog, 100.0)
        np.testing.assert_allclose(near[:3], [np.log1p(1), np.log1p(2), 3.5])
        self.assertGreater(near[4], near[3])
        np.testing.assert_allclose(far, [0, 0, 2.0, -3, -3])

    def test_recent_activity_without_any_event(self):
        empty = tuple(np.array([]) for _ in range(4))
        np.testing.assert_allclose(weekly.recent_features(Catalog, np.arange(2), empty, 100.0), [[0, 0, 2, -3, -3]] * 2)

    def test_later_years_do_not_change_earlier_chances(self):
        d = sample()
        first = weekly.rolling(d)
        changed = {**d, "outcome": np.where(d["year"] >= 2018, 1 - d["outcome"], d["outcome"])}
        second = weekly.rolling(changed)
        early = d["year"] <= 2018
        for m in weekly.MODELS:
            np.testing.assert_array_equal(first[m][early], second[m][early])
            self.assertTrue(np.isnan(first[m][d["year"] == 2009]).all())
            self.assertTrue(np.isfinite(first[m][d["year"] >= 2010]).all())

    def test_grouped_weights_match_the_full_sum(self):
        d = sample(sites=5)
        y = d["outcome"] == 1
        mean = d["mean"] * np.exp(np.random.default_rng(1).normal(0, 1, len(y)))
        p = np.clip(weekly.grid_chance(mean), 1e-12, 1 - 1e-12)
        value = weekly.STATION_WEIGHT * np.where(y, np.log(p), np.log1p(-p)).sum(axis=2)
        full = np.exp(value - value.max())
        np.testing.assert_allclose(weekly.multiplier_weight(mean, y), full / full.sum(), atol=2e-3)

    def test_the_test_can_pass_and_can_fail(self):
        good, bad = weekly.score(sample()), weekly.score(sample(useful=False))
        self.assertTrue(good["pass"]["A"]["all"] and good["pass"]["B"]["all"])
        self.assertFalse(bad["pass"]["A"]["all"] or bad["pass"]["B"]["all"])

    def test_shallow_share_uses_only_earlier_events(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "events.csv"
            row = "{},42.7,13.2,{},3.0,earthquake\n"
            path.write_text("event_time_utc,latitude,longitude,depth_km,magnitude,event_type\n" + "".join(
                [row.format("2010-01-01T00:00:00Z", 200)] * 30 + [row.format("2010-01-02T00:00:00Z", 10)] * 10 + [row.format("2020-01-01T00:00:00Z", 10)] * 50))
            region, projection, grid, _ = weekly.geometry()
            cell = grid.index(*projection.xy(np.array([42.7]), np.array([13.2])))[0]
            early, late = (weekly.shallow_share(path, (region, projection, grid), float(weekly.days_since(weekly.START, [t])[0]))
                           for t in ("2015-01-01T00:00:00Z", "2021-01-01T00:00:00Z"))
        self.assertAlmostEqual(early[cell], 0.25)
        self.assertGreater(late[cell], 0.6)
        self.assertTrue((early > 0).all() and (early <= 1).all())

    def test_unknown_stations_are_left_out(self):
        d = sample()
        d["outcome"][::3] = -1
        self.assertEqual(weekly.score(d)["all"]["station_weeks"], int(((d["outcome"] >= 0) & (d["year"] >= 2010)).sum()))

    def test_intervals_resample_whole_blocks(self):
        change, yes = np.repeat([1.0, -1.0, 1.0, 1.0], 50), np.ones(200)
        wide = weekly.ratio_interval(change, yes, np.repeat(np.arange(4), 50))
        narrow = weekly.ratio_interval(change, yes, np.arange(200))
        self.assertGreater(wide[1] - wide[0], 3 * (narrow[1] - narrow[0]))


if __name__ == "__main__":
    unittest.main()
