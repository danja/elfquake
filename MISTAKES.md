# Mistakes

Log of what went wrong, why, and what prevents a repeat. Newest first.

## 2027-01-01: The live score could not handle its own saved forecasts

Live forecasts were saved with nine decimals. The quietest cell expects about 2e-10 events a day,
so it was saved as 0, and the log score of 0 is not a number. The first national score would have
stopped the daily run, before it issued the next forecast. A rehearsal on a copy found it seven
hours earlier. The unit tests had passed because their model gives every cell the same rate of 0.01.
Save small numbers with significant digits, not decimals. Issue forecasts before scoring. Before a
live series starts, run its whole cycle on a copy with the real model, scoring included.

## 2026-12-31: Scored before looking at the largest values

The ground movement test was scored while two stations showed "movement" of 6 and 147 metres. They
had been moved, and the published list of changes did not say so. They caused 3 of the 5 flagged
earthquakes. The warning was visible before scoring: the 99th percentile of the scaled movement was
7, about twice what noise gives, and it was put down to noise. The run was corrected with the same
settings, but the first result had been seen. Before scoring, list the largest values in real units
and explain each one. Do not trust a published list of faults to be complete.

## 2026-12-31: A new page for every experiment

Each forecasting experiment got its own public page, so 15 pages and 14,800 words built up in
twelve days. The same limits, warnings and definitions were repeated, and the main results were
hard to find. `docs/README.md` already said to update an existing page first. The pages are now
four. Add a new experiment as a short section or table row on an existing page. Put the numbered
result in the findings log and the full tables in the local report.

## 2026-12-31: Controls that did not know what the model knew

The weekly shaking test asked for a gain in quiet weeks over two simple forecasts. Both had
learned their level from all weeks, large sequences included, so on quiet weeks they expected
too much shaking and were easy to beat. The mark passed, and most of the gain was this
difference. It was seen because expected over observed was about 2.5 times too high for the
control. When a test looks at one kind of week, let every control learn from earlier weeks of
that kind, and compare expected with observed for the controls as well as the model.

## 2026-12-31: An error page was saved as a catalog

The first pull of the historical catalog used the layer name from the service's own
documentation. That name no longer exists. The service answered with status 200 and an
XML error, and the script stored it as the raw CSV. It was seen when the file was opened,
before any use. `scripts/fetch-history-and-faults.sh` now refuses such an answer. After a
new pull, check the row count against the published one.

## 2026-12-30: Nine parallel fits filled the GPU

Nine model fits were started together after looking at free GPU memory once, before
they had grown. Each takes up to 1.8 GB, so eleven of eighteen failed for lack of
memory. No other program was using the GPU for compute, but one could have been.
Measure the peak memory of the largest single job first, then start each job only when
that much is free.

## 2026-12-30: A pass mark that the old method also passed

The test of a new 95% range asked only for 90% of counts inside. The method it was
meant to replace scored 100% on the same sets, and very wide ranges pass by
construction. Before fixing a pass mark, check that it includes the current method and
a cost for width, and that the test sets hold cases that could fail.

## 2026-12-30: A command waited for input that never came

A leftover `cat > file` with no input stood first in a long command, so nothing after it
ran for three minutes. Remove placeholder lines before running, and check that a silent
background command has started its real work.

## 2026-12-30: Live pull sized for quiet years

**What happened.** The first `etas-live-cycle.sh` asked for the oldest 355 days of
M≥2 events in one request with a 10,000-row limit. After the 2016 sequence that
window held 14,403 rows. The capped-pull check would have refused it, so the live
series would have stopped in the year after a large sequence. Found before any
scheduled run.

**Root cause.** The pull was tested only on the current, quiet year.

**Prevention.** `etas-live-pull.sh` uses parts of at most 60 days. The busiest 60
days on record held 7,656 rows. Size any live request against the busiest period in
the long catalog, not against today.

## 2026-12-30: Registered a baseline without checking it against its parts

`clustering_etas` was registered as the bar for VLF. ETAS alone beats it on every
split checked (finding 138). The cell mean, `clustering` and ETAS scores were
already in each report but nobody compared them before registering. Before fixing
a baseline, score it against each of its components on several splits.

## 2026-12-30: Code cited a finding that was never written

Commit `306da16` changed the scoring after registration and cited "log item 125".
The entry was never added and the number was reused, so the reasons for a
post-registration change were lost for nine days. One cited claim did not hold
when tested. Write the log entry in the same commit as the code that cites it.

## 2026-12-30: Decimal magnitudes truncated by the shell locale

An `awk` count of `M≥3.5` events returned the `M≥3` count, because the system
locale uses a decimal comma. The ratio between thresholds looked wrong and the
count was redone. Set `LC_ALL=C` for numeric shell work, or use Python.

## 2026-12-30 — Attributed an equal-epoch gain to the extra station

Finding 116b called higher Cumiana reconstruction skill evidence of transfer.
Adding Moshiri increased updates per epoch. Pair seeds and masks and include
a control with the same optimizer update count. On the later split in finding
135 the direction reversed after matching updates.

## 2026-12-29 — Started a mount while manual requests were pending

I checked the mount table and systemd state but missed two manual mount
processes blocked in kernel I/O. Starting backup.mount added a third
request and the systemd filesystem check aborted because the partition was
busy. Also inspect running mount and fsck processes before starting either
operation. Wait for pending requests and verify the resulting mount count.

## 2026-12-28 — Replaying an older snapshot moved the summary clock back

Using the original training CSV to issue the recent-activity comparison
also rewrote the daily summary from 14:09 to 13:54 UTC. Reconciliation
accepted any fresh snapshot. Restored the newer coverage and added a test
and a guard against moving backwards. Neither issued counts nor scores changed.

During the domain checks a temporary runner also tried reading the November
fit before it finished, and a failed edit left one duplicate experimental
run on the prior code. Wait for successful completion and check the report
fields before using a run. Only the final matched comparisons enter item 129.

## 2026-12-28 — Held-out locations entered the ETAS background

The catalog and count checks appended all later events with mean background
weight. The time mask applied only to triggering, so future locations changed
past forecasts. Keep the fitted background immutable and pass a separate
trigger catalog. Test both sides of an added event (finding 125).

## 2026-08-21 — Used a null control that carried a hundred times the evidence

**What happened.** The timestamp-shuffle control (`permute-spatial-targets`) was
the standing temporal null from item 8 onward, and items 8 and 93 drew a
conclusion from it: all five shuffled controls beat real chronological order, so
destroying temporal structure makes the task easier, which is the opposite of a
predictive signal. Counting held-out label transitions showed the controls were
not solving the same problem. Real order carried **1** transition in `era_0` and
**19** in `era_3`; the shuffled controls carried **94-119** and **315-342**. The
control was scored on up to a hundred times the evidence of the run it was
supposed to null, so the comparison was meaningless in both directions. Under a
matched null the pattern disappears entirely.

**Root cause.** Shuffling is a valid null for independent rows. These rows are
not independent: anchors are 30 minutes apart against a 1-7 day horizon, so each
cell's labels are a few long runs, and shuffling the order converts them into
many short ones. Every new run boundary is a label transition. The control
destroyed the autocorrelation along with the signal, and the autocorrelation was
most of what the labels contained. Nothing reported the transition count, so the
asymmetry was invisible for four rounds of results.

**Prevention.** `evaluate-italy-spatial-shift-controls.sh` replaces it with a
circular shift that preserves each cell's sequence length and positive count
exactly and its run structure apart from the wrap seam. It prints
`transitions: N before, M after`, and a difference beyond two or three means the
control is unusable. `_stratified_metrics` reports `label_transitions` for every
run including controls, so a control and its run can always be compared on
evidence before their scores are compared. When choosing a null for
autocorrelated data, ask what the null does to the effective sample size, not
just to the signal.

## 2026-08-21 — Evaluated against a four-day-stale event catalog

**What happened.** The item-104 evaluation was run, reported, and written up
against an INGV catalog whose last event was 2026-08-17. Refreshing it added
**22 events between 2026-08-17 and 2026-08-21**, all inside the held-out
partition, every one of which had been labeled a non-event. The corrected run
moved `era_3` held-out transitions from 10 to 19, scoreable cells from 6 to 8,
and `seismic_only` stratified from `0.652961` to `0.552836`. The `0.652961` was
the largest apparent VLF-era result in the project and it was an artifact of
missing events.

**Root cause.** Two things, and either alone would have been caught.

The live `elfquake-prospective.timer` fires every 30 minutes and looks like a
data collector, but `elfquake-prospective.service` only extracts VLF image
features and updates the window table. It never fetches INGV. The event catalog
advances only when a human runs `refresh-prospective-labels.sh`. A timer that
had run four minutes earlier was taken as evidence the data was current.

`build-italy-spatial-vlf-targets.sh` then defaulted `CATALOG_END` to
`$(date -u)`, which asserts the catalog covers up to this moment. The maturity
guard was therefore certifying coverage from wall-clock time rather than from
the catalog, so anchors in the staleness gap were declared mature and labeled
negative — absence of events in a catalog that had stopped.

**Prevention.** `CATALOG_END` now defaults to the catalog's own
`max(ingested_at_utc)`, which is when the fetch actually happened, so the guard
cannot certify coverage that does not exist. The
`elfquake-fixed-cell-evaluation` skill opens with the refresh and a freshness
check, and pins `AS_OF`/`CATALOG_END` so a reported number can be regenerated.
Before any evaluation, print `max(ingested_at_utc)` and compare it with now; a
running timer is not evidence of a current catalog. The live collector now runs
`refresh-ingv-events.sh` as its first step, so the catalog advances every 30
minutes instead of only when someone remembers (item 105(a), installed and
verified 2026-08-21).

## 2026-08-21 — Quoted a whole-record diagnostic for a per-era evaluation

**What happened.** Item 103 recommended a 1-day / M≥2.0 target design on the
strength of `27` held-out label transitions, and item 104 was written to test
whether `27` was enough. Neither number was ever available to a real run: item
96 forbids pooling `era_0` and `era_3`, so every evaluation happens inside one
era, and the split leaves **1** held-out transition in `era_0` and **19** in
`era_3`. The design was recommended, built, and scheduled for evaluation
against an evidence count no run could see.

**Root cause.** `diagnose_spatial_target_design` measures a CSV as one record.
The evaluator splits by era first and then takes a held-out fraction of each.
Two tools computed "held-out transitions" under different partitions and only
one label was used for both. The whole-record figure is not wrong; it answers a
question no run asks.

**Prevention.** The transition count is now computed inside the evaluator —
`_stratified_metrics` emits `label_transitions` per stratum and in the summary,
and the CLI prints it beside every score — so the number quoted always comes
from the same partition as the score it qualifies. When a design diagnostic and
an evaluation disagree, the evaluator's count is operative. Run design
diagnostics per era, not per file, before recommending a design.

## 2026-08-20 — Reported held-out row counts as if they were sample sizes

**What happened.** Four rounds of fixed-cell Italy results (findings-log items
6, 8, 93, 96, 102) were reported as scores over 1,064 or 1,368 held-out rows.
The cell-stratified control shows the held-out partition contains **seven**
independent label transitions at the current design, and **zero** in `era_0` —
no cell's held-out label varies there at all. Every one of those scores was
computed against single-digit information. They were treated as weak evidence
when they were no evidence.

**Root cause.** Anchors are 30 minutes apart and the target horizon is 7 days,
so consecutive target windows overlap by `99.7%` and the rows within a cell are
near-copies. Nothing in the pipeline reported the quantity that actually varies,
so the row count was the only number available and it stood in for the sample
size by default. The repeated `0.5` results were read as "the features carry no
signal" when "the target carries almost no variation" fits equally well and was
never checked.

**Prevention.** `./scripts/diagnose-spatial-target-design.sh` counts label
transitions for a candidate design before any model is fitted, and
`./scripts/evaluate-italy-spatial-cell-stratified.sh` reports how many strata
could be scored at all. Report the held-out transition count next to every
fixed-cell score; a score without it is not reportable. More generally: when
target windows overlap, state the effective sample size, not the row count.

## 2026-08-17 — New systemd unit omitted the Numba cache guard its sibling carried

**What happened.** `elfquake-space-weather.service` failed on its first timer
run with `RuntimeError: cannot cache function '_measure_local_damage': no
locator available`. Importing `elfquake.cli` pulls in `elfquake.sim`, whose
`@njit(cache=True)` kernels try to write a cache directory that
`ProtectSystem=strict` makes read-only. The existing
`elfquake-prospective.service` and `elfquake.service` both set
`Environment=ELFQUAKE_NUMBA_CACHE=0` for exactly this; the new unit did not.

**Root cause.** The unit was written from the shape of its sibling rather than
from its contents, and the omission was invisible to every local check — the
script runs fine outside the sandbox, so testing it in a normal shell proved
nothing about the sandboxed path.

**Prevention.** When adding a systemd unit that runs the CLI, diff it against an
existing working unit and carry over every `Environment=` line unless there is a
reason not to. A unit that runs under `ProtectSystem=strict` has to be exercised
under those settings, not just from a shell — `systemd-run` with the same
directives, or `systemctl start` plus `journalctl`, before considering it done.

## 2026-08-17 — Kyoto Dst normalizer split a fixed-width table on whitespace

**What happened.** `normalize_kyoto_dst_text` split each line on whitespace and
took fields 3 onward as the 24 hourly values. Kyoto's monthly pages are
fixed-width: a missing hour is the sentinel `9999`, and consecutive missing
hours run together with no separating space, so a line ending
`-10 -19999999999999 9999...` yields three whitespace tokens where the table has
twelve values. Any month with a data gap — which is every current month, since
the tail of the month is not yet observed — would have produced hours shifted
against their values, with no error raised.

**Root cause.** The function was written against an assumed plain-text WDC
export and never run against a real capture. It had test cover, but the test
constructed its own whitespace-delimited input, so the test and the code shared
the same wrong assumption about the format.

**Prevention.** Parse by column position and derive the month from the page
itself. Test fixtures for a fixed-width format must reproduce the real
layout including its sentinel runs, not a convenient whitespace variant. More
generally: a normalizer is not validated by a test whose fixture the same author
invented — check it against a stored raw capture before marking the source
usable, per the source-validation rule in AGENTS.md.

## 2026-08-17 — Test fixture built with the wrong column offset made a correct parser look broken

**What happened.** After writing the fixed-width Dst parser and verifying it
against a real capture, the unit test failed with 13 rows instead of 26. The
parser was right; the synthetic fixture used a 4-character day prefix where the
real format uses 3, shifting every value field by one.

**Root cause.** The fixture was written from a visual reading of the sample
output rather than from the offsets the parser was verified against.

**Prevention.** When a test for freshly verified code fails, check the fixture
against the real artifact before touching the code.

## 2026-08-17 — Two long pipeline steps in one foreground command hit the tool timeout mid-loop

**What happened.** A `for` loop rebuilding the `all_italy` and `central_italy`
prospective tables was run in the foreground. It timed out after two minutes
with the first scope written and the second not, leaving the derived layer in a
half-updated state.

**Root cause.** No runtime estimate before running a loop over commands that
each scan 700+ capture metadata files.

**Prevention.** Run multi-step data rebuilds in the background, or raise the
timeout explicitly. Prefer one command per invocation when each is slow, so a
timeout cannot leave a partial rebuild.

## 2026-08-22 — The transformer trained on dead channels for 13 days because sequences and fixture are separate artifacts

**What happened.** Item 100 aligned 19 real astronomy channels into
`common_transformer_fixture.csv` on 2026-08-17, and item 99's audit was
treated as answered. But the transformer does not read the fixture; it reads
the sequence tensors materialized from it, and nothing rebuilt those. Until
2026-08-22 the astronomy sequence still carried `astro_capture_count` and
`astro_noaa_solar_cycle_f107_value` — the two channels item 99 had condemned
as a collector-activity indicator and a monthly constant.

**Root cause.** A two-hop derivation where only the first hop was on anyone's
refresh list. `materialize-common-transformer-sequences.sh` is a separate
manual step with no dependency check, so "the fixture has the channels" was
read as "the model gets the channels".

**Prevention.** `run-cross-region-generative-smoke.sh` now checks both hops
with `require_fresh_inputs` (see `docs/input-freshness.md`), and the
reproduction steps in `docs/astronomy-alignment.md` name the materialize step
explicitly. More generally: when checking whether a fix reached a model, look
at the artifact the model opens, not the artifact the fix wrote.

## 2026-08-22 — A frozen literal in an argument list is staleness no timestamp can show

**What happened.** Both weekly forecast scripts defaulted
`AS_OF_UTC="${AS_OF_UTC:-2026-07-08T00:00:00Z}"`. Every run since then
forecast the same July week regardless of how far the event catalog had
advanced, on inputs that were themselves current.

**Root cause.** A date pinned during development to make a run reproducible,
left as the default. The item-89 audit looked for stale *files*; this was a
stale *question* asked of fresh files, and no modification-time check would
ever have found it.

**Prevention.** Both scripts now derive the default from
`catalog_coverage_end`, so the as-of date follows the catalog and an explicit
`AS_OF_UTC` is needed to reproduce an old run. When pinning a date, magnitude,
or window during development, make the pinned value the override and the
derived value the default, not the other way round.

## 2026-08-27 — A path named for a join that never ran

**What happened.** The 1-day / M≥2.0 target design of findings-log item 104 was
built by writing `build-prospective-vlf-windows` output directly to
`all_italy.prospective_vlf_image_windows.h1m20.csv`. The live pipeline reaches
that filename in two steps: build the window table, then
`join-vlf-image-features` onto it. The recipe in `docs/target-design.md` skipped
the join and kept the name. The table had 47 columns where the live one had 63,
missing all 16 `vlf_image_*` features.

Because `vlf_only` resolves to `vlf_metadata + vlf_image + ...`
(`src/elfquake/models/feature_groups.py:46`), and only `vlf_metadata` was
present, every VLF ablation in item 104 — `vlf_only` `0.506800`, `seismic_vlf`
`0.515191`, `full_multimodal` `0.489631`, `all_features` `0.455515` — was scored
on capture counts, byte totals, JPEG dimensions and file entropy. No
spectrogram content entered any of them. The scores are not wrong about what
they measured; they were read as being about VLF radio data, and they were about
file bookkeeping.

**Root cause.** The output path was named for the schema it was supposed to
have rather than the schema it did have, and nothing downstream checked. The
channel gate counts constant channels, not absent ones, so a table missing a
whole modality passes every guard in the repo.

**Prevention.** Rebuilt through the join (see
`docs/target-design.md`). More generally: a derived table's filename is not
evidence of its schema. When a recipe writes to a path the live pipeline
produces in more steps than the recipe has, compare the column sets before
reading any score off it — `head -1 a.csv | tr ',' '\n' | sort` against the
same for `b.csv` takes one command and would have caught this immediately.

## 2026-08-27 — A pinned API tier that was guaranteed to expire, and a failure that ate the steps after it

**What happened.** `elfquake-space-weather.service` had been failing since at
least 2026-08-26 and `data/derived/astronomy/*.csv` had not advanced since
2026-08-23. Every astronomy channel used in the item-110 runs was four days
stale. Nothing downstream reported anything.

Two independent defects stacked:

1. **A pinned tier with an expiry date.** Kyoto serves Dst from exactly one of
   `final`, `provisional` or `realtime` per month, promoting months as they are
   revised. `refresh-space-weather.sh` pinned `DST_TIER=realtime` and fetched
   both the current and the previous month. Probed 2026-08-27: `202608` →
   `realtime 200`; `202607` and `202606` → `realtime 403`, `provisional 200`.
   The previous month therefore fails **every month, permanently, from the first
   rollover onward**. It worked when written and could not keep working.
2. **`set -e` turning a partial failure into a silent one.** The 403 aborted the
   script before the `normalize-*` steps at the bottom. Kp/ap and F10.7 were
   fetched successfully and stored as raw captures on every run — so the raw
   tree looked healthy — while the derived tables the model actually reads
   stopped being written.

**Root cause.** The script does two unrelated jobs (fetch, then normalize three
sources) in one `set -e` sequence, so any fetch failure silently cancels all
normalization. Compounded by the same class of error as the frozen `AS_OF_UTC`
of 2026-08-22: a value pinned because it was correct at the time, in a place
where upstream guarantees it will not stay correct.

**Prevention.** Tiers are now probed `final provisional realtime` and a month no
tier serves is a counted warning, not an abort. More generally: when an upstream
publishes the same resource through tiers, epochs, or versions, **probe, never
pin** — a pinned tier is a timer set for the next promotion. And when one script
fetches several independent sources, a failure in one must not cancel the
processing of the others.

**Second prevention, separate lesson.** Two of the three timer-driven collectors
were in `failed` state and nothing surfaced it. `require_fresh_inputs` compares
derived artifacts against the event catalog and cannot detect a collector that
stopped, because the file it would check is the one that stopped being written.
Freshness guards verify that *derivations* ran; they say nothing about whether
*acquisition* ran. `systemctl list-units --all | grep elfquake` is now part of
the post-refresh routine in `docs/next-actions.md`.

## 2026-09-04 — A guard on a file that nothing writes

**What happened.** `all_italy.spatial_vlf_image_windows.labeled.csv` — the input
every fixed-cell evaluation reads — was 13 days old against an event catalog
current to the minute. `refresh-prospective-labels.sh` built the prospective
tables and the `label-multimodal-targets` outputs and never built the spatial
one.

**Root cause.** Item 89 established that a script reading a derived artifact
should check its age against the catalog, and all five
`evaluate-italy-spatial-*.sh` scripts duly call `require_fresh_inputs` on
`SPATIAL_LABELS`. But no script on any refresh path wrote `SPATIAL_LABELS`. The
guard was watching a file that could only ever get older, so it would have
reported the staleness forever and fixed it never. Adding the guard had made the
gap look closed.

**Prevention.** The refresh now builds both spatial designs and ends by printing
held-out transition counts for each. More generally: **a freshness guard is a
detector, not a producer.** For every input a guard watches, name the script
that writes it; if there is no such script, the guard is documenting a hole
rather than covering one.

## 2026-09-04 — Three single-seed scores reported as results

**What happened.** Items 107, 109 and 110 each reported a single-seed transformer
balanced accuracy — `0.513960`, `0.500000`, `0.502434` — and reasoned about the
differences between them. Item 109 explicitly diagnosed the first as seed noise
but then quoted its own single seed the same way. Item 110 went further and
called `0.502434` "the first `0.5` in this project that carries weight".

Running five seeds on identical data gives mean `0.507415`, SD `0.024332`,
range `0.475160`-`0.541439`, 95% CI `0.4772`-`0.5376`. All three published
values fall between the 40th and 60th percentile of that one distribution.

**Root cause.** `--seed` already accepted `action="append"` and the evaluator
already looped over seeds and wrote a summary mean. The capability was present
the whole time; `run-cross-region-generative-smoke.sh` passed one seed, and no
one checked. The cost of the ensemble turned out to be run time alone.

**Prevention.** The smoke script now takes `SEEDS` and defaults to five. Added to
the reading rules in `docs/next-actions.md`: never quote a single-seed
transformer score. More generally: before concluding anything from the
difference between two runs, establish the spread *within* one configuration —
otherwise the comparison is between two draws from an unmeasured distribution.

## 2026-12-20 — Six months of raw captures kept on one disk

**What happened.** The `/chalet` disk on the collector machine failed. It held
the only copy of every Cumiana capture from 2026-06-28 onward, so `era_3` and
every derived table built from it are gone (findings-log item 115).

**Root cause.** `data/raw` is git-ignored, which is correct for its size, but
nothing replaced git as a second copy. The rule "store raw source records
unchanged" was followed. The other half of it, that a raw record which cannot be
re-fetched must exist in more than one place, was never written down. Cumiana
serves current images only, so a capture that is not kept is gone for good.

**Prevention.** `scripts/backup-raw-data.sh` and the `elfquake-backup` timer
copy `data/raw` to a second disk every night, and the "after each data refresh"
checks in `docs/next-actions.md` now include the backup's age. More
generally: for every source that cannot be re-fetched, name the second copy.

## 2026-12-20 — Point-process gain reported on zero held-out events

**What happened.** The first `evaluate-point-process` run printed `+1.57`
nats/event and p ≈ 0.03 against the day-aligned null, with "held out 0" on the
line above it.

**Root cause.** `--holdout-end 2027-01-15` set the record end in the future, so
the 80% split fell after the last data. The per-event gain divided by
`max(1, n)`, which silently turned an empty holdout into a number.

**Prevention.** The record now ends at the last labelled target window, and an
empty training or held-out side raises an error. When adding a per-event or
per-transition score, refuse a zero denominator rather than guard it, and read
the evidence line before the score.

