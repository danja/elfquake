# VLF Before Two Earthquakes

Two earthquakes in summer 2026 were checked by hand for unusual VLF in the two weeks before. **Neither
shows a precursor.** These are single cases with no control periods, so they are not evidence for or against
a link.

| | Pisa, Italy | Kyushu, Japan |
| --- | --- | --- |
| Time | 4 August 2026, 08:15 UTC | 28 July 2026, 07:27 UTC |
| Magnitude | 4.3 | 6.8 in the local catalog, about 7.1 in [news reports](https://apnews.com/article/japan-earthquake-tsunami-09e6f40acbcc96053946c9c104e7a242) |
| Receiver | Cumiana, 275 km away | Moshiri (ISEE) |
| Main problem | No data for the first 8 of 14 days | Few samples before 28 July |

## Pisa

The two highest anomaly scores of the whole record fell inside the two weeks. **They came from the gap in
the data, not from the signal.** The score looks back over 24 captures, and just after the restart those
reached across 13 days without data. Once they had passed, the score fell from 0.98 to 0.38 in one step.

| Period, without the gap | Mean score |
| --- | ---: |
| 30 June to 16 July | 0.54 |
| 30 July to the earthquake | 0.41 |
| After the earthquake, to 8 August | 0.72 |

So the days before were quieter than usual, and the days after were more active.

The scorer now marks any window that crosses a gap and cannot raise an alert from it. In a check of the whole
record, 43 of 101 alerts had come from gaps. Recompute any older alert count.

## Kyushu

The score is the distance from a baseline of 15 to 24 July.

* The highest daily score was 3.77 on 26 July. It fell to 1.52 on 27 July, so there was no steady rise.
* The highest hourly score was 6.3 on 27 July at 18:00 UTC, before the earthquake.
* On the day itself the highest was 5.4 at 13:00 UTC, after the earthquake.
* Raised scores also occurred earlier in the month.

High values came before and after the earthquake, so they do not single it out.

Moshiri data is for scientific research only. Keep the [credit and contact terms](vlf-japan-isee.md#training-credit).

## Before another check

Do not check another single earthquake without matched control periods from the same receiver, with the same
data coverage and time of day.

Earlier versions with every table: [Pisa](https://github.com/danja/elfquake/blob/2ad4307/docs/pisa-2026-08-04-vlf-check.md),
[Kyushu](https://github.com/danja/elfquake/blob/2ad4307/docs/japan-earthquake-vlf-window.md).
