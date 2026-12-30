import importlib.util
import unittest


@unittest.skipUnless(importlib.util.find_spec("scipy"), "requires scipy")
class ComparisonTests(unittest.TestCase):
    def setUp(self):
        from elfquake.models.vlf_tile_comparison import compare
        self.compare = compare

        def report(joint, epochs):
            runs = []
            for seed in [1, 2, 3]:
                metrics = dict(best_cheap_mse=1., model_mse=.5,
                               skill_vs_best_cheap=.1*seed + (.2 if joint else 0))
                probe = dict(tile_spectrum_r2=.1, freq_row_embedding_r2=.2)
                runs.append(dict(seed=seed, holdout=dict(by_source=dict(cumiana=metrics)),
                                 diurnal_probe=dict(by_source=dict(cumiana=probe))))
            sources = dict(cumiana=dict(train=8, holdout=4))
            if joint:
                sources["isee_japan"] = dict(train=8, holdout=4)
            return dict(runs=runs, seeds=[1, 2, 3], tiles_by_source=sources,
                        tile_prefixes=list(sources), normalization=dict(cumiana={}),
                        data_credits=["test"] if joint else [], tiles=dict(train=16 if joint else 8),
                        config=dict(epochs=epochs, batch_size=4))
        self.arms = [report(True, 10), report(False, 10), report(False, 20)]

    def test_pairs_by_seed_and_propagates_credit(self):
        self.arms[2]["runs"].reverse()
        result = self.compare(*self.arms)
        self.assertEqual(result["updates"], dict(joint=40, same_epochs=20, same_steps=40))
        self.assertEqual(result["data_credits"], ["test"])
        for value in result["joint_minus_control"]["same_steps"]["skill"]["ci95"]:
            self.assertAlmostEqual(value, .2)

    def test_rejects_different_holdout_or_mask(self):
        self.arms[1]["runs"][0]["holdout"]["by_source"]["cumiana"]["best_cheap_mse"] = 2.
        with self.assertRaisesRegex(ValueError, "mask"):
            self.compare(*self.arms)

    def test_rejects_mismatched_budget(self):
        self.arms[2]["config"]["epochs"] -= 1
        with self.assertRaisesRegex(ValueError, "optimizer"):
            self.compare(*self.arms)
