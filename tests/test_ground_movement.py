import numpy as np

from elfquake.models import ground_movement as g

ANCHORS = np.arange(1500.0, 1500 + 7 * 60, 7)


def series(rng, slip=0.0, until=None, jump=None):
    day = np.arange(0, 2000)
    place = np.stack([0.02 * day, 0.01 * day], axis=1) + 2 * np.sin(2 * np.pi * day / 365.25)[:, None]
    place = place + rng.normal(0, 0.5, place.shape)
    if until is not None:
        place[:, 0] += slip * np.clip(1 + (day - until) / 90, 0, 1)
    if jump is not None:
        place[day >= jump] += 20
    return day, place


def test_movement_ignores_the_future_and_finds_slip():
    rng = np.random.default_rng(1)
    day, place = series(rng, slip=10, until=ANCHORS[40])
    full = g.station_movement(day, place, [], ANCHORS)
    changed = place.copy()
    changed[day >= ANCHORS[40]] += 500
    again = g.station_movement(day, changed, [], ANCHORS)
    np.testing.assert_allclose(full[:41], again[:41])
    assert abs(full[10, 0, 0]) < 1.5
    assert abs(full[40, 0, 0] - 10 * g.ramp([0], 4)[0]) < 1.5


def test_known_jump_is_left_out_then_fitted():
    rng = np.random.default_rng(2)
    jump = int(ANCHORS[5])
    day, place = series(rng, jump=jump)
    out = g.station_movement(day, place, [(jump, False)], ANCHORS)
    assert np.isfinite(out[5]).all()                      # the jump is not before this week starts
    assert np.isnan(out[6:22]).all()
    assert np.isfinite(out[24:, 0]).all() and np.abs(out[24:, 0]).max() < 3
    assert np.isnan(g.station_movement(day, place, [(jump, True)], ANCHORS)[6:]).all()


def test_combine_needs_two_stations_and_resists_one_bad_station():
    z = np.array([[[9.0, 0], [1, 0], [0, 1]], [[9, 0], [np.nan, np.nan], [np.nan, np.nan]]])
    np.testing.assert_allclose(g.combine(z, "second_largest"), [1, np.nan])
    np.testing.assert_allclose(g.combine(z, "mean_square"), [83 / 3, np.nan])


def test_threshold_uses_earlier_weeks_only():
    index = np.random.default_rng(3).random((60, 60))
    before = g.thresholds(index)
    index[40:] = 99
    np.testing.assert_allclose(before[:41], g.thresholds(index)[:41])
    assert np.isnan(before[0]) and abs(before[40] - 0.95) < 0.02


def test_compare_finds_a_planted_link_and_not_noise():
    rng = np.random.default_rng(4)
    on = rng.random((300, 50)) < 0.05
    mean, use = np.full(on.shape, 0.01), np.ones(on.shape, dtype=bool)
    linked = rng.random(on.shape) < np.where(on, 0.1, 0.005)
    found = g.compare(on, use, linked, mean)
    assert found["ratio"] > 5 and found["p"] < 0.01
    values = [g.compare(on, use, rng.random(on.shape) < 0.01, mean)["p"] for _ in range(60)]
    assert np.mean(np.array(values) <= 0.05) < 0.17


def test_slip_size_matches_finding_157():
    move = g.slip_mm(5.3, np.array([42.0]), np.array([13.0]), 42.0 - 6 / 111.2, 13.0, 0.0)
    assert 1.5 < np.hypot(*move[0]) < 3.5


def test_unlisted_station_move_is_left_out_then_fitted():
    rng = np.random.default_rng(6)
    day, place = series(rng, jump=int(ANCHORS[5]))        # 20 mm, not in any list
    place[day >= ANCHORS[30]] += 5000
    out = g.station_movement(day, place, [], ANCHORS)
    assert np.isnan(out[8:21]).all() and np.isnan(out[33:46]).all()
    assert np.nanmax(np.abs(out)) < 20
    assert np.nanmax(np.abs(out[24:30, 0])) < 3


def test_long_gap_does_not_give_a_wild_value():
    rng = np.random.default_rng(7)
    day, place = series(rng)
    keep = (day < 700) | (day > 1380)
    out = g.station_movement(day[keep], place[keep], [(1000, False)], ANCHORS)
    assert not np.isfinite(out).any() or np.nanmax(np.abs(out)) < 5


def test_several_moves_in_one_month():
    rng = np.random.default_rng(8)
    day, place = series(rng)
    for k, size in ((0, 3000), (10, -9000), (20, 500)):
        place[day >= ANCHORS[5] + k] += size
    out = g.station_movement(day, place, [], ANCHORS)
    assert np.isfinite(out[27:, 0]).all() and np.nanmax(np.abs(out)) < 5
