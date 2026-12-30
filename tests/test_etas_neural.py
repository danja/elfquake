"""No future data in the inputs, and a correction that finds planted signal only."""

import importlib.util
import unittest

import numpy as np

from elfquake.models import etas_neural as neural

HAS_TORCH = importlib.util.find_spec("torch") is not None


class InputTests(unittest.TestCase):
    def setUp(self):
        rng = np.random.default_rng(2)
        self.t = np.sort(rng.uniform(0, 400, 600))
        self.cells = rng.integers(0, 4, 600)
        self.m = np.round(2 + rng.exponential(0.4, 600), 1)
        self.anchors = np.array([380.0, 390.0])
        self.touching = np.eye(4)

    def inputs(self, keep):
        return neural.extra_inputs(self.t[keep], self.cells[keep], self.m[keep], self.anchors, self.touching)

    def test_events_at_or_after_the_anchor_are_not_used(self):
        everything = np.ones(600, dtype=bool)
        np.testing.assert_array_equal(self.inputs(everything)[0], self.inputs(self.t < 380)[0])
        self.assertGreater(np.abs(self.inputs(everything)[1] - self.inputs(self.t < 380)[1]).max(), 0)

    def test_counts_and_maxima_match_direct_sums(self):
        x = self.inputs(np.ones(600, dtype=bool))
        recent = (self.t >= 373) & (self.t < 380) & (self.cells == 1)
        self.assertAlmostEqual(x[0, 1, 6], np.log1p((recent & (self.m < 2.45)).sum()), places=5)
        self.assertAlmostEqual(x[0, 1, 9], (self.m[recent].max() - 1.9) if recent.any() else 0, places=5)


@unittest.skipUnless(HAS_TORCH, "torch not installed")
class CorrectionTests(unittest.TestCase):
    def fit(self, effect):
        rng = np.random.default_rng(4)
        x = rng.normal(size=(600, 20, 3)).astype(np.float32)
        offset = np.full((600, 20), 0.3)
        rate = offset * np.exp(effect * x[..., 0]) * rng.gamma(1.0, 1.0, (600, 20))
        y = rng.poisson(rate)
        train = np.arange(600) < 400
        multiplier, log_r = neural.fit_predict(x, offset, y, train, ~train, hidden=True, device="cpu",
                                               seeds=2, steps=250)
        base = neural.cell_log_score(y[~train], offset[~train], 1.0).sum()
        new = neural.cell_log_score(y[~train], offset[~train] * np.exp(multiplier[0]), np.exp(log_r[0])).sum()
        return (new - base) / y[~train].sum(), np.corrcoef(multiplier[0].ravel(), x[~train][..., 0].ravel())[0, 1]

    def test_planted_signal_is_found_and_noise_is_not(self):
        gain, correlation = self.fit(0.8)
        self.assertGreater(gain, 0.05)
        self.assertGreater(correlation, 0.9)
        self.assertLess(self.fit(0.0)[0], 0.01)

    def test_formula_recovers_planted_shape_and_level(self):
        rng = np.random.default_rng(6)
        offset = np.exp(rng.uniform(-3, 2, (3000, 20)))
        r, mean = np.exp(-0.5 + 0.6 * np.log(offset)), 1.3 * offset ** 0.9
        y = rng.poisson(mean * rng.gamma(r, 1 / r))
        found = neural.fit_formula(offset, y, np.ones(3000, dtype=bool), change_mean=True, device="cpu")
        np.testing.assert_allclose(found, [-0.5, 0.6, np.log(1.3), -0.1], atol=0.06)


if __name__ == "__main__":
    unittest.main()
