"""The look-back flags with past data only, compares equal numbers of flags and values acting correctly."""

import unittest
from types import SimpleNamespace

import numpy as np

from elfquake.models import shaking_lookback as back
from test_weekly_shaking import sample


class ShakingLookbackTests(unittest.TestCase):
    def test_only_a_recent_nearby_earlier_m4_counts(self):
        large = np.array([10.0, 20.0, 30.0]), np.array([0.0, 0.0, 200.0]), np.zeros(3)
        when = np.array([12.0, 18.0, 20.0, 21.0, 31.0])
        self.assertEqual(back.near_large(np.zeros(5), np.zeros(5), when, large, 7.0, chunk=2).tolist(), [True, False, False, True, False])

    def test_the_first_cause_and_the_strongest_shaking(self):
        d = {"site": np.array([0, 1]), "anchor": np.array([0.0, 0.0]), "outcome": np.array([1, 0])}
        stations = SimpleNamespace(pga={("a", 0): 4.0, ("b", 0): 12.0, ("c", 0): 80.0, ("d", 0): 500.0})
        first, top = back.causes(d, stations, (np.array(list("abcd")), np.array([1.0, 2.0, 3.0, 8.0]), None, None))
        self.assertEqual((first[0], top[0]), (2.0, 80.0))
        self.assertTrue(np.isnan(first[1]))

    def test_value_is_one_for_perfect_and_zero_for_never(self):
        yes = np.arange(1000) < 5
        self.assertAlmostEqual(back.value_of_acting(yes, yes, 0.1), 1.0)
        self.assertAlmostEqual(back.value_of_acting(np.zeros(1000, bool), yes, 0.1), 0.0)
        self.assertAlmostEqual(back.value_of_acting(np.ones(1000, bool), yes, 0.001), 0.0)
        self.assertLess(back.value_of_acting(np.arange(1000) >= 500, yes, 0.1), 0)

    def test_same_number_of_flags(self):
        self.assertEqual(back.same_number(np.array([0.1, 0.5, 0.5, 0.2]), 2).tolist(), [False, True, True, False])

    def look(self, useful):
        d = sample(useful=useful)
        d["shallow"], sites = d["mean"], 40
        weeks = np.unique(d["anchor"])
        # M4+ at every place one day before a tenth of the weeks, unrelated to the shaking.
        large = np.arange(len(weeks[::10])).astype(str), weeks[::10] - 1, np.zeros(len(weeks[::10])), np.zeros(len(weeks[::10]))
        return back.look_back(d, SimpleNamespace(x=np.zeros(sites), y=np.zeros(sites), pga={}), large)

    def test_the_marks_can_pass_and_can_fail(self):
        with np.errstate(invalid="ignore"):
            good, bad = self.look(True), self.look(False)
        self.assertTrue(good["pass"]["B"] and good["pass"]["A"]["0.03"])
        self.assertFalse(good["pass"]["A"]["0.3"])
        self.assertFalse(bad["pass"]["B"])
        versus = good["same_number_flagged"]
        self.assertEqual(versus["model"]["flagged"], versus["after an M4+"]["flagged"])
        self.assertGreater(good["value_by_cost_over_loss"]["0.03"]["model"], 0.2)


if __name__ == "__main__":
    unittest.main()
