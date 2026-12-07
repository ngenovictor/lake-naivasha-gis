"""Shore-zone building footprints from Overture Maps (merges Google Open Buildings, Microsoft
ML footprints and OSM; carries height / floors where known).

Files are picked via the release STAC index (see 04b_overture_roads.py), then filtered by bbox
so only the matching row groups are read.
Output: data/raw/overture/buildings_shore.parquet, data/processed/buildings.gpkg (UTM 37S)
Box: SCENARIO_BBOX (lake-shore box extended north to -0.55 for the flood scenarios).
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import duckdb
import geopandas as gpd

from common import SCENARIO_BBOX as LAKE_BBOX, PROC, RAW, UTM

RELEASE = "2026-11-18.0"
STAC = f"https://stac.overturemaps.org/{RELEASE}/collections.parquet"

def main():
    raw = RAW / "overture" / "buildings_shore.parquet"
    raw.parent.mkdir(parents=True, exist_ok=True)
    minx, miny, maxx, maxy = LAKE_BBOX
    con = duckdb.connect()
    con.sql("INSTALL httpfs; LOAD httpfs; INSTALL spatial; LOAD spatial;")
    # Download once: building files overlapping the box, then only the buildings inside it
    if not raw.exists():
        files = [r[0] for r in con.sql(f"""
            SELECT assets.aws.href FROM '{STAC}' WHERE collection = 'building'
              AND bbox.xmin <= {maxx} AND bbox.xmax >= {minx}
              AND bbox.ymin <= {maxy} AND bbox.ymax >= {miny}""").fetchall()]
        print(f"{len(files)} building file(s)")
        con.sql(f"""
            COPY (
              SELECT id, class, height, num_floors, sources[1].dataset AS source, geometry
              FROM read_parquet({files!r})
              WHERE bbox.xmin <= {maxx} AND bbox.xmax >= {minx}
                AND bbox.ymin <= {maxy} AND bbox.ymax >= {miny}
            ) TO '{raw}' (FORMAT PARQUET)""")
    # Load into GeoPandas (geometry via WKB) and reproject to UTM for areas in m2
    df = con.sql(f"SELECT id, class, height, num_floors, source, ST_AsWKB(geometry) AS wkb FROM '{raw}'").df()
    gdf = gpd.GeoDataFrame(df.drop(columns="wkb"), geometry=gpd.GeoSeries.from_wkb(df.wkb.map(bytes)),
                           crs=4326).to_crs(UTM)
    # Footprint area: later used to tell homes (<= 300 m2) from greenhouses and other large buildings
    gdf["area_m2"] = gdf.area.round(1)
    gdf.to_file(PROC / "buildings.gpkg", layer="buildings", driver="GPKG")
    print(f"{len(gdf):,} buildings; by source:\n{gdf.source.value_counts().to_string()}")
    print(f"with height: {gdf.height.notna().sum():,}; median area {gdf.area_m2.median():.0f} m2")

if __name__ == "__main__":
    main()
