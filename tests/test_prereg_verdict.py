"""The v2 registered decision rule must fail closed on each condition."""

import copy
import unittest

from elfquake.models.prereg_verdict import decide

ERA, END = "2026-12-12T17:45:00Z", "2027-02-14T00:00:00Z"
PALETTE = {"palette_variants": [
    {"first_capture_utc": "2026-06-28T00:00:00Z", "last_capture_utc": "2026-10-10T00:00:00Z"},
    {"first_capture_utc": ERA, "last_capture_utc": "2027-02-16T00:00:00Z"},
]}


def report():
    return {
        "baseline": "etas", "vlf_residualized": {"drivers": []}, "vlf_increment": 0.05,
        "last_anchor_utc": "2027-02-13T23:30:00Z", "evidence": {"holdout_count_changes": 300},
        "deviance": {"cell_mean": 1.4, "etas_raw": 0.80, "etas": 0.84, "etas_vlf": 0.79},
        "baseline_comparison": {
            "clustering": {"clustering": 1.5}, "etas": {"cell_mean": 1.4, "etas_raw": 0.80},
            "clustering_etas": {"clustering_etas": 1.6},
        },
        "vlf_null_any_offset": {"shifts": 1000, "p_value": 0.01},
        "vlf_null_day_aligned": {"shifts": 63, "p_value": 0.02},
    }


class VerdictTests(unittest.TestCase):
    def verdict(self, change=None, seeds=None, palette=PALETTE):
        reports = {str(i): report() for i in range(1, 6)}
        if change:
            change(reports["1"])
        for seed in seeds or []:
            reports[seed]["vlf_increment"] = -0.01
        return decide(reports, palette, era_start=ERA, test_end=END)["verdict"].split(":")[0]

    def test_all_conditions_met_passes(self):
        self.assertEqual(self.verdict(), "PASS")

    def test_each_condition_alone_fails_the_test(self):
        changes = {
            "increment": lambda r: r.update(vlf_increment=0.0),
            "any offset": lambda r: r["vlf_null_any_offset"].update(p_value=0.051),
            "day aligned": lambda r: r["vlf_null_day_aligned"].update(p_value=0.06),
            "ETAS alone": lambda r: r["baseline_comparison"]["etas"].update(etas_raw=0.79),
            "cell mean": lambda r: r["baseline_comparison"]["etas"].update(cell_mean=0.7),
            "clustering": lambda r: r["baseline_comparison"]["clustering"].update(clustering=0.7),
            "v1 baseline": lambda r: r["baseline_comparison"]["clustering_etas"].update(clustering_etas=0.7),
        }
        for name, change in changes.items():
            with self.subTest(name):
                self.assertEqual(self.verdict(change), "FAIL")

    def test_one_negative_seed_is_allowed_and_two_are_not(self):
        self.assertEqual(self.verdict(seeds=["5"]), "PASS")
        self.assertEqual(self.verdict(seeds=["4", "5"]), "FAIL")

    def test_preconditions_void_the_test(self):
        self.assertEqual(self.verdict(lambda r: r["evidence"].update(holdout_count_changes=49)), "VOID")
        self.assertEqual(self.verdict(lambda r: r["vlf_null_day_aligned"].update(shifts=18)), "VOID")
        split = copy.deepcopy(PALETTE)
        split["palette_variants"].append(
            {"first_capture_utc": "2027-02-01T00:00:00Z", "last_capture_utc": "2027-02-16T00:00:00Z"})
        self.assertEqual(self.verdict(palette=split), "VOID")
        self.assertEqual(self.verdict(palette={"palette_variants": []}), "VOID")

    def test_missing_labels_are_not_a_result(self):
        self.assertEqual(self.verdict(lambda r: r.update(last_anchor_utc="2027-02-10T00:00:00Z")), "NOT RUN")

    def test_wrong_model_is_rejected(self):
        with self.assertRaises(ValueError):
            self.verdict(lambda r: r.update(baseline="clustering_etas"))
        with self.assertRaises(ValueError):
            self.verdict(lambda r: r.update(vlf_residualized=None))


if __name__ == "__main__":
    unittest.main()
