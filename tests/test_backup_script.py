import os
import re
import shutil
import subprocess
from pathlib import Path

import pytest

from elfquake.forecast_ledger import SERIES, add

SCRIPT = Path("scripts/backup-raw-data.sh").resolve()
pytestmark = pytest.mark.skipif(not shutil.which("rsync"), reason="rsync is not installed")


def run(tmp_path):
    env = {**os.environ, "BACKUP_DEST": str(tmp_path / "disk"), "SRC": str(tmp_path / "raw"),
           "DERIVED": str(tmp_path / "derived"), "ALLOW_SAME_DEVICE": "1", "BACKUP_EXCLUDE": ""}
    return subprocess.run([str(SCRIPT)], env=env, capture_output=True, text=True)


@pytest.fixture
def data(tmp_path):
    (tmp_path / "disk").mkdir()
    (tmp_path / "raw").mkdir()
    (tmp_path / "raw/a.csv").write_text("raw")
    forecast = tmp_path / "derived/reports/etas_live/forecasts/2027-01-01_1d.json"
    forecast.parent.mkdir(parents=True)
    forecast.write_text("{}")
    (tmp_path / "derived/vlf_tiles").mkdir()
    (tmp_path / "derived/vlf_tiles/isee_mos.npz").write_text("tiles")
    add(tmp_path / "derived/reports", tmp_path / "derived/reports/forecast_ledger")
    return forecast


def test_every_live_series_is_backed_up():
    listed = re.search(r"^LIVE=\((.*?)\)", SCRIPT.read_text(), re.S | re.M)[1].split()
    assert {f"reports/{series.split('/')[0]}" for series in SERIES} <= set(listed)


def test_copies_the_record_and_keeps_deleted_files(tmp_path, data):
    assert run(tmp_path).returncode == 0
    copy = tmp_path / "disk/elfquake-live/reports/etas_live/forecasts" / data.name
    assert copy.read_text() == "{}"
    assert (tmp_path / "disk/elfquake-raw/a.csv").exists() and (tmp_path / "disk/elfquake-live.last-backup").exists()
    assert (tmp_path / "disk/elfquake-live/vlf_tiles/isee_mos.npz").read_text() == "tiles"
    data.unlink()
    assert run(tmp_path).returncode == 0
    assert copy.exists()


def test_changed_forecast_fails_but_the_old_version_and_raw_data_are_kept(tmp_path, data):
    assert run(tmp_path).returncode == 0
    (tmp_path / "disk/elfquake-live.last-backup").unlink()
    data.write_text('{"changed": 1}')
    (tmp_path / "raw/b.csv").write_text("raw")
    result = run(tmp_path)
    assert result.returncode != 0 and "LIVE RECORD BACKUP FAILED" in result.stderr
    assert [p.read_text() for p in (tmp_path / "disk/elfquake-live-replaced").rglob(data.name)] == ["{}"]
    assert (tmp_path / "disk/elfquake-raw/b.csv").exists()
    assert not (tmp_path / "disk/elfquake-live.last-backup").exists()


def test_a_series_that_disappears_is_reported(tmp_path, data):
    assert run(tmp_path).returncode == 0
    shutil.rmtree(tmp_path / "derived/reports/etas_live")
    result = run(tmp_path)
    assert result.returncode != 0 and "missing here" in result.stderr


def test_a_ledger_that_lost_lines_is_reported(tmp_path, data):
    (data.parent / "2027-01-01_7d.json").write_text("{}")
    ledger = tmp_path / "derived/reports/forecast_ledger/ledger.txt"
    add(tmp_path / "derived/reports", ledger.parent)
    assert run(tmp_path).returncode == 0
    full = ledger.read_text()
    ledger.write_text(full.splitlines(keepends=True)[0])
    result = run(tmp_path)
    assert result.returncode != 0 and "no longer starts" in result.stderr
    assert [p.read_text() for p in (tmp_path / "disk/elfquake-live-replaced").rglob("ledger.txt")] == [full]
