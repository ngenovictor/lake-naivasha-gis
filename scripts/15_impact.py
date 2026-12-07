"""What the rise since 2010 has flooded: buildings, roads and people, by period and by ward.

- Buildings (Overture, current): a building counts if its centroid falls in a flooded cell. These
  are structures mapped today inside land that is (or was) under water: submerged, abandoned or
  at the water's edge. Each gets 'first_flooded' (year) in buildings_flooded.gpkg.
- Roads: road lines intersected with the period zones; length in km by class.
- People: WorldPop counts moved onto the 30 m JRC grid with a *sum* resampling (so totals are
  kept), then summed per zone. Shown for 2010 (before most of the rise) and 2020.
- Wards: each cell and feature takes the ward it falls in (geoBoundaries ADM3).
Output: data/processed/impact_by_period.csv, impact_by_ward.csv, buildings_flooded.gpkg,
        roads_flooded.gpkg
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import geopandas as gpd
import numpy as np
import pandas as pd
import rasterio
from rasterio import features
from rasterio.warp import Resampling, reproject

from common import PROC, UTM

PERIODS = [(2011, 2015), (2016, 2020), (2021, 2023), (2024, 2026)]

def period_of(year):
    for lo, hi in PERIODS:
        if lo <= year <= hi:
            return f"{lo}-{hi}"
    return None

def main():
    with rasterio.open(PROC / "flood_first_year.tif") as src:
        first = src.read(1)
        prof, transform, crs = src.profile, src.transform, src.crs
    shape_ = first.shape
    flooded = first > 0

    wards = gpd.read_file(PROC / "admin.gpkg", layer="wards")
    # Ward number for every cell of the flood grid
    ward_id = features.rasterize(((g, i + 1) for i, g in enumerate(wards.to_crs(crs).geometry)),
                                 out_shape=shape_, transform=transform, dtype="int32")
    ward_name = {i + 1: n for i, n in enumerate(wards.name)}

    # cell area in m2 (JRC grid is geographic): from the zones file total / cell count
    zones = gpd.read_file(PROC / "flood_zones.gpkg", layer="zones")
    cell_m2 = zones.area_km2.sum() * 1e6 / flooded.sum()

    # --- people
    pop = {}
    for year in (2010, 2020):
        dst = np.zeros(shape_, "float32")
        with rasterio.open(PROC / f"worldpop_{year}.tif") as s:
            # WorldPop (~100 m) onto the 30 m flood grid; 'sum' keeps the people count
            reproject(s.read(1), dst, src_transform=s.transform, src_crs=s.crs, src_nodata=-1,
                      dst_transform=transform, dst_crs=crs, dst_nodata=0, resampling=Resampling.sum)
        pop[year] = np.clip(dst, 0, None)

    # --- buildings
    b = gpd.read_file(PROC / "buildings.gpkg", layer="buildings")
    # Each building takes the flood year and ward of the cell its centre falls in
    cent = b.geometry.centroid.to_crs(crs)
    rows_, cols_ = rasterio.transform.rowcol(transform, cent.x.values, cent.y.values)
    rows_, cols_ = np.asarray(rows_), np.asarray(cols_)
    inside = (rows_ >= 0) & (rows_ < shape_[0]) & (cols_ >= 0) & (cols_ < shape_[1])
    fy = np.zeros(len(b), "uint16")
    fy[inside] = first[rows_[inside], cols_[inside]]
    b["first_flooded"] = fy
    wid = np.zeros(len(b), "int32")
    wid[inside] = ward_id[rows_[inside], cols_[inside]]
    b["ward"] = [ward_name.get(i) for i in wid]
    bf = b[b.first_flooded > 0].copy()
    bf["period"] = bf.first_flooded.map(period_of)
    bf.to_file(PROC / "buildings_flooded.gpkg", layer="buildings_flooded", driver="GPKG")

    # --- roads
    roads = gpd.read_file(PROC / "roads.gpkg", layer="roads")
    # Road length inside each period's flooded zone, then also split by ward
    rz = gpd.overlay(roads, zones[["period", "geometry"]], how="intersection", keep_geom_type=True)
    rz["km"] = rz.length / 1000
    rz_w = gpd.overlay(rz, wards.to_crs(UTM)[["name", "geometry"]].rename(columns={"name": "ward"}),
                       how="intersection", keep_geom_type=True)
    rz_w["km"] = rz_w.length / 1000
    rz.to_file(PROC / "roads_flooded.gpkg", layer="roads_flooded", driver="GPKG")

    # --- by period
    per = []
    for lo, hi in PERIODS:
        p = f"{lo}-{hi}"
        sel = (first >= lo) & (first <= hi)
        per.append({"period": p, "area_km2": round(sel.sum() * cell_m2 / 1e6, 2),
                    "buildings": int((bf.period == p).sum()),
                    "road_km": round(rz.loc[rz.period == p, "km"].sum(), 1),
                    # Main roads = trunk, primary, secondary, tertiary
                    "road_km_main": round(rz.loc[(rz.period == p) & rz["class"].isin(
                        ["trunk", "primary", "secondary", "tertiary"]), "km"].sum(), 1),
                    "people_2010": int(pop[2010][sel].sum()), "people_2020": int(pop[2020][sel].sum())})
    tot = {k: (round(sum(r[k] for r in per), 2) if k != "period" else "total") for k in per[0]}
    per.append(tot)
    pd.DataFrame(per).to_csv(PROC / "impact_by_period.csv", index=False)
    print(pd.DataFrame(per).to_string(index=False))

    # --- by ward
    wr = []
    for i, n in ward_name.items():
        sel = flooded & (ward_id == i)
        if not sel.any():
            continue
        wr.append({"ward": n, "area_km2": round(sel.sum() * cell_m2 / 1e6, 2),
                   "buildings": int((bf.ward == n).sum()),
                   "road_km": round(rz_w.loc[rz_w.ward == n, "km"].sum(), 1),
                   "people_2010": int(pop[2010][sel].sum()), "people_2020": int(pop[2020][sel].sum())})
    wdf = pd.DataFrame(wr).sort_values("area_km2", ascending=False)
    wdf.to_csv(PROC / "impact_by_ward.csv", index=False)
    print()
    print(wdf.to_string(index=False))

if __name__ == "__main__":
    main()
