"""Shore-zone roads (all classes) from Overture Maps transportation segments.

Fallback for when Overpass is unavailable. Overture segments are derived from OSM (ODbL).
A bbox query over the whole release has to read every file footer from us-west-2, which is
too slow from here, so the release's STAC index (collections.parquet, one row per file with
its bbox) is used to pick only the files that cover the box.
Output: data/raw/overture/roads_shore.parquet
Box: SCENARIO_BBOX (lake-shore box extended north to -0.55 for the flood scenarios).
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import duckdb

from common import SCENARIO_BBOX as LAKE_BBOX, RAW

RELEASE = "2026-11-18.0"
STAC = f"https://stac.overturemaps.org/{RELEASE}/collections.parquet"

# Overture's STAC index lists every GeoParquet file with its bounding box: pick the files that overlap ours
def files_for(con, collection, bbox):
    minx, miny, maxx, maxy = bbox
    rows = con.sql(f"""
        SELECT assets.aws.href FROM '{STAC}'
        WHERE collection = '{collection}'
          AND bbox.xmin <= {maxx} AND bbox.xmax >= {minx}
          AND bbox.ymin <= {maxy} AND bbox.ymax >= {miny}""").fetchall()
    return [r[0] for r in rows]

def main():
    out = RAW / "overture" / "roads_shore.parquet"
    out.parent.mkdir(parents=True, exist_ok=True)
    minx, miny, maxx, maxy = LAKE_BBOX
    con = duckdb.connect()
    # DuckDB extensions: read files over HTTPS/S3 and handle geometries
    con.sql("INSTALL httpfs; LOAD httpfs; INSTALL spatial; LOAD spatial;")
    files = files_for(con, "segment", LAKE_BBOX)
    print(f"{len(files)} segment file(s)")
    # Keep road segments inside the box (filtering on Overture's bbox column, no geometry test needed) and save locally
    con.sql(f"""
        COPY (
          SELECT id, class, subclass, names.primary AS name, geometry
          FROM read_parquet({files!r})
          WHERE subtype = 'road'
            AND bbox.xmin <= {maxx} AND bbox.xmax >= {minx}
            AND bbox.ymin <= {maxy} AND bbox.ymax >= {miny}
        ) TO '{out}' (FORMAT PARQUET)
    """)
    # Quick check: segments per road class
    print(con.sql(f"SELECT class, COUNT(*) n FROM '{out}' GROUP BY 1 ORDER BY 2 DESC").fetchall())

if __name__ == "__main__":
    main()
