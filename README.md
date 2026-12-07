# Lake Naivasha water level rise: a GIS study (data and analysis)

How far Lake Naivasha in Kenya has risen since 2010, whose homes and roads it has reached, and what higher
levels would flood, across the lake's 3,207 km² watershed. The write-up, with interactive maps and the full
report: https://www.victorngeno.com/blog/lake-naivasha-water-level-rise/

This repository holds the data steps: every download, transformation and analysis, as scripts you can run.
`docs/REPRODUCE.md` explains each step, how to do it by hand in QGIS or the Earth Engine Code Editor, and the
numbers to check against. `docs/DISCREPANCIES.md` lists the study's limitations.

## Quick start

    git clone https://github.com/ngenovictor/lake-naivasha-gis
    cd lake-naivasha-gis
    uv sync                                    # Python environment from pyproject.toml / uv.lock
    uv run earthengine authenticate            # once; then put your project ID in scripts/common.py (EE_PROJECT)
    uv run python -I scripts/01_dem.py         # then the other steps, in the order of docs/REPRODUCE.md

Also needed: GDAL 3.x and QGIS 4.x (with GRASS) for some steps; a free Google Earth Engine project for the
satellite steps. Downloads go to `data/raw/`, results to `data/processed/` (both created by the scripts and not
kept in git).

## Data sources

Copernicus GLO-30 and FABDEM elevation; JRC Global Surface Water; Copernicus Sentinel-2; NASA/USDA G-REALM lake
levels; CHIRPS rainfall; WorldPop; Overture Maps and OpenStreetMap; Google Open Buildings Temporal; geoBoundaries;
ESA WorldCover; KNBS 2019 census tables. See `docs/REPRODUCE.md` for the exact products and licences' sources.

## Author

Victor N., GIS and Software Engineering Consultant
victorngeno.com | victor@baruamail.com
