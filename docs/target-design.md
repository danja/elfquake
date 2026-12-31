# How VLF Results Are Tested

This page gives the rules for testing whether VLF or astronomy adds anything to earthquake history
in fixed cells. **So far nothing does.** The record is too short to rule a small effect out.

The current score is in [Count Target](count-target.md). The registered test is in
[Pre-registration v2](pre-registration-v2.md).

## Rules

* Start with simple baselines: the cell rate, recent activity and [ETAS](etas-baseline.md).
* Train strictly before validation. Leave a row unlabeled until its target window has closed and the
  catalog covers it.
* Compare earthquake history alone, with VLF, with astronomy, and with both.
* Print the evidence count before any score.
* Compare with a null that keeps the same evidence count.
* Treat a negative result as a result.

## The sample size is the number of label changes

VLF captures come every 30 minutes, but the target covers days. With a 7-day target, neighbouring
windows overlap by 99.7%. A label can change only when an earthquake enters or leaves the window. So
thousands of rows may hold only a few pieces of evidence.

The first design had 11,989 rows and 27 label changes, 7 of them held out. Label changes over the
whole record to August 2026, then held out, for 1.5° cells:

| Magnitude | 1 day | 2 days | 3 days | 7 days |
| --- | --- | --- | --- | --- |
| 2.0+ | 94 / 27 | 70 / 19 | 65 / 14 | 40 / 6 |
| 2.5+ | 31 / 10 | 31 / 8 | 29 / 6 | 27 / 7 |
| 3.0+ | 17 / 6 | 16 / 5 | 15 / 4 | 16 / 4 |

A shorter window and a lower magnitude both give more evidence. Cells of 3° saturate: most are
always positive. Cells of 0.75° are mostly always negative.

**Design in use: 19 cells of 1.5°, M1.5+, 1 day.** Within one capture era (`era_3`) it raised held-out
label changes from 2 to 31, with no extra calendar time (finding 110).
`scripts/refresh-prospective-labels.sh` builds it. `scripts/count-label-transitions.sh` counts the
evidence. Print it before any score.

## Catalog completeness

From August 2025 to July 2026, INGV returned 17,196 events down to M0. The catalog is complete to
about M1.1 for Italy as a whole, with a b-value of 0.787. Some cells are less complete, so M1.5
leaves a margin.

| Threshold | Events in 360 days | Against M2.0+ |
| --- | ---: | ---: |
| M1.0+ | 10,687 | 5.90 |
| M1.5+ | 4,788 | 2.64 |
| M2.0+ | 1,812 | 1 |
| M2.5+ | 599 | 0.33 |

INGV refuses `limit` above 10,000, so pull a month at a time:

```
https://webservices.ingv.it/fdsnws/event/1/query?starttime=...&endtime=...
  &minmag=0&maxmag=10&mindepth=-10&maxdepth=1000
  &minlat=35&maxlat=48&minlon=6&maxlon=19
  &minversion=100&orderby=time-asc&format=text&limit=10000
```

M1.5+ files stay in `data/raw/ingv/m15/` and `data/derived/ingv/m15/`, so that the refresh script does
not mix them with the M2.0+ tables.

## The place control

Some cells are simply more active. A model that knows the cell can score well with no knowledge of
time. Two checks show this:

* **Score inside each cell.** A constant for each cell then scores exactly 0.5.
* **Remove the cell coordinates.** The fixed-cell models tested this way fell to about 0.5.

An early score of 0.655 was only the rate of each cell.

## The null test

Shuffling times is not a valid null. It breaks long runs of equal labels into short ones, which adds
evidence: 315 to 342 held-out label changes against 19 in the real order.

Use a **circular shift**. It moves all labels in time by one offset and wraps at the end. Each cell
keeps its length, its positives and nearly all of its runs. Only the match between features and
labels is lost. In `era_3` the shifted controls had 10 to 22 held-out changes, against 19.

```sh
./scripts/evaluate-italy-spatial-shift-controls.sh
```

It prints label changes before and after. If they differ by more than two or three, do not use it.
Refit every fitted step inside each shift. The offset is at least 10% of the record.

Results read from shuffled controls (findings 8 and 93) are retired.

## Results so far

| Test | Result | Finding |
| --- | --- | ---: |
| Earthquake history alone, `era_3`, 19 label changes | 0.5528, best shifted control 0.5525 | 105 |
| All sources, transformer, five seeds, 41 label changes | 0.507 (0.477 to 0.538) | 112 |

Scores are balanced accuracy, where 0.5 is chance. The first is scored inside cells. Neither differs
from chance. VLF scores from the first M2.0+ table are withdrawn, because the image features were
missing from it (finding 110).

## Two different Italy scores

Older reports quote 0.655 and 0.693. They measure different tasks and cannot be compared. The first
uses windows tied to VLF captures. The second uses weekly samples from the catalog with no VLF at all
([matched comparison](model-candidates.md#real-italy-data)).

## Full detail

Earlier versions with every table:
[target design](https://github.com/danja/elfquake/blob/2ad4307/docs/target-design.md),
[null control](https://github.com/danja/elfquake/blob/2ad4307/docs/shift-control.md),
[strategy](https://github.com/danja/elfquake/blob/2ad4307/docs/modeling-strategy.md),
[Italy comparison](https://github.com/danja/elfquake/blob/2ad4307/docs/italy-baseline-comparison.md).
