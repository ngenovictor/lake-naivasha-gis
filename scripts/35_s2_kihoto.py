"""Sentinel-2 true colour over the Kihoto comparison area (same extent as map 04 / the Google screenshot).

Scene: the latest one with no cloud over the area by its own SCL cloud mask (not the whole-tile figure):
2026-11-30 (tiles 36MZE + 37MBV, same date, mosaicked). Bands B4/B3/B2 at 10 m, stretched 0-2200
(gamma 1.1), exported on EPSG:3857 so it overlays the georeferenced Google image directly.
Copernicus Sentinel-2 data are free and open (credit: contains modified Copernicus Sentinel data 2026).
Output: data/processed/s2_kihoto_20261130_3857.tif (RGB uint8)
"""
import io
import sys
import zipfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import ee
import requests

from common import EE_PROJECT, PROC

DATE = "2026-11-30"
BOX = [36.4035, -0.748, 36.4446, -0.7136]

def main():
    ee.Initialize(project=EE_PROJECT)
    region = ee.Geometry.Rectangle(BOX)
    # The scenes from that one day, mosaicked, as a true-colour picture (red, green, blue bands)
    img = (ee.ImageCollection("COPERNICUS/S2_SR_HARMONIZED").filterBounds(region)
           .filterDate(DATE, ee.Date(DATE).advance(1, "day")).mosaic()
           .visualize(bands=["B4", "B3", "B2"], min=0, max=2200, gamma=1.1))
    # Web Mercator at 10 m, to lay over the georeferenced screenshot
    url = img.getDownloadURL({"region": region, "crs": "EPSG:3857", "scale": 10, "format": "GEO_TIFF"})
    r = requests.get(url, timeout=50)
    r.raise_for_status()
    data = r.content
    if data[:2] == b"PK":
        with zipfile.ZipFile(io.BytesIO(data)) as z:
            data = z.read(next(n for n in z.namelist() if n.endswith(".tif")))
    out = PROC / f"s2_kihoto_{DATE.replace('-', '')}_3857.tif"
    out.write_bytes(data)
    print(f"wrote {out} ({len(data) / 1e6:.1f} MB)")

if __name__ == "__main__":
    main()
