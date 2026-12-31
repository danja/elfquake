# A Weekly Chance of Shaking Everywhere

[The Chance of Shaking at a Place](shaking-chance.md) gives an answer only in the week after
an M4+. Can the same method give every place a useful chance every week, in quiet periods
too? Code: `src/elfquake/models/weekly_shaking.py`.

This is a retrospective research test. It does not predict main shocks and is not a
warning service. INGV and the Civil Protection Department are the official sources in
Italy. INGV already runs an operational forecast system that covers shaking.

## Method

Every week of 2009 to 2025 and every strong-motion station in the scored cells gets a
chance, issued as the week opens. The outcome is a peak horizontal acceleration of
10 cm/s² or more, about 1% of gravity, from an M4+ earthquake shallower than 30 km.

`shaking` is the corrected ETAS rate of M4+ on a 2 km map, times the ITA18 chance of the
level at the station, added up within 120 km. It is compared with two simpler forecasts:

* `history`: the station's own past rate, the long-term rate implied by M4+ earthquakes
  since 1985, and ground stiffness. It knows nothing of recent events.
* `recent`: the same, plus the number, size and implied shaking of events within 50 km in
  the last 7 and 90 days.

Settings for each year come from earlier years only, so 2009 is used for learning alone.
A week is quiet for a station when no M4+ came within 50 km in the 90 days before it.

| 2009 to 2025 | Station-weeks | Level reached | In different weeks |
| --- | ---: | ---: | ---: |
| All | 533,382 | 1,314 | 107 |
| Quiet | 500,668 | 606 | 84 |

A further 1,178 station-weeks are unknown and left out: the station has no record of an M4+
that had more than a 2% chance of the level there.

## Pass mark

Fixed after counting outcomes and before scoring. Gains are in log score per station-week
with the level reached. Intervals resample whole half-years.

**A. Useful at all.** Over both `history` and `recent`, the gain of `shaking`:

1. has a 95% interval above zero;
2. is above zero in 2010 to 2016 and in 2017 to 2025;
3. is above zero without the three half-years that have the most shaking.

The expected number must also be 0.5 to 2 times the observed one in both periods. The range
is wide because a few main shocks decide the observed number.

**B. Useful in quiet weeks.** On quiet weeks alone, the gain over `history` has an interval
above zero, the gain over `recent` is not below zero, and the expected number is in the same
range. Chances for quiet periods will be issued only if B passes.
