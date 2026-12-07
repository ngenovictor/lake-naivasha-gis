"""Place labels for maps and the web map.

Only places whose position is certain are listed; more are added from geocoded news stories
(Phase 5) once checked. Coordinates are lon/lat (EPSG:4326).
Output: data/processed/places.gpkg (layer 'places')
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import geopandas as gpd

from common import PROC

PLACES = [
    ("Naivasha town", 36.435, -0.716),
    ("Kihoto", 36.422, -0.726),          # centre of the low-lying Kihoto patches (step 17)
    ("Crescent Island", 36.398, -0.766),
    ("Lake Oloiden", 36.268, -0.812),
    ("Malewa River", 36.352, -0.672),
    ("Sanctuary Farm", 36.4092, -0.7853),  # Overture Places
    ("Karagita", 36.4289, -0.7745),        # Overture Places (Karagita Stage)
    ("Kamere Beach", 36.325, -0.8157),     # OSM Nominatim
    ("Kasarani", 36.4269, -0.7145),        # Overture Places
]

def main():
    gdf = gpd.GeoDataFrame({"name": [p[0] for p in PLACES]},
                           geometry=gpd.points_from_xy([p[1] for p in PLACES], [p[2] for p in PLACES]), crs=4326)
    gdf.to_file(PROC / "places.gpkg", layer="places", driver="GPKG")
    print(f"{len(gdf)} places")

if __name__ == "__main__":
    main()
