"""Admin boundaries from geoBoundaries (gbOpen, KEN): counties (ADM1), constituencies (ADM2)
and wards (ADM3, 1,452 units; source credited by geoBoundaries as Benedict Aboki Omare and
George Omare, 2020).

Keeps the units that intersect the watershed, at full extent (for labels and totals), plus the
wards clipped to the watershed (for watershed-only stats).
Also writes a simplified Kenya outline (ADM1 dissolved) for map locator insets.
Output: data/processed/admin.gpkg, layers counties, constituencies, wards, wards_in_watershed, kenya_outline
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import geopandas as gpd
import requests

from common import PROC, RAW, UTM

API = "https://www.geoboundaries.org/api/current/gbOpen/KEN/{level}/"
LEVELS = {"ADM1": "counties", "ADM2": "constituencies", "ADM3": "wards"}

def download(level):
    out = RAW / "admin" / f"geoBoundaries-KEN-{level}.geojson"
    out.parent.mkdir(parents=True, exist_ok=True)
    if not out.exists():
        meta = requests.get(API.format(level=level), timeout=20).json()
        r = requests.get(meta["gjDownloadURL"], timeout=45)
        r.raise_for_status()
        out.write_bytes(r.content)
        print(f"{level}: {len(r.content) / 1e6:.1f} MB")
    return out

def main():
    ws = gpd.read_file(PROC / "watershed.gpkg", layer="watershed").to_crs(UTM)
    for level, name in LEVELS.items():
        gdf = gpd.read_file(download(level)).to_crs(UTM)
        gdf = gdf.rename(columns={"shapeName": "name"})[["name", "shapeID", "geometry"]]
        hit = gdf[gdf.intersects(ws.geometry.iloc[0])].copy()
        hit["area_km2"] = (hit.area / 1e6).round(2)
        hit.to_file(PROC / "admin.gpkg", layer=name, driver="GPKG")
        print(f"{name}: {len(hit)} intersect the watershed")
        if level == "ADM3":
            clipped = gpd.clip(hit, ws)
            clipped["area_in_ws_km2"] = (clipped.area / 1e6).round(2)
            clipped = clipped[clipped.area_in_ws_km2 > 0.5]
            clipped.to_file(PROC / "admin.gpkg", layer="wards_in_watershed", driver="GPKG")
            print("wards with >0.5 km2 in the watershed:", len(clipped))
            print(", ".join(sorted(clipped.name)))
    adm1 = gpd.read_file(download("ADM1"))
    gpd.GeoDataFrame({"name": ["Kenya"]}, geometry=[adm1.union_all().simplify(0.01)], crs=adm1.crs).to_file(
        PROC / "admin.gpkg", layer="kenya_outline", driver="GPKG")

if __name__ == "__main__":
    main()
