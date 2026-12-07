"""JRC Global Surface Water yearly water classes (1984-2021) for the lake-shore box.

Years are stacked as bands (one band per year) and pulled in two chunks via getDownloadURL,
on the JRC native 30 m grid. Classes: 0 no data, 1 not water, 2 seasonal water, 3 permanent water.
Output: data/raw/jrc/jrc_yearly_<first>_<last>.tif (band i = year first+i)
"""
import io
import sys
import zipfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import ee
import requests

from common import EE_PROJECT, LAKE_BBOX, RAW

COLL = "JRC/GSW1_4/YearlyHistory"
# Two downloads of ~19 years each: one request per chunk stays under Earth Engine's size and time limits
CHUNKS = [(1984, 2002), (2003, 2021)]

def main():
    ee.Initialize(project=EE_PROJECT)
    out_dir = RAW / "jrc"
    out_dir.mkdir(parents=True, exist_ok=True)
    region = ee.Geometry.Rectangle(list(LAKE_BBOX))
    coll = ee.ImageCollection(COLL)
    # Download on JRC's own 30 m grid (no resampling)
    proj = coll.first().projection().getInfo()
    for first, last in CHUNKS:
        out = out_dir / f"jrc_yearly_{first}_{last}.tif"
        if out.exists():
            continue
        # One band per year (y1984, y1985, ...): waterClass 0 = no data, 1 = not water, 2 = seasonal, 3 = permanent
        imgs = [coll.filter(ee.Filter.eq("year", y)).first().select(["waterClass"], [f"y{y}"])
                for y in range(first, last + 1)]
        stack = ee.Image.cat(imgs).toByte()
        url = stack.getDownloadURL({"region": region, "crs": proj["crs"], "crs_transform": proj["transform"],
                                    "format": "GEO_TIFF"})
        r = requests.get(url, timeout=45)
        r.raise_for_status()
        data = r.content
        # Earth Engine sometimes returns a zip: unpack the GeoTIFF
        if data[:2] == b"PK":
            with zipfile.ZipFile(io.BytesIO(data)) as z:
                data = z.read(next(n for n in z.namelist() if n.endswith(".tif")))
        out.write_bytes(data)
        print(f"{first}-{last}: {len(data) / 1e6:.1f} MB")

if __name__ == "__main__":
    main()
