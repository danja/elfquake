"""Masked-patch pretraining of a VLF spectrogram encoder (option C4).

Trains a small transformer to reconstruct masked 8x8 patches of the fixed-grid
tiles from `elfquake.features.vlf_tiles`. No earthquake labels are used; the
point is an encoder whose embeddings can later replace the 16 summary
statistics, scored by a small downstream model on held-out data.

Two checks make a reconstruction loss readable:

* **Baselines on identical masks.** The held-out loss is reported beside
  `zero` (the per-source, per-frequency training mean after normalization) and
  `row_mean` (each frequency row's mean over the visible pixels of the same
  tile). A model that does not beat `row_mean` has learned nothing that a
  per-tile spectrum average does not already give.
* **A diurnal probe.** Ridge regression from embeddings to the sine and cosine
  of the UTC hour, fitted on training tiles and scored on held-out tiles,
  against the same probe on per-frequency tile means. Ionospheric VLF is
  strongly diurnal, so an encoder that cannot recover the hour is not
  representing the signal. Passing the probe says nothing about earthquakes.

Splits are by time within each source: the latest `1 - train_fraction` of each
source's tiles is held out, with a gap so no held-out tile overlaps a
training tile in time.
"""

from __future__ import annotations

import csv
import json
import math
import time
from datetime import datetime, timezone
from pathlib import Path

import numpy as np

from elfquake.features.vlf_credits import tile_credits
from elfquake.features.vlf_tiles import TILE_FREQ_BINS, TILE_TIME_BINS, load_tiles
from elfquake.models.torch_device import describe_device, select_device

PATCH = 8


def pretrain_vlf_tile_mae(
    *,
    tile_prefixes: list[Path],
    out_path: Path,
    checkpoint_out: Path | None = None,
    embeddings_out: Path | None = None,
    train_fraction: float = 0.8,
    train_end_utc: str = "",
    mask_ratio: float = 0.6,
    epochs: int = 40,
    batch_size: int = 64,
    learning_rate: float = 3e-4,
    width: int = 128,
    depth: int = 4,
    heads: int = 4,
    seeds: list[int] | None = None,
    device: str = "auto",
    position: str = "learned",
) -> dict[str, object]:
    import torch

    seeds = seeds or [42]
    run_device = select_device(device)
    tiles, index = _load_all(tile_prefixes)
    train_ids, holdout_ids = _time_split(index, train_fraction, train_end_utc)
    if len(train_ids) < 8 or len(holdout_ids) < 2:
        raise ValueError(
            f"too few tiles for a split: {len(train_ids)} train, {len(holdout_ids)} held out"
        )
    normalized, valid, stats = _normalize_per_source(tiles, index, train_ids)
    hours = np.array([_utc_hour(row["start_utc"], row["end_utc"]) for row in index])

    started = time.time()
    runs = []
    first_state = None  # checkpoint and embeddings come from the first seed
    for seed in seeds:
        torch.manual_seed(seed)
        np.random.seed(seed)
        model = TileMaskedEncoder(width=width, depth=depth, heads=heads, position=position).to(run_device)
        history = _train(
            model, normalized, valid, train_ids,
            mask_ratio=mask_ratio, epochs=epochs, batch_size=batch_size,
            learning_rate=learning_rate, device=run_device, seed=seed,
        )
        holdout = _evaluate_holdout(
            model, normalized, valid, holdout_ids,
            mask_ratio=mask_ratio, device=run_device, seed=seed,
        )
        by_source = {}
        for source in sorted({index[i]["source"] for i in holdout_ids}):
            ids = np.array([i for i in holdout_ids if index[i]["source"] == source], dtype=np.int64)
            if len(ids) >= 2:
                by_source[source] = _evaluate_holdout(
                    model, normalized, valid, ids,
                    mask_ratio=mask_ratio, device=run_device, seed=seed,
                )
        holdout["by_source"] = by_source
        embeddings, row_embeddings = _embed(model, normalized, valid, device=run_device)
        probe = _diurnal_probe(embeddings, normalized, valid, hours, train_ids, holdout_ids)
        probe["freq_row_embedding_r2"] = _ridge_r2(
            row_embeddings, _hour_target(hours), train_ids, holdout_ids, alpha=10.0
        )
        # Per source: UTC hour means a different local time at each station, so
        # a probe pooled across stations is confounded by longitude.
        probe["by_source"] = {}
        for source in sorted({row["source"] for row in index}):
            tr = np.array([i for i in train_ids if index[i]["source"] == source], dtype=np.int64)
            ho = np.array([i for i in holdout_ids if index[i]["source"] == source], dtype=np.int64)
            if len(tr) < 8 or len(ho) < 4:
                continue
            per = _diurnal_probe(embeddings, normalized, valid, hours, tr, ho)
            per["freq_row_embedding_r2"] = _ridge_r2(row_embeddings, _hour_target(hours), tr, ho, alpha=10.0)
            probe["by_source"][source] = per
        runs.append({"seed": seed, "final_train_loss": history[-1], "holdout": holdout, "diurnal_probe": probe})
        if first_state is None:
            first_state = (model, row_embeddings)

    credits = tile_credits(index)
    report = {
        "data_credits": credits,
        "schema": "elfquake.vlf_tile_mae.v1",
        "generated_at_utc": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "device": describe_device(run_device),
        "tile_prefixes": [str(prefix) for prefix in tile_prefixes],
        "tile_shape": [TILE_FREQ_BINS, TILE_TIME_BINS],
        "patch": PATCH,
        "tiles": {"total": len(index), "train": len(train_ids), "holdout": len(holdout_ids)},
        "tiles_by_source": _count_by_source(index, train_ids, holdout_ids),
        "normalization": stats,
        "config": {
            "train_fraction": train_fraction, "train_end_utc": train_end_utc, "mask_ratio": mask_ratio, "epochs": epochs,
            "batch_size": batch_size, "learning_rate": learning_rate,
            "width": width, "depth": depth, "heads": heads, "position": position,
        },
        "seeds": seeds,
        "runs": runs,
        "summary": _summarize(runs),
        "elapsed_seconds": round(time.time() - started, 1),
        "note": "Label-free. Neither loss nor probe is evidence about earthquakes.",
    }
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")

    model, embeddings = first_state
    if checkpoint_out is not None:
        checkpoint_out.parent.mkdir(parents=True, exist_ok=True)
        torch.save({
            "state_dict": model.state_dict(),
            "data_credits": credits,
            "config": report["config"],
            "normalization": stats,
            "seed": seeds[0],
        }, checkpoint_out)
    if embeddings_out is not None:
        _write_embeddings(embeddings_out, embeddings, index, set(holdout_ids.tolist()))
    return report


POSITION_MODES = ("learned", "rope")
# Rotary base. The patch grid is 8 x 8, so the standard 10,000 would leave most
# rotary pairs nearly still across it; 100 spreads the wavelengths over 1-100
# patches.
ROPE_BASE = 100.0


def _build_model_class():
    import torch
    from torch import nn
    from torch.nn import functional as F

    class RopeBlock(nn.Module):
        """Pre-norm transformer block whose attention rotates q and k (RoPE)."""

        def __init__(self, width: int, heads: int) -> None:
            super().__init__()
            self.heads = heads
            self.norm1 = nn.LayerNorm(width)
            self.qkv = nn.Linear(width, width * 3)
            self.proj = nn.Linear(width, width)
            self.norm2 = nn.LayerNorm(width)
            self.mlp = nn.Sequential(nn.Linear(width, width * 4), nn.GELU(), nn.Linear(width * 4, width))

        def forward(self, x, cos, sin):
            batch, tokens, width = x.shape
            qkv = self.qkv(self.norm1(x)).reshape(batch, tokens, 3, self.heads, width // self.heads)
            q, k, v = qkv.permute(2, 0, 3, 1, 4)
            q, k = _apply_axial_rope(q, cos, sin), _apply_axial_rope(k, cos, sin)
            attended = F.scaled_dot_product_attention(q, k, v)
            x = x + self.proj(attended.transpose(1, 2).reshape(batch, tokens, width))
            return x + self.mlp(self.norm2(x))

    class TileMaskedEncoderImpl(nn.Module):
        def __init__(self, *, width: int, depth: int, heads: int, position: str = "learned") -> None:
            super().__init__()
            if position not in POSITION_MODES:
                raise ValueError(f"position must be one of {POSITION_MODES}, not {position!r}")
            self.position_mode = position
            fp, tp = TILE_FREQ_BINS // PATCH, TILE_TIME_BINS // PATCH
            patches = fp * tp
            patch_dim = PATCH * PATCH
            # Input carries values and a validity mask per pixel.
            self.embed = nn.Linear(patch_dim * 2, width)
            self.mask_token = nn.Parameter(torch.zeros(1, 1, width))
            if position == "learned":
                self.position = nn.Parameter(torch.zeros(1, patches, width))
                nn.init.trunc_normal_(self.position, std=0.02)
                layer = nn.TransformerEncoderLayer(
                    d_model=width, nhead=heads, dim_feedforward=width * 4,
                    dropout=0.0, batch_first=True, norm_first=True,
                )
                self.encoder = nn.TransformerEncoder(layer, num_layers=depth, enable_nested_tensor=False)
            else:
                head_dim = width // heads
                if width % heads or head_dim % 4:
                    raise ValueError("rope needs width/heads divisible by 4 (two axes, paired dims)")
                cos, sin = _axial_rope_tables(fp, tp, head_dim)
                self.register_buffer("rope_cos", cos, persistent=False)
                self.register_buffer("rope_sin", sin, persistent=False)
                self.blocks = nn.ModuleList(RopeBlock(width, heads) for _ in range(depth))
            self.norm = nn.LayerNorm(width)
            self.head = nn.Linear(width, patch_dim)

        def forward(self, values, valid, patch_mask=None):
            tokens = self.embed(torch.cat([_patchify(values), _patchify(valid)], dim=-1))
            if patch_mask is not None:
                tokens = torch.where(patch_mask[..., None], self.mask_token.expand_as(tokens), tokens)
            if self.position_mode == "learned":
                hidden = self.encoder(tokens + self.position)
            else:
                hidden = tokens
                for block in self.blocks:
                    hidden = block(hidden, self.rope_cos, self.rope_sin)
            hidden = self.norm(hidden)
            return self.head(hidden), hidden

    return TileMaskedEncoderImpl


def TileMaskedEncoder(*, width: int, depth: int, heads: int, position: str = "learned"):
    return _build_model_class()(width=width, depth=depth, heads=heads, position=position)


def _axial_rope_tables(freq_patches: int, time_patches: int, head_dim: int):
    """cos/sin tables of shape (tokens, head_dim // 2) for 2-D axial RoPE.

    The first half of each head rotates with the patch's frequency index and
    the second half with its time index, so attention scores depend on the
    relative offset along each axis rather than on absolute slot. Token order
    matches `_patchify`: token = freq_index * time_patches + time_index.
    """
    import torch

    axis_dim = head_dim // 2
    inverse = ROPE_BASE ** (-torch.arange(0, axis_dim, 2, dtype=torch.float32) / axis_dim)
    token = torch.arange(freq_patches * time_patches)
    freq_angles = (token // time_patches).float()[:, None] * inverse[None, :]
    time_angles = (token % time_patches).float()[:, None] * inverse[None, :]
    angles = torch.cat([freq_angles, time_angles], dim=1)
    return angles.cos(), angles.sin()


def _apply_axial_rope(x, cos, sin):
    """Rotate (batch, heads, tokens, head_dim) by the axial tables."""
    import torch

    half = x.shape[-1] // 2
    out = []
    for axis, (start, stop) in enumerate(((0, half), (half, 2 * half))):
        part = x[..., start:stop]
        pairs = part.shape[-1] // 2
        a, b = part[..., :pairs], part[..., pairs:]
        c = cos[:, axis * pairs:(axis + 1) * pairs]
        s = sin[:, axis * pairs:(axis + 1) * pairs]
        out.extend([a * c - b * s, a * s + b * c])
    return torch.cat(out, dim=-1)


def _patchify(x):
    batch = x.shape[0]
    fp, tp = TILE_FREQ_BINS // PATCH, TILE_TIME_BINS // PATCH
    x = x.reshape(batch, fp, PATCH, tp, PATCH).permute(0, 1, 3, 2, 4)
    return x.reshape(batch, fp * tp, PATCH * PATCH)


def _random_patch_mask(batch: int, ratio: float, generator, device):
    import torch

    patches = (TILE_FREQ_BINS // PATCH) * (TILE_TIME_BINS // PATCH)
    count = max(1, int(round(patches * ratio)))
    scores = torch.rand(batch, patches, generator=generator, device="cpu")
    chosen = scores.argsort(dim=1)[:, :count]
    mask = torch.zeros(batch, patches, dtype=torch.bool)
    mask.scatter_(1, chosen, True)
    return mask.to(device)


def _masked_loss(prediction, target_values, target_valid, patch_mask):
    target = _patchify(target_values)
    weight = _patchify(target_valid) * patch_mask[..., None]
    return ((prediction - target) ** 2 * weight).sum() / weight.sum().clamp_min(1.0)


def _train(model, values, valid, train_ids, *, mask_ratio, epochs, batch_size,
           learning_rate, device, seed):
    import torch

    x = torch.from_numpy(values[train_ids]).to(device)
    m = torch.from_numpy(valid[train_ids]).to(device)
    optimizer = torch.optim.AdamW(model.parameters(), lr=learning_rate, weight_decay=0.05)
    steps_per_epoch = max(1, math.ceil(len(train_ids) / batch_size))
    scheduler = torch.optim.lr_scheduler.OneCycleLR(
        optimizer, max_lr=learning_rate, total_steps=epochs * steps_per_epoch
    )
    generator = torch.Generator().manual_seed(seed)
    history = []
    model.train()
    for _ in range(epochs):
        order = torch.randperm(len(train_ids), generator=generator).to(device)
        total, batches = 0.0, 0
        for start in range(0, len(train_ids), batch_size):
            batch = order[start:start + batch_size]
            patch_mask = _random_patch_mask(len(batch), mask_ratio, generator, device)
            prediction, _ = model(x[batch] * m[batch], m[batch], patch_mask)
            loss = _masked_loss(prediction, x[batch], m[batch], patch_mask)
            optimizer.zero_grad(set_to_none=True)
            loss.backward()
            torch.nn.utils.clip_grad_norm_(model.parameters(), 1.0)
            optimizer.step()
            scheduler.step()
            total += float(loss.detach())
            batches += 1
        history.append(round(total / max(1, batches), 6))
    return history


def _evaluate_holdout(model, values, valid, holdout_ids, *, mask_ratio, device, seed):
    """Held-out masked MSE for the model and two baselines on identical masks."""
    import torch

    x = torch.from_numpy(values[holdout_ids]).to(device)
    m = torch.from_numpy(valid[holdout_ids]).to(device)
    generator = torch.Generator().manual_seed(10_000 + seed)
    patch_mask = _random_patch_mask(len(holdout_ids), mask_ratio, generator, device)
    model.eval()
    with torch.no_grad():
        prediction, _ = model(x * m, m, patch_mask)
        model_loss = float(_masked_loss(prediction, x, m, patch_mask))
        zero_loss = float(_masked_loss(torch.zeros_like(prediction), x, m, patch_mask))
        row_mean = _row_mean_fill(x, m, patch_mask)
        row_loss = float(_masked_loss(_patchify(row_mean), x, m, patch_mask))
        interpolated = _time_interpolation_fill(x, m, patch_mask)
        interp_loss = float(_masked_loss(_patchify(interpolated), x, m, patch_mask))
        freq_interpolated = _time_interpolation_fill(x, m, patch_mask, axis="frequency")
        freq_loss = float(_masked_loss(_patchify(freq_interpolated), x, m, patch_mask))
        both = 0.5 * (interpolated + freq_interpolated)
        both_loss = float(_masked_loss(_patchify(both), x, m, patch_mask))
        best_cheap = min(row_loss, interp_loss, freq_loss, both_loss)
    return {
        "model_mse": round(model_loss, 6),
        "zero_mse": round(zero_loss, 6),
        "row_mean_mse": round(row_loss, 6),
        "time_interp_mse": round(interp_loss, 6),
        "freq_interp_mse": round(freq_loss, 6),
        "time_freq_interp_mse": round(both_loss, 6),
        "best_cheap_mse": round(best_cheap, 6),
        "skill_vs_best_cheap": round(1.0 - model_loss / best_cheap, 4) if best_cheap > 0 else None,
        "skill_vs_row_mean": round(1.0 - model_loss / row_loss, 4) if row_loss > 0 else None,
        "skill_vs_time_interp": round(1.0 - model_loss / interp_loss, 4) if interp_loss > 0 else None,
    }


def _row_mean_fill(x, m, patch_mask):
    """Each frequency row's mean over the tile's visible, valid pixels."""
    import torch

    fp, tp = TILE_FREQ_BINS // PATCH, TILE_TIME_BINS // PATCH
    pixel_mask = patch_mask.reshape(-1, fp, tp)
    pixel_mask = pixel_mask.repeat_interleave(PATCH, dim=1).repeat_interleave(PATCH, dim=2)
    visible = m * (~pixel_mask).float()
    sums = (x * visible).sum(dim=2, keepdim=True)
    counts = visible.sum(dim=2, keepdim=True)
    means = torch.where(counts > 0, sums / counts.clamp_min(1.0), torch.zeros_like(sums))
    return means.expand_as(x)


def _time_interpolation_fill(x, m, patch_mask, axis: str = "time"):
    """Linear interpolation from visible pixels, along time rows or frequency columns.

    Cheap baselines for a model with a relative-position bias: an encoder that
    only interpolates its neighbours will not beat both. Broadband impulses
    (sferics) light a whole time column, which frequency interpolation exploits.
    """
    import torch

    fp, tp = TILE_FREQ_BINS // PATCH, TILE_TIME_BINS // PATCH
    pixel_mask = patch_mask.reshape(-1, fp, tp)
    pixel_mask = pixel_mask.repeat_interleave(PATCH, dim=1).repeat_interleave(PATCH, dim=2)
    visible = ((m > 0) & ~pixel_mask).cpu().numpy()
    values = x.cpu().numpy()
    if axis == "frequency":
        visible, values = visible.transpose(0, 2, 1), values.transpose(0, 2, 1)
    filled = np.zeros_like(values)
    columns = np.arange(values.shape[2])
    for tile in range(values.shape[0]):
        for row in range(values.shape[1]):
            keep = visible[tile, row]
            if keep.any():
                filled[tile, row] = np.interp(columns, columns[keep], values[tile, row, keep])
    if axis == "frequency":
        filled = filled.transpose(0, 2, 1)
    return torch.from_numpy(np.ascontiguousarray(filled)).to(x.device)


def _embed(model, values, valid, *, device, batch_size: int = 256) -> np.ndarray:
    import torch

    model.eval()
    out, rows = [], []
    with torch.no_grad():
        for start in range(0, values.shape[0], batch_size):
            x = torch.from_numpy(values[start:start + batch_size]).to(device)
            m = torch.from_numpy(valid[start:start + batch_size]).to(device)
            _, hidden = model(x * m, m, None)
            out.append(hidden.mean(dim=1).cpu().numpy())
            # Pool over time only: one vector per frequency row of patches.
            fp, tp = TILE_FREQ_BINS // PATCH, TILE_TIME_BINS // PATCH
            rows.append(hidden.reshape(hidden.shape[0], fp, tp, -1).mean(dim=2).flatten(1).cpu().numpy())
    return np.concatenate(out, axis=0), np.concatenate(rows, axis=0)


def _diurnal_probe(embeddings, values, valid, hours, train_ids, holdout_ids, alpha: float = 1.0):
    """Held-out R^2 for (sin, cos) of UTC hour: embeddings vs tile spectra."""
    target = _hour_target(hours)
    counts = valid.sum(axis=2)
    spectra = np.where(counts > 0, (values * valid).sum(axis=2) / np.maximum(counts, 1), 0.0)
    return {
        "embedding_r2": _ridge_r2(embeddings, target, train_ids, holdout_ids, alpha),
        "tile_spectrum_r2": _ridge_r2(spectra, target, train_ids, holdout_ids, alpha),
    }


def _hour_target(hours):
    return np.stack([np.sin(2 * np.pi * hours / 24.0), np.cos(2 * np.pi * hours / 24.0)], axis=1)


def _ridge_r2(features, target, train_ids, holdout_ids, alpha):
    mean = features[train_ids].mean(axis=0)
    scale = features[train_ids].std(axis=0) + 1e-6
    a = (features[train_ids] - mean) / scale
    b = (features[holdout_ids] - mean) / scale
    a = np.hstack([a, np.ones((a.shape[0], 1))])
    b = np.hstack([b, np.ones((b.shape[0], 1))])
    weights = np.linalg.solve(a.T @ a + alpha * np.eye(a.shape[1]), a.T @ target[train_ids])
    prediction = b @ weights
    truth = target[holdout_ids]
    residual = ((truth - prediction) ** 2).sum()
    total = ((truth - truth.mean(axis=0)) ** 2).sum()
    return round(float(1.0 - residual / total), 4) if total > 0 else None


def _load_all(prefixes: list[Path]):
    tiles, index = [], []
    for prefix in prefixes:
        block, rows = load_tiles(prefix)
        tiles.append(block)
        index.extend(rows)
    return np.concatenate(tiles, axis=0), index


def _time_split(index, train_fraction, train_end_utc=""):
    """Per source: earliest tiles train, latest held out, no overlap in time.

    With `train_end_utc`, the split is by date instead: tiles ending at or before
    it train, tiles starting at or after it are held out (pre-registration).
    """
    if train_end_utc:
        train = [i for i, row in enumerate(index) if row["end_utc"] <= train_end_utc]
        holdout = [i for i, row in enumerate(index) if row["start_utc"] >= train_end_utc]
        return np.array(train, dtype=np.int64), np.array(holdout, dtype=np.int64)
    train, holdout = [], []
    sources = sorted({row["source"] for row in index})
    for source in sources:
        ids = sorted(
            (i for i, row in enumerate(index) if row["source"] == source),
            key=lambda i: index[i]["start_utc"],
        )
        cut = int(len(ids) * train_fraction)
        train_part = ids[:cut]
        if not train_part:
            holdout.extend(ids)
            continue
        boundary = max(index[i]["end_utc"] for i in train_part)
        train.extend(train_part)
        holdout.extend(i for i in ids[cut:] if index[i]["start_utc"] >= boundary)
    return np.array(sorted(train), dtype=np.int64), np.array(sorted(holdout), dtype=np.int64)


def _normalize_per_source(tiles, index, train_ids):
    """Z-score each source per frequency bin, from that source's training tiles."""
    values = np.zeros_like(tiles, dtype=np.float32)
    valid = np.isfinite(tiles).astype(np.float32)
    train_set = set(train_ids.tolist())
    stats = {}
    for source in sorted({row["source"] for row in index}):
        ids = np.array([i for i, row in enumerate(index) if row["source"] == source])
        fit = np.array([i for i in ids if i in train_set]) if any(i in train_set for i in ids) else ids
        block = tiles[fit]
        with np.errstate(invalid="ignore"):
            mean = np.nanmean(block, axis=(0, 2))
            std = np.nanstd(block, axis=(0, 2))
        mean = np.nan_to_num(mean, nan=0.0)
        std = np.where(np.isfinite(std) & (std > 1e-3), std, 1.0)
        values[ids] = np.nan_to_num((tiles[ids] - mean[None, :, None]) / std[None, :, None], nan=0.0)
        stats[source] = {
            "fit_tiles": int(len(fit)),
            "mean_db_range": [round(float(mean.min()), 2), round(float(mean.max()), 2)],
            "std_db_median": round(float(np.median(std)), 3),
        }
    return values, valid, stats


def _utc_hour(start_utc: str, end_utc: str) -> float:
    start = datetime.strptime(start_utc, "%Y-%m-%dT%H:%M:%SZ")
    end = datetime.strptime(end_utc, "%Y-%m-%dT%H:%M:%SZ")
    middle = start + (end - start) / 2
    return middle.hour + middle.minute / 60.0 + middle.second / 3600.0


def _count_by_source(index, train_ids, holdout_ids):
    out: dict[str, dict[str, int]] = {}
    for label, ids in (("train", train_ids), ("holdout", holdout_ids)):
        for i in ids:
            source = index[i]["source"]
            out.setdefault(source, {"train": 0, "holdout": 0})[label] += 1
    return out


def _summarize(runs):
    def stat(values):
        values = [v for v in values if v is not None]
        if not values:
            return None
        array = np.array(values, dtype=float)
        half = 1.96 * array.std(ddof=1) / math.sqrt(len(array)) if len(array) > 1 else None
        return {
            "mean": round(float(array.mean()), 6),
            "min": round(float(array.min()), 6),
            "max": round(float(array.max()), 6),
            "ci95_half_width": round(float(half), 6) if half is not None else None,
        }

    return {
        "model_mse": stat([run["holdout"]["model_mse"] for run in runs]),
        "row_mean_mse": stat([run["holdout"]["row_mean_mse"] for run in runs]),
        "zero_mse": stat([run["holdout"]["zero_mse"] for run in runs]),
        "time_interp_mse": stat([run["holdout"]["time_interp_mse"] for run in runs]),
        "freq_interp_mse": stat([run["holdout"]["freq_interp_mse"] for run in runs]),
        "time_freq_interp_mse": stat([run["holdout"]["time_freq_interp_mse"] for run in runs]),
        "skill_vs_best_cheap": stat([run["holdout"]["skill_vs_best_cheap"] for run in runs]),
        "skill_vs_row_mean": stat([run["holdout"]["skill_vs_row_mean"] for run in runs]),
        "skill_vs_time_interp": stat([run["holdout"]["skill_vs_time_interp"] for run in runs]),
        "embedding_r2": stat([run["diurnal_probe"]["embedding_r2"] for run in runs]),
        "freq_row_embedding_r2": stat([run["diurnal_probe"]["freq_row_embedding_r2"] for run in runs]),
        "tile_spectrum_r2": stat([run["diurnal_probe"]["tile_spectrum_r2"] for run in runs]),
        "diurnal_probe_by_source": {
            source: {
                key: stat([run["diurnal_probe"]["by_source"][source][key] for run in runs])
                for key in ("embedding_r2", "freq_row_embedding_r2", "tile_spectrum_r2")
            }
            for source in runs[0]["diurnal_probe"].get("by_source", {})
        },
        "skill_vs_best_cheap_by_source": {
            source: stat([run["holdout"]["by_source"][source]["skill_vs_best_cheap"] for run in runs])
            for source in runs[0]["holdout"].get("by_source", {})
        },
    }


def _write_embeddings(path: Path, embeddings: np.ndarray, index, holdout: set[int]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fields = ["tile_index", "source", "station", "era", "start_utc", "end_utc", "split"]
    # Time-pooled, one block per frequency row of patches (log item 117).
    credit = " ".join(tile_credits(index))
    if credit:
        fields.append("encoder_data_credit")
    fields += [f"vlf_tile_emb_{i:04d}" for i in range(embeddings.shape[1])]
    with path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.writer(handle, lineterminator="\n")
        writer.writerow(fields)
        for i, row in enumerate(index):
            writer.writerow(
                [i, row["source"], row["station"], row["era"], row["start_utc"], row["end_utc"],
                 "holdout" if i in holdout else "train"]
                + ([credit] if credit else [])
                + [f"{value:.6g}" for value in embeddings[i]]
            )
