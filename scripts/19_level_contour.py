"""Does the 2026 satellite shoreline match the DEM at the 2026 water level?

Optical water mapping (MNDWI) can miss water under papyrus, hyacinth, flooded woodland or
roofs, so the Sentinel-2 extent may be 'clipped'. Here the lake is rebuilt from the DEM alone
at the 2026 altimetry level ("bathtub": DEM <= level, connected to the lake) and compared to the
Sentinel-2 2026 extent.

Usage: 19_level_contour.py [glo30|fabdem]   (default glo30)
  glo30   Copernicus GLO-30 DSM (surface: includes canopy and roofs)
  fabdem  FABDEM bare-earth (20_fabdem.py), shore box only

Levels (from 13_levels.py, EGM2008 = the DEM datum):
  mean_raw    2026 annual mean, used as-is
  mean_cal    2026 annual mean + this DEM's bias
  max_cal     2026 highest pass + this DEM's bias
The bias is computed here for the chosen DEM: 25th-percentile DEM height of land cells touching
each Sentinel-2 shoreline (2016-2026) minus that year's altimetry mean, averaged over the years.
Outputs: data/processed/level_contour_2026_<dem>.gpkg with layers
  bathtub_<variant>   lake polygon from the DEM (its outline is the contour)
  dem_only_mean_cal   DEM says under water, satellite says not (possible clipping, or DEM error)
  sat_only_mean_cal   satellite says water, DEM says above the level
  shoreline_points    points every ~30 m along the S2 2026 shoreline with DEM height and
                      the difference from the calibrated level
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import geopandas as gpd
import numpy as np
import pandas as pd
import rasterio
from rasterio import features
from rasterio.warp import Resampling, reproject
from scipy import ndimage
from shapely.geometry import shape

from common import LAKE_CENTRE, PROC, UTM

DEMS = {"glo30": "dem_glo30_utm.tif", "fabdem": "fabdem_utm.tif"}
EIGHT = np.ones((3, 3), bool)

def polygons(mask, transform, crs):
    geoms = [shape(g) for g, v in features.shapes(mask.astype("uint8"), mask=mask, transform=transform) if v]
    if not geoms:
        return None
    return gpd.GeoSeries(geoms, crs=crs).union_all().buffer(0)

def s2_on_grid(year, shape_, tr, crs):
    m = np.zeros(shape_, "uint8")
    with rasterio.open(PROC / "lake_masks" / f"lake_{year}_s2.tif") as src:
        reproject(src.read(1), m, src_transform=src.transform, src_crs=src.crs,
                  dst_transform=tr, dst_crs=crs, resampling=Resampling.nearest)
    return m > 0

# DEM bias: ground height just outside each yearly Sentinel-2 lake minus that year's satellite level (mean over 2016-2026)
def dem_bias(dem, dem_lake, tr, crs, lv):
    diffs = []
    for year in range(2016, 2027):
        m = s2_on_grid(year, dem.shape, tr, crs)
        ring = ndimage.binary_dilation(m, structure=EIGHT) & ~m & ~dem_lake & (dem > 0)
        if ring.sum() and year in lv.index:
            diffs.append(np.percentile(dem[ring], 25) - lv.loc[year, "mean_m"])
    return float(np.mean(diffs)), float(np.std(diffs)), len(diffs)

def main():
    which = sys.argv[1] if len(sys.argv) > 1 else "glo30"
    lv = pd.read_csv(PROC / "level_by_year.csv").set_index("year")
    mean26, max26 = lv.loc[2026, "mean_m"], lv.loc[2026, "max_m"]

    with rasterio.open(PROC / DEMS[which]) as src:
        dem = src.read(1)
        tr, crs = src.transform, src.crs
        cell_km2 = abs(tr.a * tr.e) / 1e6
        rc = src.index(*__import__("pyproj").Transformer.from_crs(4326, UTM, always_xy=True).transform(*LAKE_CENTRE))
    with rasterio.open(PROC / "lake_dem_mask.tif") as src:
        dem_lake = src.read(1) > 0

    bias, bias_sd, n = dem_bias(dem, dem_lake, tr, crs, lv)
    print(f"[{which}] DEM shoreline - altimetry: {bias:+.2f} m (sd {bias_sd:.2f}, n={n})")
    # 2026 lake level on the DEM: as measured, and corrected by the bias
    levels = {"mean_raw": mean26, "mean_cal": mean26 + bias, "max_cal": max26 + bias}

    s2 = s2_on_grid(2026, dem.shape, tr, crs)
    out = PROC / f"level_contour_2026_{which}.gpkg"
    out.unlink(missing_ok=True)

    print(f"Sentinel-2 2026 lake: {s2.sum() * cell_km2:.1f} km2")
    tubs = {}
    for name, lvl in levels.items():
        # 'Bathtub': ground at or below the level, connected to the lake
        low = ((dem <= lvl) & (dem > 0)) | dem_lake
        lab, _ = ndimage.label(low, structure=EIGHT)
        tub = lab == lab[rc]
        # fill only small holes (< 0.05 km2: mixed pixels, reed islands); real islands such as
        # Crescent Island must stay dry
        holes = ndimage.binary_fill_holes(tub) & ~tub
        hl, nh = ndimage.label(holes)
        hs = ndimage.sum(holes, hl, range(1, nh + 1))
        tub = tub | np.isin(hl, np.where(hs * cell_km2 < 0.05)[0] + 1)
        tubs[name] = tub
        g = polygons(tub, tr, crs)
        gpd.GeoDataFrame({"variant": [name], "level_m": [round(lvl, 2)], "area_km2": [round(tub.sum() * cell_km2, 1)]},
                         geometry=[g], crs=UTM).to_file(out, layer=f"bathtub_{name}", driver="GPKG")
        # How well the DEM's lake matches the satellite's (overlap / union)
        agree = (tub & s2).sum() / (tub | s2).sum()
        print(f"{name:9s} level {lvl:7.2f} m: DEM lake {tub.sum() * cell_km2:6.1f} km2 | "
              f"DEM-only {(tub & ~s2).sum() * cell_km2:5.1f} km2 | satellite-only {(s2 & ~tub).sum() * cell_km2:5.1f} km2 | "
              f"overlap/union {agree:.0%}")

    # Where they disagree: below the level but dry on the satellite, and the reverse
    tub = tubs["mean_cal"]
    for lname, m in (("dem_only_mean_cal", tub & ~s2), ("sat_only_mean_cal", s2 & ~tub)):
        lab, n = ndimage.label(m, structure=EIGHT)
        sizes = ndimage.sum(m, lab, range(1, n + 1))
        keep = np.isin(lab, np.where(sizes * cell_km2 >= 0.01)[0] + 1)  # drop slivers < 1 ha
        geoms = [shape(g) for g, v in features.shapes(keep.astype("uint8"), mask=keep, transform=tr) if v]
        gdf = gpd.GeoDataFrame(geometry=geoms, crs=UTM)
        gdf["area_ha"] = (gdf.area / 1e4).round(1)
        gdf.to_file(out, layer=lname, driver="GPKG")
        print(f"{lname}: {gdf.area_ha.sum() / 100:.1f} km2 in {len(gdf)} patches >= 1 ha; "
              f"largest {gdf.area_ha.nlargest(3).tolist()} ha")

    # DEM height along the satellite shoreline
    ring = ndimage.binary_dilation(s2, structure=EIGHT) & ~s2 & ~dem_lake
    rr, cc = np.where(ring)
    xs, ys = rasterio.transform.xy(tr, rr, cc)
    z = dem[rr, cc]
    pts = gpd.GeoDataFrame({"dem_m": z.round(2), "diff_from_level_m": (z - levels["mean_cal"]).round(2)},
                           geometry=gpd.points_from_xy(xs, ys), crs=UTM)
    pts.to_file(out, layer="shoreline_points", driver="GPKG")
    d = pts.diff_from_level_m
    print(f"DEM along the S2 2026 shoreline minus calibrated level: median {d.median():+.2f} m, "
          f"IQR {d.quantile(.25):+.2f}..{d.quantile(.75):+.2f} m; "
          f"within +-1 m: {(d.abs() <= 1).mean():.0%}; >1 m above: {(d > 1).mean():.0%}; >1 m below: {(d < -1).mean():.0%}")

if __name__ == "__main__":
    main()
