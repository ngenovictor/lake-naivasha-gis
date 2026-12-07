"""Merge watershed main roads (OSM/Overpass) with shore-zone roads of every class (Overture).

Overture classes follow OSM highway values, so both share one 'class' field.
Main-road ways inside the shore box are dropped in favour of the Overture copies to avoid duplicates.
Output: data/processed/roads.gpkg (layer 'roads', UTM 37S) with fields class, name, source, length_m
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import duckdb
import geopandas as gpd
import pandas as pd
from shapely.geometry import box

from common import SCENARIO_BBOX, PROC, RAW, UTM

def main():
    # Main roads over the watershed from OSM (04_osm.py)
    main_roads = gpd.read_file(RAW / "osm" / "roads_main.gpkg").rename(columns={"highway": "class"})
    main_roads["source"] = "OSM (Overpass)"
    con = duckdb.connect()
    con.sql("INSTALL spatial; LOAD spatial;")
    # All roads near the shore from Overture (04b)
    df = con.sql(f"SELECT class, name, ST_AsWKB(geometry) AS wkb "
                 f"FROM '{RAW / 'overture' / 'roads_shore.parquet'}'").df()
    shore = gpd.GeoDataFrame(df.drop(columns="wkb"),
                             geometry=gpd.GeoSeries.from_wkb(df.wkb.map(bytes)), crs=4326)
    shore["source"] = "Overture (from OSM)"
    shore_box = box(*SCENARIO_BBOX)  # the box Overture shore roads cover (04b)
    # Drop OSM roads inside the shore box, where Overture already has them all (no duplicates)
    main_roads = main_roads[~main_roads.intersects(shore_box)]
    roads = pd.concat([main_roads[["class", "name", "source", "geometry"]],
                       shore[["class", "name", "source", "geometry"]]], ignore_index=True)
    roads = gpd.GeoDataFrame(roads, crs=4326).to_crs(UTM)
    # Lengths in metres (UTM)
    roads["length_m"] = roads.length.round(1)
    roads.to_file(PROC / "roads.gpkg", layer="roads", driver="GPKG")
    km = roads.groupby("class").length_m.sum().div(1000).round(1).sort_values(ascending=False)
    print(f"{len(roads)} segments, {roads.length_m.sum() / 1000:.0f} km\n", km.head(10).to_string())

if __name__ == "__main__":
    main()
