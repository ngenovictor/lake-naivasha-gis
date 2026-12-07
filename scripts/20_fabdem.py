"""FABDEM (bare-earth Copernicus GLO-30: trees and buildings removed; Hawker et al. 2022) for the
lake-shore box, via the Earth Engine community catalogue (projects/sat-io/open-datasets/FABDEM).

GLO-30 is a surface model: tree canopy and roofs read as high ground, which makes a bathtub flood
skip wooded and built-up shore (exactly where buildings and people are). FABDEM fixes that.
Downloaded on its native 1-arcsecond grid, then warped onto the dem_glo30_utm.tif grid (30 m,
UTM 37S, bilinear) so it can be swapped in directly; cells outside the shore box are 0 (nodata).
FABDEM licence: CC BY-NC-SA 4.0 (non-commercial).
Output: data/raw/fabdem/fabdem_shore_4326.tif, data/processed/fabdem_utm.tif
Box: SCENARIO_BBOX (lake-shore box extended north to -0.55 for the flood scenarios).
"""
import io
import subprocess
import sys
import zipfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import ee
import rasterio
import requests

from common import EE_PROJECT, SCENARIO_BBOX as LAKE_BBOX, PROC, RAW

def main():
    raw = RAW / "fabdem" / "fabdem_shore_4326.tif"
    raw.parent.mkdir(parents=True, exist_ok=True)
    if not raw.exists():
        ee.Initialize(project=EE_PROJECT)
        # FABDEM (bare earth: GLO-30 with forests and buildings removed) from the Earth Engine community catalogue
        c = ee.ImageCollection("projects/sat-io/open-datasets/FABDEM")
        region = ee.Geometry.Rectangle(list(LAKE_BBOX))
        proj = c.filterBounds(region).first().projection().getInfo()
        url = c.filterBounds(region).mosaic().toFloat().getDownloadURL(
            {"region": region, "crs": proj["crs"], "crs_transform": proj["transform"], "format": "GEO_TIFF"})
        r = requests.get(url, timeout=50)
        r.raise_for_status()
        data = r.content
        if data[:2] == b"PK":
            with zipfile.ZipFile(io.BytesIO(data)) as z:
                data = z.read(next(n for n in z.namelist() if n.endswith(".tif")))
        raw.write_bytes(data)
        print(f"downloaded {len(data) / 1e6:.1f} MB")
    # Reproject onto exactly the GLO-30 UTM grid (same extent and size) so the two DEMs compare cell by cell
    with rasterio.open(PROC / "dem_glo30_utm.tif") as ref:
        b, w, h = ref.bounds, ref.width, ref.height
    subprocess.run(["gdalwarp", "-q", "-overwrite", "-t_srs", "EPSG:32737", "-te", str(b.left), str(b.bottom),
                    str(b.right), str(b.top), "-ts", str(w), str(h), "-r", "bilinear", "-dstnodata", "0",
                    "-co", "COMPRESS=DEFLATE", "-co", "TILED=YES", str(raw), str(PROC / "fabdem_utm.tif")], check=True)
    print("wrote", PROC / "fabdem_utm.tif")

if __name__ == "__main__":
    main()
