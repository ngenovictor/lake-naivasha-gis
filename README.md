# Lake Naivasha water level rise: a GIS study (code)

The scripts behind *Lake Naivasha Water Level Rise – A GIS Study*: every download, transformation and analysis step,
from the elevation model and the watershed to yearly shorelines, flooded buildings and population, rainfall and level
scenarios.

- The study, with interactive maps and the full report: https://www.victorngeno.com/blog/lake-naivasha-water-level-rise/
- The step-by-step guide (what each script does, how to do it by hand in QGIS or the Earth Engine Code Editor, and the
  numbers to check against): https://www.victorngeno.com/blog/lake-naivasha-reproduce/
- The study's limitations: https://www.victorngeno.com/blog/lake-naivasha-water-level-rise/#limitations

## Quick start

    git clone https://github.com/ngenovictor/lake-naivasha-gis
    cd lake-naivasha-gis
    uv sync                                    # Python environment from pyproject.toml / uv.lock
    uv run earthengine authenticate            # once; then set EE_PROJECT in scripts/common.py to your project ID
    uv run python -I scripts/01_dem.py         # then the other steps, in the guide's order

Also needed: QGIS 4.x (with GRASS) and the GDAL 3.x command-line tools for some steps, and a free Google Earth Engine
project for the satellite steps. Downloads go to `data/raw/`, results to `data/processed/`; the scripts create both.

## Licence

MIT: see `LICENSE`. The data sources keep their own licences (listed in the guide).

Victor N., GIS and Software Engineering Consultant | victorngeno.com
