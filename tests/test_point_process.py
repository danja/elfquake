import unittest

import numpy as np

from elfquake.models.point_process import _fit_theta, _log_likelihood


class PointProcessTest(unittest.TestCase):
    def test_recovers_a_planted_background_modulation(self) -> None:
        rng = np.random.default_rng(3)
        bins, mu_dt = 4000, 0.5
        z = rng.normal(size=bins)
        design = np.stack([np.ones(bins), z], axis=1)
        counts = rng.poisson(mu_dt * np.exp(0.2 + 0.6 * z))
        event_bin = np.repeat(np.arange(bins), counts)
        background = np.ones(event_bin.size)
        trigger = np.zeros(event_bin.size)
        train_bin = np.arange(bins) < 3000
        theta = _fit_theta(design, event_bin, background, trigger, train_bin[event_bin],
                           train_bin, mu_dt, ridge=1e-6)
        self.assertAlmostEqual(theta[0], 0.2, delta=0.06)
        self.assertAlmostEqual(theta[1], 0.6, delta=0.06)

        holdout = ~train_bin
        base = _fit_theta(design[:, :1], event_bin, background, trigger, train_bin[event_bin],
                          train_bin, mu_dt, ridge=1e-6)
        gain = (_log_likelihood(theta, design, event_bin, background, trigger, holdout[event_bin],
                                holdout, mu_dt)
                - _log_likelihood(base, design[:, :1], event_bin, background, trigger,
                                  holdout[event_bin], holdout, mu_dt))
        self.assertGreater(gain, 0)


if __name__ == "__main__":
    unittest.main()
