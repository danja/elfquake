# Scoring VLF on Earthquake Counts

This is the main test of whether VLF helps. It scores the number of M1.5+ events in each of 19 cells in
the next day. **On `era_4` so far, VLF adds nothing beyond chance.**

```sh
./scripts/evaluate-italy-count-target.sh
```

Code: `src/elfquake/models/count_target.py`. A yes/no target gains evidence only when a label changes. A
count gains it whenever the count changes, which was about twice as often in the first run: 20 changes
against 10. See [How VLF Results Are Tested](target-design.md).

## Models

Each is a Poisson model, scored by mean deviance on later rows. Lower is better.

| Model | Uses |
| --- | --- |
| `cell_mean` | Average count of each cell |
| `clustering` | That, plus counts over the past 1, 7 and 30 days, plus hour of day |
| `etas` | [ETAS](etas-baseline.md) forecast, plus hour of day |
| `clustering_etas` | `clustering` plus the ETAS forecast. **Default** |
| `<baseline>_vlf` | The chosen baseline plus VLF features |

Training rows must end before the first held-out capture.

## Two nulls

The **VLF gain** is the deviance of the baseline minus that of the baseline with VLF. It is compared with
the gain after shifting only the VLF series in time:

* **Any offset:** 200 circular shifts of at least 10% of the record.
* **Whole days:** each row keeps VLF from the same time of day. This catches effects that only follow the
  daily cycle. It cannot reject anything with less than about 20 days of record.

**The first readings below are out of date.** Their ETAS background was contaminated by later events
(finding 125). Use the weekly results, and rebuild older scores before quoting them.

## Removing known causes (option B1)

VLF follows the time of day and space weather. `--residualize` removes what those explain, fitted on
training rows only. In the first run they explained 94% of the main VLF component, and the gain fell from
about 0.011 to between 0.002 and 0.007, inside both nulls (finding 120). **Quote the residualized run.**

In a short record, space weather mostly drifts. So this step also removes any slow VLF change, and a slow
precursor could not be told apart from space weather.

## Ionosphere observables (option B2)

Published studies of VLF before earthquakes use signals from a named transmitter: shifts at dawn and dusk,
a lower night level and more variation at night. **Cumiana's images show no transmitter.** They stop at 15
kHz, below nearly all of them. So the same quantities are measured on natural radio noise, as a rough
substitute. Code: `src/elfquake/features/vlf_ionosphere.py`.

* Images are decoded to decibels and averaged in two bands, 5.5 to 9 and 9 to 14 kHz.
* A day's values are used only after its dusk window has closed.

First reading, 8 days (finding 122):

| Observable | Variation between days | Agreement between bands |
| --- | --- | ---: |
| Dawn shift | 25 to 40 min | 0.56 |
| Dusk shift | 38 to 46 min | 0.47 |
| Night level | 2.5 to 3.2 dB | **0.95** |
| Night variation | 0.2 dB | 0.12 |

The shifts vary as much from day to day as the effects reported in the literature. Night level is a real
signal, but it also follows solar activity. The count gain was 0.0012, which is negligible. Read the weekly
`vlf_incr_iono` value only after a month of one unbroken era.

## Point-process score (option A4)

This scores each earthquake instead of each cell and day, so evidence builds faster. VLF is allowed to raise
or lower the ETAS background over time. The baseline already allows for hour of day. Code:
`src/elfquake/models/point_process.py`. It is exploratory and not part of the registered test.

First reading, 15 held-out events (finding 124):

| VLF features | Gain per event | p, any offset | p, whole days |
| --- | ---: | ---: | ---: |
| Residualized embeddings | -0.029 | 0.51 | 0.57 |
| Ionosphere observables | -0.298 | 0.99 | 1.00 |

Neither adds anything. The weekly job always passes `--holdout-end 2027-01-15`, so that it does not read the
registered test window.

## Reading a result

1. Print the evidence count first.
2. The gain must beat **both** nulls, for several encoder seeds.
3. Keep hour of day in the baseline. It explained two thirds of the first apparent gain (finding 118).
4. Do not add a straight-line trend. It makes the baseline worse in the test period, and VLF then looks
   useful.

## Commands and full detail

<details markdown="1"><summary>Ionosphere observables and point-process score</summary>

```sh
PYTHONPATH=src .venv/bin/python -m elfquake.cli build-vlf-ionosphere-cumiana \
  --image-root data/raw/vlf/cumiana/captures --era-start 2026-12-12T17:45:00Z \
  --reference-end <80% of the era> --out-prefix data/derived/vlf_ionosphere/cumiana_era_4
```

Use the output with `--vlf-source ionosphere --embeddings <daily.csv>`.

```sh
PYTHONPATH=src .venv/bin/python -m elfquake.cli evaluate-point-process \
  --labeled data/derived/multimodal/all_italy.spatial_vlf_image_windows.h1m15.labeled.csv \
  --events data/derived/ingv/m15/events_italy_m15.current.normalized.csv \
  --era-start 2026-12-12T17:45:00Z --holdout-end 2027-01-15T00:00:00Z \
  --vlf-source embeddings --embeddings <embeddings.csv> --out <report.json>
```

</details>

Earlier versions with every table:
[counts](https://github.com/danja/elfquake/blob/2ad4307/docs/count-target.md),
[ionosphere](https://github.com/danja/elfquake/blob/2ad4307/docs/vlf-ionosphere-observables.md),
[point process](https://github.com/danja/elfquake/blob/2ad4307/docs/point-process.md).
