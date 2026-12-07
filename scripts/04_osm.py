"""Main roads (motorway..tertiary) for the whole watershed from OSM via Overpass.

An all-classes query over the watershed box is too heavy for Overpass, and Overpass was
unreliable when this was built, so every-class roads for the lake shore come from Overture
instead (04b_overture_roads.py). 05_roads.py merges the two.
Output: data/raw/osm/roads_main.gpkg (EPSG:4326, clipped to the watershed)
Raw responses are kept in data/raw/osm/.
"""
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import geopandas as gpd
import requests
from shapely.geometry import LineString

from common import PROC, RAW

# Main instance first, then public mirrors (the main one often 502s under load).
OVERPASS = [
    "https://overpass-api.de/api/interpreter",
    "https://overpass.private.coffee/api/interpreter",
    "https://overpass.kumi.systems/api/interpreter",
]
HEADERS = {"User-Agent": "lake-naivasha-gis/0.1 (research script)"}

def fetch(name, query):
    out = RAW / "osm" / f"{name}.json"
    out.parent.mkdir(parents=True, exist_ok=True)
    if not out.exists():
        for url in OVERPASS:
            try:
                r = requests.post(url, data={"data": query}, headers=HEADERS, timeout=40)
                r.raise_for_status()
                json.loads(r.content)  # mirrors can return an HTML error page with HTTP 200
                break
            except (requests.RequestException, ValueError) as exc:
                print(f"{name}: {url} failed ({exc.__class__.__name__}), trying next")
        else:
            raise SystemExit(f"{name}: all Overpass endpoints failed")
        out.write_bytes(r.content)
        print(f"{name}: {len(r.content) / 1e6:.1f} MB from {url}")
    return json.loads(out.read_text())

def main():
    ws = gpd.read_file(PROC / "watershed.gpkg", layer="watershed").to_crs(4326)
    w, s, e, n = ws.total_bounds
    # Overpass wants the box as south,west,north,east
    bb = f"{s:.4f},{w:.4f},{n:.4f},{e:.4f}"

    main = fetch("roads_main", f'[out:json][timeout:45];way["highway"~"^(motorway|trunk|primary|secondary|tertiary)(_link)?$"]({bb});out tags geom;')
    # Each way's node coordinates -> a line; then clip to the watershed polygon
    rows = [{"osm_id": el["id"], "highway": el["tags"].get("highway"), "name": el["tags"].get("name"),
             "geometry": LineString([(p["lon"], p["lat"]) for p in el["geometry"]])}
            for el in main["elements"] if el["type"] == "way" and len(el.get("geometry", [])) > 1]
    rg = gpd.clip(gpd.GeoDataFrame(rows, crs=4326), ws)
    out = RAW / "osm" / "roads_main.gpkg"
    rg.to_file(out, driver="GPKG")
    print(f"main roads: {len(rg)} ways -> {out.name}\n", rg.highway.value_counts().to_string())


if __name__ == "__main__":
    main()
