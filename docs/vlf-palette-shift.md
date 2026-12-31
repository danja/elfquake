# Cumiana Capture Eras

The Cumiana record is a series of spectrogram images. Its colour scale has changed twice, each time
while the collector was down. **Do not pool image features from different eras.** The same colour means
a different signal level in each.

| Era | Dates in 2026 | Solid red starts at step | Levels shown |
| --- | --- | ---: | --- |
| `era_0` | 28 June to 6 July | 59 | -80.0 to -37.9 dB |
| `era_3` | 28 July to 7 October | 48 | -91.6 to -49.5 dB |
| `era_4` | From 12 December, 17:45 UTC | 56 | -83.2 to -41.1 dB |

`era_1` and `era_2` are single captures from about 10 and 15 July. The second change came between 10 October
and 12 December. The captures from before December were lost in a disk failure (finding 115), so
results for `era_0` and `era_3` cannot be run again.

Check for a new change after each data refresh:

```sh
./scripts/diagnose-vlf-palette-shift.sh
```

A new colour scale inside `era_4` would split it and void the registered test.

## How the change was found

Each image carries its own colour bar with a fixed decibel ruler. In July the colours moved by 11
steps, or 11.58 dB. The ruler, the frequency marks and the image size did not move. So the display
setting changed.

It first showed as a model that scored below chance (0.415). The time split had put mostly `era_0` in
training and `era_3` in the test. Inside one era the score returned to 0.655 and 0.575, but both were
only the rate of each cell. Without cell coordinates both fell to exactly 0.5 (finding 93).

## Levels in decibels

`src/elfquake/features/vlf_image_db.py` turns each pixel back into decibels with that image's own
colour bar. Run it with `./scripts/extract-vlf-image-db-features.sh`.

* This removes the effect of the display setting.
* **The eras still cannot be pooled.** From `era_0` to `era_3` the decoded level fell by 17.9 dB, and
  by 16.6 to 21.6 dB across the eight bands. That is 2.8 times the spread between days within an era.
* A band too dark or too bright for the colour scale is missing, not quiet. Each band records its
  censored share, and has no level when that share passes 50%.
* About a fifth of the pixels do not match any colour on the bar, because of JPEG noise and grid lines.
  They are left out.

The drop is broad, even and sudden, which suggests a change of receiver gain. The images cannot prove
it. Only the operator can say.

`./scripts/diagnose-vlf-db-era-step.sh` measures the step. Whether decibel features carry any
earthquake signal is a separate question, not tested here.

## A related fault, now fixed

A column that never changes must be scaled to zero. Rounding error made one look variable, and it
took the largest weight in a model. `src/elfquake/models/scaling.py` now uses a tolerance.

## Full detail

Earlier versions with every table:
[colour scale](https://github.com/danja/elfquake/blob/2ad4307/docs/vlf-palette-shift.md),
[era comparison](https://github.com/danja/elfquake/blob/2ad4307/docs/capture-era-shift.md).
