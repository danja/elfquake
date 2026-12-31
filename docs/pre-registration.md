# Pre-registration: VLF on `era_4` (C5)

**Withdrawn 2026-12-30, before the test window opened. Replaced by
[version 2](pre-registration-v2.md).** The text below is kept as registered.
Do not run its script for a verdict.

Registered 2026-12-20, before any data from the test window exists. The
registration is the commit tagged `prereg-era4-v1`. The test runs with
`scripts/run-preregistered-test.sh`, which refuses to start before the run date
and records whether any code changed since the tag.

**Question.** Do Cumiana VLF features add held-out skill, beyond seismic
clustering, ETAS and hour of day, for 1-day event counts in fixed Italian cells?
Passing this test is not a prediction claim. It is one prospective test on one
era, and it would justify a larger one.

## Fixed design

| Item | Registered value |
| --- | --- |
| Era | `era_4`, captures from 2026-12-12T17:45:00Z |
| Target | 1-day counts of INGV `M≥1.5` events in each of the 19 fixed 1.5° cells ([Count Target](count-target.md)) |
| Training anchors | era start to **2027-01-15T00:00Z**, target window closed before the test starts |
| Test anchors | **2027-01-15T00:00Z to 2027-02-14T00:00Z** (30 days) |
| Run date | on or after **2027-02-16**, so the last labels and catalog revisions are in |
| Metric | mean Poisson deviance per held-out cell-anchor |
| Baseline | `clustering_etas`: recent cell counts (1, 7, 30 days) + hour harmonics + log ETAS expectation, ridge 1 ([ETAS Baseline](etas-baseline.md)) |
| Primary VLF feature | tile-encoder embeddings (RoPE, Cumiana `era_4` + ISEE Moshiri, 40 epochs, encoder trained only on tiles ending before 2027-01-15), 8 PCs fitted on training anchors, **residualized** on hour harmonics, Kp, Kp max, Dst, Dst min and F10.7 (B1) |
| Primary seed | 1 (seeds 2–5 used only for the seed check) |
| Statistic | VLF increment = baseline deviance − baseline+VLF deviance on the test anchors |
| Nulls | any-offset circular shift (1,000 draws), and day-aligned shift (every whole-day offset, about 63) |

## Decision rule

**Void**, meaning no result in either direction, if any of these holds:

* a second palette variant appears between era start and test end;
* there are fewer than 50 held-out count changes;
* the day-aligned null has fewer than 19 shifts.

If the evidence check alone fails, the test window may be extended once, by 30
days, with a new tag. A void test produces no claim either way.

**Pass** only if all of these hold:

1. the primary increment is greater than 0;
2. the any-offset null p is at most 0.05;
3. the day-aligned null p is at most 0.05;
4. the increment is positive in at least 4 of the 5 encoder seeds.

**Fail** otherwise. A failure is reported as "no evidence that VLF adds held-out
skill on `era_4`", with the numbers.

## Secondary (exploratory, cannot support a claim)

Reported with the result and labelled exploratory: raw (unresidualized)
embeddings, B2 natural-noise ionosphere observables
([VLF Ionosphere Observables](count-target.md#ionosphere-observables-option-b2)), and the
hand-built image features. No secondary result changes the verdict.

## What may change after registration

* **Bug fixes only.** Each fix is logged in the findings log with the diff, and
  the provenance file lists it. A fix that changes the test's numbers is reported
  with both the before and after values.
* **No changes** to features, thresholds, baselines, nulls, dates or the
  decision rule. Changing any of them needs a new registration with new,
  still-unseen dates.
* **The weekly job stays blind to the test window.** `scripts/weekly-evaluation.sh`
  drops labelled anchors from 2027-01-15 onward (`DATA_END`). Label-free encoder
  and ionosphere building may still see test-window images: they use no
  earthquake data.

## Variants already examined on `era_4`

Recorded so the multiplicity behind this registration is visible. Before
registration, these VLF configurations were scored on `era_4` data held out from
2026-12-18 to 2026-12-20 (log items 118–122):

1. image features, clustering + hour;
2. image features, clustering + hour + trend;
3. embeddings, clustering + hour;
4. embeddings, clustering + hour + trend;
5. embeddings, clustering + ETAS;
6. embeddings, clustering + ETAS, hour-residualized;
7. embeddings, clustering + ETAS, all-driver residualized (now primary);
8. ionosphere observables, clustering + ETAS;
9. ionosphere observables, residualized.

Configurations 3, 5 and 6 were also run over 5 encoder seeds, with learned and
RoPE positions compared for the encoder. All of those held-out days fall inside
the registered **training** period. **The test window is entirely unseen.**
