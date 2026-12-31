"""The live shaking companion comes before its window, from the same pull, and is scored once from real records."""

import json
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest import mock

import numpy as np

from elfquake.models import etas_shock_chance_live as chance_live
from elfquake.models import shaking_live as live
import test_etas_live
import test_etas_shock_chance_live as helper

SHOCK = helper.SHOCK
XML = """<stationlist xmlns:e="u">{}</stationlist>"""
STATION = """<station code="{code}" netid="IV"><comp name="--.HNE"><acc value="{a}" flag="0"/></comp>
<comp name="--.HNN"><acc value="{b}" flag="{flag}"/></comp><comp name="--.HNZ"><acc value="90" flag="0"/></comp></station>"""


def settings():
    base = helper.settings()
    return {"multipliers": base["multipliers"], "shapes": base["shapes"], "shaking_weight": base["horizons"]["7"]["etas_weight"],
            "activity": {"centre": [0] * 6, "spread": [1] * 6, "beta": [-3.0, 0, 0, 0, 0, 0, 0]},
            "stations": [{"name": f"IV.{n}", "latitude": 42.7 + d, "longitude": 13.2, "vs30": 600.0}
                         for n, d in (("NEAR", 0.02), ("QUIET", 0.03), ("OFF", 0.05), ("FAR", 2.0))],
            "towns": [{"name": "Town", "latitude": 42.75, "longitude": 13.2, "population": 2000},
                      {"name": "Close", "latitude": 42.7, "longitude": 13.2, "population": 2000}]}


class ShakingLiveTests(helper.ShockChanceLiveTests):
    """Reuses the M4+ series set-up. Its own tests are not repeated here."""

    def setUp(self):
        super().setUp()
        (self.root / "shaking.json").write_text(json.dumps(settings()))
        self.asked_records = []

    def shaking(self, hours, text="", bodies=None):
        def records(event):
            self.asked_records.append(event)
            return (bodies or {}).get(event, b"")

        with mock.patch.object(live, "geometry", return_value=self.setup):
            return live.cycle(self.root / "model.json", self.root / "shaking.json", self.root / "out",
                              clock=lambda: SHOCK + timedelta(hours=hours), events_from=lambda *_: text, records_from=records)

    def pull(self, root, hours):
        """Catalog pull stored where the real one is, so that the companion can find it."""
        now, folder = SHOCK + timedelta(hours=hours), root / "pulls" / "one"
        folder.mkdir(parents=True, exist_ok=True)
        tool, middle, first = test_etas_live.LiveTests(), now - timedelta(days=30), now - timedelta(days=385)
        return [tool.pull(folder, "older", first, middle, [(first + timedelta(days=1), 3.0)]),
                tool.pull(folder, "recent", middle, now, [(SHOCK, 4.3), (SHOCK + timedelta(hours=1), 2.7)])]

    def start(self, hours=3.2):
        with mock.patch.object(chance_live, "geometry", return_value=self.setup):
            chance_live.cycle(self.root / "model.json", self.root / "settings.json", self.root / "out", clock=lambda: SHOCK + timedelta(hours=hours),
                              large_from=lambda *_: (helper.event("1", 0), "test"), pull_from=lambda root, _: self.pull(root, hours))

    def files(self, kind):
        return [json.loads(p.read_text()) for p in sorted((self.root / "out/shaking" / kind).glob("*.json"))]

    def test_nothing_to_do_leaves_no_files(self):
        self.assertEqual(self.shaking(3.2), {"issued": [], "scored": []})
        self.assertFalse((self.root / "out").exists())

    def test_companion_is_issued_once_before_the_window(self):
        self.start()
        self.assertEqual(len(self.shaking(3.2)["issued"]), 1)
        self.assertEqual(self.shaking(3.2)["issued"], [])
        report = self.files("forecasts")[0]
        self.assertLess(report["issued_utc"], report["start_utc"])
        self.assertEqual([s["name"] for s in report["stations"]], ["IV.NEAR", "IV.QUIET", "IV.OFF"])
        self.assertEqual([t["name"] for t in report["towns"]], ["Close", "Town"])
        self.assertGreater(report["towns"][0]["chance"]["shaking"], report["towns"][1]["chance"]["shaking"])
        self.assertTrue(all(0 < s["chance"]["shaking"] < 1 for s in report["stations"]))

    def test_no_companion_after_the_window_opens(self):
        self.start()
        self.assertEqual(self.shaking(4)["issued"], [])
        self.assertEqual(self.files("forecasts"), [])

    def test_scored_once_with_missing_records_left_out(self):
        self.start()
        self.shaking(3.2)
        text = helper.event("9", 20, size=4.8)
        body = XML.format(STATION.format(code="NEAR", a=4, b=1, flag=0) + STATION.format(code="QUIET", a=0.1, b=0.1, flag=0)
                          + STATION.format(code="OFF", a=4, b=4, flag=1)).encode()
        self.assertEqual(self.shaking(24 * 30, text, {"9": body})["scored"], [])
        self.assertEqual(len(self.shaking(24 * 38, text, {"9": body})["scored"]), 1)
        score = self.files("scores")[0]
        self.assertEqual(score["outcome"], {"IV.NEAR": 1, "IV.QUIET": 0, "IV.OFF": -1})
        self.assertEqual((score["stations"], score["unknown"], score["reached"]), (2, 1, 1))
        self.assertEqual(self.shaking(24 * 40, text, {"9": body})["scored"], [])
        self.assertEqual(self.asked_records, ["9"])
        summary = json.loads((self.root / "out/shaking/summary.json").read_text())
        self.assertEqual((summary["windows"], summary["sequences_with_shaking"], summary["observed_share"]), (1, 1, 0.5))

    def test_quiet_window_needs_no_records(self):
        self.start()
        self.shaking(3.2)
        self.shaking(24 * 38, helper.event("9", 20, size=4.8, lat=38.2, lon=15.6))
        self.assertEqual((self.files("scores")[0]["reached"], self.asked_records), (0, []))

    def test_a_failed_service_is_retried_a_day_later(self):
        self.start()
        self.shaking(3.2)
        text = helper.event("9", 20, size=4.8)
        with self.assertRaises(Exception):
            self.shaking(24 * 38, text, {"9": b"not xml"})
        self.assertEqual(self.shaking(24 * 38 + 1, text)["scored"], [])
        self.assertEqual(len(self.shaking(24 * 39 + 1, text)["scored"]), 1)

    def test_deep_and_small_events_do_not_count(self):
        row = helper.event("5", 1, size=4.5)
        self.assertEqual(live.parse_events(row)[0].tolist(), ["5"])
        self.assertEqual(len(live.parse_events(row.replace("|10|", "|250|", 1))[0]), 0)
        self.assertEqual(len(live.parse_events(helper.event("5", 1, size=3.9))[0]), 0)

    def test_acceleration_is_the_geometric_mean_in_cm_per_second_squared(self):
        got = live.parse_records(XML.format(STATION.format(code="A", a=4, b=1, flag=0)).encode())
        self.assertAlmostEqual(got["IV.A"], 2 * 9.80665)


# The parent's own tests run in their own module.
for name in [n for n in dir(helper.ShockChanceLiveTests) if n.startswith("test_")]:
    setattr(ShakingLiveTests, name, None)


if __name__ == "__main__":
    unittest.main()
