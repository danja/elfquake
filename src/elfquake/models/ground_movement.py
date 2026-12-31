"""Does unusual ground movement come before M4+ earthquakes more often than ETAS expects?

    python -m elfquake.models.ground_movement movement --stations <dir> --out <movement.npz>
    python -m elfquake.models.ground_movement power --movement <movement.npz> --counts <a.npz ...> --out <json>
    python -m elfquake.models.ground_movement score --movement <movement.npz> --counts <a.npz ...> --out <json>

Data: daily east and north positions from the Nevada Geodetic Laboratory (finding 157), and the
weekly M4+ forecasts of the live model `both` for 2009 to 2026. One row a week, one column a cell.

Movement of a station at the start of a week, from earlier days only:
* the mean of its last 4 (or 13) weekly medians, minus the value expected from the 3 years that
  end 13 weeks earlier (straight line, yearly and half-yearly waves, and a jump at each known
  equipment change or large earthquake);
* minus the median of the same quantity at stations 75 to 300 km away, which removes movement
  shared by a region;
* divided by the usual size of that quantity at the same station in weeks at least 13 before.
A station is left out for 17 weeks after a known jump, and for 2 years after an M6+ earthquake close
enough to move it, so that movement after an earthquake does not count.

A cell needs 2 usable stations within 40 km of its centre. Its index is either the mean square or
the second largest movement of those stations. It is flagged when the index is above the 95th
percentile of all cells in earlier weeks.

Scored cell-weeks: the cell has an index and a threshold, no M4+ occurred in it or in a touching
cell in the 91 days before, and it is not within 40 km of an active volcano, where movement has
another cause. The outcome is an M4+ in the cell in the next 7 days.

Measure: the ratio of observed to ETAS-expected weeks with an M4+ in flagged cell-weeks, divided by
the same ratio in unflagged ones. Its chance level comes from moving all flags together in time by
every shift of 26 weeks or more, which keeps their pattern in space and time.

Fixed before scoring. The idea passes only if
1. at most 5% of the shifts give a ratio as large as the real one;
2. the ratio is above 1 in 2009 to 2016 and in 2017 to 2026.
The choice of 4 or 13 weeks and of the index is made by `power`, which uses planted signals at
made-up earthquakes and never compares movement with real ones. It is recorded in CHOSEN.

Correction after the first scoring. The first run (commit dc351c1) trusted the published jump list.
Some stations had been moved by metres without an entry, and two of them caused 3 of the 5 flagged
earthquakes. That run failed both marks (ratio 1.62, p 0.12; no flagged earthquake in 2009 to 2016).
Now a change of more than 15 mm between weekly medians also counts as a jump, and a week is left out
when the earlier fit cannot predict it. Settings, choice rule and pass marks are unchanged, but the
result had been seen, so the second run is a corrected run, not a fresh test.

What the planted signals show on corrected data (400 repeats, 60 earthquakes): mark 1 is passed in
2.5% of runs with nothing planted. With slow slip equal to M6 in the 90 days before 10, 20 or 40% of
earthquakes it is passed in 39, 84 and 100%. With slip equal to M5.5 before 40% it is passed in 6%.
Twelve other ways to combine stations found at most 16% of M5.5 slips, where chance gives about 5%.
So this can test for slip of about M6. It says nothing about slip of M5.5 or less.

Limits. Final positions are used. A live version would have the rapid ones. The jump list includes
changes found by its authors, but a jump after the forecast time is never used.
"""

from __future__ import annotations

import argparse
import datetime as dt
import json
import warnings
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import numpy as np

from elfquake.models.etas_depth import read_sets
from elfquake.models.etas_sequences import expected
from elfquake.models.etas_shock_chance import SHRINKAGE, geometry

ORIGIN = dt.date(2005, 5, 1)                 # day 0 of the stored forecasts
MJD_ORIGIN = 53491                           # the same day as a Modified Julian Date
GAP, FIT, MINIMUM_FIT = 13, 156, 78          # weeks
QUIET_AFTER_JUMP, QUIET_AFTER_LARGE = 119, 730          # days
WINDOWS = (4, 13)
INDEXES = ("mean_square", "second_largest")
LARGEST_WEEKLY_MM = 15.0                     # a larger change between weekly medians is a jump, not slow slip
LARGEST_ERROR = 1.0                          # of the expected value, in units of weekly scatter
REGION_KM, REGION_STATIONS = (75, 300), 10
SCALE_WEEKS, SMALLEST_SCALE_MM = 52, 0.3
REACH_KM, SHARE, THRESHOLD_VALUES = 40, 0.95, 2000
RECENT_DAYS, SMALLEST_SHIFT = 91, 26
VOLCANOES = ((37.75, 15.00), (40.83, 14.14), (40.82, 14.43), (38.79, 15.21), (38.40, 14.96))
HALVES = {"2009-2016": (2009, 2016), "2017-2026": (2017, 2026)}
CHOSEN = (4, "mean_square")                  # best of four in `power`, set before `score`
DEPTH_KM, RIGIDITY = 8.0, 3e10


def distance_km(lat, lon, lat0, lon0):
    return 111.2 * np.hypot(lat - lat0, (lon - lon0) * np.cos(np.radians(lat0)))


def read_station(path):
    """Days since ORIGIN and (east, north) in mm."""
    rows = [line.split() for line in Path(path).read_text().splitlines()[1:]]
    rows = [r for r in rows if len(r) > 12]
    day = np.array([int(r[3]) for r in rows]) - MJD_ORIGIN
    place = np.array([(float(r[7]) + float(r[8]), float(r[9]) + float(r[10])) for r in rows]) * 1e3
    return day, place


def read_jumps(path):
    """{station: [(day, is an M6+ earthquake)]}."""
    out = {}
    for line in Path(path).read_text().splitlines():
        f = line.split()
        if len(f) < 4:
            continue
        year = int(f[1][:2])
        when = dt.datetime.strptime(f"{year + (1900 if year >= 80 else 2000)}{f[1][2:]}", "%Y%b%d").date()
        out.setdefault(f[0], []).append(((when - ORIGIN).days, f[2] == "2" and float(f[5]) >= 6))
    return out


def weekly_medians(day, place, anchors):
    """Median position in each of the GAP + FIT weeks before each anchor: [anchor, week back, 2]."""
    low = int(anchors[0]) - 7 * (GAP + FIT)
    daily = np.full((int(anchors[-1]) - low, 2), np.nan)
    use = (day >= low) & (day < anchors[-1])
    daily[day[use] - low] = place[use]
    if not use.any():
        return np.full((len(anchors), GAP + FIT, 2), np.nan)
    daily -= np.nanmedian(daily, axis=0)
    seven = np.lib.stride_tricks.sliding_window_view(daily, 7, axis=0)
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        value = np.nanmedian(seven, axis=2)
    value[np.isfinite(seven[:, 0]).sum(axis=1) < 4] = np.nan
    start = anchors.astype(int)[:, None] - 7 * (np.arange(GAP + FIT) + 1) - low
    return value[start]


def found_jumps(weeks):
    """Per anchor, the weeks back that begin after a change too fast to be slow slip. Uses earlier days only."""
    out = []
    for value in weeks:
        have = np.flatnonzero(np.isfinite(value[:, 0]))
        change = np.hypot(*(value[have[:-1]] - value[have[1:]]).T) if len(have) > 1 else np.array([])
        out.append(have[:-1][change > LARGEST_WEEKLY_MM] if len(change) else [])
    return out


def station_movement(day, place, jumps, anchors):
    """Recent mean minus the value expected from the earlier fit: [anchor, window, 2] in mm."""
    weeks = weekly_medians(day, place, anchors)
    out = np.full((len(anchors), len(WINDOWS), 2), np.nan)
    back = 7.0 * np.arange(GAP + FIT) + 3.5
    unlisted = found_jumps(weeks)
    for i, anchor in enumerate(anchors):
        fit = np.isfinite(weeks[i, GAP:, 0])
        recent = [np.isfinite(weeks[i, :w, 0]) for w in WINDOWS]
        if fit.sum() < MINIMUM_FIT or recent[0].sum() < 3:
            continue
        past = sorted([(j, large) for j, large in jumps if j < anchor] + [(anchor - 7 * (b + 1), False) for b in unlisted[i]])
        if any(anchor - j <= (QUIET_AFTER_LARGE if large else QUIET_AFTER_JUMP) for j, large in past):
            continue
        t = anchor - back
        columns = [np.ones(len(t)), (t - anchor) / 365.25]
        columns += [f(2 * np.pi * k * t / 365.25) for k in (1, 2) for f in (np.sin, np.cos)]
        groups = []                                        # jumps within 28 days of each other count as one
        for j, _ in past:
            if groups and j - groups[-1][1] <= 28:
                groups[-1][1] = j
            else:
                groups.append([j, j])
        for first, last in groups:
            fit &= (t[GAP:] + 3.5 <= first) | (t[GAP:] - 3.5 >= last)
        if fit.sum() < MINIMUM_FIT:
            continue
        for _, last in groups:
            step = (t >= last).astype(float)
            if step[GAP:][fit].min() == 0:                 # otherwise all data are after the jump
                columns.append(step)
        design = np.array(columns).T
        known = design[GAP:][fit]
        if np.linalg.matrix_rank(known) < known.shape[1]:
            continue                                       # a jump with no data on one side
        inverse = np.linalg.inv(known.T @ known)
        now = design[:max(WINDOWS)].mean(axis=0)
        if np.sqrt(now @ inverse @ now) > LARGEST_ERROR:
            continue                                       # too little data to extrapolate
        solution = inverse @ known.T @ weeks[i, GAP:][fit]
        rest = weeks[i, :GAP] - design[:GAP] @ solution
        for k, (w, ok) in enumerate(zip(WINDOWS, recent)):
            if ok.sum() >= 0.75 * w:
                out[i, k] = rest[:w][ok].mean(axis=0)
    return out


def _one(job):
    path, jumps, anchors = job
    return station_movement(*read_station(path), jumps, anchors)


def standardize(raw, lat, lon):
    """Remove the regional median and divide by the station's own usual size. Also returns that size."""
    movement = np.full_like(raw, np.nan)
    for s in range(len(lat)):
        d = distance_km(lat, lon, lat[s], lon[s])
        others = raw[:, (d >= REGION_KM[0]) & (d <= REGION_KM[1])]
        enough = np.isfinite(others[..., 0]).sum(axis=1) >= REGION_STATIONS
        with warnings.catch_warnings():
            warnings.simplefilter("ignore")
            movement[:, s] = np.where(enough[..., None], raw[:, s] - np.nanmedian(others, axis=1), np.nan)
    size = np.full_like(raw, np.nan)
    for i in range(GAP + SCALE_WEEKS, len(raw)):
        past = np.abs(movement[:i - GAP])
        enough = np.isfinite(past[..., 0]).sum(axis=0) >= SCALE_WEEKS
        with warnings.catch_warnings():
            warnings.simplefilter("ignore")
            size[i] = np.where(enough[..., None], np.maximum(1.4826 * np.nanmedian(past, axis=0), SMALLEST_SCALE_MM), np.nan)
    return movement / size, size


def _standardize(job):
    return standardize(*job)


def combine(z, index):
    """Index of one cell from z[..., station, 2]. NaN with fewer than 2 usable stations."""
    square = (z ** 2).sum(axis=-1)
    count = np.isfinite(square).sum(axis=-1)
    filled = np.where(np.isfinite(square), square, -1.0)
    if index == "mean_square":
        value = np.where(filled < 0, 0, filled).sum(axis=-1) / np.maximum(count, 1)
    elif filled.shape[-1] < 2:
        return np.full(filled.shape[:-1], np.nan)
    else:
        value = np.sqrt(np.maximum(np.sort(filled, axis=-1)[..., -2], 0))
    return np.where(count >= 2, value, np.nan)


def thresholds(index):
    """95th percentile over all cells in earlier weeks, NaN until enough values exist."""
    out = np.full(len(index), np.nan)
    for i in range(1, len(index)):
        past = index[:i][np.isfinite(index[:i])]
        if len(past) >= THRESHOLD_VALUES:
            out[i] = np.quantile(past, SHARE)
    return out


def centres():
    _, _, grid, touching = geometry()
    row, column = np.divmod(np.flatnonzero(grid.active), grid.columns)
    return grid.lat_edges[row] + grid.size / 2, grid.lon_edges[column] + grid.size / 2, touching


def outcomes(counts):
    """(year, M4+ in the week, ETAS chance, scored) as [week, cell], from the catalog alone."""
    data = read_sets(counts, ["weekly"])["weekly"]
    anchors, large = data["anchor"], data["large"] > 0
    mean = expected(data, "missing", SHRINKAGE) * data["fraction"][:, None]
    lat, lon, touching = centres()
    recent = np.array([(large[(anchors < a) & (anchors >= a - RECENT_DAYS)].any(axis=0) @ touching) > 0 for a in anchors])
    scored = ~recent
    scored[anchors < anchors[0] + RECENT_DAYS] = False
    for v in VOLCANOES:
        scored[:, distance_km(lat, lon, *v) <= REACH_KM] = False
    return data["year"], large, 1 - np.exp(-mean), scored


class Flags:
    """Cell indexes, thresholds and flags for one window and one index."""

    def __init__(self, movement, window, index):
        k = WINDOWS.index(window)
        self.z, self.size, self.index = movement["z"][:, :, k], movement["size"][:, :, k], index
        self.lat, self.lon = movement["lat"], movement["lon"]
        self.cell_lat, self.cell_lon, _ = centres()
        self.near = [np.flatnonzero(distance_km(self.lat, self.lon, a, b) <= REACH_KM) for a, b in zip(self.cell_lat, self.cell_lon)]
        value = np.stack([combine(self.z[:, s], index) if len(s) > 1 else np.full(len(self.z), np.nan) for s in self.near], axis=1)
        self.limit = thresholds(value)
        self.covered = np.isfinite(value) & np.isfinite(self.limit)[:, None]
        self.on = self.covered & (value > np.nan_to_num(self.limit, nan=np.inf)[:, None])


def ratio(hit_on, mean_on, hit_all, mean_all):
    """(observed / expected) in flagged weeks over the same in unflagged weeks."""
    return (hit_on / np.maximum(mean_on, 1e-9)) / np.maximum((hit_all - hit_on) / np.maximum(mean_all - mean_on, 1e-9), 1e-9)


def shifts(weeks):
    return np.arange(SMALLEST_SHIFT, weeks - SMALLEST_SHIFT + 1)


def shifted_expected(on, mean, use):
    return np.array([(np.roll(on, s, axis=0) & use).ravel() @ mean.ravel() for s in shifts(len(on))])


def compare(on, use, large, mean, shifted=None):
    """The ratio and the share of time shifts with one at least as large."""
    week, cell = np.nonzero(large & use)
    total, everything = len(week), mean[use].sum()
    real = ratio(on[week, cell].sum(), mean[on & use].sum(), total, everything)
    shifted = shifted_expected(on, mean, use) if shifted is None else shifted
    hits = on[(week[None] - shifts(len(on))[:, None]) % len(on), cell[None]].sum(axis=1)
    chance = ratio(hits, shifted, total, everything)
    return {"ratio": float(real), "p": float((1 + (chance >= real).sum()) / (1 + len(chance))),
            "earthquakes": total, "in_flagged": int(on[week, cell].sum()), "expected_in_flagged": float(mean[on & use].sum()),
            "expected": float(everything), "flagged_share": float((on & use).sum() / use.sum()),
            "shifts_95th_percentile": float(np.quantile(chance, 0.95))}


def slip_mm(magnitude, lat, lon, lat0, lon0, axis):
    """Horizontal movement [station, 2] from slow slip of this magnitude, by a simple point formula."""
    east = 111.2 * (lon - lon0) * np.cos(np.radians(lat0))
    north = 111.2 * (lat - lat0)
    flat = np.maximum(np.hypot(east, north), 1e-6)
    r = np.hypot(flat, DEPTH_KM)
    size = 10 ** (1.5 * magnitude + 9.05) / (4 * np.pi * RIGIDITY * (r * 1e3) ** 2) * 1e3 * flat / r
    along = np.abs(east * np.sin(axis) + north * np.cos(axis)) / flat
    return (size * along)[:, None] * np.stack([east, north], axis=1) / flat[:, None]


def ramp(days_before, window):
    """Share of a 90-day steady slip seen by the recent mean, `days_before` its end."""
    t = -np.asarray(days_before, dtype=float)[:, None] - 7 * np.arange(window) - 3.5
    return np.clip(1 + t / 90, 0, 1).mean(axis=1)


def power(movement, counts, sizes=(5.0, 5.5, 6.0), shares=(0.0, 0.1, 0.2, 0.4), repeats=200, seed=5,
          windows=WINDOWS, indexes=INDEXES):
    """How often planted slow slip before made-up earthquakes passes mark 1. Real earthquakes are used only for their number."""
    _, large, mean, scored = outcomes(counts)
    report = {}
    for window in windows:
        for index in indexes:
            f = Flags(movement, window, index)
            use = scored & f.covered
            total = int((large & use).sum())
            shifted = shifted_expected(f.on, mean, use)
            week, cell = np.nonzero(use)
            chance = mean[use] / mean[use].sum()
            entry = {"cell_weeks": int(use.sum()), "earthquakes": total, "flagged_share": round(float((f.on & use).sum() / use.sum()), 4)}
            for size in sizes:
                for share in shares:
                    if share == 0 and size != sizes[0]:
                        continue
                    rng, passed, seen = np.random.default_rng(seed), 0, []
                    for _ in range(repeats):
                        pick = rng.choice(len(week), total, replace=False, p=chance)
                        fake, on = np.zeros_like(large), f.on.copy()
                        fake[week[pick], cell[pick]] = True
                        for p in pick[:round(share * total)]:
                            w, c = week[p], cell[p]
                            place = f.cell_lat[c] + rng.uniform(-0.25, 0.25), f.cell_lon[c] + rng.uniform(-0.25, 0.25)
                            stations, rows = f.near[c], np.arange(max(w - 12, 0), w + 1)
                            move = slip_mm(size, f.lat[stations], f.lon[stations], *place, rng.uniform(0, np.pi))
                            planted = ramp((w - rows) * 7.0, window)[:, None, None] * move[None]
                            value = combine(f.z[rows][:, stations] + planted / f.size[rows][:, stations], index)
                            on[rows, c] = f.covered[rows, c] & (value > f.limit[rows])
                            seen.append(bool(on[w, c]))
                        passed += compare(on, use, fake, mean, shifted)["p"] <= 0.05
                    entry[f"M{size} before {share:.0%}" if share else "none planted"] = {
                        "passes": passed / repeats, **({"slip_flagged": round(float(np.mean(seen)), 3)} if seen else {})}
            report[f"{window} weeks, {index}"] = entry
    return report


def _power(job):
    path, counts, repeats, window, index = job
    return power(dict(np.load(path)), counts, repeats=repeats, windows=(window,), indexes=(index,))


def all_power(path, counts, repeats, workers):
    """`power` with one process for each choice."""
    jobs = [(path, counts, repeats, w, i) for w in WINDOWS for i in INDEXES]
    with ProcessPoolExecutor(min(workers, len(jobs))) as pool:
        return {k: v for part in pool.map(_power, jobs) for k, v in part.items()}


def score(movement, counts):
    """The registered test. Run once, after CHOSEN is committed."""
    if CHOSEN is None:
        raise SystemExit("set CHOSEN from `power` and commit it first")
    year, large, mean, scored = outcomes(counts)
    f = Flags(movement, *CHOSEN)
    use = scored & f.covered
    report = {"chosen": list(CHOSEN), "all": compare(f.on, use, large, mean)}
    for name, (low, high) in HALVES.items():
        part = (year >= low) & (year <= high)
        report[name] = compare(f.on[part], use[part], large[part], mean[part])
    report["pass"] = {"1": report["all"]["p"] <= 0.05, "2": all(report[h]["ratio"] > 1 for h in HALVES)}
    report["pass"]["all"] = all(report["pass"].values())
    return report


def prepare(folder, counts, workers):
    folder = Path(folder)
    anchors = read_sets(counts, ["weekly"])["weekly"]["anchor"]
    place = {}
    for line in (folder / "DataHoldings.txt").read_text().splitlines()[1:]:
        f = line.split()
        if len(f) >= 11:
            place[f[0]] = float(f[1]), (float(f[2]) + 180) % 360 - 180
    names = [s for s in (folder / "stations.txt").read_text().split() if (folder / f"{s}.IGS20.tenv3").exists()]
    jumps = read_jumps(folder / "steps.txt")
    jobs = [(folder / f"{s}.IGS20.tenv3", jumps.get(s, []), anchors) for s in names]
    with ProcessPoolExecutor(workers) as pool:
        raw = np.stack(list(pool.map(_one, jobs, chunksize=4)), axis=1)
    lat, lon = np.array([place[s] for s in names]).T
    parts = [(raw[:, :, [k]][..., [c]], lat, lon) for k in range(len(WINDOWS)) for c in range(2)]
    with ProcessPoolExecutor(min(workers, len(parts))) as pool:
        done = list(pool.map(_standardize, parts))
    z, size = (np.concatenate([np.concatenate([done[2 * k + c][n] for c in range(2)], axis=-1)
                               for k in range(len(WINDOWS))], axis=2) for n in range(2))
    return {"names": np.array(names), "lat": lat, "lon": lon, "anchor": anchors, "z": z, "size": size}


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("step", choices=("movement", "power", "score"))
    parser.add_argument("--stations", type=Path, default=Path("data/raw/gnss/ngl"))
    parser.add_argument("--movement", type=Path)
    parser.add_argument("--counts", type=Path, nargs="+", required=True)
    parser.add_argument("--workers", type=int, default=6)
    parser.add_argument("--repeats", type=int, default=200)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    args.out.parent.mkdir(parents=True, exist_ok=True)
    if args.step == "movement":
        np.savez_compressed(args.out, **prepare(args.stations, args.counts, args.workers))
        return
    if args.step == "power":
        report = all_power(args.movement, args.counts, args.repeats, args.workers)
    else:
        report = score(dict(np.load(args.movement)), args.counts)
    args.out.write_text(json.dumps(report, indent=1) + "\n")
    print(json.dumps(report, indent=1))


if __name__ == "__main__":
    main()
