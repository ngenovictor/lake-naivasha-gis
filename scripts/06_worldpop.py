"""WorldPop 100 m population counts for the watershed box via Earth Engine.

R2025A (2015-2030, includes projections) for recent/future years, and the older GP/100m
release for 2000 and 2010. Downloaded on WorldPop's native grid (crs_transform), so the
per-pixel counts are not resampled.
Output: data/raw/worldpop/worldpop_<year>.tif (EPSG:4326, people per ~100 m cell)
"""
import io
import sys
import zipfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import ee
import requests

from common import EE_PROJECT, RAW, WATERSHED_BBOX

NEW = "WorldPop/GP/100m/R2025A/v1/pop"
OLD = "WorldPop/GP/100m/pop"  # deprecated, but the only source for pre-2015 years
YEARS = {2000: OLD, 2010: OLD, 2015: NEW, 2020: NEW, 2024: NEW, 2026: NEW, 2030: NEW}

def main():
    ee.Initialize(project=EE_PROJECT)
    out_dir = RAW / "worldpop"
    out_dir.mkdir(parents=True, exist_ok=True)
    region = ee.Geometry.Rectangle(list(WATERSHED_BBOX))
    for year, coll in YEARS.items():
        out = out_dir / f"worldpop_{year}.tif"
        if out.exists():
            continue
        # Kenya's raster for that year; the band is renamed 'population' (names differ between releases)
        img = (ee.ImageCollection(coll).filter(ee.Filter.eq("country", "KEN"))
               .filter(ee.Filter.eq("year", year)).first())
        band = "population"
        img = img.select([img.bandNames().get(0)], [band])
        # Download on WorldPop's own ~100 m grid
        proj = img.projection().getInfo()
        url = img.getDownloadURL({"region": region, "crs": proj["crs"],
                                  "crs_transform": proj["transform"], "format": "GEO_TIFF"})
        r = requests.get(url, timeout=40)
        r.raise_for_status()
        data = r.content
        if data[:2] == b"PK":  # some responses come zipped
            with zipfile.ZipFile(io.BytesIO(data)) as z:
                data = z.read(next(n for n in z.namelist() if n.endswith(".tif")))
        out.write_bytes(data)
        print(f"{year}: {len(data) / 1e6:.1f} MB from {coll}")

if __name__ == "__main__":
    main()
