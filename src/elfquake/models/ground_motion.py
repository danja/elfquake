"""Peak ground acceleration for shallow crustal earthquakes in Italy (ITA18).

Lanzano et al. (2019), https://doi.org/10.1785/0120180210, Joyner-Boore distance version,
coefficients as published in OpenQuake 3.26 (`LanzanoEtAl2019_RJB_OMO`). It covers M3.5 to
8.0, up to 200 km and hypocentres shallower than 30 km. `python -m
elfquake.models.ground_motion <ITA18_SA_flatfile.zip>` checks it against its own records.
"""

from __future__ import annotations

import numpy as np

A, B1, B2 = 3.4210464090, 0.1939540900, -0.0219827770
C1, C2, C3 = 0.2871492910, -1.4056354760, -0.0029112640
K, F_STRIKE, F_THRUST = -0.3945759700, 0.0859837430, 0.0105002390
TAU, PHI_SITE, PHI_0 = 0.1559878330, 0.2205815790, 0.2000991410
M_HINGE, M_REFERENCE, H = 5.5, 5.3239727140, 6.9237429440
SIGMA = float(np.sqrt(TAU**2 + PHI_SITE**2 + PHI_0**2))
MAX_DEPTH_KM = 30.0


def median_log10_pga(magnitude, distance_km, vs30=800.0, strike=0.0, thrust=0.0):
    """log10 of the median horizontal PGA (RotD50, cm/s^2). Normal faulting unless flagged."""
    magnitude, r = np.asarray(magnitude, float), np.hypot(distance_km, H)
    slope = np.where(magnitude <= M_HINGE, B1, B2)
    return (A + slope * (magnitude - M_HINGE) + (C1 * (magnitude - M_REFERENCE) + C2) * np.log10(r) + C3 * r
            + K * np.log10(np.minimum(vs30, 1500.0) / 800.0) + F_STRIKE * strike + F_THRUST * thrust)


def chance_above(level_cm_s2, magnitude, distance_km, vs30=800.0, sigma=SIGMA, **mechanism):
    """Chance that one earthquake gives a PGA of `level_cm_s2` or more."""
    from scipy.stats import norm

    return norm.sf((np.log10(level_cm_s2) - median_log10_pga(magnitude, distance_km, vs30, **mechanism)) / sigma)


def check(path):
    import csv
    import io
    import zipfile

    with zipfile.ZipFile(path) as archive, archive.open("ITA18_SA_flatfile.csv") as handle:
        rows = list(csv.DictReader(io.TextIOWrapper(handle, "utf-8", errors="replace"), delimiter=";"))
    kept = []
    for r in rows:
        size, distance = r["Mw"] or r["ML"], r["JB_dist"] or r["epi_dist"]
        vs30 = r["vs30_m_sec"] or r["vs30_m_sec_WA"]
        if size and distance and vs30 and r["rotD50_pga"]:
            kept.append((float(size), float(distance), float(vs30), r["fm_type_code"] == "SS", r["fm_type_code"] == "TF",
                         abs(float(r["rotD50_pga"])), r["ev_nation_code"] == "IT"))
    m, d, v, ss, tf, pga, italy = np.array(kept, float).T
    residual = np.log10(pga) - median_log10_pga(m, d, v, ss, tf)
    for name, use in (("all", m > 0), ("Italy", italy > 0), ("M<4.5", m < 4.5), ("M>=5.5", m >= 5.5), ("<20 km", d < 20), (">=100 km", d >= 100)):
        print(f"{name:9s} records {use.sum():5d}  mean residual {residual[use].mean():+.3f}  scatter {residual[use].std():.3f}")
    print("published scatter", round(SIGMA, 3))


if __name__ == "__main__":
    import sys

    check(sys.argv[1])
