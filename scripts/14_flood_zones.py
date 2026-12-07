"""Newly flooded land since 2010: the year each 30 m cell first joined the lake.

Baseline = any water in JRC 2010 (class >= 2, any water body, so Lake Oloiden's own water is
not counted as flooded land). For each later year in order (JRC 2011-2015, Sentinel-2 2016-2026,
lake masks from 12_shorelines.py), a dry-in-2010 cell inside that year's lake gets that year as
'first_flooded'. 'flooded_2026' marks cells still under water in 2026.

Periods used in the story: 2011-2015, 2016-2020, 2021-2023, 2024-2026.
Output: data/processed/flood_first_year.tif (0 = never, else year; JRC grid),
        data/processed/flood_zones.gpkg layer 'zones' (one multipolygon per period, with area)
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import geopandas as gpd
import numpy as np
import rasterio
from rasterio import features
from shapely.geometry import shape

from common import PROC, RAW, UTM

PERIODS = [(2011, 2015), (2016, 2020), (2021, 2023), (2024, 2026)]

def mask(year):
    src = "jrc" if year <= 2015 else "s2"
    with rasterio.open(PROC / "lake_masks" / f"lake_{year}_{src}.tif") as s:
        return s.read(1) > 0, s.profile

def main():
    with rasterio.open(RAW / "jrc" / "jrc_yearly_2003_2021.tif") as s:
        # Baseline: any water in 2010 (seasonal or permanent), so Oloiden's own water isn't counted as flooded land
        water_2010 = s.read(2010 - 2003 + 1) >= 2
    first = None
    for year in range(2011, 2027):
        m, prof = mask(year)
        if first is None:
            first = np.zeros(m.shape, "uint16")
        # First year each dry-in-2010 cell is inside the lake
        first[(first == 0) & m & ~water_2010] = year
    still, _ = mask(2026)
    prof.update(count=1, dtype="uint16", nodata=0, compress="deflate")
    with rasterio.open(PROC / "flood_first_year.tif", "w", **prof) as dst:
        dst.write(first, 1)

    rows = []
    for lo, hi in PERIODS:
        sel = (first >= lo) & (first <= hi)
        # Cells that first flooded in this period -> one (multi)polygon, measured in UTM
        geoms = [shape(g) for g, v in features.shapes(sel.astype("uint8"), mask=sel, transform=prof["transform"]) if v]
        g = gpd.GeoSeries(geoms, crs=prof["crs"]).to_crs(UTM).union_all()
        cell_m2 = g.area / sel.sum()  # true cell area in UTM (JRC cells are ~0.00027 deg, not exactly 30 m)
        still_sel = sel & still
        rows.append({"period": f"{lo}-{hi}", "first_year": lo, "last_year": hi,
                     "area_km2": round(g.area / 1e6, 2),
                     "still_flooded_2026_km2": round(still_sel.sum() * cell_m2 / 1e6, 2), "geometry": g})
        print(f"{lo}-{hi}: {rows[-1]['area_km2']} km2 newly flooded "
              f"({rows[-1]['still_flooded_2026_km2']} km2 of it still under water in 2026)")
    gdf = gpd.GeoDataFrame(rows, crs=UTM)
    gdf.to_file(PROC / "flood_zones.gpkg", layer="zones", driver="GPKG")
    print(f"total flooded at some point since 2010: {gdf.area_km2.sum():.1f} km2")

if __name__ == "__main__":
    main()
