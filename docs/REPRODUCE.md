# Reproducing the Lake Naivasha analysis

By Victor N., GIS and Software Engineering Consultant. victorngeno.com, victor@baruamail.com

This is a step-by-step record of how every dataset in this project was made. Each step has three parts:

- **Script:** the command that does it automatically.
- **Manually:** how to do the same thing by hand in QGIS, the Earth Engine Code Editor, or a browser.
- **Check:** the numbers you should get, so you can tell the result is right.

**Gotchas** record problems hit along the way and how they were worked around.

Run every script from the project folder as `uv run python -I scripts/<script>.py`. The `-I` keeps Python from picking up stray files lying in the data folders. The scripts find the project folders by themselves and create `data/raw/` and `data/processed/` as needed. Every download is cached, so re-running a script picks up where it stopped.

**Conventions:**
- Analysis CRS is **EPSG:32737** (WGS 84 / UTM 37S), 30 m cells.
- Boxes are in EPSG:4326 (lon/lat), defined in `scripts/common.py`:
  - **Watershed box** `36.0, -1.2, 37.0, 0.0` (minx, miny, maxx, maxy)
  - **Lake-shore box** `36.22, -0.92, 36.50, -0.66`
  - **Lake centre** `36.35, -0.77`
- `data/raw/` will hold downloads exactly as received. `data/processed/` will hold outputs.

---

## 0. Setup

1. Install the system software: [QGIS](https://qgis.org/download/) 4.x with the [GRASS](https://grass.osgeo.org/download/) provider, [GDAL](https://gdal.org/en/stable/download.html) 3.x (its command-line tools `gdalwarp`, `gdaldem` and `gdal_polygonize.py` come with a standard install, e.g. the `gdal-bin` package on Ubuntu), [git](https://git-scm.com/downloads) and [uv](https://docs.astral.sh/uv/getting-started/installation/).
2. Get the code and create the Python environment:

        git clone https://github.com/ngenovictor/lake-naivasha-gis
        cd lake-naivasha-gis
        uv sync          # creates .venv from pyproject.toml / uv.lock

3. Set up **Google Earth Engine** (needed for steps 6, 9, 10):
   1. Register a Cloud project for non-commercial use at https://code.earthengine.google.com/register (choose "Use with a Cloud project", then "Unpaid usage"). This project uses **`naivasha-flooding`**.
   2. Enable the Earth Engine API for it: `https://console.developers.google.com/apis/api/earthengine.googleapis.com/overview?project=<id>`.
   3. Authenticate: `uv run earthengine authenticate`. Use the Google account that **owns** the project.
   4. Put the project ID in `EE_PROJECT` in `scripts/common.py`.
   - **Gotcha:** the Cloud project *ID* (e.g. `naivasha-flooding`) is not the project *number* or display name. Using the wrong one gives "Caller does not have required permission".

## 1. Elevation data (DEM): `01_dem.py`

- **Source:** Copernicus GLO-30 DSM. This is a surface model, so it includes buildings and trees. It was captured around 2011–15.
- **Script:** searches the Planetary Computer STAC catalogue (collection `cop-dem-glo-30`) for the watershed box. That returns four 1° tiles: S01/S02 × E036/E037. It then reads only the needed window of each tile through `/vsicurl/` and mosaics with `gdalwarp -te 36 -1.2 37 0`. A UTM copy is made with `gdalwarp -t_srs EPSG:32737 -tr 30 30 -r bilinear`.
- **Manually:** download the four tiles from https://spacedata.copernicus.eu or OpenTopography. Then in QGIS run *Raster ▸ Miscellaneous ▸ Merge*, *Clip Raster by Extent* (the box above), and *Warp (Reproject)* to EPSG:32737 at 30 m, bilinear.
- **Outputs:** `dem_glo30_4326.tif`, `dem_glo30_utm.tif` (3714 × 4427 cells)
- **Check:** the lake surface value is **1882 m** at 36.35, −0.77.

## 2. Lake mask: `02_lake_mask.py`

- **Method:** take every cell at or below the lake-surface height (1882 + 0.5 m) and keep only the connected patch that contains the lake centre. That patch is the lake as the DEM captured it.
- **Manually:**
  1. Raster Calculator: `"dem@1" <= 1882.5 AND "dem@1" > 0`.
  2. *Polygonize*.
  3. Keep the polygon that contains the lake centre.
- **Outputs:** `lake_dem_mask.tif` (1 = lake); `lake_dem.gpkg` (from `gdal_polygonize.py`, DN = 1)
- **Check:** **127.6 km²** (141,730 cells).

## 3. Watershed: QGIS + `03_watershed.py`

The lake has no surface outlet (a closed basin). Standard flow routing would push water *out* over the lowest pass, so the lake must be marked as a real sink.

1. **QGIS Processing ▸ GRASS ▸ r.watershed**
   - elevation = `dem_glo30_utm.tif`
   - *Locations of real depressions* = `lake_dem_mask.tif`
   - threshold = 5000
   - tick *Enable Single Flow Direction (D8)* (`-s`)
   - memory = 4000
   - outputs: drainage → `drainage_d8.tif`, accumulation → `accumulation.tif`, stream → `streams.tif`
   - The "SetColorTable() only supported for Byte or UInt16" warnings are harmless.
2. **`03_watershed.py`**
   - **Method:** a cell belongs to the watershed if its D8 flow path ends in the lake. The script follows every path at once with "pointer jumping" (each cell's downstream pointer is replaced by its pointer's pointer until nothing changes). It then fills holes, polygonises, keeps the largest polygon and simplifies it by 30 m.
   - **Manual alternative:** GRASS `r.water.outlet` on one lake cell does **not** work, because flow enters the lake at many different cells. Instead, use *SAGA ▸ Upslope Area* with the lake polygon as the target, or `r.stream.basins` with the lake as the outlet.
3. **Streams:**
   - *GRASS ▸ r.to.vect* (`streams.tif`, type = line) → `streams_all.gpkg`
   - *Vector ▸ Clip* by the watershed → `streams.gpkg`
4. **Hillshade:** `gdaldem hillshade -multidirectional -z 2 dem_glo30_utm.tif hillshade.tif`

- **Check:** watershed **3,207 km²**, not touching the edge of the box; **2,060** stream segments.

## 4. Roads: `04_osm.py`, `04b_overture_roads.py`, `05_roads.py`

1. **Main roads, whole watershed (`04_osm.py`):** an Overpass API query over the watershed's extent:
   - query: `way["highway"~"^(motorway|trunk|primary|secondary|tertiary)(_link)?$"](bbox); out tags geom;`
   - result: 311 ways after clipping to the watershed
   - **Manually:** use QuickOSM in QGIS with the same key/value and the watershed layer extent.
2. **Every road class, lake-shore box (`04b_overture_roads.py`):** Overture Maps release `2026-11-18.0`, `theme=transportation/type=segment`, `subtype = 'road'`, filtered to the shore box.
   - The script reads the release's STAC index `https://stac.overturemaps.org/2026-11-18.0/collections.parquet` (one row per file, with its bbox) to pick the one file that covers the box. It then queries that file with DuckDB.
   - **Manually:** the Overture Maps QGIS plugin, or the `overturemaps download --bbox=36.22,-0.92,36.50,-0.66 -f geoparquet --type=segment` command.
3. **Merge (`05_roads.py`):** main roads inside the shore box are dropped in favour of the Overture copies to avoid duplicates. The output has fields `class`, `name`, `source`, `length_m`.

- **Output:** `roads.gpkg`
- **Check:** **9,820 segments, 3,464 km** (Overture covers the scenario box, step 22). It was 7,922 segments / 2,623 km while Overture covered only the lake-shore box.
- **Gotchas:**
  - An all-classes Overpass query for the whole watershed timed out.
  - overpass-api.de returned 502s, and the mirrors returned HTML error pages with HTTP 200. The script now checks a response is valid JSON before caching it.
  - The Geofabrik Kenya extract (353 MB) downloaded at ~80 KB/s.
  - A DuckDB bbox query over the whole Overture release reads every file's footer from S3 and was too slow. Selecting files through the STAC index fixes that.

## 5. Buildings: `08_buildings.py`

- **Source:** Overture `theme=buildings/type=building`, shore box. Two files, selected through the STAC index as in step 4. Kept fields: `class`, `height`, `num_floors`, `sources[1].dataset`.
- **Output:** `buildings.gpkg`, with `area_m2`
- **Check:** **122,335** footprints in the scenario box (it was 96,579 for the lake-shore box: 76,439 OSM, 16,408 Google Open Buildings, 3,732 Microsoft). Almost none have heights.

## 6. Population: `06_worldpop.py`, `07_population.py`

- **Source:** WorldPop 100 m population counts from Earth Engine:
  - `WorldPop/GP/100m/R2025A/v1/pop` for 2015, 2020, 2024, 2026, 2030 (2027+ are projections)
  - `WorldPop/GP/100m/pop` (older release) for 2000 and 2010
  - Filter `country == 'KEN'`.
- **Important:** download on WorldPop's **native grid** (`crs_transform` taken from the image), so the per-cell counts are not resampled. Resampling a count raster changes its total.
- **Manually:**
  - Code Editor: `Export.image.toDrive` with `crsTransform: img.projection().getInfo().transform`. Or download the Kenya GeoTIFFs from https://hub.worldpop.org.
  - Then in QGIS: set negative values to nodata, and run *Zonal Statistics* (sum) with the watershed polygon.
- **Outputs:** `worldpop_<year>.tif` (nodata = −1), `population_watershed.csv`
- **Check:**
  - 2000: 454,794
  - 2010: 588,950
  - 2015: 670,657
  - 2020: 743,764
  - 2024: 802,711
  - 2026: 833,720
  - 2030: 896,493
- **Caveat:** 2000/2010 and 2015+ come from different releases, so the step between them isn't strictly like-for-like.
- **Gotcha:** the raw downloads declare no nodata value (outside cells are about −99999).

## 7. Admin boundaries and wards: `11_admin.py`

- **Source:** geoBoundaries gbOpen, Kenya, via the API `https://www.geoboundaries.org/api/current/gbOpen/KEN/<ADM1|ADM2|ADM3>/`:
  - ADM1 = 47 counties
  - ADM2 = 290 constituencies (IEBC)
  - ADM3 = 1,452 wards
- **Method:** keep the units that intersect the watershed. `wards_in_watershed` holds the wards clipped to the watershed, keeping those with > 0.5 km² inside it.
- **Manually:**
  1. Download the GeoJSONs from https://www.geoboundaries.org (Kenya, gbOpen).
  2. In QGIS, *Select by Location* (intersect) against the watershed.
  3. *Clip* the wards.
- **Output:** `admin.gpkg`, with layers `counties`, `constituencies`, `wards`, `wards_in_watershed`
- **Check:**
  - 5 counties, 13 constituencies and 37 wards intersect the watershed; 33 wards have > 0.5 km² inside it.
  - Lakeside wards: Hells Gate, Olkaria, Lakeview, Viwandani, Biashara, Naivasha East, Maiella, Maai-Mahiu.

## 8. Historical shorelines, JRC (1984–2021): `09_jrc_yearly.py`

- **Source:** `JRC/GSW1_4/YearlyHistory`, band `waterClass`:
  - 0 = no data
  - 1 = not water
  - 2 = seasonal water
  - 3 = permanent water
- **Method:** each year becomes one band, and the bands are stacked into two images (1984–2002, 2003–2021). Both are downloaded on the JRC 30 m grid for the shore box.
- **Manually:** Code Editor, filter `year == Y`, `Export.image.toDrive` per year with the shore box.
- **Check:** water area (seasonal + permanent) in the box:
  - 1984: 147.1 km²
  - 2000: 134.8 km²
  - 2010: **119.7 km²** (the low point)
  - 2015: 149.4 km²
  - 2020: 164.2 km²
  - 2021: 166.3 km²
- **Caveats:**
  - **No data at all** for 1988–93 and 1996–98, and 1994 is mostly missing. Landsat rarely covered East Africa in those years. These show as gaps.
  - The constant ~83 % class 0 is JRC masking land that is never water, not missing data over the lake.

## 9. Recent shorelines, Sentinel-2 (2016–2026): `10_s2_water.py` (44 quarterly files)

- **Source:** `COPERNICUS/S2_SR_HARMONIZED` over the shore box.
- **Scene filter:** `CLOUDY_PIXEL_PERCENTAGE < 70` for 2016–18 (sparse archive), `< 20` from 2019.
- **Per scene:**
  - clear = SCL not in {0, 1, 3, 8, 9, 10, 11}: no data, saturated/defective, cloud shadow, cloud (medium probability), cloud (high probability), thin cirrus, snow/ice
  - water = MNDWI `(B3 − B11)/(B3 + B11) > 0` and clear
- **How clouds are handled (plain terms):** clouds aren't detected by this project. Two layers use what ships with each image:
  1. **Whole images:** each image's `CLOUDY_PIXEL_PERCENTAGE` tag drops very cloudy images (the scene filter above).
  2. **Pixel by pixel:** the Level-2A **Scene Classification Layer (SCL)**, ESA's label for every 20 m pixel, removes cloud, shadow and cirrus in each remaining image. An image can be clear over Kihoto and cloudy over the Malewa delta; each spot is judged on its own.
  - Everything not removed counts as a **clear observation** of that spot; the water test only runs on clear observations.
  - **Limits:** SCL misses some thin haze and cloud edges, which can read as false water or hide real water. The frequency thresholds (≥ 30 % for the yearly lake, ≥ 50 % of at least 2 clear observations for the episodic layer) stop one bad image from flipping a spot. Sentinel-1 radar would avoid cloud altogether.
- **Per quarter (Jan–Mar, Apr–Jun, Jul–Sep, Oct–Dec):** sum of water and sum of clear, as two uint16 bands, on the JRC grid.
- **Annual frequency** = Σ water / Σ clear over the four quarters (step 10).
- **Manually:** in the Code Editor, map the function above over the collection, `.sum()`, and `Export.image.toDrive` per quarter with the JRC `crsTransform`.
- **Check (earlier annual test run):**
  - 2016: 141.8 km² at ≥ 50 % frequency, against JRC 150.3
  - 2017: 147.6 km², against JRC 149.7
- **Gotchas:**
  - Whole-year synchronous requests for 2019+ (~250 scenes) ran past a minute, so requests are split into quarters.
  - Batch export to EE assets failed with "Asset 'projects/naivasha-flooding/assets' does not exist". A new Cloud project has no asset root until it's set up in the Code Editor's Assets tab.

## 10. Water level from altimetry: `13_levels.py`

- **Source:** NASA Global Water Monitor / USDA G-REALM, lake 91 "Naivasha": https://earth.gsfc.nasa.gov/gwm/lake/91
- **Data file:** `https://earth.gsfc.nasa.gov/gwm/timeseries/lake000091.10d.2.txt` (10-day, 1992→now). It combines these missions: TOPEX, POSDN, JASN1, JASN2, JASN3, SEN6A.
- **Columns:**
  - **Column 15** is the level in m above mean sea level on **EGM2008**, the same datum as GLO-30. 9999.99 means no valid pass.
  - Column 14 is an ice flag, not the level.
- **Manually:** download the .txt, keep the rows whose first word is a mission name, take column 15, and average by year.
- **Outputs:** `level_10day.csv`, `level_by_year.csv`
- **Check:**
  - 750 valid passes, 1992-10-20 → 2026-11-15
  - annual mean in 2009 (the low) 1883.2 m; 2021 1888.2 m; 2023 1886.8 m; 2026 1889.0 m
  - highest single pass 1889.84 m (2025)
  - no data 2003–07

## 11. Shorelines, areas and calibration: `12_shorelines.py`

1. **JRC years:** water = class ≥ 2. A year counts as a *gap* if > 10 % of the "ever water" pixels have no data. The constant ~9 % no data is flagged "partial" but kept.
2. **Sentinel-2 years:** annual frequency = Σ water / Σ clear over the four quarters. The threshold is the value from 20–80 % that best matches JRC lake area over 2016–21. The result is **30 %**, with a mean |S2 − JRC| of 2.1 km².
3. **Lake:** the 8-connected water patch containing the lake centre. Holes < 0.05 km² are filled; Crescent Island stays a hole.
4. **Lake Oloiden:** the separate Oloiden patch in 2023, widened by 300 m (~9.9 km²), is the "Oloiden basin". `area_excl_oloiden_km2` leaves it out, and `oloiden_joined` marks the years it's connected: **2020–22 and 2024–26**.
5. **DEM shoreline level:** the 25th-percentile DEM height of land cells touching the shoreline. It's left blank when the lake is smaller than the DEM's own flattened lake.
6. **Calibration:** DEM shoreline level − altimetry annual mean = **−0.39 m** (median −0.43, SD 0.45, n = 19). To turn an altimetry level *L* into a flood map, threshold the DEM at **L − 0.4 m**. The DEM's flattened lake surface (1882 m) is **not** a real water level.

- **Manually:**
  1. Raster Calculator per year: `"jrc@band" >= 2`, or `100*water/clear >= 30` for Sentinel-2.
  2. *Polygonize*, then select the polygon that contains the lake centre.
  3. Compute area in EPSG:32737.
  4. For the level, *Buffer* the shoreline outward by 30 m and run *Zonal Statistics* (25th percentile) on the DEM.
- **Outputs:** `shorelines.gpkg` (one polygon per year and source), `lake_area_by_year.csv`, `lake_masks/lake_<year>_<src>.tif`
- **Check (lake area km² / without Oloiden):**
  - 1984: 140.8
  - 2000: 128.7
  - 2010: **118.0** (the low point)
  - 2015: 143.0
  - 2020: 163.1 / 157.3
  - 2023: 157.1 / 157.0
  - 2024: 168.2 / 161.9
  - 2026: **177.6 / 171.3**

## 12. Flooded land since 2010: `14_flood_zones.py`

- **Baseline:** JRC 2010 water class ≥ 2. This covers *any* water body, so Lake Oloiden's own water doesn't count as newly flooded land.
- **First-flooded year:** for each year from 2011 to 2026, every cell that was dry in 2010 and is inside that year's lake mask (step 11) gets that year, if it doesn't have one already.
- **Periods:** 2011–15, 2016–20, 2021–23, 2024–26.
- **Manually:**
  1. Raster Calculator chain, one step per year: `if(first = 0 AND lake_Y AND NOT water2010, Y, first)`.
  2. Reclassify the result into the periods.
  3. *Polygonize* and *Dissolve* by period.
- **Outputs:** `flood_first_year.tif`, `flood_zones.gpkg`
- **Check (km² newly flooded):**
  - 2011–15: 27.5
  - 2016–20: 17.3
  - 2021–23: 4.4
  - 2024–26: 10.1
  - total **59.4**, of which 58.7 is still under water in 2026

## 13. Impact by period and ward: `15_impact.py`

- **Buildings:** an Overture footprint counts if its centroid is in a flooded cell (*Join attributes by location* with the flood raster, or *Sample raster values* on centroids).
- **Roads:** *Intersection* of the roads with the period zones, then length.
- **People:** reproject WorldPop onto the 30 m grid with **Sum** resampling, so totals are kept (GDAL `-r sum`). Then *Zonal Statistics* (sum) per zone and per ward.
- **Outputs:** `impact_by_period.csv`, `impact_by_ward.csv`, `buildings_flooded.gpkg`, `roads_flooded.gpkg`
- **Check:**
  - 377 mapped buildings, 19.0 km of road, 7,356 people (WorldPop 2010) / 574 (WorldPop 2020)
  - wards: Olkaria 18.1 km², Malewa West 16.1, Viwandani 9.9, Hells Gate 7.9, Lakeview 7.3

## 14. Buildings over time: `16_buildings_temporal.py`

- **Source:** `GOOGLE/Research/open-buildings-temporal/v1`, band `building_fractional_count`, 2016–2023. Mosaic each year, restricted to the flooded zones' extent.
- **Method:** the band is stored at 0.5 m. Ask Earth Engine for the **mean** at the JRC 30 m grid, then multiply by cell area / 0.25 m² to get buildings per cell.
- **Manually:** in the Code Editor, `.mosaic()` per year, then `Export.image.toDrive` with the JRC `crsTransform`.
- **Output:** `buildings_lost.csv` (buildings per period zone, per year)
- **Check:** the 2016–20 zone falls from 213 (2016) to 115 (2020); the 2024–26 zone has 238 in 2023. The yearly values are noisy, so use the year before flooding.

## 15. People affected: `17_affected_population.py`

- **Homes before flooding:** the Open Buildings Temporal count in the year before each zone flooded (2016 for 2016–20, the median of 2016–20 for 2021–23, 2023 for 2024–26). This is scaled by the share of Overture footprints in the zone that are ≤ 300 m², to leave out greenhouses, packhouses and hotels.
- **Method A:** homes × **3.0**, the KNBS 2019 average household size for Naivasha sub-county (KPHC 2019 Vol. I).
- **Check against the census (Limitations item 13):** the KNBS 2019 tables from https://open.africa/dataset/2019-kenya-population-and-housing-census, saved in `data/raw/knbs/`: `kenya_population_by_subcounty_2019.csv` (Vol. I; Naivasha 355,383) and `population_by_sublocation_2019_vol2.csv` (Vol. II; Naivasha Central → Lakeview sub-location 39,286). Compare with WorldPop summed over the 8 Naivasha wards (Biashara, Hells Gate, Lakeview, Maai-Mahiu, Maiella, Naivasha East, Olkaria, Viwandani) for 2019 = 2015 + 0.8 × (2020 − 2015). Expected: ≈ 375,700 (+6 %) and Lakeview ward ≈ 46,500 (+18 %). The table is at https://africaopendata.org/dataset/2019-kenya-population-and-housing-census/resource/27107613-0f4b-481b-88ea-8c83165130d2
- **Method B:** homes × people per home-sized building in the ward (WorldPop 2020 ÷ Overture buildings ≤ 300 m², ward ∩ shore box):
  - Olkaria 5.4
  - Lakeview 4.4
  - Viwandani 2.9
  - Hells Gate 2.6
  - Malewa West 2.3
- **Method C:** the WorldPop 2010 zone sum from step 13.
- **Check (2016–26 zones):**
  - homes ≈ 367
  - A ≈ 1,100 people
  - B ≈ 1,590 people
  - C = 5,117 people
  - The 2011–15 zone (2,239 by WorldPop) predates the building record.

## 17. Check: 2026 satellite shoreline vs the DEM contour at the 2026 level: `20_fabdem.py`, `19_level_contour.py`

- **Why:** optical water mapping can miss water under papyrus, hyacinth, flooded trees or roofs, so the satellite extent might be "clipped".
- **FABDEM (`20_fabdem.py`):** bare-earth GLO-30, with trees and buildings removed (Hawker et al. 2022; CC BY-NC-SA 4.0).
  - Source: Earth Engine community catalogue, `projects/sat-io/open-datasets/FABDEM`, shore box.
  - It's warped onto the `dem_glo30_utm.tif` grid → `fabdem_utm.tif`.
  - **Manually:** download the tiles from https://data.bris.ac.uk (FABDEM V1-2), then *Warp* to EPSG:32737 at 30 m.
- **Check (`19_level_contour.py glo30|fabdem`):**
  1. Compute the DEM's own bias against altimetry: the 25th-percentile DEM height along the Sentinel-2 shorelines minus the altimetry mean, over 2016–26. Result: GLO-30 −0.26 m, FABDEM −0.23 m.
  2. Rebuild the lake from the DEM at the 2026 mean (raw and calibrated) and the 2026 maximum (calibrated). Keep cells connected to the lake. Fill only holes < 0.05 km², so Crescent Island stays dry.
  3. Difference both ways against the Sentinel-2 2026 lake.
  - **Manually:** `gdal_contour -fl <level>`, or Raster Calculator `dem <= level` → *Polygonize*, keeping the polygon that touches the lake. Then *Difference* both ways.
- **Results (calibrated 2026 mean):**

| | GLO-30 | FABDEM |
|---|---|---|
| DEM lake | 165.9 km² | 168.7 km² |
| Satellite water, DEM above level | 14.3 km² | 12.9 km² |
| DEM below level, satellite dry | 2.3 km² | 3.7 km² |

  - At the 2026 maximum level, FABDEM gives 178.7 km² against the satellite's 177.9 km², with 93 % overlap.
- **What the differences are:**
  - Satellite-only: 6.4 km² is **Lake Oloiden**. The rest is a strip on the east and south-east shore, where the surface model records the canopy of flooded woodland.
  - DEM-only, FABDEM: **Kihoto (Lakeview ward), 79 + 40 ha, ~1,900 buildings.** Ground there is at 1888.2 m (median), below the 2026 level. Sentinel-2 shows it **flooding on and off**: 6–15 % of observations in mid-2020 to early 2021, 23–26 % in April–June 2024, some in late 2025, and none in 2019 or 2023. It's below the 30 % annual threshold, so the yearly extent leaves it out.
- **Consequence:** projections use FABDEM, and impact gets an "intermittently flooded" category.

## 18. Rainfall over the watershed: `21_rainfall.py`

- **Source:** CHIRPS daily (`UCSB-CHG/CHIRPS/DAILY`), summed per year and averaged over the watershed polygon (5 km cells), 1981 → latest (Sept 2026).
- **Manually:** in the Code Editor, filter by year, `.sum()`, then `reduceRegion(ee.Reducer.mean(), watershed, 5000)`.
- **Output:** `rainfall_watershed_annual.csv`
- **Check:**
  - wettest years: 2018 1,662 mm, 2024 1,537 mm, 2020 1,457 mm
  - 2009: 821 mm; 2000: 655 mm

## 19. Level projections: `22_trend.py`

1. **Linear:** a least-squares line through the annual mean levels for 2009–2026: **+0.24 m/yr**.
2. **Rainfall-driven:** `dL = a + b·rain + c·L_prev`.
   - Fitted on consecutive altimetry years with full-year rainfall (n = 27, R² = 0.58): +0.25 m per extra 100 mm of rain.
   - Run forward from the 2026 mean under three rainfall futures: long-term mean 1,027 mm, recent mean 1,158 mm, and recent +10 % (1,274 mm).
- **Manually:** spreadsheet regression (LINEST) on yearly level change against rainfall and the previous year's level.
- **Output:** `level_projection.csv`, `level_projection_fit.txt`
- **Check (2030 / 2040):**
  - long-term rain: 1888.1 / 1886.8
  - recent rain: 1889.2 / 1889.6 (settles at ~1889.9)
  - recent +10 %: 1890.2 / 1892.1
  - linear: 1889.6 / 1892.0

## 20. Land cover: `23_worldcover.py`

- **Source:** ESA WorldCover v200 (2021, 10 m) for the scenario box, native grid.
- **Output:** `worldcover_2021_shore.tif`

## 21. Flood scenarios and episodic flooding: `24_scenarios.py`

- **DEM:** FABDEM (step 17) for the **scenario box** `36.22, -0.92, 36.50, -0.55`. It extends the lake-shore box north because +2 m and higher run up the Malewa valley floor; with the old box, +2 m was cut off at −0.66.
- **Levels:**
  - peak = **1889.84 m** (the Nov 2025 pass)
  - then +1, +2, +3, +5 m
  - DEM threshold = level − 0.23 m (FABDEM bias)
- **Method:** keep cells connected to today's lake, and fill only holes < 0.05 km². "Newly flooded" = scenario minus today's lake (Sentinel-2 2026 ∪ DEM lake).
- **Episodic 2020–26:** outside the 2026 annual lake, cells where in at least one quarter ≥ 50 % of at least 2 clear observations were water, connected to the lake.
- **Impact:**
  - buildings: Overture centroids; homes ≤ 300 m²
  - people: homes × 3.0, homes × ward ratio (`ward_people_per_home.csv`), and WorldPop 2026 (sum-resampled)
  - road km
  - WorldCover classes of the newly flooded land
  - each building gets `floods_at` (the lowest scenario that floods it)
- **Manually:**
  1. Raster Calculator `fabdem <= level - 0.23`.
  2. *Polygonize*, then keep the polygons touching the lake (*Select by Location*).
  3. *Difference* with today's lake.
  4. *Count Points in Polygon* with building centroids; *Zonal Statistics* for WorldPop; *Intersection* for roads.
- **Gotcha:** when reprojecting 0/1 masks with `rasterio.reproject`, don't pass `dst_nodata=0`. The result came back almost all ones.
- **Outputs:** `scenarios.gpkg` (layers per scenario), `scenario_impact.csv`, `scenario_impact_by_ward.csv`, `scenario_landcover.csv`, `buildings_scenarios.gpkg`
- **Level `riparian_1906`:** 1892.8 − 2.4 = 1890.4 m, the 1906 high-water mark converted to EGM2008 using news-reported distances below the mark (DISCREPANCIES #16). Result: 9.5 km² / 3,330 buildings / 3,231 homes / 14,000 people (Lakeview: 3,177 buildings).
- **Check (newly flooded km² / buildings / homes / people as homes × ward ratio):**
  - episodic 2020–26: 3.0 / 106 / 65 / 270
  - 2025 peak: 7.3 / 3,129 / 3,040 / 13,200 (of which Lakeview 2,968 homes)
  - +1 m: 11.5 / 3,415 / 3,311 / 14,300
  - +2 m: 17.1 / 3,657 / 3,540 / 15,300
  - +3 m: 22.2 / 3,918 / 3,771 / 16,300
  - +5 m: 33.1 / 4,666 / 4,381 / 18,700

## 22. News layer: `news/news.csv` → `26_news.py`

- **Search:** web searches covering Kihoto, the hotels, Oloiden, the 2021 government report, the 2024 floods and 2025–26 coverage.
- **Reading:** each article was read in full. Paywalled (3), blocked (2) and missing (1) pages were left out.
- **CSV columns:** `date, outlet, headline, url, place, lon, lat, kind, figures, summary`. Summaries are paraphrased, not quoted.
- **Positions:**
  - Overture Places: Sanctuary Farm, Karagita Stage, Kasarani, the Oloiden camps
  - OSM Nominatim: Kamere Beach (36.325, −0.8157)
  - Kihoto: the centre of the low-lying patches from step 17 (36.422, −0.726)
  - whole-lake stories: the lake centre
- **Manually:** for each story, add a point in QGIS (*Add Point Feature*) with the same attributes, or load `news.csv` with *Add Delimited Text Layer* (X = lon, Y = lat).
- **Check:** 15 stories, 2020-10-14 → 2026-09-06; 10 placed in Kihoto.
- **Places (`25_places.py`):** 9 labels, including the geocoded places above.

## 27. Kihoto in imagery: `34_georef_screenshot.py`, `35_s2_kihoto.py`

- **Google Maps screenshot** (`data/raw/google_maps/`, see `SOURCE.txt`): Web Mercator, centre = the URL's lat/lon, pixel size = view height H (the "Hm" in the URL) ÷ window height ÷ cos(lat). Here 4,772 m / 1,000 px, which matches the 500 m scale bar. UI boxes are masked. Visual reference only.
  - **Manually:** QGIS *Georeferencer*, using road junctions from OSM as control points.
- **Sentinel-2:** the latest scene with no cloud over the area by its own SCL mask: 2026-11-30, tiles 36MZE + 37MBV mosaicked, B4/B3/B2 at 10 m on EPSG:3857.
- **Maps:** 04 (Google image, the 2026 yearly lake, the below-peak extent, buildings at or below the peak) and 05 (Google and Sentinel-2 side by side).

## 28. Kihoto flooded today: `36_kihoto_flooded_now.py`, map 06

- **Scene:** Sentinel-2, 2026-11-30 (the latest with no cloud over the area). Bands B2/B3/B4/B8 at 10 m and B11 at 20 m resampled, on EPSG:3857.
- **Rule:** flooded today = open water (MNDWI > 0) **or** wet floating vegetation (NDMI > 0.3), on FABDEM ground below the Nov 2025 peak, outside the 2026 yearly lake, connected to the lake. Patches under 0.1 ha are dropped.
  - NDMI > 0.3 covers 43 % of the below-peak ground but only 9 % of dry land above it.
- **Manually:** in the Raster Calculator, compute `(B8-B11)/(B8+B11) > 0.3 OR (B3-B11)/(B3+B11) > 0`; clip to the below-peak polygon minus the yearly lake; *Polygonize*; keep the polygons touching the lake.
- **Check:** in Lakeview ward (Kihoto), **85 ha** flooded or waterlogged, **220 buildings** standing in it (218 homes). Across the comparison area, 0.86 km².
- **Map 06:** "Part of Kihoto is flooded today". The Sentinel-2 image underneath, flooded ground hatched orange, buildings in it in yellow, the yearly lake outline in white.
