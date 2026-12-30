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

## 2. Decide on pre-registration v2, then push, before 2027-01-15

Read [docs/pre-registration-v2.md](docs/pre-registration-v2.md). The registered
baseline is weaker than ETAS alone, and v2 replaces it. Say yes, no or what to
change. Claude then writes the v2 runner, dry-runs it and creates the tag.

The registration tag has a public timestamp only once it is on GitHub.
`prereg-era4-v1` was not there on 2026-12-30. The current work is on the branch
`seismic-cycle-and-plan`.

```sh
git push -u origin seismic-cycle-and-plan
git push origin prereg-era4-v1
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

## 6. Ask INFREP for data

INFREP runs the VLF/LF receiver at L'Aquila. Its
[data page](https://infrep.iwf.oeaw.ac.at/data-access/) says data is available on
request but gives no address there. Try the site's
[team page](https://infrep.iwf.oeaw.ac.at/infrep/team-members/). Draft:

> Subject: Request for INFREP L'Aquila VLF data for a reproducible research test
>
> Hello,
>
> I run ELFQuake (https://github.com/danja/elfquake), an open research project
> that tests whether VLF radio data adds anything to standard seismic forecasts
> for Italy. We publish negative results, and make no prediction claims.
>
> Would you be able to share amplitude and, if recorded, phase data from the
> L'Aquila receiver? ICV (20.27 kHz) matters most to us. Could you tell me:
>
> * which transmitters L'Aquila records, and since when;
> * the file format, sampling interval and known gaps or equipment changes;
> * the terms of use, and how you would like to be credited;
> * whether derived features and results may be published openly?
>
> A sample of a few days would be enough to start. We would fix the analysis
> plan before comparing the data with any earthquakes, and share it with you.
>
> Thank you,
> [your name]
