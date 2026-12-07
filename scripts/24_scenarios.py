"""Projected flooding at higher lake levels, plus land that has flooded on and off since 2020.

Scenario levels (altimetry, m above sea level, EGM2008):
  peak_2025  1889.84 m, the highest single pass (Nov 2025)
  riparian_1906   ~1890.4 m, the 1906 official high-water mark converted to this datum (approx.)
  plus1 .. plus5  peak + 1, 2, 3, 5 m
  For reference (22_trend.py): both the linear trend and the 'recent rain +10 %' model reach
  ~1892.0 m (about peak + 2 m) by 2040; 'recent rain' settles near the peak (~1889.9 m).
Method: FABDEM (bare earth, 20_fabdem.py) thresholded at level + bias (-0.23 m, FABDEM vs
altimetry, 19_level_contour.py); keep cells connected to today's lake; fill holes < 0.05 km2 only.
'Newly flooded' = scenario extent minus today's lake (Sentinel-2 2026 annual lake + DEM lake).

Episodic flooding 2020-2026: outside the 2026 annual lake, cells where at least one quarter had
>= 50 % of >= 2 clear observations as water, connected to the lake (see DISCREPANCIES.md #1).

Impact per scenario and for the episodic layer (and by ward):
  area, buildings (Overture centroids), homes (<= 300 m2), people via WorldPop 2026 (sum
  resampled) and via homes x ward people-per-home (17_*, fallback 3.0 = KNBS household size),
  road km (main = trunk..tertiary), land cover (ESA WorldCover 2021) of newly flooded land.
Each building also gets 'floods_at' (the lowest scenario that floods it) and 'episodic' (in the
episodic 2020-26 area), for the maps and the web map.
Outputs: data/processed/scenarios.gpkg, scenario_impact.csv, scenario_impact_by_ward.csv,
         scenario_landcover.csv, buildings_scenarios.gpkg
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import geopandas as gpd
import numpy as np
import pandas as pd
import rasterio
from pyproj import Transformer
from rasterio import features
from rasterio.warp import Resampling, reproject
from rasterio.windows import Window
from scipy import ndimage
from shapely.geometry import shape

from common import LAKE_CENTRE, PROC, RAW, UTM

# FABDEM shoreline sits 0.23 m below the satellite level (19_level_contour.py): levels are shifted by this
BIAS = -0.23
# Highest single satellite reading, November 2025 (m, EGM2008)
PEAK = 1889.84
# Official 1906 high-water (riparian) mark: 1,892.8 m on the local survey datum. News reports put the
# lake 1.4 m below it in May 2020 and ~1 m below it in late 2025; against altimetry at those times the
# local datum is ~2.0-2.8 m above EGM2008, so the mark is ~1890.4 m here (approximate, +-0.4 m).
RIPARIAN_1906 = 1892.8 - 2.4
SCENARIOS = {"peak_2025": PEAK, "riparian_1906": RIPARIAN_1906, "plus1": PEAK + 1, "plus2": PEAK + 2, "plus3": PEAK + 3, "plus5": PEAK + 5}
HOUSEHOLD = 3.0
MAX_HOME_M2 = 300
MAIN = {"motorway", "trunk", "primary", "secondary", "tertiary", "trunk_link", "primary_link",
        "secondary_link", "tertiary_link"}
WC = {10: "tree cover", 20: "shrubland", 30: "grassland", 40: "cropland", 50: "built-up",
      60: "bare / sparse", 80: "open water", 90: "herbaceous wetland"}
EIGHT = np.ones((3, 3), bool)

def onto(path, shape_, tr, crs, resampling, band=1, src_nodata=None):
    """Reproject one band onto the scenario grid. Nodata is only passed for real nodata sources
    (WorldPop); for 0/1 masks and counts, passing dst_nodata=0 made the result almost all ones."""
    with rasterio.open(path) as s:
        src = s.read(band)
        dst = np.zeros(shape_, src.dtype if src_nodata is None else "float32")
        kw = {} if src_nodata is None else {"src_nodata": src_nodata, "dst_nodata": 0}
        reproject(src, dst, src_transform=s.transform, src_crs=s.crs, dst_transform=tr, dst_crs=crs,
                  resampling=resampling, **kw)
    return dst.astype("float32")

def to_polys(mask, tr):
    geoms = [shape(g) for g, v in features.shapes(mask.astype("uint8"), mask=mask, transform=tr) if v]
    return gpd.GeoSeries(geoms, crs=UTM).union_all() if geoms else None

def main():
    # --- grid: FABDEM, cropped to its valid window
    with rasterio.open(PROC / "fabdem_utm.tif") as s:
        full = s.read(1)
        rows, cols = np.where(full > 0)
        win = Window(cols.min(), rows.min(), cols.max() - cols.min() + 1, rows.max() - rows.min() + 1)
        dem = s.read(1, window=win)
        tr, crs = s.window_transform(win), s.crs
    shape_ = dem.shape
    cell_km2 = abs(tr.a * tr.e) / 1e6
    valid = dem > 0
    with rasterio.open(PROC / "lake_dem_mask.tif") as s:
        dem_lake = s.read(1, window=win) > 0
    lake_now = (onto(PROC / "lake_masks" / "lake_2026_s2.tif", shape_, tr, crs, Resampling.nearest) > 0) | dem_lake
    x, y = Transformer.from_crs(4326, UTM, always_xy=True).transform(*LAKE_CENTRE)
    rc = rasterio.transform.rowcol(tr, x, y)
    # Grid edge and no-data border: a scenario touching them is cut off by the box
    edge = np.zeros(shape_, bool)
    edge[[0, -1], :] = True; edge[:, [0, -1]] = True
    edge |= ndimage.binary_dilation(~valid, structure=EIGHT)

    # --- episodic flooding 2020-2026 (quarterly counts on the JRC grid -> this grid)
    wet_any = np.zeros(shape_, bool)
    for yr in range(2020, 2027):
        for q in range(1, 5):
            f = RAW / "s2" / f"s2_counts_{yr}_q{q}.tif"
            w = onto(f, shape_, tr, crs, Resampling.nearest, band=1)
            c = onto(f, shape_, tr, crs, Resampling.nearest, band=2)
            # Wet in at least one quarter: water in half or more of at least 2 clear looks
            wet_any |= (c >= 2) & (w >= 0.5 * c)
    lab, _ = ndimage.label(wet_any | lake_now, structure=EIGHT)
    # Keep only wet land connected to the lake, outside the 2026 yearly lake
    episodic = (lab == lab[rc]) & ~lake_now

    masks = {"episodic_2020_2026": episodic}
    for name, lvl in SCENARIOS.items():
        # 'Bathtub' at each level: ground below it (bias-corrected), connected to the lake; small holes filled
        low = ((dem <= lvl + BIAS) & valid) | lake_now
        lab, _ = ndimage.label(low, structure=EIGHT)
        tub = lab == lab[rc]
        holes = ndimage.binary_fill_holes(tub) & ~tub
        hl, nh = ndimage.label(holes)
        hs = ndimage.sum(holes, hl, range(1, nh + 1))
        tub |= np.isin(hl, np.where(hs * cell_km2 < 0.05)[0] + 1)
        if (tub & edge & ~lake_now).any():
            print(f"WARNING {name}: reaches the edge of the FABDEM box; extent there is cut off")
        # Only the new land beyond today's lake
        masks[name] = tub & ~lake_now

    # --- inputs for impact
    pop26 = onto(PROC / "worldpop_2026.tif", shape_, tr, crs, Resampling.sum, src_nodata=-1)
    pop26 = np.clip(pop26, 0, None)
    wards = gpd.read_file(PROC / "admin.gpkg", layer="wards").to_crs(UTM)
    ward_grid = features.rasterize(((g, i + 1) for i, g in enumerate(wards.geometry)), out_shape=shape_,
                                   transform=tr, dtype="int32")
    ward_name = dict(enumerate(wards.name, start=1))
    ppb = pd.read_csv(PROC / "ward_people_per_home.csv").set_index("ward").people_per_home.to_dict()
    b = gpd.read_file(PROC / "buildings.gpkg", layer="buildings")
    cx, cy = b.geometry.centroid.x.values, b.geometry.centroid.y.values
    br, bc = rasterio.transform.rowcol(tr, cx, cy)
    br, bc = np.asarray(br), np.asarray(bc)
    inb = (br >= 0) & (br < shape_[0]) & (bc >= 0) & (bc < shape_[1])
    b["ward"] = None
    b.loc[inb, "ward"] = [ward_name.get(i) for i in ward_grid[br[inb], bc[inb]]]
    # Homes = buildings up to 300 m2
    b["home"] = b.area_m2 <= MAX_HOME_M2
    b["floods_at"] = None
    b["ground_m"] = np.nan
    b.loc[inb, "ground_m"] = dem[br[inb], bc[inb]]
    roads = gpd.read_file(PROC / "roads.gpkg", layer="roads")
    with rasterio.open(RAW / "worldcover" / "worldcover_2021_shore.tif") as s:
        wc, wtr, wcrs = s.read(1), s.transform, s.crs
        wc_cell_m2 = None

    out = PROC / "scenarios.gpkg"
    out.unlink(missing_ok=True)
    rows, ward_rows, lc_rows = [], [], []
    for name, m in masks.items():
        hit = np.zeros(len(b), bool)
        hit[inb] = m[br[inb], bc[inb]]
        if name != "episodic_2020_2026":
            # Scenarios run lowest first, so floods_at keeps the lowest level that reaches the building
            b.loc[hit & b.floods_at.isna(), "floods_at"] = name
        else:
            b["episodic"] = hit
        bb = b[hit]
        homes = bb[bb.home]
        poly = to_polys(m, tr)
        km_main = km_all = 0.0
        if poly is not None:
            gpd.GeoDataFrame({"scenario": [name], "level_m": [SCENARIOS.get(name)]}, geometry=[poly], crs=UTM).to_file(
                out, layer=name, driver="GPKG")
            rr = gpd.clip(roads, poly)
            km_all = rr.length.sum() / 1000
            km_main = rr[rr["class"].isin(MAIN)].length.sum() / 1000
        # People: homes x the ward's people per home (household size where unknown)
        people_b = sum(ppb.get(w, HOUSEHOLD) for w in homes.ward)
        rows.append({"scenario": name, "level_m": SCENARIOS.get(name), "new_area_km2": round(m.sum() * cell_km2, 2),
                     "buildings": len(bb), "homes": len(homes), "people_homes_x3": round(len(homes) * HOUSEHOLD),
                     "people_homes_x_ward": round(people_b), "people_worldpop_2026": round(float(pop26[m].sum())),
                     "road_km": round(km_all, 1), "road_km_main": round(km_main, 1)})
        for wid, wname in ward_name.items():
            sel = m & (ward_grid == wid)
            if sel.sum() * cell_km2 < 0.01:
                continue
            hw = homes[homes.ward == wname]
            ward_rows.append({"scenario": name, "ward": wname, "new_area_km2": round(sel.sum() * cell_km2, 2),
                              "buildings": int((bb.ward == wname).sum()), "homes": len(hw),
                              "people_homes_x_ward": round(len(hw) * ppb.get(wname, HOUSEHOLD)),
                              "people_worldpop_2026": round(float(pop26[sel].sum()))})
        # land cover of the newly flooded land (mask moved onto the 10 m WorldCover grid)
        mw = np.zeros(wc.shape, "uint8")
        reproject(m.astype("uint8"), mw, src_transform=tr, src_crs=crs, dst_transform=wtr, dst_crs=wcrs,
                  resampling=Resampling.nearest)
        vals, counts = np.unique(wc[mw > 0], return_counts=True)
        tot = counts.sum()
        for v, n in zip(vals, counts):
            lc_rows.append({"scenario": name, "class": WC.get(int(v), str(v)), "share": round(n / tot, 3),
                            "area_km2": round(n / tot * m.sum() * cell_km2, 2)})

    df = pd.DataFrame(rows)
    df.to_csv(PROC / "scenario_impact.csv", index=False)
    pd.DataFrame(ward_rows).to_csv(PROC / "scenario_impact_by_ward.csv", index=False)
    lc = pd.DataFrame(lc_rows)
    lc.to_csv(PROC / "scenario_landcover.csv", index=False)
    b[b.floods_at.notna() | b.episodic].to_file(PROC / "buildings_scenarios.gpkg", layer="buildings_scenarios", driver="GPKG")
    print(df.to_string(index=False))
    print()
    print(lc.pivot_table(index="class", columns="scenario", values="share").round(2).fillna(0).to_string())

if __name__ == "__main__":
    main()
