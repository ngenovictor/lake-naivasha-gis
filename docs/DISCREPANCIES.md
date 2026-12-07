# Known discrepancies, limitations and workarounds

This is a running log of places where the data sources disagree with each other, or with what you can see on the ground. Each entry covers:

- **What:** the discrepancy.
- **Evidence:** how we know.
- **Effect on results.**
- **Workaround used:** what this project does about it.
- **Better fix:** what would improve it if time or data allow.

---

## Water extent

### 1. The satellite lake outline misses some flooded ground

- **What:** the yearly lake outline (Sentinel-2 MNDWI, a cell is water in ≥ 30 % of clear observations) leaves out land that floods **on and off**, and water hidden **under vegetation or between buildings**. Areas that look flooded on recent Google Maps imagery aren't inside the 2026 outline.
- **Evidence:** comparing the 2026 outline with the ground below the 2026 level.
  - On bare-earth FABDEM, **Kihoto (Lakeview ward, ~1,900 buildings, 79 + 40 ha)** sits at a median 1888.2 m, below the 2026 level (~1888.7 m calibrated; peaks ~1889.5 m).
  - Sentinel-2 shows it flooding episodically: 6–15 % of observations in mid-2020 to early 2021, **23–26 % in April–June 2024**, some in late 2025, none in 2019 or 2023.
  - Smaller patches in the papyrus and swamp zone in the north (Viwandani, Malewa West) behave the same way.
- **Effect:** flooded area, buildings and people are **under-counted** if only the yearly outline is used.
- **Workaround:** a separate **episodically flooded** layer: ground outside the 2026 lake, connected to it, that in at least one quarter (three months) of 2020–2026 showed water in at least half of the Sentinel-2 satellite images taken that quarter (counting only images where the spot was not hidden by cloud). Impact is reported for "lake" and "episodically flooded" separately. The FABDEM below-level layer marks land that is below lake level but not visibly wet.
- **Better fix:** Sentinel-1 radar sees water through cloud and partly under vegetation, and is better at flooded built-up areas. It wasn't tried here, for scope: it needs its own calibration, and wind and flooded buildings (which show bright, not dark) need special handling. A field check, or drone or news photos, would show how much of Kihoto is actually flooded.

### 2. The Sentinel-2 water-frequency threshold (30 %) was chosen to match JRC

- **What:** for Sentinel-2 years (2016–26), "lake in year Y" means a spot showed water in ≥ 30 % of that year's cloud-free images. Other thresholds give other outlines.
- **Evidence:** of thresholds from 20 to 80 %, 30 % gave the closest match to JRC's lake area over 2016–21, when both sources overlap (mean difference 2.1 km²), so the record doesn't jump when it switches from JRC to Sentinel-2. Ground flooded for two of twelve months doesn't count.
- **Effect:** the yearly outline shows ground under water for at least about a third of the year (roughly four months): bigger than the dry-season lake, smaller than the year's peak.
- **How it's handled:** the same 30 % rule every year, so years stay comparable; ground flooded only briefly, which the rule leaves out, is counted separately as episodic flooding (item 1).
- **Better fix:** also publish the peak-quarter extent per year.

### 3. Lake Oloiden joins and splits from Naivasha

- **What:** the satellite counts Lake Oloiden as part of Naivasha in **2020–22 and 2024–26**, and as separate in other years.
- **Evidence:** the "Oloiden joined" column in the table under *The lake through time*. The 2023 dip in total area is partly Oloiden splitting off.
- **Effect:** total area jumps by ~6 km² whenever it joins, which isn't real growth of Naivasha.
- **Workaround:** two area figures, with and without Oloiden. The one without Oloiden is used for trends and the headline numbers.
- **Better fix:** none needed. It's a real feature of the system and part of the story.

### 4. Satellite water where the surface DEM says "above the lake"

- **What:** ~13–14 km² of satellite-detected water lies on ground that GLO-30 puts above the 2026 level.
- **Evidence:** 6.4 km² of it is Oloiden (item 3). Most of the rest is a strip on the east and south-east shore (Hells Gate, Olkaria). GLO-30 is a **surface** model there, so it records the **tree canopy** of drowned acacia woodland, not the ground under it.
- **Effect:** with GLO-30, flood scenarios would skip wooded and built-up shore.
- **Workaround:** **FABDEM (bare earth)** is used for all projections. The satellite-only area outside Oloiden drops from ~7.9 to ~6.2 km².
- **Better fix:** a lidar or drone survey of the shoreline. FABDEM is itself modelled and can over-lower dense built-up areas (see item 6).

## Elevation and levels

### 5. The DEM's lake surface is not a real water level

- **What:** GLO-30 and FABDEM both show the lake as a flat **1882 m** surface. Altimetry puts the 2011–15 level at ~1885–1887 m.
- **Evidence:** Copernicus flattens and edits water surfaces.
- **Effect:** the DEM's lake height can't be used as a level, and there's no bathymetry, so no lake volume.
- **Workaround:** levels come from **land heights where each shoreline meets the ground**. The DEM is calibrated against altimetry on that basis: bias **GLO-30 −0.26 m, FABDEM −0.23 m** (2016–26), so a level *L* maps to the DEM contour *L* − 0.23 m.
- **Better fix:** published bathymetry (e.g. KMFRI / Lake Naivasha Riparian Association surveys).

### 6. The size of the DEM bias depends on which years it's fitted over

- **What:** the GLO-30 bias was −0.39 m over the JRC and Sentinel-2 years, but −0.26 m over the Sentinel-2 years only.
- **Effect:** ~0.1 m on scenario contours, which is small next to the DEM's own vertical error (~±2 m).
- **Workaround:** projections use the **Sentinel-2-years bias of the DEM actually used** (FABDEM, −0.23 m), because those shorelines are the most reliable.
- **Better fix:** none practical.
- **Related caution:** FABDEM removes buildings by modelling, so in dense settlements like Kihoto it may set the ground a little too low. The episodic flooding seen there (item 1) supports the low ground, but treat building-level results as indicative.

### 7. Gaps and noise in the altimetry record

- **What:** no valid passes in **2003–07**. Single passes scatter by ±0.5–1 m within a year.
- **Effect:** the 2003–07 trend comes only from shoreline areas. Single-pass extremes, such as the 1889.84 m peak in Nov 2025, are noisier than annual means.
- **Workaround:** annual means drive calibration and trends. The peak pass is used only as the base for the "+x m" scenarios, where it's labelled as a single pass.
- **Better fix:** a second altimetry source (DAHITI, Hydroweb; free accounts) or the WRA gauge record.

## Imagery coverage

### 8. JRC gaps (1988–93, 1996–98, most of 1994)

- **What:** there are no usable Landsat observations of the lake in those years. Every kept JRC year also has ~8–10 % of the "ever water" pixels with no data.
- **Workaround:** those years are shown as **gaps**, not interpolated. The other years are flagged "partial".
- **Better fix:** Landsat 5 TM scenes from the USGS archive, classified by hand for one or two of those years.

### 9. Sentinel-2 is sparse before 2019

- **What:** the surface-reflectance archive has ~40 scenes a year before late 2018, against ~250 after. 2016 Q2–Q3 have almost no clear observations.
- **Workaround:** a looser scene cloud filter before 2019 (< 70 %, against < 20 %). 2016 effectively rests on Q1 and Q4. JRC covers 2016–21 as well and agrees to within 2.1 km².

## Population and buildings

### 10. WorldPop puts people in the water, then removes them

- **What:** the older WorldPop release (2000/2010) spreads population across 100 m cells, including the lake fringe. The newer release (R2025A, 2015+) places people only where buildings exist, so people "leave" a zone once its buildings are gone.
- **Evidence:** WorldPop counts 7,356 people (2010) in land flooded since 2010, but 574 (2020).
- **Workaround:** a building-based estimate: homes standing before flooding × household size, or × people per building in the ward. It gives **~1,100–1,600 people for 2016–26**, about a third of WorldPop's figure. Both are reported as a range.
- **Better fix:** ward or sub-location census counts (KNBS 2019), and county displacement figures from the news phase.

### 11. Building counts

- **What:**
  - Today's footprints (Overture) mostly leave out buildings already destroyed.
  - Open Buildings Temporal counts vary year to year: e.g. 213 → 115 → 206 in the 2016–20 zone.
  - Footprints don't say whether a building is a home.
- **Workaround:**
  - Use the Open Buildings Temporal count from the **year before** each zone flooded.
  - Count a building as a home if it's ≤ 300 m², which drops greenhouses, packhouses and hotels.
  - Assume one household per home. This undercounts plots of rental rooms.
- **Better fix:** classify building use (OSM tags, field knowledge), and look for any Kihoto household survey.

### 12. People-per-building ratios mix dates

- **What:** WorldPop 2020 divided by Overture buildings (mapped up to 2026).
- **Effect:** small. It mostly matters in fast-growing wards.

### 13. WorldPop runs above the 2019 census

- **What:** WorldPop's 2019 population (interpolated from its 2015 and 2020 layers) is higher than the KNBS 2019 census.
- **Evidence:**
  - Naivasha sub-county: census 355,383; WorldPop over its 8 wards ≈ 375,700 (**+6 %**). The wards cover 1,738 km² against the census's 1,958 km², so WorldPop is high even over a smaller area.
  - Lakeview: census sub-location 39,286; WorldPop over Lakeview ward ≈ 46,500 (**+18 %**). The census sub-location and the electoral ward share a name but may not share a boundary, and no open sub-location boundary exists to check.
- **Effect:** method A (homes × 3.0, the census household size) is unaffected. Method B's people per home in Lakeview would drop from about 4.4 to about 3.7, bringing the upper estimate of people whose homes went under from about 1,590 towards 1,400. Method C and the scenario people counts are likewise a little high, mostly in Lakeview.
- **Workaround:** none applied; the gap is recorded here and the ranges are left as they are.
- **Better fix:** a sub-location boundary matching the census, so WorldPop can be scaled to census counts area by area.

## Projections

### 14. ~3,100 buildings stand below a level the lake has already reached, but most are dry

- **What:** at the Nov 2025 peak level (1889.84 m), bare-earth FABDEM puts **7.3 km²** outside today's lake under water, with **3,129 buildings**. Of the ~3,040 homes, about 2,970 are in **Lakeview ward (Kihoto)**. Satellite imagery shows this ground wet only on and off (item 1).
- **Evidence:** both DEMs agree the ground is low. Even the surface model, which includes roofs, gives a median of 1888.6 m in the Kihoto patches.
- **Possible reasons:**
  - raised roads, dykes, plot walls or pumping hold the water back, and the 30 m grid can't see features that narrow
  - local DEM error of ~1 m (the calibration SD is 0.42 m shoreline-wide, but larger locally is possible)
  - FABDEM over-lowering ground among dense buildings (item 6)
  - peaks are short, and single altimetry passes are noisy (item 7)
- **Effect:** this level can't be reported as "flooded". It is **"below the lake's peak level: at risk now"**.
- **Workaround:** reported as its own row, separate from the episodic (observed) flooding row, which is 3.0 km², 106 buildings and ~200–270 people. Scenario increments (+1, +2 m …) are read *on top of* this row.
- **Better fix:** a field check or drone survey of Kihoto's ground and dyke heights; Sentinel-1 radar for flood timing; local news and photos (Phase 5).

### 15. Scenario box enlarged; earlier counts restated

- **What:** +2 m and higher reached the northern edge of the original lake-shore box (−0.66) up the Malewa valley.
- **Workaround:** a larger study area for the scenarios, reaching north to latitude −0.55°, for the elevation model, buildings, shore roads and land cover. The road total rose from 2,623 to 3,464 km and buildings from 96,579 to 122,335 (bigger box). The 2010–2026 results are unchanged; they were re-run to confirm.

### 16. The official 1906 high-water mark is on a different height datum

- **What:** the Lake Naivasha Riparian Association's 1906 high-water mark is **1,892.8 m** on the local survey datum. Altimetry and the DEMs use EGM2008.
- **Evidence (news):**
  - The lake was **1.4 m below** the mark in May 2020 (The Conversation, 2020-10-14). Altimetry then: mean 1887.8 m, max 1888.6 m.
  - Late-2025 flooding was **~1 m below** it (AP, 2025-12-22). Altimetry then: mean 1889.0 m, max 1889.8 m.
  - Peak against peak, the local datum sits **~2.0–2.8 m above EGM2008**. Mean against mean gives 2.8–3.6 m.
- **Effect:** the "+3 m" scenario (1892.84 m EGM2008) is *not* the 1906 mark, even though the numbers look alike. The mark is ~1890.4 m on our datum (±0.4 m).
- **Workaround:** a 1906-mark level at 1892.8 − 2.4 = **1890.4 m**, labelled approximate. Below it, beyond today's lake: 9.5 km², ~3,330 buildings, 3,177 of them in Lakeview (Kihoto).
- **Better fix:** WRA gauge readings with their datum, or a surveyed riparian beacon height, to pin the offset down.

### 17. Reported displacement vs our estimates (validation)

- **Reported (news layer):**
  - 5,000+ people (June 2024, The Star)
  - 4,000+ (Sept 2025, Standard)
  - 7,000 (Nov 2025, Nakuru County via AFP)
  - ~5,000 (2025, AP)
  - "5,000+ families" (Sept 2026, Standard; the wording is unclear on people vs families)
- **Ours:**
  - homes under the yearly lake since 2016: **~1,100–1,600 people**
  - plus observed episodic flooding 2020–26: ~190–270
  - homes on ground below the Nov 2025 peak: **~6,400–13,200 people** (WorldPop to ward ratio)
- **Reading:** the reported figures fall **between** our lower bound (homes actually under the yearly lake) and our "at risk now" figure. That fits the reports of Kihoto being partly flooded ("three-quarters of residential areas", "50 %+ of Kihoto"), with many people displaced from homes that are surrounded or flooded only some of the time.
- **Workaround:** present all three: reported figures, the lower bound, and at-risk.

### 18. Visual check of Kihoto against high-resolution imagery

- **What:** a Google Maps satellite view of Kihoto (Airbus / Maxar, capture date not shown), georeferenced from its URL and scale bar. OSM roads and Overture buildings line up with it without adjustment.
- **What it shows:**
  - Kihoto's western long plots stand in **open water and water hyacinth**, beyond the 2026 yearly lake outline from Sentinel-2.
  - That ground lies **inside** the FABDEM "below the Nov 2025 peak" extent (map 04).
  - A clear Sentinel-2 scene of the same area (2026-11-30, map 05) shows the same zone as **green vegetation mixed with roofs**, not dark water.
- **Reading:**
  - This confirms items 1 and 14: the ground below the peak really is flooded.
  - The optical water index under-maps it because floating vegetation and hyacinth cover the water, so MNDWI reads them as plants.
- **Limits:** the Google image is a visual reference only. Google's terms restrict extracting data from it, so no outline or count is derived from it. It has no capture date.
- **Better fix:** a Sentinel-1 radar flood map for Kihoto (2024–26), which sees water under floating vegetation; dated, openly licensed high-resolution imagery.

## Other

### 19. Wards come from geoBoundaries, not the IEBC file directly

- **What:** ADM3 from geoBoundaries (1,452 units; credited to Omare & Omare, 2020). IEBC lists 1,450 wards.
- **Workaround:** the names were checked against known Naivasha wards.
- **Better fix:** the official IEBC ward shapefile, if one can be obtained.

### 20. The projections are illustrative

- **What:** the rainfall-driven model `dL = a + b·rain + c·L_prev` explains 58 % of year-to-year change (n = 27). It leaves out groundwater, abstraction (flower farms, geothermal), land use and evaporation changes.
- **Workaround:** projections are presented as scenarios, not forecasts. Several rainfall futures and a straight-line trend are shown. The "+x m" maps are tied to these numbers: both the wet-future model and the linear trend reach ~+2 m above the 2025 peak by 2040.
- **Better fix:** a water-balance model with gauged inflows (Malewa, Gilgil) and abstraction records (WRA).
