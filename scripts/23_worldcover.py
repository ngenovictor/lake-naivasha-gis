"""ESA WorldCover 10 m land cover (v200, 2021) for the lake-shore box via Earth Engine.

Classes: 10 tree cover, 20 shrubland, 30 grassland, 40 cropland, 50 built-up, 60 bare/sparse,
70 snow/ice, 80 permanent water, 90 herbaceous wetland, 95 mangroves, 100 moss/lichen.
Downloaded on its native grid. Manually: https://esa-worldcover.org (tile S03E036) or the
Code Editor (ESA/WorldCover/v200), clipped to the shore box.
Output: data/raw/worldcover/worldcover_2021_shore.tif
Box: SCENARIO_BBOX (lake-shore box extended north to -0.55 for the flood scenarios).
"""
import io
import sys
import zipfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import ee
import requests

from common import EE_PROJECT, SCENARIO_BBOX as LAKE_BBOX, RAW

def main():
    out = RAW / "worldcover" / "worldcover_2021_shore.tif"
    out.parent.mkdir(parents=True, exist_ok=True)
    if out.exists():
        return
    ee.Initialize(project=EE_PROJECT)
    # ESA WorldCover 2021 (v200), 10 m land cover, on its own grid
    img = ee.ImageCollection("ESA/WorldCover/v200").first()
    proj = img.projection().getInfo()
    url = img.getDownloadURL({"region": ee.Geometry.Rectangle(list(LAKE_BBOX)), "crs": proj["crs"],
                              "crs_transform": proj["transform"], "format": "GEO_TIFF"})
    r = requests.get(url, timeout=50)
    r.raise_for_status()
    data = r.content
    # Earth Engine sometimes returns a zip: unpack the GeoTIFF
    if data[:2] == b"PK":
        with zipfile.ZipFile(io.BytesIO(data)) as z:
            data = z.read(next(n for n in z.namelist() if n.endswith(".tif")))
    out.write_bytes(data)
    print(f"downloaded {len(data) / 1e6:.1f} MB")

if __name__ == "__main__":
    main()
