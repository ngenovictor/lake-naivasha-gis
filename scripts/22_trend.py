"""Projected lake levels for 2030 and 2040: a straight-line trend and a rainfall-driven model.

1. Linear: least-squares line through annual mean levels 2009-2026 (from the 2009 low).
2. Rainfall-driven: yearly change in mean level explained by that year's watershed rainfall
   (CHIRPS) and the previous year's level:
        dL_t = a + b * rain_t + c * L_(t-1)
   The level term lets the lake settle (a closed lake loses more to evaporation and seepage as
   it grows) instead of rising forever. Fitted on consecutive altimetry years with full-year
   rainfall (1993-2002, 2009-2025), then run forward from the 2026 mean under three rainfall
   futures: long-term mean (1981-2025), recent mean (2010-2025), and recent +10 %.
   Illustrative only: no abstraction, land-use or groundwater terms.
Output: data/processed/level_projection.csv (year, scenario, level_m),
        data/processed/level_projection_fit.txt
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import numpy as np
import pandas as pd

from common import PROC

def main():
    lv = pd.read_csv(PROC / "level_by_year.csv").set_index("year")["mean_m"]
    rain = pd.read_csv(PROC / "rainfall_watershed_annual.csv").set_index("year")
    rain = rain[rain.days >= 365]["rain_mm"]

    # 1. linear trend
    yrs = [y for y in lv.index if y >= 2009]
    slope, icpt = np.polyfit(yrs, lv.loc[yrs], 1)

    # 2. rainfall-driven
    rows = [(y, lv[y] - lv[y - 1], rain[y], lv[y - 1]) for y in lv.index
            if y - 1 in lv.index and y in rain.index]
    d = pd.DataFrame(rows, columns=["year", "dL", "rain", "L_prev"])
    # Least squares: yearly level change = a + b x rain + c x last year's level
    X = np.column_stack([np.ones(len(d)), d.rain, d.L_prev])
    coef, *_ = np.linalg.lstsq(X, d.dL, rcond=None)
    pred = X @ coef
    # Share of the year-to-year change the model explains
    r2 = 1 - ((d.dL - pred) ** 2).sum() / ((d.dL - d.dL.mean()) ** 2).sum()
    a, b, c = coef
    lines = [f"linear 2009-2026: {slope:+.3f} m/yr",
             f"rainfall model: dL = {a:.2f} + {b * 1000:.3f} * rain_m + {c:.4f} * L_prev   (n={len(d)}, R2={r2:.2f})",
             f"  -> +{b * 100:.2f} m level change per extra 100 mm of rain; equilibrium level at rain R: -(a + b*R)/c"]

    # Rainfall futures to run forward from 2026
    futures = {"long-term rain": rain.loc[1981:2025].mean(), "recent rain": rain.loc[2010:2025].mean()}
    futures["recent rain +10%"] = futures["recent rain"] * 1.1
    out = [{"year": y, "scenario": "linear trend", "level_m": round(slope * y + icpt, 2)} for y in range(2026, 2041)]
    for name, R in futures.items():
        L = lv[2026]
        out.append({"year": 2026, "scenario": name, "level_m": round(L, 2)})
        for y in range(2027, 2041):
            # Step the model one year; c < 0 makes the lake settle at -(a + b R)/c
            L = L + a + b * R + c * L
            out.append({"year": y, "scenario": name, "level_m": round(L, 2)})
        lines.append(f"  {name} ({R:.0f} mm/yr): 2030 {next(o['level_m'] for o in out if o['scenario'] == name and o['year'] == 2030)} m, "
                     f"2040 {L:.2f} m, equilibrium {-(a + b * R) / c:.2f} m")
    lines.append(f"  linear trend: 2030 {slope * 2030 + icpt:.2f} m, 2040 {slope * 2040 + icpt:.2f} m")
    pd.DataFrame(out).to_csv(PROC / "level_projection.csv", index=False)
    (PROC / "level_projection_fit.txt").write_text("\n".join(lines) + "\n")
    print("\n".join(lines))

if __name__ == "__main__":
    main()
