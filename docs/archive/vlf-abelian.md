# Abelian VLF

> **Dead source — `abelian.org` no longer exists (checked 2026-08-27).**
> A public resolver returns `SERVFAIL` with no NS records for the domain, while
> `vlf.it` resolves normally from the same resolver, so this is the domain being
> gone rather than a local network problem. Every endpoint and command below is
> retained as a record of what was tried; none of them can work. This closes the
> archive-backfill route (option A5) and the raw-sample route (option B3) in
> [Next Actions](../next-actions.md); see
> [log item 111](../findings-log.md).
>
> The live Cumiana spectrograms this project actually captures were never served
> from here — they come from `http://www.vlf.it/cumiana/last_E-VLF.jpg`
> (`data/raw/vlf/cumiana/manifest.csv`) and are unaffected.

Candidate source for live and archived natural-radio samples.

## Endpoints

| Endpoint | Use | Status |
| --- | --- | --- |
| `http://abelian.org/vlf/` | live receiver page | Cumiana `vlf15` listed |
| `http://abelian.org/vlf/live-stream.php?stream=vlf15` | Cumiana live Ogg audio | endpoint confirmed; first body was zero bytes |
| `http://abelian.org/vlf/retrieve.php` | archive retrieval form | form confirmed |

## Cumiana Metadata

* station: Cumiana, NW Italy
* stream id: `vlf15`
* coordinates: `44.96`, `7.42`
* operator: Renato Romero / Openlab

## Archive Form

The retrieval form uses GET parameters:

* `ts`: UTC start, `YYYY-MM-DD HH:MM:SS.SSSSSS`
* `len`: seconds, `0.05` to `120.0`
* `vlf15=on`: include Cumiana
* `format`: `sg`, `td`, `vt`, or `wav`

Submitted responses can include generated download links under `/vlf/live/retrieve/`.

## Commands

Record a short live audio chunk. The command fails if the endpoint returns no bytes:

```sh
PYTHONPATH=src python -m elfquake.cli record-vlf-abelian-cumiana --duration-seconds 10 --max-bytes 1048576
```

Fetch an archive request and any nonempty generated download:

```sh
PYTHONPATH=src python -m elfquake.cli fetch-vlf-abelian-cumiana-archive --start 2026-07-05T10:38:11Z --duration-seconds 5 --format wav
```

Write a CSV source-validation probe:

```sh
PYTHONPATH=src python -m elfquake.cli probe-vlf-abelian-cumiana-archive --start 2026-07-05T10:38:11Z --duration-seconds 0.05 --format wav --format vt --out data/derived/vlf/abelian_cumiana_archive_probe_2026-07-05.csv
```

Extract coarse audio/container features:

```sh
PYTHONPATH=src python -m elfquake.cli extract-vlf-audio-features --audio-root data/raw/vlf/abelian/cumiana --out data/derived/vlf/abelian_cumiana_audio.features.csv
```

## Decision

~~Treat Abelian as a promising raw VLF candidate, not yet a validated dataset. Mark it usable only after reproducible nonempty live or archive pulls cover time ranges useful for INGV alignment.~~

**Superseded 2026-08-27: unusable, host gone.** It never reached a reproducible
nonempty pull and now cannot. Nine archive probes spanning 1 to 800 days back
all failed at DNS resolution before reaching HTTP.

## Probe Results

`data/derived/vlf/abelian_cumiana_archive_probe_2026-07-05.csv` tested Cumiana `vlf15` at `2026-07-05T10:38:11Z` for `wav` and `vt`. Both responses were HTTP 200, but both reported `no database`, one generated link, declared download size `0`, and `usable_nonempty=0`.

`data/derived/vlf/abelian_cumiana_archive_probe_multi_2026-06-29_2026-07-05.csv` tested five additional timestamps from `2026-06-29` through `2026-07-05` for `wav` and `vt`. All ten rows were HTTP 200, but all reported `no database`, declared download size `0`, and `usable_nonempty=0`.
