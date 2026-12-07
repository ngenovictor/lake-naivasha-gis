"""Annual rainfall over the Lake Naivasha watershed from CHIRPS (UCSB-CHG/CHIRPS/DAILY), 1981 to date.

Mean of the daily totals summed per year, averaged over the watershed polygon (5 km CHIRPS cells).
The current year is partial; 'days' records how many days it covers.
Manually: Earth Engine Code Editor, filter CHIRPS by year, .sum(), reduceRegion(mean) over the watershed.
Output: data/processed/rainfall_watershed_annual.csv (year, rain_mm, days)
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import ee
import geopandas as gpd
import pandas as pd

from common import EE_PROJECT, PROC

def main():
    ee.Initialize(project=EE_PROJECT)
    ws = gpd.read_file(PROC / "watershed.gpkg", layer="watershed").to_crs(4326)
    # Watershed as an Earth Engine geometry (simplified ~200 m to keep the request small)
    geom = ee.Geometry(ws.geometry.iloc[0].simplify(0.002).__geo_interface__)
    chirps = ee.ImageCollection("UCSB-CHG/CHIRPS/DAILY")
    # Latest CHIRPS day: the current year is partial ('days' records how many)
    last = ee.Date(chirps.aggregate_max("system:time_start")).format("YYYY-MM-dd").getInfo()
    years = list(range(1981, int(last[:4]) + 1))

    def per_year(y):
        y = ee.Number(y)
        # Sum the year's daily rasters, then average over the watershed at CHIRPS's 5 km scale
        c = chirps.filterDate(ee.Date.fromYMD(y, 1, 1), ee.Date.fromYMD(y.add(1), 1, 1))
        v = c.sum().reduceRegion(ee.Reducer.mean(), geom, 5000).get("precipitation")
        return ee.Feature(None, {"year": y, "rain_mm": v, "days": c.size()})

    # All years computed server-side in one request
    fc = ee.FeatureCollection(ee.List(years).map(per_year)).getInfo()
    df = pd.DataFrame([f["properties"] for f in fc["features"]])
    df["rain_mm"] = df.rain_mm.round(0)
    df.to_csv(PROC / "rainfall_watershed_annual.csv", index=False)
    print(f"CHIRPS to {last}")
    print(df.to_string(index=False))

if __name__ == "__main__":
    main()
