# VLF Ionosphere Observables (B2)

The VLF-precursor literature reports effects on **named transmitter-to-receiver
paths**:
* the terminator time shifts, so the dawn and dusk amplitude minima move;
* night-time amplitude drops;
* night-time fluctuation rises.

Option B2 asked for those observables in place of a generic tile embedding.

## No transmitter in the Cumiana record

The Cumiana `last_E-VLF.jpg` panel covers 1–15 kHz at about 45 Hz per row. Every
MSK communications transmitter is above 15 kHz. The Russian Alpha navigation
frequencies inside the panel (11.905 and 12.649 kHz) show no excess over the
local background in a week of captures, and 14.881 kHz is off the panel. The
only narrow feature is the known interference line near 4.75–5.0 kHz. The other
vlf.it products (`last-geomar`, the multistrip images and `last-plotted`) are
ELF, geophone and Schumann monitors, not transmitter monitors. **No
path-specific observable can be measured from data this project holds.**

## What is measured instead

The same quantities, measured on the natural sferic background at Cumiana
(`src/elfquake/features/vlf_ionosphere.py`). They are local and not
path-specific: a proxy for lower-ionosphere state, not the published method.

1. **Band series.** Each capture is decoded to dB through its own colourbar.
   Rows are averaged into 5.5–9 and 9–14 kHz bands, excluding 4.5–5.5 kHz. Each
   column is placed at its absolute time, at 40.0 s per column: the 2-hour tick
   lines are 180 px apart, and the right edge is at capture time. Overlapping
   captures are combined by median. The 1.5–4.5 kHz band was dropped because
   its diurnal range is one colour step.
2. **Daily observables**, per UTC day and band:
   * **Dawn and dusk shift:** the lag (±90 min, 10-min steps) that best aligns
     the day's ±3 h window around computed sunrise or sunset with the median
     curve of the reference days. Templates use only days before
     `--reference-end`.
   * **Night level:** the median from sunset + 2 h to sunrise − 2 h.
   * **Night fluctuation:** the SD of the detrended 10-min medians.
3. **Count target:** `--vlf-source ionosphere` gives each anchor the latest day
   whose dusk window had closed (sunset + 4.5 h), averaged over bands.

```sh
PYTHONPATH=src .venv/bin/python -m elfquake.cli build-vlf-ionosphere-cumiana \
  --image-root data/raw/vlf/cumiana/captures --era-start 2026-12-12T17:45:00Z \
  --reference-end <80% of the era> --out-prefix data/derived/vlf_ionosphere/cumiana_era_4
```

The weekly job runs this, then scores it in the count target.

## First reading, `era_4`, 8 days ([log item 122](findings-log.md))

| Observable | SD across days | Agreement between bands (r) |
| --- | --- | --- |
| Dawn shift | 25–40 min | 0.56 |
| Dusk shift | 38–46 min | 0.47 |
| Night level | 2.5–3.2 dB | **0.95** |
| Night fluctuation | 0.2 dB | 0.12 |

* **Shifts.** The day-to-day scatter is as large as the effects the literature
  reports, and several shifts reach the search limit.
* **Night fluctuation** is noise.
* **Night level** is a real broadband quantity. It fell about 10 dB over the
  week, tracking F10.7 (r = +0.67) as closely as elapsed time (−0.65). Receiver
  gain and global thunderstorm activity are the other candidates.
* **Count target:** the increment over `clustering_etas` is `+0.0012`, which is
  negligible. The nulls do not test it yet. Shifting a feature with about seven
  distinct daily values wrecks the fit, so the null means are very negative
  (−0.34 and −0.77). Residualizing on 11 drivers overfits the daily values
  (held-out R² −6 to −24).

Read the weekly `vlf_incr_iono` column after a month of one unbroken era.
