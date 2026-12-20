import tempfile
import unittest
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

import numpy as np

from elfquake.features import vlf_ionosphere as iono


def _synthetic(days, shifts_min, step=40.0):
    """Night-loud diurnal series whose dawn transition is shifted per day."""
    start = datetime(2026, 12, 1, tzinfo=timezone.utc).timestamp()
    t = np.arange(start, start + days * 86400, step)
    v = np.full(t.size, -78.0)
    for d in range(-1, days + 1):
        day = date(2026, 12, 1) + timedelta(days=d)
        sunrise, sunset = iono.sun_times(day, iono.CUMIANA_LAT, iono.CUMIANA_LON)
        shift = shifts_min.get(d, 0) * 60
        dawn = 1 / (1 + np.exp((t - (sunrise + shift)) / 1200))
        dusk = 1 / (1 + np.exp(-(t - sunset) / 1200))
        next_sunrise = iono.sun_times(day + timedelta(days=1), iono.CUMIANA_LAT, iono.CUMIANA_LON)[0]
        night_after = (t >= sunset - 4 * 3600) & (t < next_sunrise - 4 * 3600)
        v = np.where((t >= sunrise - 6 * 3600) & (t < sunrise + 6 * 3600), -78.0 + 7 * dawn, v)
        v = np.where(night_after & (t >= sunset - 6 * 3600), -78.0 + 7 * dusk, v)
    return t, v


class VlfIonosphereTest(unittest.TestCase):
    def test_sun_times_at_cumiana_in_december(self) -> None:
        sunrise, sunset = iono.sun_times(date(2026, 12, 20), iono.CUMIANA_LAT, iono.CUMIANA_LON)
        rise = datetime.fromtimestamp(sunrise, tz=timezone.utc)
        sets = datetime.fromtimestamp(sunset, tz=timezone.utc)
        self.assertEqual((rise.hour, sets.hour), (7, 15))  # 08:05 and 16:51 CET

    def test_template_lag_recovers_a_planted_dawn_shift(self) -> None:
        t, v = _synthetic(8, {5: 40})
        rows = iono.daily_observables(t, {"b": v})
        shifts = {r["date_utc"]: r.get("dawn_shift_min") for r in rows}
        self.assertEqual(shifts["2026-12-06"], 40)
        self.assertEqual(shifts["2026-12-04"], 0)

    def test_ionosphere_features_wait_for_the_dusk_window(self) -> None:
        from elfquake.models.count_target import _ionosphere_features

        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "daily.csv"
            iono.write_daily([
                {"date_utc": "2026-12-01", "band": "b", "sunset_utc": "2026-12-01T15:50:00Z",
                 "night_level_db": -70.0, "night_fluct_db": 1, "dawn_shift_min": 0,
                 "dusk_shift_min": 0, "status": "ok"},
                {"date_utc": "2026-12-02", "band": "b", "sunset_utc": "2026-12-02T15:50:00Z",
                 "night_level_db": -80.0, "night_fluct_db": 1, "dawn_shift_min": 0,
                 "dusk_shift_min": 0, "status": "ok"},
            ], path)
            anchors = ["2026-12-02T20:00:00Z", "2026-12-02T20:30:00Z"]
            values, names = _ionosphere_features(anchors, path, np.array([True, True]))
        level = names.index("vlf_iono_night_level_db")
        self.assertEqual(values[0, level], -70.0)  # 2026-12-02 ready only at 20:20
        self.assertEqual(values[1, level], -80.0)


if __name__ == "__main__":
    unittest.main()
