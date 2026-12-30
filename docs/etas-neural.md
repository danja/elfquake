# A Neural Correction to ETAS

Can a network find anything in the earthquake catalog that ETAS misses? It cannot,
in this test. Code: `src/elfquake/models/etas_neural.py`.

This is retrospective, on years already used for model choice and on a revised
catalog. It is not evidence of earthquake prediction capability.

## Method

The target is the 1-day count of M2.5+ in each of 231 cells. A small network
multiplies the mean of the corrected ETAS model and sets a negative binomial shape
for each cell and day. It starts at the ETAS forecast, so it can only add to it.

| Model | Sees |
| --- | --- |
| `both_wide` | ETAS mean, one shape chosen on earlier years. The reference |
| `recalibrated` | Only quantities ETAS already uses. The control |
| `network` | Also 27 catalog inputs that ETAS does not use |
| `placebo` | As `network`, with those inputs taken from other dates |
| `linear` | All inputs, through a linear map |

The extra inputs are counts of M2.0 to 2.4 and M2.5+ events, and largest
magnitudes, over 1, 7, 30 and 365 days; the same nearby and nationally; mean
magnitude nearby, as a b-value measure; and time since the last M4+.

Test years are 2013 to 2026. Each uses only earlier years for training, and the
ETAS forecasts of those years were themselves out of sample. Settings were fixed
before any score was seen: two hidden layers of 64, 1,500 steps, five seeds. The
forecast is the equal mixture of the seeds.

## Result

Gain in nats per event, 11,705 M2.5+ events, 95% intervals over years:

| Model | Over the reference | Over the control |
| --- | ---: | ---: |
| `recalibrated` | 0.094 [0.067, 0.113] | |
| `network` | 0.107 [0.079, 0.129] | 0.013 [-0.009, 0.044] |
| `placebo` | 0.105 [0.058, 0.137] | 0.011 [-0.017, 0.028] |
| `linear` | 0.106 [0.074, 0.129] | 0.012 [0.000, 0.020] |
| `shape_only` | 0.093 [0.065, 0.110] | -0.001 [-0.013, 0.014] |

* **The extra inputs add nothing.** Inputs from the wrong dates score as well as the
  right ones. Every single seed of `network` is worse than the control. Only the
  mixture of seeds ties with it.
* **The control gains in all 14 years, and needs no network.** `shape_only` was added
  afterwards to see why. It keeps the ETAS mean and sets
  `log(shape) = a + b log(mean)`, about -1.05 and 0.63 in 2026. That gives the whole
  gain. Counts are less scattered, relative to their mean, where more are expected.
* **M4+ does not improve.** Every model scores below the reference on 242 events, by
  0.07 to 0.20, with intervals that include zero. All were fitted on M2.5+.

## What follows

Summaries of the same catalog are unlikely to beat ETAS at this scale. New
information has to come from elsewhere: smaller events, waveforms or another
modality. Any such input should pass the same two checks, a control without it and
a placebo from the wrong dates.

The live series keeps its frozen score. The two-number shape can be applied later,
since each live forecast stores its expected counts.

## Reproduce

After [Simulated Aftershock Cascades](etas-simulation.md#reproduce). Training takes
about 5 minutes on the GPU when the years are split into three parts. Finished years
are kept, so a stopped run can resume.

```sh
export PYTHONPATH=src
root=data/derived/reports/etas_neural
simulated=data/derived/reports/etas_simulation/sim.npz
.venv/bin/python -m elfquake.models.etas_neural run --simulated $simulated \
  --events data/derived/ingv/long/events_m2_1985_2026.csv --out $root/years
.venv/bin/python -m elfquake.models.etas_neural score --simulated $simulated \
  --store $root/years/*.npz --out $root/report.json
```
