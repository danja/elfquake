# HUMANS.md

Things only you can do. Claude: add a section here when a task needs a manual
step, and say so in the reply. Everything else is in
[docs/next-actions.md](docs/next-actions.md).

## 1. Write to the Cumiana operator

The operator is the only route back to the lost July–December 2026 record, and
the only way to do path-specific B2. Ask:

* Is there an archive of past `last_E-VLF.jpg` spectrograms, especially for
  July–December 2026?
* Did receiver gain or display range change around 2026-07-06 to 07-11, and
  between 2026-10-10 and 12-12?
* Are raw samples available in any form?
* Does anyone at Cumiana log transmitter amplitude above 15 kHz (ICV 20.27 kHz,
  GQD 19.6 kHz, NSY 45.9 kHz)?

## 2. Push to GitHub

Several commits on `main` are not yet on `origin`, plus the registration tag
`prereg-era4-v1`. Pushing the tag puts a public timestamp on the
pre-registration, so push it before 2027-01-15.

```sh
git push origin main --tags
```

## 3. Decide on an off-site backup

Raw data is copied nightly to `/backup/elfquake`, but that disk is in the same
machine. Choose whether a second copy elsewhere is worth it (for example a
cloud bucket or another host), and Claude can script it.

## 4. Read the weekly summary from early January

The weekly timer is installed and first runs Monday 2026-12-21 at 04:30.
Nothing in it can reject anything before about 2027-01-04.

```sh
column -t -s $'\t' data/derived/reports/weekly/summary.tsv
```

Say if a line shows `palette CHANGED`: that starts a new era.

## 5. Run the pre-registered test on or after 2027-02-16

```sh
./scripts/run-preregistered-test.sh
```

Or ask Claude to run it. The verdict is in
`data/derived/reports/preregistered/result.json`. Don't change anything in that
script or in `docs/pre-registration.md` before then.
