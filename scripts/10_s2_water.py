"""Sentinel-2 water observation counts (2016-2026), by quarter, for the lake-shore box via Earth Engine.

Per scene: S2 L2A (harmonized), clouds/shadows/cirrus masked with the SCL band, water where
MNDWI = (B3 - B11) / (B3 + B11) > 0. Per quarter we download two counts per pixel:
'water' (clear observations that are water) and 'clear' (clear observations). Summing the
quarters gives the exact annual frequency (12_shorelines.py), and the quarters show the
seasonal swing. On the JRC 30 m grid so it lines up with 09_jrc_yearly.py.

Why quarters: the L2A archive is dense from late 2018 (~250 scenes/yr), and a synchronous
request for a whole year runs past a minute. Batch exports to EE assets would avoid that, but
the new Cloud project has no asset root. From 2019 scenes are pre-filtered to < 20 % cloud
(SCL still masks per pixel); 2016-2018 keep < 70 % because the archive is sparse then.

Output: data/raw/s2/s2_counts_<year>_q<n>.tif  (band 1 = water count, band 2 = clear count, uint16)
"""
import io
import sys
import zipfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import ee
import requests

from common import EE_PROJECT, LAKE_BBOX, RAW

YEARS = range(2016, 2027)
QUARTERS = {1: ("01-01", "04-01"), 2: ("04-01", "07-01"), 3: ("07-01", "10-01"), 4: ("10-01", None)}
BAD_SCL = [0, 1, 3, 8, 9, 10, 11]  # no data, saturated, cloud shadow, cloud med/high, cirrus, snow
OUT_DIR = RAW / "s2"

def counts(img):
    # Clear = the scene classification (SCL) is not cloud, shadow, cirrus, snow or no data
    clear = img.select("SCL").remap(BAD_SCL, [0] * len(BAD_SCL), 1).eq(1)
    # Water = MNDWI (green vs short-wave infrared) above 0
    wet = img.normalizedDifference(["B3", "B11"]).gt(0)
    return ee.Image.cat(wet.And(clear).rename("water"), clear.rename("clear")).toUint16()

def main():
    ee.Initialize(project=EE_PROJECT)
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    region = ee.Geometry.Rectangle(list(LAKE_BBOX))
    # Download on the JRC 30 m grid, so Sentinel-2 years line up with JRC years
    proj = ee.ImageCollection("JRC/GSW1_4/YearlyHistory").first().projection().getInfo()
    for year in YEARS:
        for q, (start, end) in QUARTERS.items():
            out = OUT_DIR / f"s2_counts_{year}_q{q}.tif"
            if out.exists():
                continue
            end_date = f"{year}-{end}" if end else f"{year + 1}-01-01"
            coll = (ee.ImageCollection("COPERNICUS/S2_SR_HARMONIZED").filterBounds(region)
                    .filterDate(f"{year}-{start}", end_date)
                    # Skip very cloudy scenes (looser before 2019, when there are few scenes)
                    .filter(ee.Filter.lt("CLOUDY_PIXEL_PERCENTAGE", 70 if year < 2019 else 20)))
            # Per pixel: how many clear looks, and how many of them showed water, this quarter
            img = coll.map(counts).sum().unmask(0).toUint16()
            url = img.getDownloadURL({"region": region, "crs": proj["crs"], "crs_transform": proj["transform"],
                                      "format": "GEO_TIFF"})
            r = requests.get(url, timeout=45)
            r.raise_for_status()
            data = r.content
            if data[:2] == b"PK":
                with zipfile.ZipFile(io.BytesIO(data)) as z:
                    data = z.read(next(n for n in z.namelist() if n.endswith(".tif")))
            out.write_bytes(data)
            print(f"{year} q{q}: {len(data) / 1e6:.2f} MB", flush=True)

if __name__ == "__main__":
    main()
