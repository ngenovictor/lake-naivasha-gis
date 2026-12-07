"""Estimate people affected by the rise since 2010, three ways, by period zone and by ward.

Buildings standing before each zone flooded come from Open Buildings Temporal (16_*):
  2016-20 zone: 2016 count;  2021-23 zone: median of 2016-2020;  2024-26 zone: 2023 count.
  2011-15 zone: flooded before the building record starts (2016), so only method C applies.
Only home-sized buildings count: the count is scaled by the share of today's mapped footprints in
the zone (Overture) that are <= MAX_HOME_M2 (greenhouses, packhouses and hotel blocks are bigger).

A. homes x average household size (KNBS 2019, Naivasha sub-county = 3.0), i.e. one household
   per home-sized building. Undercounts multi-household rental plots.
B. homes x people per building in the ward: WorldPop 2020 in (ward within the shore box) /
   home-sized Overture buildings in the same area.
C. WorldPop 2010 summed over the zone (from 15_impact.py), before most of the rise.

Output: data/processed/affected_population.csv, affected_population_by_ward.csv,
        ward_people_per_home.csv (method B ratios, reused by 24_scenarios.py)
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import geopandas as gpd
import numpy as np
import pandas as pd
import rasterio
from rasterio import features
from rasterio.mask import mask as rmask
from shapely.geometry import box

from common import LAKE_BBOX, PROC, RAW, UTM

HOUSEHOLD_SIZE = 3.0   # KNBS 2019 KPHC Vol. I, average household size, Naivasha sub-county
MAX_HOME_M2 = 300
PERIODS = [(2011, 2015), (2016, 2020), (2021, 2023), (2024, 2026)]
YEARS = list(range(2016, 2024))

# Which Open Buildings years count as 'before flooding' for each period (the record starts in 2016)
def pre_flood_index(lo):
    if lo < 2016:
        return None
    if lo == 2016:
        return [0]                      # 2016
    if lo == 2021:
        return list(range(0, 5))        # median of 2016-2020
    return [YEARS.index(lo - 1)]        # year before the period, e.g. 2023 for 2024-26

def main():
    with rasterio.open(PROC / "flood_first_year.tif") as src:
        first_full, ftr, fcrs = src.read(1), src.transform, src.crs
    zones = gpd.read_file(PROC / "flood_zones.gpkg", layer="zones")
    cell_m2 = zones.area_km2.sum() * 1e6 / (first_full > 0).sum()
    with rasterio.open(RAW / "open_buildings_temporal" / "obt_count_2016_2023.tif") as src:
        # Buildings per 30 m cell and year (mean of 0.25 m2 source pixels x cell area), cut to the flood grid's window
        obt = np.nan_to_num(src.read().astype("float64")) * cell_m2 / 0.25
        otr, oshape = src.transform, (src.height, src.width)
        win = rasterio.windows.from_bounds(*src.bounds, transform=ftr)
        r0, c0 = int(round(win.row_off)), int(round(win.col_off))
    first = first_full[r0:r0 + oshape[0], c0:c0 + oshape[1]]

    wards = gpd.read_file(PROC / "admin.gpkg", layer="wards")
    # Ward number for each cell
    ward_grid = features.rasterize(((g, i + 1) for i, g in enumerate(wards.to_crs(fcrs).geometry)),
                                   out_shape=oshape, transform=otr, dtype="int32")
    ward_names = dict(enumerate(wards.name, start=1))

    # home-sized share among buildings mapped today in flooded land, per period
    bf = gpd.read_file(PROC / "buildings_flooded.gpkg", layer="buildings_flooded")
    home_share_all = (bf.area_m2 <= MAX_HOME_M2).mean()

    # people per home-sized building, per ward, inside the shore box
    b = gpd.read_file(PROC / "buildings.gpkg", layer="buildings")
    homes = b[b.area_m2 <= MAX_HOME_M2]
    shore = gpd.GeoSeries([box(*LAKE_BBOX)], crs=4326).to_crs(UTM).iloc[0]
    ppb = {}
    with rasterio.open(PROC / "worldpop_2020.tif") as wp:
        for _, w in wards.to_crs(UTM).iterrows():
            part = w.geometry.intersection(shore)
            if part.is_empty:
                continue
            n_b = int(homes.geometry.centroid.within(part).sum())
            arr, _ = rmask(wp, [gpd.GeoSeries([part], crs=UTM).to_crs(wp.crs).iloc[0]], crop=True, nodata=-1)
            pop = float(arr[arr >= 0].sum())
            if n_b >= 50:
                ppb[w["name"]] = pop / n_b
    pd.DataFrame([{"ward": k, "people_per_home": round(v, 3)} for k, v in sorted(ppb.items())]).to_csv(
        PROC / "ward_people_per_home.csv", index=False)
    print("people per home-sized building (WorldPop 2020 / buildings):",
          {k: round(v, 2) for k, v in sorted(ppb.items()) if k in set(bf.ward.dropna())})

    impact = pd.read_csv(PROC / "impact_by_period.csv").set_index("period")
    rows, ward_rows = [], {}
    for lo, hi in PERIODS:
        p = f"{lo}-{hi}"
        # Cells that first flooded in this period
        sel = (first >= lo) & (first <= hi)
        idx = pre_flood_index(lo)
        sub = bf[bf.period == p]
        # Home-sized share of today's mapped buildings there (overall share if too few)
        share = (sub.area_m2 <= MAX_HOME_M2).mean() if len(sub) >= 10 else home_share_all
        if idx is None:
            n_build = None
        else:
            # Buildings standing before the flood: median over the chosen years
            per_year = [obt[i][sel].sum() for i in idx]
            n_build = float(np.median(per_year))
        homes_pre = None if n_build is None else n_build * share
        est_b = 0.0
        if homes_pre is not None:
            for wid, wname in ward_names.items():
                ws = sel & (ward_grid == wid)
                if not ws.any():
                    continue
                n_w = float(np.median([obt[i][ws].sum() for i in idx])) * share
                # Method B: the ward's people per home (household size if the ward has too few buildings)
                ratio = ppb.get(wname, HOUSEHOLD_SIZE)
                est_b += n_w * ratio
                wr = ward_rows.setdefault(wname, {"ward": wname, "homes_pre_flood": 0.0, "A_households_x3": 0.0,
                                                  "B_ward_ratio": 0.0})
                wr["homes_pre_flood"] += n_w
                wr["A_households_x3"] += n_w * HOUSEHOLD_SIZE
                wr["B_ward_ratio"] += n_w * ratio
        rows.append({"period": p,
                     "buildings_pre_flood": None if n_build is None else round(n_build),
                     "home_share": round(share, 2),
                     "homes_pre_flood": None if homes_pre is None else round(homes_pre),
                     "A_households_x3": None if homes_pre is None else round(homes_pre * HOUSEHOLD_SIZE),
                     "B_ward_ratio": None if homes_pre is None else round(est_b),
                     "C_worldpop_2010": int(impact.loc[p, "people_2010"])})
    df = pd.DataFrame(rows)
    total = {"period": "total"}
    for c in df.columns[1:]:
        total[c] = df[c].sum(min_count=1) if c != "home_share" else None
    df = pd.concat([df, pd.DataFrame([total])], ignore_index=True)
    df.to_csv(PROC / "affected_population.csv", index=False)
    print(df.to_string(index=False))
    wdf = pd.DataFrame(ward_rows.values()).round(0).sort_values("B_ward_ratio", ascending=False)
    wdf.to_csv(PROC / "affected_population_by_ward.csv", index=False)
    print()
    print(wdf.to_string(index=False))

if __name__ == "__main__":
    main()
