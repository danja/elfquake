"""Run-time device selection. Every model path must also run on CPU."""

from __future__ import annotations


def select_device(requested: str = "auto") -> "torch.device":  # noqa: F821
    """Return `cuda` when requested or available under `auto`, else `cpu`.

    An explicit `cuda` request on a machine without CUDA is an error rather
    than a silent CPU fallback, so a report never mislabels where it ran.
    """
    import torch

    if requested not in {"auto", "cpu", "cuda"}:
        raise ValueError(f"device must be auto, cpu or cuda, not {requested!r}")
    if requested == "cpu":
        return torch.device("cpu")
    if torch.cuda.is_available():
        return torch.device("cuda")
    if requested == "cuda":
        raise RuntimeError("device 'cuda' requested but torch.cuda.is_available() is False")
    return torch.device("cpu")


def describe_device(device: "torch.device") -> str:  # noqa: F821
    import torch

    if device.type == "cuda":
        return f"cuda:{torch.cuda.get_device_name(device)}"
    return "cpu"
