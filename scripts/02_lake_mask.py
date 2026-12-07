"""Lake mask from the DEM: cells at or below the DEM lake surface, connected to the lake centre.

Used as the 'real depression' input for r.watershed (the lake is a closed basin).
Output: data/processed/lake_dem_mask.tif (1 = lake, 0 = not), UTM grid of dem_glo30_utm.tif.
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import numpy as np
import rasterio
from pyproj import Transformer
from scipy import ndimage

from common import LAKE_CENTRE, PROC, UTM

def main():
    with rasterio.open(PROC / "dem_glo30_utm.tif") as src:
        dem = src.read(1)
        prof = src.profile
        # Lake centre (lon/lat) -> UTM -> row/column in the DEM
        x, y = Transformer.from_crs("EPSG:4326", UTM, always_xy=True).transform(*LAKE_CENTRE)
        r, c = src.index(x, y)
    # The DEM stores the lake as a flat surface: read its height at the centre
    surface = dem[r, c]
    # Cells within 0.5 m of that surface (0 = no data)
    low = (dem <= surface + 0.5) & (dem > 0)
    # Keep only the connected patch that contains the lake centre
    lab, _ = ndimage.label(low)
    lake = lab == lab[r, c]
    print(f"lake surface {surface:.1f} m, lake cells {lake.sum()}, area {lake.sum() * 900 / 1e6:.1f} km2")
    # Write a 0/1 mask on the DEM's grid
    prof.update(dtype="uint8", nodata=0, compress="deflate")
    with rasterio.open(PROC / "lake_dem_mask.tif", "w", **prof) as dst:
        dst.write(lake.astype("uint8"), 1)

if __name__ == "__main__":
    main()
