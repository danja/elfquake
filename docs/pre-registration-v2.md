# Pre-registration v2: VLF on `era_4`

**Status: registered 2026-12-30**, before any data from the test window existed.
The registration is the commit tagged `prereg-era4-v2`. It replaces
[version 1](pre-registration.md). Run `scripts/run-preregistered-test-v2.sh` on
or after **2027-02-16**. The script refuses to start earlier and records any
change since the tag. The rule is applied by
`src/elfquake/models/prereg_verdict.py`.

## Why replace version 1

1. **The registered baseline is weaker than one of its own inputs.** On three
   consecutive splits inside the training period, ETAS alone beat
   `clustering_etas` every time ([finding 138](findings-log.md)). A VLF feature
   could pass version 1 by repairing an overfitted baseline.
2. **The scoring code changed after registration.** Commit `306da16`
   (2026-12-21) made each null shift refit the PCA and residualization. The ETAS
   background fix (finding 125) followed. Both are corrections, and both change
   the numbers.
3. **Version 1 does not state its power.** A failed test needs a reading.

## Design

Everything in version 1 is kept (era, target, cells, dates, encoder, feature,
seeds, nulls, void conditions, run date) except the following.

| Item | Version 1 | Version 2 |
| --- | --- | --- |
| Primary baseline | `clustering_etas` | **`etas`**: ETAS expected count as the offset, plus level and hour harmonics, ridge 1 |
| Pass condition 5 | none | On the test anchors, the primary VLF model has lower deviance than **each** of `cell_mean`, `clustering`, `etas_raw` and `clustering_etas` |
| Reading of a failure | "no evidence that VLF adds skill" | the same, with the power table below |

`etas_raw` was slightly better than `etas` on all three splits. The hour terms
stay in the primary baseline because without them a diurnal artifact would be
credited to VLF. Condition 5 stops this choice from helping VLF.

## Decision rule

**Void** under the same conditions as version 1. **Pass** only if all hold:

1. the primary increment over `etas` is greater than 0;
2. the any-offset null p is at most 0.05;
3. the day-aligned null p is at most 0.05;
4. the increment is positive in at least 4 of the 5 encoder seeds;
5. the primary VLF model beats every comparison model listed above.

**Fail** otherwise. Passing is not a prediction claim.

## Power

Simulated on real September to December 2026 counts with eight synthetic
features. One carries a planted link to the next day's regional activity
relative to ETAS, with correlation `rho`. The simulation applies conditions 1
and 3 only, so the full rule is stricter.

| Planted `rho` | Rate of passing conditions 1 and 3 |
| --- | ---: |
| 0 (no signal) | 0.06 |
| 0.4 | 0.25 |
| 0.7 | 0.69 |
| 1.0 | 1.00 |

**A failure rules out only a strong link.** At `rho = 0.4` the test misses three
times out of four. Per-cell and regional scoring have the same power here, so
the per-cell target is kept. The script is
`scripts/simulate-preregistration-power.py`, 200 repeats.

## Version 1 after replacement

Version 1 was withdrawn before its window opened. Its primary number is still
computed and reported as secondary, so the change of baseline stays visible.
No secondary result changes the verdict.

## Variants already examined

The nine configurations listed in version 1, two point-process variants
(finding 124) and the weekly re-reads. The choice of `etas` was made after
seeing scores on 2026-12-18 to 2026-12-27, all inside the training period.

## Changes after registration

Version 1's rules apply: bug fixes only, each logged with its effect on the
numbers. The weekly job stays blind to anchors from 2027-01-15.
