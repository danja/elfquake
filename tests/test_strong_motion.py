"""The shaking formula has the published size and shape, and records are reduced without losing the strongest."""

import csv
import gzip
import tempfile
import unittest
from pathlib import Path

import numpy as np

from elfquake.models import ground_motion as motion
from elfquake.normalize import strong_motion as strong

COLUMNS = ("source_esm_id source_ingv_id source_esm_origin_time source_latitude_deg source_longitude_deg source_depth_km "
           "source_magnitude_mw source_magnitude_ml source_magnitude_ms source_magnitude_mb source_magnitude_md source_magnitude_m "
           "station_network_code station_code station_latitude_deg station_longitude_deg station_preferred_vs30_mps "
           "path_epi_dist_km path_jb_dist_km trace_rotd50_pga_cps2").split()


class GroundMotionTests(unittest.TestCase):
    def test_hand_worked_value(self):
        # M5.5 at the site on rock: a + (c1 (5.5 - Mref) + c2) log10(h) + c3 h.
        log_h = np.log10(motion.H)
        want = motion.A + (motion.C1 * (5.5 - motion.M_REFERENCE) + motion.C2) * log_h + motion.C3 * motion.H
        self.assertAlmostEqual(float(motion.median_log10_pga(5.5, 0.0)), want, places=9)
        self.assertTrue(100 < 10**want < 300)

    def test_shape(self):
        near, far = motion.median_log10_pga(5.0, np.array([5.0, 50.0]))
        self.assertGreater(near, far + 0.8)
        self.assertGreater(motion.median_log10_pga(5.0, 20, 300), motion.median_log10_pga(5.0, 20, 800))
        self.assertAlmostEqual(float(motion.chance_above(10 ** motion.median_log10_pga(4.5, 15.0), 4.5, 15.0)), 0.5)
        self.assertAlmostEqual(motion.SIGMA, 0.336, places=3)


class ReduceTests(unittest.TestCase):
    def test_box_strongest_sensor_and_magnitude_order(self):
        base = dict.fromkeys(COLUMNS, "")
        base.update(source_esm_id="E1", source_ingv_id="123.0", source_esm_origin_time="2016-08-24T01:36:32", source_latitude_deg="42.7",
                    source_longitude_deg="13.2", source_depth_km="8.1", source_magnitude_ml="6.0", station_network_code="IT",
                    station_code="AMT", station_latitude_deg="42.63", station_longitude_deg="13.29", trace_rotd50_pga_cps2="400.0")
        rows = [base, {**base, "trace_rotd50_pga_cps2": "-500.0", "source_magnitude_mw": "6.2"},
                {**base, "station_code": "FAR", "station_latitude_deg": "30.0"}, {**base, "station_code": "NIL", "trace_rotd50_pga_cps2": ""}]
        with tempfile.TemporaryDirectory() as tmp:
            raw, out = Path(tmp) / "raw.csv.gz", Path(tmp) / "out.csv"
            with gzip.open(raw, "wt", newline="") as handle:
                writer = csv.DictWriter(handle, COLUMNS)
                writer.writeheader()
                writer.writerows(rows)
            self.assertEqual(strong.normalize(raw, out), (4, 1))
            got = list(csv.DictReader(out.open()))[0]
        self.assertEqual((got["ingv_id"], got["station"], got["pga_cm_s2"], got["magnitude_type"], got["event_time_utc"]),
                         ("123", "IT.AMT", "500.0", "mw", "2016-08-24T01:36:32Z"))


if __name__ == "__main__":
    unittest.main()
