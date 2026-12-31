# Source Inventory and Onboarding

This document tracks Italy sources and the Japan parallel experiment, details the criteria to consider a source usable, and specifies the onboarding checklist for new sources. The production study remains Italy-scoped; Japan is an isolated comparative dataset until its passive-radio coverage is verified.

## 1. Master Source Inventory

Italy remains the production scope. Japan sources are maintained in a separate namespace for comparative experiments. A source is marked **Usable** only after a raw sample pull is verified as reproducible.

| Source | Use | Access / URL | Format | Status |
| --- | --- | --- | --- | --- |
| **INGV FDSN event** | Italian earthquake catalog | `https://webservices.ingv.it/fdsnws/event/1/` | text | **Usable**: tested for recent Italy exports; see connector notes. |
| **INGV FDSN station**| Station metadata | `https://webservices.ingv.it/fdsnws/station/1/` | StationXML, text | *Candidate* |
| **INGV FDSN dataselect**| Waveform signals | `https://webservices.ingv.it/fdsnws/dataselect/1/` | MiniSEED | *Candidate* (2026-12-30): network IV is CC BY 4.0 by its [DOI record](https://doi.org/10.13127/sd/x0fxnh7qfy). The availability service lists coverage without any download. Archive starts in 2008 for `IV.NRCA`, with gaps during sequences: it has no data for 2016-10-30. |
| **Dense sequence catalogs** | Small events in two sequences | [L'Aquila 2009](https://doi.org/10.5281/zenodo.4036248), 3.9 MB; [central Italy 2016 to 2017](https://doi.org/10.5281/zenodo.4736089), 106 MB | CSV | **Usable** (2026-12-30) for retrospective tests, as an addition to INGV: CC BY 4.0, cite Valoroso et al. (2013) and Tan et al. (2021). Fetch with `scripts/fetch-dense-catalogs.sh`, which caps its rate and resumes. |
| **ESM25 strong motion** | Measured shaking at stations | `https://shake.mi.ingv.it/esm25/` | CSV, 144 MB | **Usable** (2026-12-31): CC BY 4.0, cite its [DOI](https://doi.org/10.13127/ai/esm25). Fetch with `scripts/fetch-strong-motion.sh`. Holds 239 of 288 shallow M4+ since 2009, few below M4, and thins out in 2026. |
| **ESM ShakeMap service** | Shaking records by INGV event ID | `https://esm-db.eu/esmws/shakemap/1/` | XML, about 100 kB an event | **Usable** (2026-12-31): CC BY 4.0, cite its [DOI](https://doi.org/10.13127/esm.3). Held records for an event 8 days old. Agrees with ESM25. |
| **GeoNames Italy** | Town positions | `https://download.geonames.org/export/dump/` | text, 4.4 MB | **Usable** (2026-12-31): CC BY 4.0. Fetch with `scripts/fetch-geonames-italy.sh`. |
| **CPTI15 v4.0** | Historical catalog, 1000 to 2020 | `https://emidius.mi.ingv.it/services/italy/ows` | CSV, 2.1 MB | **Usable** (2026-12-31): CC BY 4.0, cite its [DOI](https://doi.org/10.13127/cpti/cpti15.4). Layer `italy:CPTI15_v4`; the documented `italy:CPTI15` fails. Fetch with `scripts/fetch-history-and-faults.sh`. |
| **DISS 3.0.4** | Fault sources of M5.5+, 2007 release | `https://diss.ingv.it/data/` | KML, 134 kB | **Usable** (2026-12-31): CC BY 4.0, cite its [DOI](https://doi.org/10.6092/ingv.it-diss3.0.4). Later releases know later earthquakes. |
| **ITA18 flat-file** | Records behind the Italian shaking formula | `https://shake.mi.ingv.it/ita18-flatfile/` | CSV, 4.7 MB | **Usable** (2026-12-31): CC BY 4.0, cite its [DOI](https://doi.org/10.13127/ita18/sa_flatfile). Checksum matches the published one. |
| **NGL GNSS positions** | Daily ground position at stations | `https://geodesy.unr.edu/` | text, about 2 MB a station | **Usable** (2026-12-31): CC BY 4.0 by the [policy](https://nbmg.unr.edu/Copyright.html) that its [disclaimer](https://geodesy.unr.edu/Disclaimer.php) points to. Cite [Blewitt et al. (2018)](https://doi.org/10.1029/2018EO104623) and any citation on the station page. List stations with `scripts/list-gnss-stations.py` and fetch them with `scripts/fetch-gnss.sh`, which can be run again to resume. Final positions run about 3 weeks late, rapid ones about a day. All 892 stations pulled, 640 MB. The list of jumps (`steps.txt`) misses some station moves of many metres, so check for them. See [findings 157 and 158](findings-log.md). |
| **EPOS GNSS products** | Daily positions from INGV and others | `https://gnssproducts.epos.ubi.pt/` | JSON, text | *Candidate* (2026-12-31): portal downloads need an account. Not pulled. |
| **vlf.it Cumiana live**| VLF radio context | `http://www.vlf.it/cumiana/livedata.html` | JPG spectrograms | **Usable**: live image endpoints confirmed; raw waveforms pending. |
| **Abelian Cumiana VLF**| VLF audio & archives | `http://abelian.org/vlf/` | Ogg live stream, retrieve form | **Dead (2026-08-27)**: domain no longer resolves, `SERVFAIL` with no NS records. Never reached a nonempty pull and now cannot. See [log item 111](findings-log.md). |
| **INFREP VLF/LF network** | Transmitter amplitude paths, one receiver at L'Aquila | `https://infrep.iwf.oeaw.ac.at/data-access/` | not stated | *Candidate* (2026-12-30): on request, 60-second data; terms and station dates not stated. No sample pulled. See finding 139. |
| **NOAA SWPC** | Solar & geomagnetic indices | `https://services.swpc.noaa.gov/json/` | JSON | **Usable**: monthly solar cycle; rolling indexes (Kp, Dst, GOES X-ray). |
| **NOAA/NCEI GOES SEM**| GOES XRS science archives| `https://www.ncei.noaa.gov/instruments/solar-space-observing/particle-detectors/sem/goes/access/` | NetCDF | **Usable**: historical GOES-15 NetCDF archive (2010–2020) confirmed. |
| **NOAA/NCEI GOES-19 flare list** | Solar flare times and sizes | `https://data.ngdc.noaa.gov/platforms/solar-space-observing-satellites/goes/goes19/l2/data/xrsf-l2-flsum_science/` | NetCDF, about 45 kB a day | **Usable** (2026-12-30): `scripts/fetch-goes-flares.sh`. Some days are missing. |
| **GFZ Kp** | Planetary Kp/ap archive | `https://kp.gfz.de/app/files/Kp_ap_since_1932.txt` | text | **Usable**: historical Kp/ap data since 1932 confirmed. |
| **Kyoto WDC Dst** | Dst hourly index | `https://wdc.kugi.kyoto-u.ac.jp/dstdir/` | text, HTML | **Usable**: final (to 2020) and provisional (to 2026) pages confirmed. |
| **Space Weather Canada**| Daily F10.7 solar flux | `https://www.spaceweather.gc.ca/solar_flux_data/daily_flux_values/fluxtable.txt` | text | **Usable**: daily archive since 2004 confirmed. |
| **USNO** | Lunar phase events | `https://aa.usno.navy.mil/api/` | JSON | **Usable**: Moon phase events API confirmed. |
| **USGS FDSN event** | Japan regional earthquake catalog | `https://earthquake.usgs.gov/fdsnws/event/1/` | GeoJSON | **Candidate**: connector and bounded sample path implemented; verify a live sample before modelling. |
| **Japan ISEE VLF/ELF network** | Passive natural-radio context | `https://stdb2.isee.nagoya-u.ac.jp/vlf/`; [ERGSC CDF archive](https://ergsc.isee.nagoya-u.ac.jp/data/ergsc/ground/vlf/) | plots and CDF spectra | **Research sample verified**: two Moshiri CDF files decoded with station metadata and units; scientific-use permission confirmed. Keep Japan separate from the Italy production dataset. See [vlf-japan-isee.md](vlf-japan-isee.md). |
| **Japan/WALDO broadband VLF** | Historical passive-radio fallback | `https://waldo.world/` | MATLAB v4-like broadband waveform | **Deferred**: old, browser/account-dependent, and unsuitable as the primary current Japan source. See [waldo.md](waldo.md). |

---

## 2. Italy Region Bounding Filter

Use an explicit geographic filter for Italy on all spatial sources. We start with a bounding box and will replace it with precise regional polygons when finer spatial labels are required.

*   **Latitude Bounds**: `35` to `48`
*   **Longitude Bounds**: `6` to `19`

## 2a. Japan Region Bounding Filter

The initial Japan experiment uses `30` to `46` degrees latitude and `129` to
`146` degrees longitude. This is an acquisition box, not a claim that every
event in the box belongs to one tectonic regime.

---

## 3. Source Checklist Criteria

When evaluating or onboarding a new data source, document and verify the following criteria:

1.  **Access Method**: API endpoint pattern, query parameters, and update frequency/cadence.
2.  **Licensing**: Reuse or commercial distribution constraints (e.g. Kyoto Dst non-commercial notice, GFZ CC BY 4.0).
3.  **Schema / Format**: Raw response structure (JSON, NetCDF, CSV, text).
4.  **Time Domain**: Precision, resolution, timezone (always normalize to UTC), and alignment keys.
5.  **Spatial Scope**: Bounding box alignment or station coordinates.
6.  **Quality / Completeness**: Document known gaps, service outages, or missing periods.

---

## 4. Ingestion and Normalization Guidelines

*   **Immutable Raw Data**: Store raw data payloads exactly as received from the source. Do not edit raw records.
*   **Decoupled Connectors**: Keep source connectors separate from normalization and feature extraction.
*   **Explicit Provenance**: Include raw source files, ingestion timestamps, and request URLs in the metadata of all normalized tables.

---

## References
*   See [VLF Feasibility](vlf-feasibility.md) for details on Cumiana and Abelian VLF data.
*   See [Astronomical Feasibility](astronomical-feasibility.md) for details on solar, lunar, and geomagnetic archives.
