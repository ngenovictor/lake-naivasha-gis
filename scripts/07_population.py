"""Clean WorldPop rasters (set nodata) and total population inside the watershed per year.

Output: data/processed/worldpop_<year>.tif (nodata=-1), data/processed/population_watershed.csv
"""
import csv
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import geopandas as gpd
import numpy as np
import rasterio
from rasterio.mask import mask

from common import PROC, RAW

def main():
    # Watershed polygon in lon/lat, the WorldPop rasters' CRS
    ws = gpd.read_file(PROC / "watershed.gpkg", layer="watershed").to_crs(4326)
    rows = []
    for src_path in sorted((RAW / "worldpop").glob("worldpop_*.tif")):
        year = int(src_path.stem.split("_")[1])
        with rasterio.open(src_path) as src:
            data = src.read(1)
            prof = src.profile
        # Negative values are no data: set them to -1 and declare -1 as nodata
        data = np.where(data < 0, -1, data).astype("float32")
        prof.update(nodata=-1, dtype="float32", compress="deflate")
        out = PROC / src_path.name
        with rasterio.open(out, "w", **prof) as dst:
            dst.write(data, 1)
        # Sum the people inside the watershed
        with rasterio.open(out) as src:
            clipped, _ = mask(src, ws.geometry, nodata=-1)
        total = clipped[clipped >= 0].sum()
        rows.append({"year": year, "population": round(float(total))})
        print(f"{year}: {total:,.0f} people in the watershed")
    with open(PROC / "population_watershed.csv", "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=["year", "population"])
        w.writeheader()
        w.writerows(rows)

if __name__ == "__main__":
    main()
