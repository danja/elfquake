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

    mae = subparsers.add_parser("pretrain-vlf-tile-mae")
    mae.add_argument("--tiles", type=Path, action="append", required=True,
                     help="tile prefix (without .npz); repeat to pool sources")
    mae.add_argument("--out", type=Path, required=True)
    mae.add_argument("--checkpoint-out", type=Path)
    mae.add_argument("--embeddings-out", type=Path)
    mae.add_argument("--train-fraction", type=float, default=0.8)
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
        mask_ratio=args.mask_ratio, epochs=args.epochs, batch_size=args.batch_size,
        learning_rate=args.learning_rate, width=args.width, depth=args.depth,
        heads=args.heads, seeds=args.seed, device=args.device, position=args.position,
    )
    print(f"device: {report['device']}  position: {args.position}  tiles: {report['tiles']}")
    print(json.dumps(report["summary"], indent=2))
    print(f"output: {args.out}")
    return 0
