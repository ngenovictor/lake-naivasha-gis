"""News layer: hand-curated, dated stories about the rising lake, each placed at the place it names.

Source of truth is news/news.csv (committed). Each row was read in full (2026-12-05); paywalled
or unreachable articles were left out. Positions: Overture Places or OSM Nominatim for named
places (Sanctuary Farm, Karagita, Kamere Beach, Lake Oloiden), the centre of the low-lying Kihoto
patches (step 17) for Kihoto, and the lake centre for whole-lake stories.
Output: data/processed/news.gpkg (layer 'news')
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import geopandas as gpd
import pandas as pd

from common import PROC, ROOT

def main():
    df = pd.read_csv(ROOT / "news" / "news.csv", parse_dates=["date"])
    # Each story is a point at the place it reports on (lon/lat in news.csv)
    gdf = gpd.GeoDataFrame(df, geometry=gpd.points_from_xy(df.lon, df.lat), crs=4326)
    gdf["date"] = gdf.date.dt.strftime("%Y-%m-%d")
    gdf.to_file(PROC / "news.gpkg", layer="news", driver="GPKG")
    print(f"{len(gdf)} stories, {gdf.date.min()} .. {gdf.date.max()}")
    print(gdf.groupby("place").size().sort_values(ascending=False).to_string())

if __name__ == "__main__":
    main()
