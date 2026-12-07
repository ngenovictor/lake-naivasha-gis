"""One buildings layer for maps and the web map: every building the rise has reached or would reach,
with a single 'category' saying how soon, in this order of precedence:

  1 under_water      inside land flooded since 2010 and still lake (15_impact.py)
  2 on_and_off       in the area seen flooding on and off, 2020-26 (24_scenarios.py, episodic)
  3 below_peak       on ground below the Nov 2025 peak level (1889.84 m)
  4 below_1906       below the approximate 1906 riparian line (~1890.4 m)
  5 plus1_2          flooded at +1 or +2 m above the peak
  6 plus3_5          flooded only at +3 or +5 m
Buildings come from Overture footprints (today's maps), so 'under_water' lists only buildings still
mapped; many already destroyed are no longer in the data (see DISCREPANCIES #11).
Also writes the approximate 1906 riparian line as a line: the outer edge of (2026 lake + land below the
mark), so it does not trace today's shore.
Output: data/processed/buildings_affected.gpkg (layer 'buildings_affected'), buildings_affected_counts.csv,
        scenarios.gpkg layer 'riparian_1906_line'
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import geopandas as gpd
import pandas as pd
from shapely.geometry import LineString

from common import PROC

CATS = [("under_water", "Under the lake since 2010"), ("on_and_off", "Flooded on and off, 2020–26"),
        ("below_peak", "Below the 2025 peak level"), ("below_1906", "Below the 1906 riparian line"),
        ("plus1_2", "Floods at +1 to +2 m"), ("plus3_5", "Floods at +3 to +5 m")]

def main():
    flooded = gpd.read_file(PROC / "buildings_flooded.gpkg", layer="buildings_flooded")
    scen = gpd.read_file(PROC / "buildings_scenarios.gpkg", layer="buildings_scenarios")
    # One category per building, the soonest that applies: under the lake first, then on-and-off flooding, then by level
    flooded["category"] = "under_water"
    scen = scen[~scen.id.isin(flooded.id)].copy()
    # floods_at = the lowest scenario level that floods the building
    fa = scen.floods_at.fillna("")
    scen["category"] = None
    scen.loc[scen.episodic.astype(bool), "category"] = "on_and_off"
    for cat, names in (("below_peak", ["peak_2025"]), ("below_1906", ["riparian_1906"]),
                       ("plus1_2", ["plus1", "plus2"]), ("plus3_5", ["plus3", "plus5"])):
        scen.loc[scen.category.isna() & fa.isin(names), "category"] = cat
    cols = ["id", "area_m2", "category", "geometry"]
    out = pd.concat([flooded[cols + ["first_flooded", "ward"]],
                     scen.loc[scen.category.notna(), cols + ["ward", "ground_m", "floods_at"]]],
                    ignore_index=True)
    out = gpd.GeoDataFrame(out, crs=flooded.crs)
    order = {c: i + 1 for i, (c, _) in enumerate(CATS)}
    out["rank"] = out.category.map(order)
    out["label"] = out.category.map(dict(CATS))
    # Homes = buildings up to 300 m2 (larger ones are mostly greenhouses, sheds and hotels)
    out["home"] = out.area_m2 <= 300
    out.to_file(PROC / "buildings_affected.gpkg", layer="buildings_affected", driver="GPKG")
    counts = out.groupby(["rank", "category", "label"]).agg(buildings=("id", "size"), homes=("home", "sum")).reset_index()
    counts.to_csv(PROC / "buildings_affected_counts.csv", index=False)
    print(counts.to_string(index=False))

    # The 1906 line: outer edge of the 2026 lake plus the land below the 1906 level
    lake = gpd.read_file(PROC / "shorelines.gpkg", layer="shorelines")
    lake = lake[(lake.year == 2026) & (lake.source == "S2")].geometry.iloc[0]
    rip = gpd.read_file(PROC / "scenarios.gpkg", layer="riparian_1906").geometry.iloc[0]
    # Close tiny gaps between the two shapes (buffer out and back 15 m)
    full = lake.union(rip).buffer(15).buffer(-15)
    polys = getattr(full, "geoms", [full])
    # The main water body only; its outline is the line
    big = max(polys, key=lambda g: g.area)
    gpd.GeoDataFrame({"name": ["Approx. 1906 riparian line (~1890.4 m)"]}, geometry=[LineString(big.exterior.coords)],
                     crs=out.crs).to_file(PROC / "scenarios.gpkg", layer="riparian_1906_line", driver="GPKG")

if __name__ == "__main__":
    main()
