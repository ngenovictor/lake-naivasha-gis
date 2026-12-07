"""Which part of Kihoto is flooded today? From the clear Sentinel-2 scene of 2026-11-30.

Downloads B2, B3, B4, B8 (10 m) and B11 (20 m, resampled) for the Kihoto comparison area on
EPSG:3857 (same grid family as map 05), then classifies flooded ground beyond the 2026 yearly lake:
  open water      MNDWI = (B3 - B11) / (B3 + B11) > 0
  wet vegetation  water hyacinth / flooded plots: NDMI = (B8 - B11) / (B8 + B11) above a threshold
                  (floating plants over water are far wetter in SWIR than dry grass or crops)
Only cells on ground below the Nov 2025 peak (FABDEM extent, 24_scenarios.py) and connected to the
lake count, so dry fields and gardens higher up are excluded. Thresholds were set by comparing
zones in this scene: NDMI > 0.3 covers 43 % of the below-peak ground outside the lake but only 9 % of
dry land above it (irrigated crops, riparian trees); open water has MNDWI ~ +0.74. Approximate.
Output: data/raw/s2/s2_kihoto_20261130_bands_3857.tif, data/processed/kihoto_flooded_20261130.gpkg
        (layers 'flooded' and 'buildings_in_flood', the latter for Lakeview ward / Kihoto; used by map 06)
"""
import io
import sys
import zipfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import ee
import geopandas as gpd
import numpy as np
import rasterio
import requests
from rasterio import features
from scipy import ndimage
from shapely.geometry import shape

from common import EE_PROJECT, PROC, RAW

DATE = "2026-11-30"
BOX = [36.4035, -0.748, 36.4446, -0.7136]

def download():
    out = RAW / "s2" / f"s2_kihoto_{DATE.replace('-', '')}_bands_3857.tif"
    if out.exists():
        return out
    ee.Initialize(project=EE_PROJECT)
    region = ee.Geometry.Rectangle(BOX)
    img = (ee.ImageCollection("COPERNICUS/S2_SR_HARMONIZED").filterBounds(region)
           .filterDate(DATE, ee.Date(DATE).advance(1, "day")).mosaic()
           # Blue, green, red, near-infrared and short-wave infrared bands of the one cloud-free day
           .select(["B2", "B3", "B4", "B8", "B11"]).toInt16())
    url = img.getDownloadURL({"region": region, "crs": "EPSG:3857", "scale": 10, "format": "GEO_TIFF"})
    r = requests.get(url, timeout=50)
    r.raise_for_status()
    data = r.content
    if data[:2] == b"PK":
        with zipfile.ZipFile(io.BytesIO(data)) as z:
            data = z.read(next(n for n in z.namelist() if n.endswith(".tif")))
    out.write_bytes(data)
    return out

def main():
    path = download()
    with rasterio.open(path) as s:
        b2, b3, b4, b8, b11 = s.read().astype("float32")
    # Open water: MNDWI > 0; wet or floating vegetation: NDMI > 0.3
    mndwi = (b3 - b11) / (b3 + b11 + 1e-6)
    ndmi = (b8 - b11) / (b8 + b11 + 1e-6)
    ndvi = (b8 - b4) / (b8 + b4 + 1e-6)
    with rasterio.open(path) as s:
        tr, crs, sh = s.transform, s.crs, (s.height, s.width)
    lake = gpd.read_file(PROC / "shorelines.gpkg", layer="shorelines")
    lake = lake[(lake.year == 2026) & (lake.source == "S2")].to_crs(crs)
    peak = gpd.read_file(PROC / "scenarios.gpkg", layer="peak_2025").to_crs(crs)
    m_lake = features.geometry_mask(lake.geometry, sh, tr, invert=True)
    # Search only below the 2025 peak and outside the 2026 yearly lake
    m_peak = features.geometry_mask(peak.geometry, sh, tr, invert=True) & ~m_lake
    wet = m_peak & ((mndwi > 0) | (ndmi > 0.3))
    lab, _ = ndimage.label(wet | m_lake, structure=np.ones((3, 3)))
    # Keep wet patches connected to the lake; a 1-pixel opening removes noise but keeps clear open water
    keep = np.isin(lab, np.unique(lab[m_lake])) & wet
    keep = ndimage.binary_opening(keep, iterations=1) | (keep & (mndwi > 0))
    geoms = [shape(g) for g, v in features.shapes(keep.astype("uint8"), mask=keep, transform=tr) if v]
    g = gpd.GeoDataFrame(geometry=geoms, crs=crs).dissolve().explode(index_parts=False)
    # Measure in UTM metres
    g = g.to_crs(32737)
    g = g[g.area >= 1000].copy()  # drop specks < 0.1 ha
    g["kind"] = "flooded or water-logged (water / floating vegetation)"
    g["date"] = DATE
    out = PROC / "kihoto_flooded_20261130.gpkg"
    g.to_file(out, layer="flooded", driver="GPKG")
    b = gpd.read_file(PROC / "buildings.gpkg", layer="buildings")
    inside = gpd.sjoin(b[["area_m2", "geometry"]], g[["geometry"]], predicate="intersects").drop_duplicates(subset="geometry")
    wards = gpd.read_file(PROC / "admin.gpkg", layer="wards").to_crs(g.crs)
    # Kihoto (Lakeview ward): flooded area and the buildings in it
    fk = gpd.overlay(g, wards[wards.name == "Lakeview"][["geometry"]], how="intersection")
    bk = gpd.sjoin(b[["area_m2", "geometry"]].to_crs(g.crs), fk[["geometry"]], predicate="intersects").drop_duplicates(subset="geometry")
    bk.to_file(out, layer="buildings_in_flood", driver="GPKG")
    print(f"Lakeview ward (Kihoto): flooded {fk.area.sum() / 1e4:.0f} ha; buildings in it {len(bk)}; homes {(bk.area_m2 <= 300).sum()}")
    print(f"flooded today beyond the yearly lake: {g.area.sum() / 1e6:.2f} km2 in {len(g)} patches; "
          f"buildings touching it: {len(inside):,} (homes <= 300 m2: {(inside.area_m2 <= 300).sum():,})")

if __name__ == "__main__":
    main()
