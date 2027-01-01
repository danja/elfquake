"""Prospective rules: no future data, no rewriting, no overlapping windows in the summary."""

import json
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest import mock

import numpy as np

from elfquake.models import etas_live as live
from elfquake.models.etas import days_since

NOW = datetime(2027, 1, 5, 14, 0, tzinfo=timezone.utc)
QUIET = (NOW - timedelta(days=20), 3.0)
HEADER = "event_id,event_time_utc,latitude,longitude,magnitude,event_type,raw_file\n"
PARAMS = {"mu": 1.0, "K": 0.3, "alpha": 1.0, "c": 0.01, "p": 1.1, "D": 1.0, "q": 1.9, "gamma": 0.8}


def stamp(when):
    return when.strftime("%Y-%m-%dT%H:%M:%SZ")


class LiveTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.setup = live.geometry()
        cells = np.flatnonzero(cls.setup[2].active).tolist()
        flat = [0.01] * len(cells)
        part = {"params": PARAMS, "background_per_day": flat, "cascade": {"1": 1.1, "7": 1.2}}
        cls.model = {"cells": cells, "detection_curve": [2.4, 4.4, 0.85, 0.3], "smoothed_per_day": flat,
                     "large_fraction": 0.03, "shrinkage": 1.0, "models": {"base": part, "both": part}}

    def pull(self, root, name, start, end, events, limit=10000):
        raw = root / f"{name}.txt"
        raw.write_text("#header\n" + "row\n" * len(events))
        Path(f"{raw}.metadata.json").write_text(json.dumps({
            "status": 200, "limit": str(limit), "min_magnitude": "2", "url": "test", "start_utc": stamp(start),
            "end_utc": stamp(end), "captured_at_utc": stamp(end)}))
        path = root / f"{name}.csv"
        path.write_text(HEADER + "".join(
            f"{name}{i},{stamp(when)},42.7,13.2,{size},earthquake,{raw}\n" for i, (when, size) in enumerate(events)))
        return path

    def run_cycle(self, root, now, events):
        (root / "model.json").write_text(json.dumps(self.model))
        middle = now - timedelta(days=30)
        first = now - timedelta(days=385)
        pulls = [self.pull(root, "older", first, middle, [(first + timedelta(days=1), 3.0)]),
                 self.pull(root, "recent", middle, now, events)]
        return live.cycle(root / "model.json", pulls, root / "out", now=now)

    def test_forecast_ignores_events_after_the_cutoff(self):
        start = float(days_since(live.START, ["2027-01-06T00:00:00Z"])[0])
        cutoff = start - 10 / 24
        past = np.array([[cutoff - 2.0], [42.7], [13.2], [5.5]])
        with_future = np.column_stack([past, [cutoff + 0.1, 42.7, 13.2, 6.5]])
        a = live.forecast(self.model, past, cutoff, start, 1, self.setup)
        b = live.forecast(self.model, with_future, cutoff, start, 1, self.setup)
        for name in live.MODELS:
            np.testing.assert_array_equal(a[name], b[name])
        quiet = live.forecast(self.model, past - [[100], [0], [0], [0]], cutoff, start, 1, self.setup)
        self.assertGreater(a["both"].sum(), quiet["both"].sum())

    def test_cycle_issues_once_and_scores_after_the_delay(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            shock = (NOW - timedelta(days=1), 5.0)
            self.run_cycle(root, NOW, [shock])
            files = sorted((root / "out/forecasts").glob("*.json"))
            self.assertEqual([f.stem for f in files], ["2027-01-06_1d", "2027-01-06_7d"])
            before = files[0].read_bytes()
            target = (datetime(2027, 1, 6, 5, tzinfo=timezone.utc), 4.2)
            later = self.run_cycle(root, NOW + timedelta(hours=8), [shock, (NOW, 4.0)])
            self.assertEqual(files[0].read_bytes(), before)
            self.assertEqual(later["scores"]["1d_M4+"]["windows"], 0)
            early = self.run_cycle(root, datetime(2027, 1, 7, 11, tzinfo=timezone.utc), [shock, target])
            self.assertEqual(early["scores"]["1d_M4+"]["windows"], 0)
            done = self.run_cycle(root, datetime(2027, 1, 7, 13, tzinfo=timezone.utc), [shock, target])
            self.assertEqual(done["scores"]["1d_M4+"]["events"], 1)
            self.assertGreater(done["scores"]["1d_M4+"]["gain_per_event_vs_recent"]["both"], 0)

    def test_near_zero_cells_are_kept_and_old_rounded_zeros_still_get_a_score(self):
        with tempfile.TemporaryDirectory() as tmp:
            root, usual = Path(tmp), self.model
            tiny = [2e-10] + usual["smoothed_per_day"][1:]      # as in the real model
            part = {**usual["models"]["both"], "background_per_day": tiny}
            self.model = {**usual, "smoothed_per_day": tiny, "models": {"base": part, "both": part}}
            self.run_cycle(root, NOW, [QUIET])
            path = root / "out/forecasts/2027-01-06_1d.json"
            report = json.loads(path.read_text())
            self.assertGreater(min(min(v) for v in report["expected"].values()), 0)
            for values in report["expected"].values():
                values[0] = 0.0                                 # a forecast saved before the correction
            path.write_text(json.dumps(report))
            self.run_cycle(root, datetime(2027, 1, 7, 13, tzinfo=timezone.utc), [QUIET])
            score = json.loads((root / "out/scores/2027-01-06_1d.json").read_text())["score"]
            for target in score.values():
                for values in target["models"].values():
                    self.assertTrue(np.isfinite(list(values.values())).all())

    def test_a_scoring_fault_does_not_stop_the_next_forecast(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            with mock.patch.object(live, "score_closed", side_effect=ValueError("broken")), \
                    self.assertRaisesRegex(ValueError, "broken"):
                self.run_cycle(root, NOW, [QUIET])
            self.assertTrue((root / "out/forecasts/2027-01-06_1d.json").exists())

    def test_unusable_pulls_are_refused(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            a, b = NOW - timedelta(days=30), NOW - timedelta(days=29)
            good = self.pull(root, "good", NOW - timedelta(days=60), a, [(a - timedelta(days=1), 3.0)])
            capped = self.pull(root, "capped", a, NOW, [(b, 3.0)] * 3, limit=3)
            gapped = self.pull(root, "gapped", b, NOW, [(b, 3.0)])
            with self.assertRaisesRegex(ValueError, "capped"):
                live.read_pull([good, capped])
            with self.assertRaisesRegex(ValueError, "gap"):
                live.read_pull([good, gapped])

    def test_summary_uses_non_overlapping_weeks(self):
        body = {t: {"events": 1, "models": {m: {"expected": 1.0, "log_likelihood": 0.0, "wide_log_score": 0.0} for m in live.MODELS}}
                for t in ("M2.5+", "M4+")}
        scores = [{"start_utc": f"2027-01-{day:02d}T00:00:00Z", "horizon_days": 7, "score": body}
                  for day in range(4, 18)]
        self.assertEqual(live.summarize(scores)["7d_M4+"]["windows"], 2)


if __name__ == "__main__":
    unittest.main()
