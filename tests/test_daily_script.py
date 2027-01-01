"""The daily run must survive a full GPU and a fault in one series."""
import os
import shutil
import subprocess
from pathlib import Path

import pytest

SCRIPT = Path("scripts/seismic-cycle.sh").resolve()
PYTHON = """#!/usr/bin/env bash
echo "$2 ${CUDA_VISIBLE_DEVICES-gpu}" >> calls
[[ $2 != elfquake.models.seismic_cycle ]] || [[ $WORKS == *"${CUDA_VISIBLE_DEVICES-gpu}"* && $WORKS != none ]]
"""


def run(tmp_path, works, etas="exit 0"):
    (tmp_path / "scripts").mkdir()
    shutil.copy(SCRIPT, tmp_path / "scripts")
    for name, text in (("python", PYTHON),
                       ("scripts/etas-live-cycle.sh", f"#!/usr/bin/env bash\necho etas >> calls\n{etas}\n")):
        (tmp_path / name).write_text(text)
        (tmp_path / name).chmod(0o755)
    env = {k: v for k, v in os.environ.items() if k != "CUDA_VISIBLE_DEVICES"}
    done = subprocess.run(["scripts/seismic-cycle.sh"], cwd=tmp_path, capture_output=True, text=True,
                          env={**env, "PYTHON_BIN": str(tmp_path / "python"), "WORKS": works})
    return done.returncode, (tmp_path / "calls").read_text().splitlines()[2:]


NATIONAL, STAMP = "elfquake.models.seismic_cycle", "elfquake.forecast_ledger gpu"


@pytest.mark.parametrize("works, etas, code, calls", [
    ("gpu", "exit 0", 0, [f"{NATIONAL} gpu", "etas", STAMP]),
    ("cpu", "exit 0", 0, [f"{NATIONAL} gpu", f"{NATIONAL} ", "etas", STAMP]),
    ("none", "exit 0", 1, [f"{NATIONAL} gpu", f"{NATIONAL} ", "etas", STAMP]),
    ("gpu", "exit 3", 3, [f"{NATIONAL} gpu", "etas", STAMP]),
])
def test_one_fault_does_not_stop_the_rest(tmp_path, works, etas, code, calls):
    assert run(tmp_path, works, etas) == (code, calls)
