# Development and Deployment Environment

This document outlines the local setup, virtual environment, systemd production service deployment, and the pre-deployment checklist.

## 1. Local Python Environment

Use a project virtual environment for Python packages to avoid conflicts (and Ubuntu PEP 668 restrictions).

```sh
python3 -m venv .venv
. .venv/bin/activate
pip install -r requirements-optional.txt
```

Run optional simulation, visualization, and full offline test commands with the venv activated.

CPU PyTorch is optional but required for neural tabular/Transformer baselines:

```sh
pip install torch
```

### NumPy and Numba Compatibility
If NumPy has been upgraded to a version incompatible with Numba, repair the venv with:

```sh
pip install --upgrade --force-reinstall --no-cache-dir -r requirements-optional.txt
```

*Note: Numba `0.65.1` requires `numpy<2.5`. Do not let `pip` upgrade NumPy to `2.5.x`.*

### Hardware Target
The current target system has no GPU. Keep sandpile simulation and smoke tests CPU-only; do not add CUDA, CuPy, or GPU-only ML dependencies unless the runtime target changes.

---

## 2. Production Systemd Services

The systemd configuration is defined in:
*   `deploy/systemd/elfquake.service` - Main Cumiana VLF capture loop
*   `deploy/systemd/elfquake-prospective.service` - Prospective row updater
*   `deploy/systemd/elfquake-prospective.timer` - Trigger timer for update-prospective
*   `deploy/systemd/elfquake.env` - Configuration environment file

### Manual Installation
```sh
sudo cp deploy/systemd/elfquake.service /etc/systemd/system/elfquake.service
sudo cp deploy/systemd/elfquake-prospective.service /etc/systemd/system/elfquake-prospective.service
sudo cp deploy/systemd/elfquake-prospective.timer /etc/systemd/system/elfquake-prospective.timer
sudo cp deploy/systemd/elfquake.env /etc/default/elfquake
sudo systemctl daemon-reload
sudo systemctl enable --now elfquake.service
sudo systemctl enable --now elfquake-prospective.timer
```

### Nightly backup

`data/raw` is git-ignored and Cumiana serves current images only, so a capture
that exists on one disk exists once. The `/chalet` disk failure lost six months
of captures this way (`MISTAKES.md`, 2026-12-20). The backup timer copies
`data/raw` nightly to `BACKUP_DEST`, append-only, and refuses a destination that
is missing or on the same device as the source.

The same script copies the [live forecasts](etas-live.md), their scores, signed dates and frozen
settings to `elfquake-live/`, with the prepared Moshiri input for the
[registered test](pre-registration-v2.md). It checks the copy against the ledger. If one of these files changes,
the old version is kept in `elfquake-live-replaced/`. To restore them, copy the folder to a new place
and check it before replacing anything:

```sh
rsync -a /backup/elfquake/elfquake-live/ /tmp/restored/
PYTHONPATH=src .venv/bin/python -m elfquake.forecast_ledger verify --reports /tmp/restored/reports
```

```sh
# in /etc/default/elfquake
BACKUP_DEST=/media/danny/<second-disk>/elfquake-backup
sudo cp deploy/systemd/elfquake-backup.{service,timer} /etc/systemd/system/
sudo systemctl daemon-reload
sudo systemctl enable --now elfquake-backup.timer
cat "$BACKUP_DEST"/elfquake-*.last-backup     # times of the last good copies
```

### Weekly evaluation

`scripts/weekly-evaluation.sh` runs the label refresh, the palette check, tile
pretraining (Cumiana + Japan, RoPE) and the count-target evaluation. It then
appends one line to `data/derived/reports/weekly/summary.tsv`, with a full log
next to it. It warns if the palette changes inside the era, and while the
day-aligned null is too short to reject anything.

```sh
sudo cp deploy/systemd/elfquake-weekly-evaluation.{service,timer} /etc/systemd/system/
sudo systemctl daemon-reload
sudo systemctl enable --now elfquake-weekly-evaluation.timer
column -t -s $'\t' data/derived/reports/weekly/summary.tsv
```

### Supervision and Logs
```sh
systemctl status elfquake.service
systemctl list-timers elfquake-prospective.timer
journalctl -u elfquake.service -f
journalctl -u elfquake-prospective.service -f
```

*Note: Adjust `User`, `Group`, `WorkingDirectory`, and `PYTHONPATH` in service files if the repository location changes. Adjust `/etc/default/elfquake` to configure timers, lookback horizons, or target thresholds.*

---

## 3. Pre-Real-Data Deployment Checklist

Verify the following before starting production services or live backfills:

*   **Service Installation**: Install and successfully smoke-test `deploy/systemd/elfquake.service`.
*   **System Time**: Confirm the target host clock uses UTC and has reliable NTP enabled.
*   **Manual Fetch Test**: Run one manual test fetch: `PYTHONPATH=src python3 -m elfquake.cli fetch-vlf-cumiana --only last_E_VLF`
*   **Live Tests**: Run live endpoint tests with `ELFQUAKE_LIVE_TESTS=1 PYTHONPATH=src python3 -m unittest discover -s tests_live`.
*   **Ingest Plan**: Review the generated INGV pull plan (e.g., `data/derived/backfill/ingv_italy_2026-06.plan.csv`).
*   **NetCDF Support**: Verify `netCDF4` is importable in the target environment (required for GOES X-ray files).
*   **Disk Policy**: Confirm the storage and retention policy for raw VLF images under `data/raw/vlf/`.

