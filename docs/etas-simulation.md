# Simulated Aftershock Cascades

Follows [ETAS in Large Sequences](etas-sequences.md). Two questions: does
simulating aftershocks of aftershocks fix forecasts that run low after a shock,
and does it give an honest range of counts? Code:
`src/elfquake/models/etas_simulation.py`.

This is retrospective, on years already used for model choice and on a revised
catalog. It is not evidence of earthquake prediction capability.

## Method

Each 1-day and 7-day window from 2009 to 2026, and each window opening 3 hours
after an M5+, was simulated 1,000 times from the corrected model. Parameters come
only from earlier events. The simulated first generation matches its exact
expected count.

| Forecast | Average | Spread |
| --- | --- | --- |
| `both` | Corrected model with one cascade constant | Poisson |
| `both_wide` | Same | One negative binomial shape per cell, chosen on earlier years |
| `sim` | Simulated | Simulated, fitted productivity |
| `sim_scaled` | Simulated | Later generations also use the sequence scale |
| `sim_varied` | Simulated | As `sim_scaled`, with random productivity |
| `sim_spread` | Simulated | As `sim`, with random productivity |

`both_wide` is the control. It costs nothing, so a simulation must beat it.
`sim_varied` was the primary variant. `sim_spread` was added after nine trial
windows showed the scaled variants running away.

## Result

* **The average does not improve.** `sim` and `sim_spread` change the score by
  between -0.01 and +0.02 nats per event. The simple cascade constant was good
  enough.
* **Scaling every generation fails.** `sim_varied` expects 9 times the observed
  weekly M2.5+ count.
* **Spread matters a great deal.** `both_wide` gains 0.76 to 0.93 nats per event
  over Poisson on the daily and weekly forecasts.
* **Simulation does not beat the control.** `sim_spread` against `both_wide`, in
  nats per event:

| Forecast | M2.5+ | M4+ |
| --- | ---: | ---: |
| 1 day | 0.03 [-0.01, 0.06] | -0.26 [-0.45, 0.00] |
| 7 days | -0.02 [-0.06, 0.04] | -0.33 [-0.50, -0.07] |

`sim_spread` does give the better national totals on ordinary days. After a shock
neither works for M2.5+. In the 1-day case 42% of observed counts lie above its 95%
range, and the ranges of `both_wide` are far too wide.

## Ranges after a shock

What the simulation lacks is the difference between one sequence and the next.
The 7-day observed count was from 0.4 to 6.4 times the forecast. So the range is
learned directly: a multiplier and a negative binomial shape for the national
count, fitted on earlier post-shock forecasts whose windows had closed. This was
added after the simulated ranges were scored.

| Window opening 3 hours after an M5+ | Forecasts | Inside the 95% range | Above | Below |
| --- | ---: | ---: | ---: | ---: |
| 1 day, M2.5+ | 33 | 31 | 1 | 1 |
| 1 day, M4+ | 33 | 33 | 0 | 0 |
| 7 days, M2.5+ | 30 | 27 | 2 | 1 |
| 7 days, M4+ | 30 | 23 | 2 | 5 |

The 7-day M4+ range is not good enough to use: the multiplier fitted on M2.5+ is
too high for M4+. The windows overlap. All 36 M5+ events fall in 16 groups
more than 30 days apart, and three long sequences supply most of them, so the true
evidence is much smaller than 33 forecasts.

The ranges are wide. For the latest M5+ in the test, the 1-day range was 11 to 84
events of M2.5+ (39 occurred) and 0 to 4 of M4+ (none occurred).

## Finding 142 under this score

Poisson scoring exaggerates any gain made inside a burst. With a shape for each
model chosen on earlier years, the corrected model gains, in nats per event:

| Forecast | Over the simple baseline | Over plain ETAS |
| --- | ---: | ---: |
| 1 day, M2.5+ | 0.16 [0.08, 0.23] | 0.02 [0.00, 0.04] |
| 1 day, M4+ | 0.42 [0.18, 0.70] | 0.08 [0.00, 0.16] |
| 7 days, M2.5+ | 0.10 [0.07, 0.15] | 0.02 [0.01, 0.03] |
| 7 days, M4+ | 0.33 [0.19, 0.54] | 0.08 [0.00, 0.17] |

The gain over the simple baseline holds. The M2.5+ gain over plain ETAS falls
from 0.11 and 0.15 to 0.02.

## Reproduce

After the runs in [ETAS in Large Sequences](etas-sequences.md#reproduce):

```sh
export PYTHONPATH=src OMP_NUM_THREADS=1
root=data/derived/reports/etas_simulation
.venv/bin/python -m elfquake.models.etas_simulation run --workers 12 \
  --events data/derived/ingv/long/events_m2_1985_2026.csv \
  --store data/derived/reports/etas_sequences/a.npz data/derived/reports/etas_sequences/b.npz \
  --out $root/sim.npz
.venv/bin/python -m elfquake.models.etas_simulation score --simulated $root/sim.npz --out $root/report.json
```
