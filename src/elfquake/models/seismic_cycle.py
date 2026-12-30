"""Issue or score a frozen one-day Italy count forecast from one INGV pull."""
import argparse
import csv
import hashlib
import json
from datetime import datetime, timedelta, timezone
from pathlib import Path

import numpy as np

from elfquake.features.common import format_utc, parse_utc
from elfquake.models import etas
from elfquake.models.real_transfer_trial import _cells

ORIGIN = "2026-06-29T00:00:00Z"
BURN = 14
M0 = 1.5


def snapshot(path):
    with path.open(newline="") as handle:
        rows = list(csv.DictReader(handle))
    if not rows or len({(r["raw_file"], r["raw_uri"]) for r in rows}) != 1:
        raise ValueError("need a single nonempty normalized INGV pull")
    raw = rows[0]["raw_file"]
    meta = json.loads(Path(raw + ".metadata.json").read_text())
    with Path(raw).open("rb") as handle:
        records = sum(1 for line in handle if line.strip() and not line.startswith(b"#"))
    if (records != len(rows) or meta["status"] != 200 or meta["url"] != rows[0]["raw_uri"]
            or meta["start_utc"] != ORIGIN or float(meta["min_magnitude"]) != M0
            or len(rows) >= int(meta["limit"]) or len(set(r["event_id"] for r in rows)) != len(rows)):
        raise ValueError("unexpected, duplicated or capped catalog")
    return dict(raw_file=raw, url=meta["url"], coverage_end_utc=meta["end_utc"],
                captured_at_utc=meta["captured_at_utc"],
                csv_sha256=hashlib.sha256(path.read_bytes()).hexdigest())


def recent_rates(times, codes, anchors, rate, lead_hours):
    """Equal blend of the previous seven 24-hour periods and the fit rate."""
    rates = []
    for cutoff in anchors - lead_hours / 24:
        known = (times >= cutoff-7) & (times < cutoff) & (codes >= 0)
        counts = np.bincount(codes[known], minlength=len(rate))
        rates.append((counts / 7 + rate) / 2)
    return np.array(rates)


def issue(source, cells, catalog, start):
    times, lat, lon, mag = catalog
    end = etas.days_since(ORIGIN, [source["coverage_end_utc"]])[0]
    anchor = etas.days_since(ORIGIN, [start])[0]
    if not BURN < end <= anchor or np.any(times > end):
        raise ValueError("invalid catalog coverage")
    projection = etas.Projection(*np.mean(cells, axis=0)[:2])
    model = etas.fit_etas(times=times, latitudes=lat, longitudes=lon, magnitudes=mag,
                          m0=M0, fit_start=BURN, fit_end=end, projection=projection)
    forecast = model.expected_counts(anchor_days=[anchor], horizon_days=1,
                                     rectangles=[projection.cell_rectangle(*c) for c in cells])[0]
    ids = etas.cell_indices(lat, lon, cells)
    counts = np.bincount(ids[(times >= BURN) & (times < end)], minlength=len(cells))
    return dict(source=source, fit=model.summary(), cells_lat_lon_size=cells,
                start_utc=start, end_utc=format_utc(parse_utc(start) + timedelta(days=1)),
                expected=dict(etas=forecast.tolist(), cell_rate=(counts.clip(min=0.5) / (end - BURN)).tolist(),
                              uniform=[float(counts.mean() / (end - BURN))] * len(cells)))


def score(report, source, catalog):
    if parse_utc(source["coverage_end_utc"]) < parse_utc(report["end_utc"]):
        raise ValueError("forecast window still open")
    times, lat, lon, _ = catalog
    cells = report["cells_lat_lon_size"]
    start, end = etas.days_since(ORIGIN, [report["start_utc"], report["end_utc"]])
    ids = etas.cell_indices(lat, lon, cells)
    observed = np.bincount(ids[(times >= start) & (times < end)], minlength=len(cells))
    dev = {key: float(etas.daily_deviance(observed[None, :], np.array(values))[0])
           for key, values in report["expected"].items()}
    return dict(source=source, forecast=report, observed=observed.tolist(), deviance=dev)


def write_json(path, result, *, replace=False):
    """Publish complete files only. Forecasts and individual scores are write-once."""
    from tempfile import NamedTemporaryFile

    path.parent.mkdir(exist_ok=True, parents=True)
    with NamedTemporaryFile(dir=path.parent, delete=False, mode="w") as handle:
        temp = Path(handle.name)
    try:
        temp.write_text(json.dumps(result, indent=2, allow_nan=False) + "\n")
        if replace:
            temp.replace(path)
        else:
            path.hardlink_to(temp)
    finally:
        temp.unlink(missing_ok=True)


def validate_forecast(report, cells):
    start = parse_utc(report["start_utc"])
    issued = parse_utc(report["issued_utc"])
    source = report["source"]
    if (start.time() != datetime.min.time()
            or parse_utc(report["end_utc"]) != start + timedelta(days=1)
            or not parse_utc(source["coverage_end_utc"]) <= issued < start
            or parse_utc(source["captured_at_utc"]) > issued
            or report["fit"]["m0"] != M0 or report["cells_lat_lon_size"] != cells
            or report.get("mode", "live") != "live"):
        raise ValueError("incompatible forecast or invalid issue time")
    if set(report["expected"]) != {"etas", "cell_rate", "uniform"}:
        raise ValueError("missing forecast baseline")
    values = np.asarray(list(report["expected"].values()), dtype=float)
    if values.shape != (3, len(cells)) or not np.isfinite(values).all() or (values < 0).any():
        raise ValueError("invalid expected counts")


def freeze_recent(path, report, source, catalog):
    """Issue a companion baseline only from the same pre-window snapshot."""
    if source != report["source"]:
        raise ValueError("the recent baseline requires the original training snapshot")
    times, lat, lon, _ = catalog
    ids = etas.cell_indices(lat, lon, report["cells_lat_lon_size"])
    cutoff = etas.days_since(ORIGIN, [source["coverage_end_utc"]])
    rate = np.asarray(report["expected"]["cell_rate"])
    recent = recent_rates(times, ids, cutoff, rate, 0)[0]
    now = datetime.now(timezone.utc)
    if not parse_utc(report["issued_utc"]) <= now < parse_utc(report["start_utc"]):
        raise ValueError("baseline must be frozen after issue and before the forecast day")
    write_json(path.parent / "recent" / path.name, dict(
        issued_utc=format_utc(now), forecast_sha256=hashlib.sha256(path.read_bytes()).hexdigest(),
        source=source, start_utc=report["start_utc"], end_utc=report["end_utc"],
        expected=recent.tolist(), method="0.5 * (cell_rate + previous_7_day_count / 7)"))


def score_recent(path, result):
    companion = path.parent / "recent" / path.name
    if not companion.exists():
        return
    recent = json.loads(companion.read_text())
    report = result["forecast"]
    issued = parse_utc(recent["issued_utc"])
    mu = np.asarray(recent["expected"])
    y = np.asarray(result["observed"])
    if (recent["forecast_sha256"] != hashlib.sha256(path.read_bytes()).hexdigest()
            or recent["source"] != report["source"]
            or recent["start_utc"] != report["start_utc"] or recent["end_utc"] != report["end_utc"]
            or not parse_utc(report["issued_utc"]) <= issued < parse_utc(report["start_utc"])
            or mu.shape != y.shape or not np.isfinite(mu).all() or (mu < 0).any()):
        raise ValueError("invalid or unmatched recent activity forecast")
    result["recent"] = recent
    result["deviance"]["recent"] = float(etas.daily_deviance(y[None, :], mu)[0])


def reconcile(root, source, cells, catalog):
    """Score each mature UTC day once, even after missed runs or later revisions."""
    summary_path = root / "summary.json"
    if summary_path.exists():
        last = json.loads(summary_path.read_text())["coverage_end_utc"]
        if parse_utc(last) > parse_utc(source["coverage_end_utc"]):
            raise ValueError("refusing to move daily coverage backwards")
    cutoff = parse_utc(source["coverage_end_utc"]) - timedelta(hours=12)
    pending, results = [], []
    for path in sorted(root.glob("????-??-??.json")):
        report = json.loads(path.read_text())
        validate_forecast(report, cells)
        day = report["start_utc"][:10]
        if day != path.stem:
            raise ValueError(f"forecast date mismatch in {path}")
        target = root / "scores" / path.name
        if target.exists():
            result = json.loads(target.read_text())
            if result["forecast"] != report:
                raise ValueError(f"forecast changed after scoring: {day}")
        elif parse_utc(report["end_utc"]) <= cutoff:
            result = score(report, source, catalog)
            score_recent(path, result)
            write_json(target, result)
        else:
            pending.append(day)
            continue
        results.append(result)

    summary = dict(coverage_end_utc=source["coverage_end_utc"], pending=pending,
                   scored_days=len(results), events=sum(sum(r["observed"]) for r in results),
                   dates=[r["forecast"]["start_utc"][:10] for r in results])
    if results:
        summary["models"] = {
            key: dict(mean_deviance=float(np.mean([r["deviance"][key] for r in results])),
                      expected_total=sum(sum(r["forecast"]["expected"][key]) for r in results))
            for key in ("uniform", "cell_rate", "etas")
        }
    paired = [r for r in results if "recent" in r]
    if paired:
        summary["paired_recent"] = dict(
            dates=[r["forecast"]["start_utc"][:10] for r in paired],
            mean_deviance={key: float(np.mean([r["deviance"][key] for r in paired]))
                           for key in ("cell_rate", "etas", "recent")})
    write_json(root / "summary.json", summary, replace=True)
    return summary


def replay(source, cells, catalog, actual_source, actual_catalog):
    """Reconstruct tomorrow's forecast using only a snapshot captured before midnight."""
    cutoff = parse_utc(source["coverage_end_utc"])
    start = (cutoff + timedelta(days=1)).replace(hour=0, minute=0, second=0, microsecond=0)
    if not cutoff <= parse_utc(source["captured_at_utc"]) < start:
        raise ValueError("training snapshot unavailable before target day")
    if parse_utc(actual_source["coverage_end_utc"]) < start + timedelta(days=1):
        raise ValueError("forecast window still open")
    report = issue(source, cells, catalog, format_utc(start))
    report["mode"] = "retrospective"
    return score(report, actual_source, actual_catalog)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("events", type=Path)
    parser.add_argument("output", type=Path)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--score", type=Path, help="previously issued JSON")
    mode.add_argument("--daily", action="store_true", help="issue and reconcile in output directory")
    mode.add_argument("--replay", type=Path, metavar="LATER_CSV",
                      help="train on archived events and score against a later snapshot")
    args = parser.parse_args()
    source = snapshot(args.events)
    cells = [[a, b, 1.5] for a, b in _cells(1.5)]
    catalog = etas.read_catalog(args.events, magnitude_min=M0, rectangles_deg=cells, origin_utc=ORIGIN)
    now = datetime.now(timezone.utc)
    coverage = parse_utc(source["coverage_end_utc"])
    if coverage > now or parse_utc(source["captured_at_utc"]) > now:
        parser.error("future snapshot")
    if args.replay:
        actual = snapshot(args.replay)
        if parse_utc(actual["coverage_end_utc"]) > now:
            parser.error("future scoring snapshot")
        later = etas.read_catalog(args.replay, magnitude_min=M0, rectangles_deg=cells,
                                  origin_utc=ORIGIN)
        write_json(args.output, replay(source, cells, catalog, actual, later))
        print(args.output)
        return
    if args.score:
        previous = json.loads(args.score.read_text())
        validate_forecast(previous, cells)
        result = score(previous, source, catalog)
        score_recent(args.score, result)
        write_json(args.output, result)
        print(args.output)
        return
    if now - coverage > timedelta(hours=2):
        parser.error("need a fresh snapshot within two hours")
    start = (now + timedelta(days=1)).replace(hour=0, minute=0, second=0, microsecond=0)
    target = args.output / f"{start.date()}.json" if args.daily else args.output
    if not (args.daily and target.exists()):
        result = issue(source, cells, catalog, format_utc(start))
        issued = datetime.now(timezone.utc)
        if issued >= start:
            parser.error("window already started")
        result["issued_utc"] = format_utc(issued)
        validate_forecast(result, cells)
        write_json(target, result)
        print(target)
    if args.daily:
        report = json.loads(target.read_text())
        validate_forecast(report, cells)
        if source == report["source"] and not (target.parent / "recent" / target.name).exists():
            freeze_recent(target, report, source, catalog)
        print(json.dumps(reconcile(args.output, source, cells, catalog), indent=2))


if __name__ == "__main__":
    main()
