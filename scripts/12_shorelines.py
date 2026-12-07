"""Yearly Lake Naivasha shorelines (1984-2026) from JRC (to 2021) and Sentinel-2 (2016+).

JRC: water = seasonal or permanent (class >= 2). A year is a gap if more than MAX_GAP of the
     pixels that were ever water have no data.
S2:  annual frequency = sum(water) / sum(clear) over the four quarters; water = frequency >= T,
     where T is chosen to best match JRC lake area over the 2016-2021 overlap.
Lake = the 8-connected water patch containing the lake centre (Oloiden and Sonachi count only
when joined to it). The lake polygon is filled (Crescent Island etc. kept as holes only if > 0.05 km2).

Per year the table records area, perimeter, source, and a DEM-derived level: the 25th percentile
DEM height of land cells touching the shoreline (lower percentile to reduce bias from shore
vegetation in the DSM). Only meaningful where the shoreline lies outside the DEM's own lake
(i.e. the lake is bigger than in ~2011-15). The table also carries the altimetry annual mean and
max (13_levels.py) and the script prints the DEM-vs-altimetry bias, which calibrates the
level scenarios.

Lake Oloiden (SW) is joined to Naivasha in some years. Its basin is taken as the separate Oloiden
water patch in 2023 (high but not joined) dilated by 300 m; 'area_excl_oloiden_km2' leaves it out
so years compare like-for-like, and 'oloiden_joined' flags the years it is connected.

Output: data/processed/shorelines.gpkg (layer 'shorelines'), data/processed/lake_area_by_year.csv
        data/processed/lake_masks/lake_<year>.tif
"""
import csv
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import geopandas as gpd
import numpy as np
import rasterio
from rasterio import features
from rasterio.warp import Resampling, reproject
from scipy import ndimage
from shapely.geometry import shape

from common import LAKE_CENTRE, PROC, RAW, UTM

# A JRC year with more than 10% no data over 'ever water' pixels is a gap year, not a shoreline
MAX_GAP = 0.10
# A point inside Lake Oloiden, which joined Naivasha in 2020-22 and again from 2024.
OLOIDEN = (36.285, -0.815)
S2_YEARS = range(2016, 2027)
EIGHT = np.ones((3, 3), bool)

# JRC yearly water classes, one array per year
def jrc_years():
    out = {}
    for f in sorted((RAW / "jrc").glob("jrc_yearly_*.tif")):
        first = int(f.stem.split("_")[2])
        with rasterio.open(f) as src:
            for i in range(src.count):
                out[first + i] = src.read(i + 1)
            prof = src.profile
    return out, prof

# Sentinel-2: share of a year's clear looks that showed water, in %, summed over the four quarters
def s2_freq(year):
    water = clear = None
    for q in range(1, 5):
        with rasterio.open(RAW / "s2" / f"s2_counts_{year}_q{q}.tif") as src:
            w, c = src.read(1).astype("int32"), src.read(2).astype("int32")
        water = w if water is None else water + w
        clear = c if clear is None else clear + c
    with np.errstate(invalid="ignore", divide="ignore"):
        return np.where(clear > 0, 100 * water / clear, np.nan)

# The water body connected to the lake centre (8-neighbour), with small holes filled
def lake_component(water, rc):
    lab, _ = ndimage.label(water, structure=EIGHT)
    if lab[rc] == 0:
        return np.zeros_like(water)
    lake = lab == lab[rc]
    # fill small holes (reed islands, mixed pixels) but keep big islands such as Crescent Island
    holes = ndimage.binary_fill_holes(lake) & ~lake
    hl, n = ndimage.label(holes)
    sizes = ndimage.sum(holes, hl, range(1, n + 1))
    small = np.isin(hl, np.where(sizes * 900 < 0.05e6)[0] + 1)
    return lake | small

# Shoreline height on the DEM: 25th percentile of the ground just outside the lake (skipped where the DEM's flat lake hides it)
def dem_level(lake, dem_on_grid, dem_lake_on_grid):
    if lake.sum() <= dem_lake_on_grid.sum():  # lake smaller than the DEM's own (flattened) lake
        return None
    ring = ndimage.binary_dilation(lake, structure=EIGHT) & ~lake
    vals = dem_on_grid[ring & ~dem_lake_on_grid & (dem_on_grid > 0)]
    if ring.sum() == 0 or len(vals) < 0.3 * ring.sum():  # shoreline mostly inside the DEM's lake
        return None
    return float(np.percentile(vals, 25))

def main():
    jrc, prof = jrc_years()
    transform, crs = prof["transform"], prof["crs"]
    shape_ = next(iter(jrc.values())).shape
    rc = rasterio.transform.rowcol(transform, *LAKE_CENTRE)
    px_area = 900.0  # JRC grid is ~30 m; exact areas come from the UTM polygons below

    def on_grid(path, resampling):
        dst = np.zeros(shape_, "float32")
        with rasterio.open(path) as src:
            reproject(src.read(1), dst, src_transform=src.transform, src_crs=src.crs,
                      dst_transform=transform, dst_crs=crs, resampling=resampling)
        return dst
    dem = on_grid(PROC / "dem_glo30_4326.tif", Resampling.bilinear)
    dem_lake = on_grid(PROC / "lake_dem_mask.tif", Resampling.nearest) > 0

    # Pixels that were water in any JRC year: where no data matters
    ever = np.zeros(shape_, bool)
    for a in jrc.values():
        ever |= a >= 2

    masks, meta = {}, {}
    for year, a in sorted(jrc.items()):
        gap = (a[ever] == 0).mean()
        if gap > MAX_GAP:
            meta[year] = {"source": "JRC", "status": f"gap ({gap:.0%} no data)"}
            continue
        masks[("JRC", year)] = lake_component(a >= 2, rc)
        meta[year] = {"source": "JRC", "status": "ok" if gap < 0.02 else f"partial ({gap:.0%} no data)"}

    # Pick the Sentinel-2 water threshold that best matches JRC's lake area in the years both cover
    freqs = {y: s2_freq(y) for y in S2_YEARS if all((RAW / "s2" / f"s2_counts_{y}_q{q}.tif").exists() for q in range(1, 5))}
    overlap = [y for y in freqs if ("JRC", y) in masks]
    best_t, best_err = 50, None
    for t in range(20, 85, 5):
        err = np.mean([abs(lake_component(np.nan_to_num(freqs[y]) >= t, rc).sum() - masks[("JRC", y)].sum()) * px_area / 1e6
                       for y in overlap]) if overlap else 0
        if best_err is None or err < best_err:
            best_t, best_err = t, err
    print(f"S2 threshold {best_t}% (mean |S2 - JRC| = {best_err:.1f} km2 over {overlap})")
    for y, f in freqs.items():
        masks[("S2", y)] = lake_component(np.nan_to_num(f) >= best_t, rc)

    # Oloiden's basin (from 2023, when it was separate, widened 10 cells): left out of the 'without Oloiden' areas
    orc = rasterio.transform.rowcol(transform, *OLOIDEN)
    olo_lab, _ = ndimage.label(np.nan_to_num(freqs[2023]) >= best_t, structure=EIGHT)
    oloiden_zone = ndimage.binary_dilation(olo_lab == olo_lab[orc], structure=EIGHT, iterations=10)
    print(f"Oloiden basin zone: {oloiden_zone.sum() * px_area / 1e6:.1f} km2 (approx.)")

    (PROC / "lake_masks").mkdir(exist_ok=True)
    rows, polys = [], []
    for (src_name, year), m in sorted(masks.items(), key=lambda k: (k[0][1], k[0][0])):
        mp = prof.copy(); mp.update(count=1, dtype="uint8", nodata=0, compress="deflate")
        with rasterio.open(PROC / "lake_masks" / f"lake_{year}_{src_name.lower()}.tif", "w", **mp) as dst:
            dst.write(m.astype("uint8"), 1)
        # Mask -> polygon in UTM for true areas
        geoms = [shape(g) for g, v in features.shapes(m.astype("uint8"), mask=m, transform=transform) if v == 1]
        g = gpd.GeoSeries(geoms, crs=crs).to_crs(UTM).union_all().buffer(0)
        level = dem_level(m, dem, dem_lake)
        joined = bool(m[orc])
        excl = [shape(g2) for g2, v in features.shapes(m.astype("uint8"), mask=m & ~oloiden_zone, transform=transform) if v == 1]
        area_excl = gpd.GeoSeries(excl, crs=crs).to_crs(UTM).union_all().area / 1e6
        row = {"year": year, "source": src_name, "area_km2": round(g.area / 1e6, 2),
               "area_excl_oloiden_km2": round(area_excl, 2), "oloiden_joined": joined,
               "perimeter_km": round(g.length / 1000, 1), "dem_level_m": None if level is None else round(level, 1),
               "status": meta.get(year, {}).get("status", "ok") if src_name == "JRC" else "ok"}
        rows.append(row)
        polys.append({**row, "geometry": g.simplify(15)})
    for year, m in meta.items():
        if m["status"].startswith("gap"):
            rows.append({"year": year, "source": "JRC", "area_km2": None, "area_excl_oloiden_km2": None,
                         "oloiden_joined": None, "perimeter_km": None,
                         "dem_level_m": None, "status": m["status"]})
    # Add the year's altimetry level next to each shoreline
    alt = {}
    with open(PROC / "level_by_year.csv") as f:
        for r in csv.DictReader(f):
            alt[int(r["year"])] = r
    for r in rows:
        a = alt.get(r["year"])
        r["alt_mean_m"] = float(a["mean_m"]) if a else None
        r["alt_max_m"] = float(a["max_m"]) if a else None
    rows.sort(key=lambda r: (r["year"], r["source"]))
    for p in polys:
        a = alt.get(p["year"])
        p["alt_mean_m"] = float(a["mean_m"]) if a else None
    # Calibration: how far the DEM's shoreline height sits from the satellite level (the DEM bias)
    diffs = [r["dem_level_m"] - r["alt_mean_m"] for r in rows if r["dem_level_m"] and r["alt_mean_m"]
             and (r["source"] == "S2" or r["year"] < 2016)]
    if diffs:
        print(f"DEM shoreline level - altimetry annual mean: mean {np.mean(diffs):+.2f} m, "
              f"median {np.median(diffs):+.2f} m, sd {np.std(diffs):.2f} m, n={len(diffs)}")
    gpd.GeoDataFrame(polys, crs=UTM).to_file(PROC / "shorelines.gpkg", layer="shorelines", driver="GPKG")
    with open(PROC / "lake_area_by_year.csv", "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)
    for r in rows:
        print(r)

if __name__ == "__main__":
    main()
