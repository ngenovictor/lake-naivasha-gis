"""Building counts per year (2016-2023) from Google Open Buildings 2.5D Temporal, on the JRC grid.

'building_fractional_count' sums to the number of buildings. It is stored at 0.5 m; summing
0.5 m pixels into 30 m cells on request is very heavy, so we ask Earth Engine for the *mean* at
the 30 m grid (served from its mean pyramid) and multiply by the number of 0.5 m pixels per cell
(cell area / 0.25 m2). Restricted to the extent of the flooded zones (14_flood_zones.py).

This counts buildings that existed in a given year, including ones later flooded and lost,
which today's footprint maps (Overture) mostly no longer show.
Output: data/raw/open_buildings_temporal/obt_count_2016_2023.tif (8 bands, buildings per cell)
        data/processed/buildings_lost.csv (per period zone: buildings in 2016 / 2023)
"""
import io
import sys
import zipfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import ee
import geopandas as gpd
import numpy as np
import pandas as pd
import rasterio
import requests

from common import EE_PROJECT, PROC, RAW

YEARS = range(2016, 2024)
PERIODS = [(2011, 2015), (2016, 2020), (2021, 2023), (2024, 2026)]

def download(path):
    ee.Initialize(project=EE_PROJECT)
    zones = gpd.read_file(PROC / "flood_zones.gpkg", layer="zones").to_crs(4326)
    w, s, e, n = zones.total_bounds
    # Only the flooded zones' box (+~200 m), not the whole shore
    region = ee.Geometry.Rectangle([w - 0.002, s - 0.002, e + 0.002, n + 0.002])
    # Download on the JRC 30 m grid, so cells line up with flood_first_year.tif
    proj = ee.ImageCollection("JRC/GSW1_4/YearlyHistory").first().projection().getInfo()
    coll = ee.ImageCollection("GOOGLE/Research/open-buildings-temporal/v1").filterBounds(region)
    bands = []
    for y in YEARS:
        # One band per year 2016-2023: building count per source pixel, mosaicked
        img = (coll.filterDate(f"{y}-01-01", f"{y + 1}-01-01").select("building_fractional_count")
               .mosaic().rename(f"y{y}"))
        bands.append(img)
    stack = ee.Image.cat(bands).setDefaultProjection(coll.first().projection()).toFloat()
    url = stack.getDownloadURL({"region": region, "crs": proj["crs"], "crs_transform": proj["transform"],
                                "format": "GEO_TIFF"})
    r = requests.get(url, timeout=50)
    r.raise_for_status()
    data = r.content
    if data[:2] == b"PK":
        with zipfile.ZipFile(io.BytesIO(data)) as z:
            data = z.read(next(n for n in z.namelist() if n.endswith(".tif")))
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(data)
    print(f"downloaded {len(data) / 1e6:.1f} MB")

def main():
    path = RAW / "open_buildings_temporal" / "obt_count_2016_2023.tif"
    if not path.exists():
        download(path)
    with rasterio.open(PROC / "flood_first_year.tif") as src:
        first_full, ftr, fcrs = src.read(1), src.transform, src.crs
    zones = gpd.read_file(PROC / "flood_zones.gpkg", layer="zones")
    with rasterio.open(path) as src:
        means = src.read().astype("float64")
        # Cut the flood-year raster to the same window as the download
        win = rasterio.windows.from_bounds(*src.bounds, transform=ftr)
        first = first_full[int(round(win.row_off)):int(round(win.row_off)) + src.height,
                           int(round(win.col_off)):int(round(win.col_off)) + src.width]
    # Earth Engine averaged the source pixels (0.25 m2 each) into each 30 m cell: mean x cell area / 0.25 = buildings per cell
    cell_m2 = zones.area_km2.sum() * 1e6 / (first_full > 0).sum()
    counts = np.nan_to_num(means) * cell_m2 / 0.25
    rows = []
    for lo, hi in PERIODS:
        # Cells that first flooded in this period: buildings standing there in each year
        sel = (first >= lo) & (first <= hi)
        row = {"period": f"{lo}-{hi}"}
        for i, y in enumerate(YEARS):
            row[str(y)] = int(round(counts[i][sel].sum()))
        rows.append(row)
    df = pd.DataFrame(rows)
    df.to_csv(PROC / "buildings_lost.csv", index=False)
    print(df.to_string(index=False))

if __name__ == "__main__":
    main()
