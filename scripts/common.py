"""Shared paths and extents for the Lake Naivasha project."""
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
RAW = ROOT / "data" / "raw"
PROC = ROOT / "data" / "processed"

# Generous box around the Lake Naivasha watershed (Aberdares / Kinangop to the lake), EPSG:4326.
# The delineated watershed is cut from this.
WATERSHED_BBOX = (36.0, -1.2, 37.0, 0.0)  # minx, miny, maxx, maxy
# Lake-shore zone: the lake plus a few km of shore all round, for detailed impact work.
LAKE_BBOX = (36.22, -0.92, 36.50, -0.66)  # minx, miny, maxx, maxy
# Scenario box: the lake-shore box extended north up the Malewa valley floor, which +2 m and higher
# scenarios reach. Used for FABDEM, buildings, shore roads and land cover.
SCENARIO_BBOX = (36.22, -0.92, 36.50, -0.55)  # minx, miny, maxx, maxy
# Lake approximate centre, used to seed the pour point / lake mask.
LAKE_CENTRE = (36.35, -0.77)

UTM = "EPSG:32737"

# Google Earth Engine Cloud project (non-commercial registration).
EE_PROJECT = "naivasha-flooding"

# Author credit, shown on every output (maps, charts, PDFs, video, web pages).
AUTHOR = "Victor N."
AUTHOR_ROLE = "GIS and Software Engineering Consultant"
AUTHOR_EMAIL = "victor@baruamail.com"
AUTHOR_WEB = "victorngeno.com"
CREDIT = f"{AUTHOR}, {AUTHOR_ROLE}  |  {AUTHOR_WEB}  |  {AUTHOR_EMAIL}"
