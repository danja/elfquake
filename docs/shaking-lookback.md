# Would the Shaking Chances Have Helped?

[A Weekly Chance of Shaking Everywhere](weekly-shaking.md) gives each place a chance of light
shaking for the coming week. If people had acted on it from 2010 to 2025, how much shaking
would they have been ready for, and how often would they have prepared for nothing? Code:
`src/elfquake/models/shaking_lookback.py`.

This is a retrospective research test. It does not predict main shocks and is not a
warning service. INGV and the Civil Protection Department are the official sources in Italy.

## Method

Each chance comes from earlier years only, with the
[correction for deep earthquakes](weekly-shaking.md#correction-for-deep-earthquakes). Only
strong-motion stations can be checked, so they stand in for towns. A place is flagged for a
week when its chance is at or above a level. Shaking means 10 cm/s² or more from an M4+.

The rule to beat needs no model: be ready for a week after an M4+ within 50 km.

The marks were fixed before running, but after seeing the results of the weekly test.

* **A. A level can be stated to people** if, in 2010 to 2016 and in 2017 to 2025, shaking
  followed at least half as often as the mean chance given, and the cases come from at least
  5 half-years. The levels are 1%, 3%, 10% and 30%.
* **B. The model beats the plain rule** if, with the same number of flags, it catches more of
  the shaking, with a 95% interval above zero and more in both periods.
