"""Delineate the Lake Naivasha watershed from r.watershed D8 drainage.

A cell is in the watershed if its downstream path ends in the lake mask. Paths are resolved
with pointer jumping (next = next[next]) instead of walking each cell.
GRASS D8 codes: 1=NE 2=N 3=NW 4=W 5=SW 6=S 7=SE 8=E; <=0 means it leaves the region / sinks.
Output: data/processed/watershed.gpkg (layer 'watershed'), watershed_mask.tif

Inputs made in QGIS (Processing) before this script:
  grass:r.watershed  elevation=dem_glo30_utm.tif depression=lake_dem_mask.tif threshold=5000 -s
                     -> drainage_d8.tif, accumulation.tif, streams.tif
After it:
  grass:r.to.vect    streams.tif type=line -> streams_all.gpkg
  native:clip        streams_all.gpkg by watershed.gpkg -> streams.gpkg
  gdal_polygonize.py lake_dem_mask.tif -> lake_dem.gpkg;  gdaldem hillshade -multidirectional -z 2
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import geopandas as gpd
import numpy as np
import rasterio
from rasterio import features
from scipy import ndimage
from shapely.geometry import shape

from common import PROC, UTM

# GRASS r.watershed drainage codes -> (row, column) step to the downslope neighbour
DR = {1: (-1, 1), 2: (-1, 0), 3: (-1, -1), 4: (0, -1), 5: (1, -1), 6: (1, 0), 7: (1, 1), 8: (0, 1)}

def main():
    with rasterio.open(PROC / "drainage_d8.tif") as src:
        drain = src.read(1)
        prof, transform = src.profile, src.transform
    with rasterio.open(PROC / "lake_dem_mask.tif") as src:
        lake = src.read(1).astype(bool)

    h, w = drain.shape
    # nxt[cell] = the cell water flows to; lake cells and edge-leaving cells point to themselves
    idx = np.arange(h * w, dtype=np.int64).reshape(h, w)
    nxt = idx.copy()
    rows, cols = np.indices((h, w))
    for code, (dr, dc) in DR.items():
        m = (drain == code) & ~lake
        r2, c2 = rows[m] + dr, cols[m] + dc
        ok = (r2 >= 0) & (r2 < h) & (c2 >= 0) & (c2 < w)
        tgt = np.where(ok, r2.clip(0, h - 1) * w + c2.clip(0, w - 1), idx[m])
        nxt[m] = tgt
    # Pointer jumping: follow the flow two, four, eight... steps at once until every cell points to where its water ends up
    nxt = nxt.ravel()
    for i in range(40):  # 2^40 steps is far beyond any path length
        new = nxt[nxt]
        if np.array_equal(new, nxt):
            break
        nxt = new
    print(f"pointer jumping converged after {i} rounds")

    # Watershed = cells whose water ends in the lake, plus the lake; fill enclosed holes
    basin = lake.ravel()[nxt].reshape(h, w) | lake
    basin = ndimage.binary_fill_holes(basin)
    edge = basin[0].any() or basin[-1].any() or basin[:, 0].any() or basin[:, -1].any()
    area = basin.sum() * abs(transform.a * transform.e) / 1e6
    print(f"watershed area {area:.0f} km2; touches box edge: {edge}")
    if edge:
        print("edge sides  top/bottom/left/right:",
              basin[0].any(), basin[-1].any(), basin[:, 0].any(), basin[:, -1].any())

    prof.update(dtype="uint8", nodata=0, compress="deflate")
    with rasterio.open(PROC / "watershed_mask.tif", "w", **prof) as dst:
        dst.write(basin.astype("uint8"), 1)
    # Raster -> polygon: keep the largest piece, smooth the 30 m staircase edges
    polys = [shape(g) for g, v in features.shapes(basin.astype("uint8"), mask=basin, transform=transform) if v == 1]
    gdf = gpd.GeoDataFrame(geometry=polys, crs=UTM)
    gdf = gdf.loc[[gdf.area.idxmax()]].reset_index(drop=True)
    gdf["geometry"] = gdf.buffer(0).simplify(30)
    gdf["area_km2"] = gdf.area / 1e6
    gdf["name"] = "Lake Naivasha watershed"
    gdf.to_file(PROC / "watershed.gpkg", layer="watershed", driver="GPKG")
    print("wrote watershed.gpkg", round(gdf.area_km2.iloc[0], 1), "km2")

if __name__ == "__main__":
    main()
