import unittest

import numpy as np

from elfquake.models import vlf_tile_followup as followup


class FollowupTests(unittest.TestCase):
    def test_purge_extension_and_refuse_changed_history(self):
        rows = [dict(source="cumiana", era="era_4", start_utc=i, end_utc=i+2)
                for i in range(10)]
        self.assertEqual(followup.extension(rows[:5], rows), [6, 7, 8, 9])
        self.assertEqual(followup.extension(rows[:3], rows, after=6), [6, 7, 8, 9])
        with self.assertRaises(ValueError):
            followup.extension(rows[:5], rows[1:])
        with self.assertRaises(ValueError):
            followup.extension(rows[:5], rows[:-1])
        with self.assertRaises(ValueError):
            followup.extension(rows[:5], rows + [dict(rows[-1], era="era_5")])

    def test_expanding_folds_purge_overlap(self):
        starts = np.arange(100)
        ends = starts + 2
        splits = list(followup.folds(starts, ends))
        self.assertEqual([len(tr) for tr, _ in splits], [55, 70, 85])
        for tr, va in splits:
            self.assertLessEqual(max(ends[tr]), min(starts[va]))

    def test_fresh_features_cannot_affect_tuning(self):
        hours = np.arange(120).astype('timedelta64[h]') + np.datetime64("2026-01-01")
        stamps = np.datetime_as_string(hours, unit="s", timezone="UTC")
        x = np.random.default_rng(42).normal(size=(120, 4))
        data = dict(ntrain=100, starts=stamps, ends=stamps, freq=x, pooled=x, spectrum=x)
        before = followup.probe(data)["freq"]
        x[100:] *= 100
        after = followup.probe(data)["freq"]
        self.assertEqual(before["validation_r2"], after["validation_r2"])
        self.assertEqual(before["alpha"], after["alpha"])
        self.assertNotEqual(before["tuned"], after["tuned"])
