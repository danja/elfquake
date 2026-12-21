"""CLI commands for VLF spectrogram tiles and label-free tile pretraining."""

from __future__ import annotations

import json
from argparse import Namespace, _SubParsersAction
from pathlib import Path


def register_vlf_tile_commands(subparsers: _SubParsersAction) -> None:
    cumiana = subparsers.add_parser("build-vlf-tiles-cumiana")
    cumiana.add_argument("--image-root", type=Path, required=True)
    cumiana.add_argument("--filename-prefix", default="last_E_VLF")
    cumiana.add_argument("--era", required=True)
    cumiana.add_argument("--era-start", default="", help="UTC; captures before it are skipped")
    cumiana.add_argument("--out-prefix", type=Path, required=True)
    cumiana.set_defaults(func=_build_cumiana)

    japan = subparsers.add_parser("build-vlf-tiles-japan")
    japan.add_argument("--cdf-root", type=Path, required=True)
    japan.add_argument("--station", default="mos")
    japan.add_argument("--max-files", type=int, default=0, help="0 means all")
    japan.add_argument("--out-prefix", type=Path, required=True)
    japan.set_defaults(func=_build_japan)

    iono = subparsers.add_parser("build-vlf-ionosphere-cumiana",
                                 help="B2: natural-noise dawn/dusk shifts and night level per UTC day")
    iono.add_argument("--image-root", type=Path, required=True)
    iono.add_argument("--filename-prefix", default="last_E_VLF")
    iono.add_argument("--era-start", default="", help="UTC; captures before it are skipped")
    iono.add_argument("--reference-end", default="",
                      help="UTC; only days before it build the dawn/dusk templates")
    iono.add_argument("--out-prefix", type=Path, required=True)
    iono.set_defaults(func=_build_ionosphere)

    mae = subparsers.add_parser("pretrain-vlf-tile-mae")
    mae.add_argument("--tiles", type=Path, action="append", required=True,
                     help="tile prefix (without .npz); repeat to pool sources")
    mae.add_argument("--out", type=Path, required=True)
    mae.add_argument("--checkpoint-out", type=Path)
    mae.add_argument("--embeddings-out", type=Path)
    mae.add_argument("--train-fraction", type=float, default=0.8)
    mae.add_argument("--train-end", default="", help="UTC; split by date instead of fraction")
    mae.add_argument("--mask-ratio", type=float, default=0.6)
    mae.add_argument("--epochs", type=int, default=40)
    mae.add_argument("--batch-size", type=int, default=64)
    mae.add_argument("--learning-rate", type=float, default=3e-4)
    mae.add_argument("--width", type=int, default=128)
    mae.add_argument("--depth", type=int, default=4)
    mae.add_argument("--heads", type=int, default=4)
    mae.add_argument("--seed", type=int, action="append")
    mae.add_argument("--device", default="auto", choices=["auto", "cpu", "cuda"])
    mae.add_argument("--position", default="learned", choices=["learned", "rope"],
                     help="learned absolute patch embeddings, or 2-D axial rotary (RoPE)")
    mae.set_defaults(func=_pretrain_mae)

    count = subparsers.add_parser("evaluate-count-target")
    count.add_argument("--labeled", type=Path, required=True)
    count.add_argument("--events", type=Path, required=True)
    count.add_argument("--out", type=Path, required=True)
    count.add_argument("--era-start", default="")
    count.add_argument("--train-fraction", type=float, default=0.8)
    count.add_argument("--target-magnitude-min", type=float, default=1.5)
    count.add_argument("--vlf-source", default="image", choices=["none", "image", "embeddings", "ionosphere"])
    count.add_argument("--embeddings", type=Path,
                       help="tile embeddings CSV (embeddings) or daily observables CSV (ionosphere)")
    count.add_argument("--embedding-components", type=int, default=8)
    count.add_argument("--shifts", type=int, default=200)
    count.add_argument("--control", action="append", choices=["hour", "trend"],
                       help="baseline nuisance terms; default hour")
    count.add_argument("--baseline", default="clustering", choices=["clustering", "etas", "clustering_etas"],
                       help="what VLF must add to: recent counts, ETAS alone, or recent counts + ETAS")
    count.add_argument("--device", default="auto", choices=["auto", "cpu", "cuda"],
                       help="device for the ETAS fit")
    count.add_argument("--holdout-start", default="", help="UTC; fixed split instead of --train-fraction")
    count.add_argument("--holdout-end", default="", help="UTC; anchors at or after it are dropped")
    count.add_argument("--target-scope", default="cell", choices=["cell", "regional"],
                       help="score each cell, or the total over all cells (log item 125)")
    count.add_argument("--residualize", action="store_true",
                       help="B1: replace VLF features with residuals after fitting hour and space weather")
    count.add_argument("--residual-drivers", default="all", choices=["hour", "all"],
                       help="hour harmonics only, or hour plus Kp, Dst and F10.7")
    count.set_defaults(func=_evaluate_count)

    pp = subparsers.add_parser("evaluate-point-process",
                               help="A4: event-level log-likelihood gain of VLF over modulated ETAS")
    pp.add_argument("--labeled", type=Path, required=True)
    pp.add_argument("--events", type=Path, required=True)
    pp.add_argument("--era-start", required=True)
    pp.add_argument("--holdout-start", default="")
    pp.add_argument("--holdout-end", default="")
    pp.add_argument("--vlf-source", default="embeddings", choices=["none", "image", "embeddings", "ionosphere"])
    pp.add_argument("--embeddings", type=Path)
    pp.add_argument("--no-residualize", action="store_true")
    pp.add_argument("--shifts", type=int, default=200)
    pp.add_argument("--device", default="auto", choices=["auto", "cpu", "cuda"])
    pp.add_argument("--out", type=Path, required=True)
    pp.set_defaults(func=_evaluate_point_process)

    etas = subparsers.add_parser("check-etas-catalog")
    etas.add_argument("--events", type=Path, required=True)
    etas.add_argument("--out", type=Path, required=True)
    etas.add_argument("--magnitude-min", type=float, default=1.5)
    etas.add_argument("--origin", default="2026-06-29T00:00:00Z")
    etas.add_argument("--burn-in-days", type=float, default=14.0)
    etas.add_argument("--fit-end", required=True)
    etas.add_argument("--test-end", required=True)
    etas.add_argument("--cell-degrees", type=float, default=1.5)
    etas.add_argument("--device", default="auto", choices=["auto", "cpu", "cuda"])
    etas.set_defaults(func=_check_etas)


def _build_cumiana(args: Namespace) -> int:
    from elfquake.features.vlf_tiles import build_cumiana_tiles

    paths = sorted(args.image_root.rglob(f"{args.filename_prefix}_*.jpg"))
    result = build_cumiana_tiles(
        image_paths=paths, out_prefix=args.out_prefix, era=args.era, era_start_utc=args.era_start
    )
    print(json.dumps(result))
    return 0


def _build_japan(args: Namespace) -> int:
    from elfquake.features.vlf_tiles import build_japan_tiles

    paths = sorted(args.cdf_root.glob(f"isee_vlf_{args.station}_*.cdf"))
    if args.max_files > 0:
        paths = paths[-args.max_files:]
    result = build_japan_tiles(cdf_paths=paths, out_prefix=args.out_prefix, station=args.station)
    print(json.dumps(result))
    return 0


def _pretrain_mae(args: Namespace) -> int:
    from elfquake.models.vlf_tile_mae import pretrain_vlf_tile_mae

    report = pretrain_vlf_tile_mae(
        tile_prefixes=args.tiles, out_path=args.out, checkpoint_out=args.checkpoint_out,
        embeddings_out=args.embeddings_out, train_fraction=args.train_fraction,
        train_end_utc=args.train_end,
        mask_ratio=args.mask_ratio, epochs=args.epochs, batch_size=args.batch_size,
        learning_rate=args.learning_rate, width=args.width, depth=args.depth,
        heads=args.heads, seeds=args.seed, device=args.device, position=args.position,
    )
    print(f"device: {report['device']}  position: {args.position}  tiles: {report['tiles']}")
    print(json.dumps(report["summary"], indent=2))
    print(f"output: {args.out}")
    return 0


def _evaluate_count(args: Namespace) -> int:
    from elfquake.models.count_target import evaluate_count_target

    report = evaluate_count_target(
        labeled_csv=args.labeled, events_csv=args.events, out_path=args.out,
        era_start_utc=args.era_start, train_fraction=args.train_fraction,
        target_magnitude_min=args.target_magnitude_min, vlf_source=args.vlf_source,
        embeddings_csv=args.embeddings, embedding_components=args.embedding_components,
        shifts=args.shifts, controls=tuple(args.control) if args.control else ("hour",),
        baseline=args.baseline, etas_device=args.device, residualize=args.residualize,
        residual_drivers=args.residual_drivers,
        holdout_start_utc=args.holdout_start, holdout_end_utc=args.holdout_end,
        target_scope=args.target_scope,
    )
    evidence = report["evidence"]
    print(
        f"evidence: held-out count changes {evidence['holdout_count_changes']}, "
        f"binary transitions {evidence['holdout_binary_transitions']}, "
        f"events {evidence['holdout_events_in_cells']} in {evidence['holdout_cells_with_events']} cells"
    )
    print(f"controls: {report['controls']}  vlf: {args.vlf_source} ({len(report['vlf_features'])} features)")
    if report.get("etas"):
        etas = report["etas"]
        print(f"etas: branching {etas['branching_ratio']}  background {etas['background_fraction']}  "
              f"params {etas['parameters']}")
    print(f"baseline comparison: {report['baseline_comparison']}")
    print(f"deviance ({report['baseline']}): {report['deviance']}")
    if report.get("vlf_residualized"):
        residual = report["vlf_residualized"]
        print(f"residualized on {residual['drivers']}")
        print(f"  driver R2 train   {residual['driver_r2_train']}")
        print(f"  driver R2 holdout {residual['driver_r2_holdout']}")
    print(f"vlf increment: {report['vlf_increment']}")
    print(f"null any-offset: {report['vlf_null_any_offset']}")
    print(f"null day-aligned: {report['vlf_null_day_aligned']}")
    print(f"output: {args.out}")
    return 0


def _check_etas(args: Namespace) -> int:
    from elfquake.models.etas import catalog_check
    from elfquake.models.real_transfer_trial import _cells

    cells = [(lat, lon, args.cell_degrees) for lat, lon in _cells(args.cell_degrees)]
    report = catalog_check(
        events_csv=args.events, cells_deg=cells, magnitude_min=args.magnitude_min,
        origin_utc=args.origin, burn_in_days=args.burn_in_days, fit_end_utc=args.fit_end,
        test_end_utc=args.test_end, device=args.device,
    )
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print(f"test: {report['test_days']} days, {report['test_events']} events, "
          f"{report['test_cell_days_with_events']} cell-days with events")
    print(f"deviance: {report['deviance']}")
    print(f"etas gain per cell-day: {report['etas_gain_per_cell_day']}")
    print(f"mean daily total: {report['mean_daily_total']}")
    print(f"etas: {report['etas']['parameters']}  branching {report['etas']['branching_ratio']}")
    print(f"output: {args.out}")
    return 0


def _build_ionosphere(args: Namespace) -> int:
    from elfquake.features.vlf_ionosphere import (
        build_band_series, daily_observables, write_daily, write_series,
    )

    paths = sorted(args.image_root.rglob(f"{args.filename_prefix}_*.jpg"))
    times, series = build_band_series(image_paths=paths, era_start_utc=args.era_start)
    rows = daily_observables(times, series, reference_end_utc=args.reference_end)
    series_path = args.out_prefix.with_name(args.out_prefix.name + ".band_series.csv")
    daily_path = args.out_prefix.with_name(args.out_prefix.name + ".daily.csv")
    write_series(times, series, series_path)
    write_daily(rows, daily_path)
    ok = sum(1 for row in rows if row.get("status") == "ok")
    print(f"captures: {len(paths)}  40-s bins: {len(times)}  day-band rows: {len(rows)} ({ok} ok)")
    print(f"output: {series_path}\noutput: {daily_path}")
    return 0


def _evaluate_point_process(args: Namespace) -> int:
    from elfquake.models.point_process import evaluate_point_process

    report = evaluate_point_process(
        labeled_csv=args.labeled, events_csv=args.events, out_path=args.out,
        era_start_utc=args.era_start, holdout_start_utc=args.holdout_start,
        holdout_end_utc=args.holdout_end, vlf_source=args.vlf_source,
        embeddings_csv=args.embeddings, residualize=not args.no_residualize,
        shifts=args.shifts, device=args.device,
    )
    print(f"events: train {report['train_events']}  held out {report['holdout_events']}"
          f"  (holdout {report['holdout_start_utc']} to {report['holdout_end_utc']})")
    print(f"baseline (ETAS + level + hour) held-out LL/event: {report['baseline_holdout_ll_per_event']}")
    if "vlf_increment_nats_per_event" in report:
        print(f"vlf increment: {report['vlf_increment_nats_per_event']} nats/event")
        print(f"null any-offset: {report['vlf_null_any_offset']}")
        print(f"null day-aligned: {report['vlf_null_day_aligned']}")
    print(f"output: {args.out}")
    return 0
