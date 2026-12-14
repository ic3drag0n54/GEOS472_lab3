# Decision log: Vancouver runoff tracer

Kept by the LLM (Claude, Opus 5.5, running in Claude Code inside VS Code) while building the project.
Each entry records **what was decided, what else was considered, why, and what it costs us**.
The *Student response* line under each entry is for Terri to fill in: agree, disagree, questions, or changes requested.

Status key: **Adopted** = in the build · **Provisional** = working assumption, revisit later · **Replaced** = superseded by a later entry

---

## D1. Route water in two stages: over the ground, then through pipes
**Status:** Adopted · **Date:** 2026-11-30

**Context.** The first idea was to trace flow on the DEM alone. In urban Vancouver almost all rain enters a catch basin within a block or so and then travels underground, so a DEM-only trace would draw a path that real water rarely follows.

**Decision.** Stage 1 follows the DEM downhill (D8 flow direction) from the clicked point until the path comes within a set distance of a catch basin, or reaches the water. Stage 2 traces the sewer network downstream from that catch basin to an outfall or the treatment plant.

**Alternatives considered.**
- DEM only. Simple, but wrong for most of the city.
- Pipes only, snapping the click to the nearest catch basin. Ignores that water on a hillside flows downhill to a basin, not necessarily to the nearest one.
- A full hydraulic model (e.g. EPA SWMM). Realistic, but needs pipe inverts, diameters and slopes we don't have, and is far beyond a lab's scope.

**Trade-offs.** Parks and areas without catch basins still use the DEM-only path, which is reasonable there.

*Student response:*

---

## D2. Model combined sewers as two possible destinations
**Status:** Adopted · **Date:** 2026-11-30

**Context.** Much of older Vancouver has combined sewers (stormwater and sewage in one pipe). In dry or light rain that water goes to a treatment plant. In heavy rain the pipes overflow untreated to the ocean (combined sewer overflows, CSOs).

**Decision.** When a trace enters a combined pipe, the map shows both routes: the dry-weather route to treatment and the wet-weather route to the nearest overflow outfall. A rainfall control chooses which one is highlighted.

**Why.** This is the most important pollution story in Vancouver's drainage, and the pipe data labels each pipe Storm, Sanitary or Combined, so the data supports it.

*Student response:*

---

## D3. Data sources used
**Status:** Adopted · **Date:** 2026-11-30

Downloaded by Terri from the City of Vancouver Open Data portal into `472 Lab 3/`:

| File | Contents | Used for |
|---|---|---|
| `DEM_2013_TIF/DEM_2013.tif` | 2013 LiDAR DEM, 0.5 m cells, EPSG:26910 (UTM 10N) | Overland flow, shaded relief |
| `sewer-mains.geojson` | 39,936 city mains, typed Storm / Sanitary / Combined | Pipe network |
| `gvrd-sewer-trunk-mains.geojson` | 1,657 Metro Vancouver trunk mains | Main routes to the treatment plant |
| `sewer-catch-basins.geojson` | 45,031 catch basins ("location approximate") | Where surface water enters pipes |
| `sewer-manholes.geojson` | 36,075 manholes with cover (ground) elevation | Checked; see D7 |
| `shoreline-2002.geojson` | 2 shoreline lines | Drawn on the map for reference |

**Format choice.** GeoJSON for vectors (easy in both Python and the browser), GeoTIFF for the DEM (it is a raster).

**Known limits.** The DEM is from 2013, the shoreline from 2002, and the catch basin locations are marked approximate. The DEM doesn't cover most of UBC or Pacific Spirit Park.

*Student response:*

---

## D4. Toolchain: Python (via uv) for processing, a hand-built canvas map for display
**Status:** Adopted · **Date:** 2026-11-30

**Decision.**
- Python 3.12 managed by **uv** in `runoff_map/` (the macOS Python 3.9 is too old for current geospatial libraries). Libraries: geopandas, rasterio, pysheds, networkx, scipy.
- All heavy computation (DEM conditioning, flow directions, pipe routing) happens **once, in Python**. The browser only follows precomputed pointers, so clicks are instant.
- The web map is drawn on an HTML **canvas in UTM coordinates**, not with a tile library such as Leaflet or MapLibre.

**Why the custom canvas.** The published page blocks external map tiles (OpenStreetMap etc.), so a tile library would have no basemap anyway. Drawing in UTM also means the click position maps directly onto the DEM grid with no reprojection in the browser. The basemap is built from our own data: shaded relief, shoreline, pipes and neighbourhood names.

**Alternative considered.** QGIS or ArcGIS. Good for analysis, but the result wouldn't be an interactive click-to-trace tool.

*Student response:*

---

## D5. Resample the DEM from 0.5 m to 5 m
**Status:** Adopted · **Date:** 2026-11-30

**Context.** The DEM has about 800 million cells (2 GB), too large for a browser and slow to condition.

**Decision.** Average it down to 5 m cells (about 8 million cells).

**Why 5 m.** Catch basins are typically tens of metres apart, so 5 m still resolves which basin water reaches. 10 m would blur street crowns and gutters more.

**Cost.** Curbs and gutters (about 15 cm high) are lost at 5 m, so overland paths follow general slope rather than the exact gutter line.

*Student response:*

---

## D6. Detect the ocean from the DEM's flattened water surface
**Status:** Adopted · **Date:** 2026-11-30

**Finding.** Sampling showed water cells in this DEM are flattened to a constant **−1.8 m**, and some tiles are NoData.

**Decision.** Water = cells that are NoData or ≤ −1.75 m, kept only if connected to the edge of the grid (so inland low spots are not mistaken for ocean). Water cells are the outlets that overland flow drains to.

**Why not use the shoreline file.** It is two open lines rather than polygons, so it can't directly say which side is water.

*Student response:*

---

## D7. Build one combined pipe network, snapping pipe ends within 3 m
**Status:** Adopted · **Date:** 2026-11-30

**Finding.** Pipe ends rarely coincide exactly. Connectivity tests:

| Pipes included | Snap tolerance | Separate pieces | Largest piece (pipe ends) |
|---|---|---|---|
| Storm only | 3 m | 2,386 | 1,418 of 34,620 |
| Combined + Sanitary | 3 m | 699 | 17,378 of 48,582 |
| All types | 3 m | 1,143 | 72,342 of 83,202 (87%) |

**Decision.** Use a single network of all pipe types, snapped at 3 m, with each pipe keeping its type. Storm-only networks are highly fragmented because many storm systems discharge into combined sewers. Routing on all types together reproduces that.

**For the remaining disconnected pieces:** link small gaps with "virtual" connections that carry a cost penalty. If a piece still has no route, the water re-emerges at its lowest point and continues overland. Both cases are flagged in the click result so they are visible, not hidden.

**On manhole elevations.** The manhole file has *cover* (ground) elevation, not pipe invert depth, so it adds little beyond the DEM. 231 manholes have 0.0 and 43 have 999.0, which are clearly placeholder values. The DEM is used for node elevation instead.

*Student response:*

---

## D8. Infer flow direction in pipes with least-cost routing
**Status:** Provisional · **Date:** 2026-11-30

**Context.** The pipe data has no flow direction and no invert elevations, so we can't tell which way water moves in a pipe.

**Decision.** Assume gravity sewers generally follow the ground downhill toward an outlet. For each destination type, run a shortest-path search (Dijkstra) outward from the outlets. Each pipe's cost is its length, plus a penalty for each metre of *ground rise* in the flow direction, plus a large penalty for storm water entering a sanitary-only pipe. Every pipe junction then stores "next junction downstream", which the browser follows.

**Why provisional.** Real sewers sometimes run against ground slope (deep trunks, pump stations). Penalty weights are tunable, and results should be spot-checked against known drainage (e.g. False Creek and Burrard Inlet outfalls).

*Student response:*

---

## D9. Treatment destination: Highbury Interceptor to Iona Island
**Status:** Provisional · **Date:** 2026-11-30

**Finding.** Plotting the Metro Vancouver trunk mains shows a long north–south trunk along about Highbury St (UTM x ≈ 486,300) that ends near the Fraser River at about (485,500, 5,452,200). That is about 1.3 km from Iona Island Wastewater Treatment Plant (about 484,650, 5,451,990). This matches the Highbury Interceptor, which carries much of Vancouver's sewage to Iona.

**Decision.** That trunk end is the single "to treatment" outlet. The map draws a dashed connector from it to Iona and labels that connector as approximate.

**Caveat.** Some trunks at the city's east edge connect to Burnaby. Parts of east Vancouver may be served differently, so this should be checked against Metro Vancouver sewerage-area maps if time allows.

*Student response:*

---

## D10. Land/ocean from the shoreline file, closed outside the map's east edge
**Status:** Adopted (revised once) · **Date:** 2026-11-30

**Finding.** The DEM's NoData area along the west edge covers *both* ocean and UBC/Pacific Spirit land, so "NoData = ocean" (D6) would have turned UBC into sea. The two shoreline lines join end to end into one line running from the NE corner of the city, around Stanley Park, False Creek, Point Grey and up the Fraser, to the SE corner.

**Decision.** Close that line into a land polygon. Cells outside it are ocean, plus any −1.8 m water cells connected to the ocean. Land cells with no DEM are treated as "outside DEM coverage", not ocean.

**Revision.** The first version closed the ring *on* the east edge, which turned the last column of cells into "ocean". Pipes along Boundary Road then looked like 14 ocean outfalls. The ring now closes 2 km east of the grid.

*Student response:*

---

## D11. Replace pysheds' depression filling with a priority-flood algorithm
**Status:** Adopted · **Date:** 2026-11-30

**Finding.** With pysheds (`fill_depressions` + `resolve_flats` + `flowdir`), **46% of land cells** had flow paths ending at about 2,600 scattered interior cells. These were flats pysheds could not resolve, so the paths stopped there. Found by tracing every cell to its end point and mapping the results.

**Decision.** A priority-flood with epsilon (Barnes, Lehman & Mulla, 2014, *Computers & Geosciences* 62:117–127), written in Python and sped up with numba. It floods inward from every outlet (ocean edge, edge of DEM coverage, map border), so **every land cell is guaranteed a downhill path to an outlet**. Flow direction is the steepest-descent D8 neighbour, falling back to the flood's own path across flats.

**Result.** 89.5% of land cells drain to the ocean. 10.5% leave the map, mostly east across Boundary Road into Burnaby, which is correct, plus the edge of UBC. 0% get stuck.

**Trade-off.** Depression filling assumes every hollow fills up and spills. Real hollows in parks may hold water or soak it in.

*Student response:*

---

## D12. Outfalls and combined sewer overflow (CSO) points
**Status:** Provisional · **Date:** 2026-11-30

**Decision, in three parts.**
1. **Outfall** = a pipe end with nothing else connected (a dangling end) within 30 m of the ocean, on a Storm or Combined pipe → 73 outfalls.
2. An outfall is a **likely CSO** if a combined pipe is within 150 m of it along the network. Overflow pipes from combined interceptors to the water are often typed "Storm" in this kind of data → 7 likely CSOs.
3. Only 7 is far too few for Vancouver, so **16 modelled overflow points** were added. These are combined-sewer junctions within 60 m of the water, kept at least 400 m apart. The map labels them "modelled (approximate)".

Also: 14 storm pipe ends at the east edge are labelled **"leaves Vancouver (to Burnaby)"** instead of ocean.

**Why provisional.** Modelled points are where combined pipes come close to the shore, not surveyed overflow structures. **Suggested improvement for Terri:** Metro Vancouver's annual CSO reports list the real outfall names and locations. Adding them as a layer would replace part 3.

*Student response:*

---

## D13. Routing costs for the three downstream trees
**Status:** Provisional · **Date:** 2026-11-30

The pipe network is routed three times, once per destination, by least-cost search from the outlets (D8). The cost of a pipe = length × type factor + 20 × (metres of ground rise in the flow direction).

| Tree | Used for | Destinations | Storm | Sanitary | Combined | Gap link |
|---|---|---|---|---|---|---|
| S | Water entering from a catch basin | All outfalls + east boundary | 1 | 20 | 1.5 | 5 |
| C | Combined sewage in heavy rain | CSO + modelled overflow points | 20 | 3 | 1 | 5 |
| T | Combined sewage in dry weather | Iona exit (Highbury Interceptor) | 30 | 1 | 1 | 5 |

**Why these numbers.** Big factors make "impossible" moves rare but still possible where the data has errors. For example, storm water shouldn't enter a sanitary-only pipe, so that move gets a factor of 20. The uphill penalty means a route climbing 1 m of ground must save 20 m of pipe to be chosen. These are judgment calls, not calibrated values.

**Result.** About 95% of junctions reach a destination in every tree. Gap links: 2,399 virtual connections (≤ 20 m) reduced the network from 1,142 pieces to 460.

*Student response:*

---

## D14. Naming the receiving water body
**Status:** Adopted · **Date:** 2026-11-30

Rough longitude/latitude rules assign each outfall to Fraser River (North Arm), False Creek (east of Burrard Bridge), Burrard Inlet (including Coal Harbour), English Bay, or Strait of Georgia. Rules are in `scripts/02_network.py`, function `water_body`. These are approximate names for display, not official boundaries.

*Student response:*

---

## D15. Buildings are in the DEM
**Status:** Adopted (accepted as-is) · **Date:** 2026-11-30

**Finding.** Shaded relief shows building footprints (e.g. BC Place), so this "DEM" keeps at least some structures. It isn't a pure bare-earth model.

**Decision.** Keep it. Water routes around buildings, which is roughly what happens at ground level. Water landing on a roof really goes down a downspout into the sewer lateral; the model treats it as flowing off the roof edge instead. The difference is a few metres, so the end result is similar.

*Student response:*

---

## D16. Rain and pollution model (phase 4)
**Status:** Provisional (all values are assumptions to check) · **Date:** 2026-11-30

**Runoff: SCS curve-number method** (USDA NRCS, TR-55). For storm rainfall P (mm): S = 25400/CN − 254, initial abstraction Ia = 0.2·S, runoff Q = (P − Ia)² / (P − Ia + S) when P > Ia. **Ia answers "how much rain before water from this spot starts heading to the ocean at all."** The user picks the surface, because the data has no land-cover layer:

| Surface | CN | Rain before runoff (Ia) |
|---|---|---|
| Road or roof | 98 | 1.0 mm |
| Lawn or garden | 80 | 12.7 mm |
| Park or forest | 70 | 21.8 mm |

**Pollutant loads** = runoff volume from a 100 m² patch × a typical concentration. Values are order-of-magnitude figures of the kind reported for urban stormwater (e.g. the US National Stormwater Quality Database) and for combined sewer overflows (e.g. US EPA 2004 report to Congress on CSOs):

| | TSS (mg/L) | Zinc (mg/L) | Copper (mg/L) | Fecal coliform (/100 mL) |
|---|---|---|---|---|
| Urban stormwater | 60 | 0.12 | 0.015 | 10⁴ |
| CSO (stormwater + sewage) | 150 | 0.15 | 0.03 | 10⁶ |

**CSO trigger.** Combined sewers are assumed to overflow when the 24-hour rainfall reaches **15 mm** (editable on the page). This is a placeholder, not a sourced figure. **Terri: please check it against Metro Vancouver's CSO reporting, or cite your own source and change the default.**

**Travel time.** 0.3 m/s over the ground (a mix of sheet and gutter flow) and 1.0 m/s in pipes (typical design velocities are about 0.6–3 m/s).

**Why this level of detail.** These numbers show the *contrast* between storm sewers (untreated, straight to the ocean), combined sewers in dry weather (treated) and combined sewers in heavy rain (untreated sewage). They are not meant as precise predictions, and the page says so.

*Student response:*

---

## D17. Web page behaviour
**Status:** Adopted · **Date:** 2026-11-30

- **Capture radius 12 m.** Overland water is captured by the first catch basin within 12 m of its path. Catch basins sit at the curb, and 12 m is about half a road width plus the basin's "approximate" location error. Too small a radius lets water slip past basins on the 5 m grid. Too large a radius captures water from backyards.
- **Opens on a worked example** (Main St & 10th Ave, Mount Pleasant) so the page shows what it does before anyone clicks.
- **"Surface only" toggle** shows the pure DEM path for comparison. This is phase 1, and it demonstrates why pipes matter (D1).
- **Both combined-sewer routes are always drawn.** The one matching the rain slider is solid and the other dashed, so you see the choice the rain makes.
- **Data shipped gzip-compressed** (about 9 MB total) and decompressed in the browser. All tracing happens in the browser, so no server is needed.

*Student response:*

---

## D18. How the work was checked
**Status:** Adopted · **Date:** 2026-11-30

- **Every DEM cell was traced to its end point** (a vectorised "pointer-jumping" check in `01_terrain.py`), and the results were mapped. This check exposed the pysheds failure (D11) and later confirmed the fix.
- **Plots of outlets on the pipe network** exposed the east-edge bug (D10) and the low CSO count (D12).
- **The trace logic was re-implemented in Python** and run at 7 known locations before the web page was written, to check that the destinations make sense. For example, Kitsilano reaches English Bay, Dunbar reaches the Fraser, and Mount Pleasant reaches False Creek or Iona.
- **The page was tested in a headless browser** in light and dark themes and at phone width, with 30 random clicks and every control exercised. No JavaScript errors.
- **Not verified:** pipe flow directions against city records, real CSO locations, and the pollutant values. These are the main places where the model could be wrong.

*Student response:*

---

## D19. Ship grids as lossless PNGs instead of gzip files
**Status:** Adopted (replaces the gzip part of D17) · **Date:** 2026-11-30

**Finding.** The artifact host (the claude.ai page where the map is published) refused `.gz` files.

**Decision.** The flow-direction grid is a greyscale PNG (one byte per cell). Elevation is packed into an RGB PNG: red × 256 + green = decimetres + 10,000. The page draws each PNG onto a hidden canvas and reads the bytes back. Network files are plain JSON.

**Check.** The sum of all 7,965,144 flow codes decoded in the browser equals the sum in Python (48,735,667), so the decoding is exact.

*Student response:*

---

## D20. Address search from the city's own address list, stored in the page
**Status:** Adopted · **Date:** 2026-12-12

**Context.** Terri asked for a box to type an address into, while keeping click-to-trace.

**Decision.** `scripts/03_addresses.py` turns the City of Vancouver *Property addresses* dataset (99,707 rows, 92,603 unique addresses, 900 streets) into `web/data/addresses.json` (1.9 MB). The page searches it in the browser. The trace starts at the property's point in that dataset, and the map zooms to show the whole route.

**Alternatives considered.**
- An online geocoder (Google, OpenStreetMap Nominatim). Handles more kinds of places, but the published page blocks outside requests, and it would send people's addresses to another company.
- The address points or street intersections from other datasets. Not needed for a first version.

**Trade-offs.**
- The city says the list holds each property's primary address only. If a number is missing, the page uses the nearest number on that street (within 100) and says so.
- Landmarks and intersections ("Main & 10th") can't be searched.
- If two streets fit equally well (E and W Broadway), the page asks rather than guessing.
- "Trutch" finds Musqueamview St, the name this dataset uses for the renamed street.
- The start point is usually on the building, so the overland part begins on a roof (D15).

*Student response:*

---

## D21. Remove the elevation profile
**Status:** Adopted (requested by Terri) · **Date:** 2026-12-12

**Context.** Terri found the "Elevation along the route" chart confusing. It also showed the ground *above* the pipes rather than the pipes themselves, so most of the line did not describe the water's actual path.

**Decision.** Remove the chart and its code. The small readout at the bottom left of the map (coordinates and ground elevation under the cursor) stays.

**Trade-off.** The page no longer shows directly that the route runs downhill.

*Student response:*

---

## D22. Colour the route by what the water is travelling through
**Status:** Adopted (requested by Terri; replaces the route styling in D17) · **Date:** 2026-12-12

**Context.** The panel listed colours for storm, sanitary and combined sewers, but the map drew the route green and then pink or blue by destination. The listed colours never appeared on the route.

**Decision.**
- Each stretch of the route is drawn in the colour of its type: green over the ground, blue storm, purple combined, amber sanitary, dark dots for gaps in the data.
- The panel list is now a key to the map: one row per colour, in the order the water first meets it, with its total length. Markers for the catch basin and the end point match too.
- The route that does *not* apply at the chosen rainfall is a thin grey dashed line. D17 drew both routes in colour, which would now be hard to read.
- The treatment plant changed from indigo to teal, and data gaps from red to dark dots, because they looked too much like storm blue and overflow pink.
- A line now joins the catch basin to its pipe. Its length is included, so totals are a few metres to tens of metres longer than in session 1.

**Trade-off.** If a route switches between types several times, the list shows one total per type, not every switch. The map shows the switches.

*Student response:*

---

## D23. Flag routes whose storm pipe is disconnected in the data
**Status:** Provisional · **Date:** 2026-12-12

**Finding.** Testing the address search showed 1234 Kingsway running 4.8 km over the ground to False Creek, labelled "Never enters a pipe". It does enter a pipe after 22 m, but that pipe isn't connected to the rest of the network in the data, so the fallback in D7 sends the water back over the ground, ignoring later catch basins. In a random sample of 3,000 addresses:

| Result | Share of addresses |
|---|---|
| Reaches a combined sewer | 77.1% |
| Storm pipes all the way to an outfall (or Burnaby) | 18.4% |
| **Storm pipe is disconnected, so the route returns to the ground** | **3.6%** |
| Never reaches a catch basin | 1.0% |

**Decision.** Correct the label and warn on the page that the route is unreliable. The routing itself is unchanged.

**Possible improvement.** Let the water enter the next catch basin it meets that has a connected pipe. That would be more realistic, but it changes the model's results, so it's left for Terri to decide.

*Student response:*

---

## D24. Light and Heavy rain buttons, with the slider under them
**Status:** Adopted (requested by Terri; amounts chosen by the LLM) · **Date:** 2026-12-12

**Context.** The "Dry weather" and "Heavy rain" boxes looked like buttons but did nothing. The slider that switched between them was further down the page.

**Decision.**
- The boxes are now buttons. **Light rain sets 5 mm** (a typical rainy-season rainy day) and **Heavy rain sets 25 mm** (about 6 days per rainy season, D25). The slider sits directly under them.
- The highlighted button follows the slider. It switches at the assumed overflow threshold (15 mm, D16), so "heavy" here means "enough to overflow".
- "Where the rain lands" moved up beside the slider, because it now also decides whether a line is drawn (D26).
- The page now opens at 25 mm instead of 20 mm, to match the Heavy button.

**Alternative considered.** "Dry weather" as the first button. With no rain there is no runoff to trace, so "Light rain" is more accurate.

**Trade-off.** The switch point still depends on the unsourced 15 mm threshold. Real overflows also depend on how intense the rain is and how wet the previous days were, not just the daily total.

*Student response:*

---

## D25. What counts as typical rain
**Status:** Adopted · **Date:** 2026-12-12

**Context.** Terri asked for typical daily precipitation in the rainy months, so users know what to expect.

**Decision.** Use Environment and Climate Change Canada's daily records for Vancouver International Airport (Climate ID 1108395), October to March, 2014 to 2025: 2,179 days, with only a few missing. `scripts/04_rain_stats.py` calculates the numbers. A rainy day is one with at least 0.2 mm.

| Measure | Value |
|---|---|
| Days with rain | 59% |
| Typical (median) rainy day | 5.0 mm |
| 1 rainy day in 10 has at least | 19.4 mm |
| Days per season with 15 mm or more | 17.7 |
| Days per season with 25 mm or more | 6.0 |
| Wettest day (2024-10-19) | 67.1 mm |

**Why the median, not the mean.** A few big storms pull the mean rainy day up to 8.0 mm. Half of rainy days bring 5 mm or less, so the median better matches "what to expect".

**Alternative considered.** Published climate normals. They give monthly totals and averages rather than how often a given daily amount falls, which is what the slider needs. Websites quoting them also disagreed with each other.

**Trade-offs.** One station, at the airport, which may not represent wetter parts of the city. Twelve years is shorter than a 30-year climate normal. Totals include melted snow.

**A check on D16.** Rain reaches 15 mm on about 18 days per rainy season. Comparing that with how often Metro Vancouver reports overflows would be one way to test the placeholder threshold.

*Student response:*

---

## D26. No line on the map when the rain soaks in
**Status:** Adopted (requested by Terri) · **Date:** 2026-12-12

**Context.** Choosing lawn or forest changed the pollution numbers but still drew a route, even when the panel said there was no runoff.

**Decision.** When the curve-number method (D16) gives zero runoff, the map shows only the start pin, and the panel explains why. This happens at or below 1.0 mm on a road or roof, 12.7 mm on a lawn or garden, and 21.8 mm in a park or forest. The grey dashed alternative is also hidden if that amount of rain would soak in.

**Interpretation.** Terri's wording was "the rain doesn't go to a sewer". Routes that have runoff but reach the shore over the ground, such as in Stanley Park, are still drawn, because that water does reach the ocean.

**Trade-off.** It's all or nothing: just above the limit, a full line appears even though the runoff is tiny. At 25 mm, a 100 m² patch of forest produces about 9 L, compared with about 1,970 L from a road. The panel shows the volume.

*Student response:*

---

## D27. Satellite photo under the DEM shading
**Status:** Adopted (requested by Terri; image source and blending chosen by the LLM) · **Date:** 2026-12-12

**Decision.** The background is a Sentinel-2 satellite image from 31 May 2026 (10 m pixels), multiplied by the DEM's hillshade so slopes still show. `scripts/05_satellite.py` downloads only the part covering the map and saves a 0.75 MB JPEG. A "Satellite photo" checkbox turns it off.

**Alternatives considered.**
- **City of Vancouver aerial photos** (7.5 to 10 cm pixels in several years). Much sharper, but a very large download, and too much detail to ship with one web page.
- **Online map tiles** (Esri, Google, Mapbox). Sharp at every zoom, but the published page blocks outside requests, and their terms limit saving copies.
- **A Sentinel-2 scene from August 2025.** Also cloud-free, but the grass was brown.

**Choices that affect how it looks.**
- The photo is lightened (darkened in dark mode) so the route colours stand out.
- Past the photo's 10 m resolution it only looks blurry, so it fades and the sharper 5 m DEM shading takes over.
- The grey dashed route has a white outline, because it was lost against the photo.

**Trade-offs.**
- It is only a backdrop and does not affect any routes.
- The photo is from 2026 and the DEM from 2013, so newer buildings appear in the photo but not in the shading.
- The photo is hidden wherever the model treats an area as ocean. That includes Richmond and the North Shore, which are really land but outside the study area. UBC, outside the DEM, is covered in D29.
- The licence requires the credit "Contains modified Copernicus Sentinel data 2026", which is under "How this works".

*Student response:*

---

## D28. Lighter water and a raindrop marker
**Status:** Adopted (requested by Terri) · **Date:** 2026-12-12

**Decision.** The water is a paler blue in both light and dark mode. The starting point is a blue raindrop, pointed at the top, with its bottom touching the exact spot being traced. It is a brighter blue than the storm sewer colour and is the first row of the key.

**Why.** The old marker was green and pointed at the bottom, so it looked like a map pin.

**Trade-off.** The drop stays the same size on screen, so when zoomed out it can cover the short green ground section and the catch basin.

*Student response:*

---

## D29. Show UBC, but don't trace it
**Status:** Adopted (requested by Terri) · **Date:** 2026-12-12

**Context.** The DEM grid stops partway across Point Grey, so the map cut off the UBC campus and drew it as water.

**Decision.** Add a 3.3 km strip west of the DEM grid (`ubc.png`), using the same satellite image and cut to the coast with the city's shoreline file. The opening view now includes it. Clicking there explains that the point can't be traced.

**Alternative considered.** Making UBC traceable. That needs other elevation data (the city's 2018 and 2022 LiDAR covers the UBC Endowment Lands) and UBC's own storm sewer data, which isn't in the files used here. A ground-only trace would be possible but misleading, for the reason in D1.

**Trade-offs.** UBC has no hill shading, so it looks flatter than the city. The shoreline file counts the tidal flats south of UBC as land. The opening view is zoomed out further to fit everything.

*Student response:*

---

## D30. Park layer that sets the surface automatically
**Status:** Adopted; outlines removed in D31 (requested by Terri) · **Date:** 2026-12-12

**Decision.**
- `scripts/06_parks.py` turns the City's *Parks – polygon representation* dataset into `parks.json` (70 KB): 243 parks covering 11.6 km².
- Parks are drawn as thin lime outlines with no fill, so the satellite styling underneath is unchanged. They can be turned off under Map layers.
- When a click or address falls inside a park, "Where the rain lands" switches to **Park or forest** and the panel names the park. Outside a park it goes back to whatever the user last chose (Road or roof by default).
- Choosing a surface by hand always wins until the next point is traced.

**Choices made by the LLM.**
- The 13 **urban plazas** (Victory Square, Art Phillips Park and others) are left out. They're paved, so treating them as parks would understate runoff.
- Every park gets the same curve number (70, "Park or forest"). Many city parks are mostly mown grass and playing fields, which are closer to "Lawn or garden" (80). Park buildings, paths and parking lots are counted as park too.

**Alternatives considered.**
- Classifying parks by their name or class (Destination, Community, and so on). The class describes the park's role, not its surface, so it doesn't help.
- A land-cover layer from the satellite image (vegetation versus pavement), which would cover private gardens as well. More accurate, but more work. This was one of the possible extras listed in session 1.

**Trade-offs.**
- Golf courses, school fields, cemeteries and private green space aren't in this dataset, so they stay Road or roof unless chosen by hand.
- The switch only depends on where the rain *lands*. Water that starts in a park and flows onto a street is still treated as park runoff.

*Student response:*

---

## D31. Use the park data without drawing it
**Status:** Adopted (requested by Terri; replaces the outlines in D30) · **Date:** 2026-12-14

**Context.** Terri asked for the park outlines to be removed. She wanted the park data only so the map knows when a click is in a park, not as a visible layer.

**Decision.** Remove the park outlines and their "City parks" checkbox. The park boundaries are still loaded, and a click or address inside a park still switches "Where the rain lands" to Park or forest and names the park in the panel (D30).

**Trade-off.** Users can't see where park boundaries are, so the switch may surprise them near a park's edge. The note under the surface buttons names the park, which explains the switch.

*Student response:*

---

## D32. Restyle: map key on the map, an Overland flow button, Bembo and Gill Sans
**Status:** Adopted (requested by Terri; font substitute chosen by the LLM) · **Date:** 2026-12-14

**Decision.**
- **Map key.** "What the colours on the map mean" moved from the side panel to a small, semi-transparent box in the bottom-left corner of the map, titled "Map key". It still lists one row per colour with its length. On phones it starts folded into a small "Map key" button so it doesn't cover the map, and opens when tapped. Notes about modelled overflow points and data gaps stay in the panel.
- **Overland flow only.** The "Surface only" checkbox at the top became a long, thin button that spans the full width under the Light and Heavy rain buttons. It shows a tick when on, and the heading then reads "Overland flow only".
- **Fonts.** Body text uses Bembo and headings use Gill Sans. Headings include the titles, section labels, the Light and Heavy rain labels and the map's place names. Water names on the map are in italic serif, as on printed maps. Numbers now use the body font too, which replaces the old monospace font.

**Bembo isn't free to load on a web page, and it isn't installed on Terri's Mac.** The page asks for Bembo first, so it is used wherever it's installed. Otherwise it falls back to **Cardo**, a free Google font cut from the same 1495 Aldine type Bembo was based on. Gill Sans comes with macOS. Windows has "Gill Sans MT" if Office is installed, and otherwise uses Segoe UI.

**Alternatives considered.**
- Paying for a Bembo web licence. Not appropriate for a class project.
- EB Garamond. A close relative, but based on a different source.

**Trade-offs.**
- The page looks slightly different on computers without Gill Sans.
- Cardo's numbers aren't fixed-width, so columns of numbers line up less neatly than with the monospace font.
- The map key now covers part of the bottom-left of the map. On a computer it can be folded by clicking "Map key".

*Student response:*

---

## D33. Poster-style look from Terri's reference image
**Status:** Adopted (requested by Terri; the translation into page styles is the LLM's) · **Date:** 2026-12-14

**Context.** Terri shared a reference image to style the site after: a charcoal background with rounded pill shapes in coral, orange, crimson and olive-brown, starburst shapes, and a grainy, printed texture.

**Decision.**
- **Colours.** Charcoal background, cream text, and four accents taken from the image: coral (#f4472f), orange (#f7952e), crimson (#a5123b) and olive-brown (#6f5d3d).
- **Pills.** Light rain is an orange pill and Heavy rain a crimson one; the chosen one is filled and the other only outlined. Overland flow only is an olive pill that turns coral when on. The surface choice, search box, map key, status boxes and "What's normal?" box are all rounded pills, and the zoom buttons are orange circles.
- **Grain.** A fine speckle (generated in the browser, with no image file) lies over the panel and every pill, like the printed texture in the image.
- **Starburst.** An orange starburst sits beside the title.
- **Map.** The water is charcoal, and the satellite photo is darkened to match.
- **One theme.** The page now looks the same whether the computer is set to light or dark mode, because the look is a single designed palette.

**What stayed the same on purpose.** The route colours on the map (green ground, blue storm, purple combined, teal treatment) still need to be told apart from one another, and the image only has four warm colours. Two map colours now use the image's palette: sanitary sewers are orange and overflow points coral.

**Trade-offs.**
- The previous light mode is gone.
- The grain is decorative and makes small grey text slightly harder to read. The main text is cream on charcoal, which has high contrast.

*Student response:*

---

## D34. Corner layout, Terri's colours, Franklin Gothic
**Status:** Adopted (requested by Terri) · **Date:** 2026-12-14

**Decision.**
- **Map key position.** The map key now sits in the bottom-left corner, where the coordinates were. The coordinates sit just above it.
- **No-runoff note.** "Why there's no line on the map" now appears directly under the "Soaks into the ground" heading, instead of further down the panel.
- **Blue.** Storm sewers, storm outfalls and the raindrop use rgb(35, 79, 238). The raindrop has no white border, only a small highlight.
- **Green.** The overland route and the catch-basin square use rgb(1, 64, 42).
- **Combined sewers.** Now #c4286a: the coral used for overflow points in the map key, made slightly darker and shifted toward purple, as Terri asked.
- **Headings.** Franklin Gothic, bold, replaces Gill Sans for headings, button labels and map place names.

**Choices made by the LLM.**
- **Cream outline on the route.** The new green and blue are dark, and on the dark map they almost disappeared. Every route line now has a cream outline instead of a charcoal one, and the key's colour samples have a thin cream edge too.
- **Franklin Gothic isn't on Terri's Mac and isn't free on the web.** The page asks for Franklin Gothic first and otherwise uses **Libre Franklin** (bold), a free revival of Franklin Gothic.
- Keyboard focus outlines changed from green to orange, because dark green can't be seen on the charcoal.

**Trade-off.** The combined-sewer pink and the coral overflow points are related colours, so they are told apart by shape (line versus dot) as much as by colour.

*Student response:*

---

## D35. Simpler map layers and a symbol key
**Status:** Adopted (requested by Terri) · **Date:** 2026-12-14

**Decision.**
- **Satellite always on.** The checkbox to turn it off is gone (D27).
- **More hill shading.** The DEM shading on the satellite photo is about 25% stronger (strength 1.5 → 1.85). The darkest slopes can now go slightly darker.
- **Symbol key.** A small key at the bottom of the map shows what the dots are: storm outfall, overflow point and modelled overflow. On narrow screens it moves to the right-hand corner above the scale bar.
- **Catch basins removed.** Their checkbox and dots are gone. They only appeared when zoomed in close, so turning them on and off made no visible difference at normal zoom. The basins are still used to trace the route, and the catch basin where the water enters is still marked on the route.
- **Edge points removed.** The grey dots where storm pipes cross Boundary Road into Burnaby are no longer drawn. A route that ends there still gets an end marker, and the panel still says it leaves Vancouver.

**Trade-off.** People can no longer see where individual catch basins are, only the one the traced water enters.

*Student response:*

---

## D36. New green and blue, no outline, fixed fonts
**Status:** Adopted (requested by Terri; replaces the colours, outline and font fallbacks in D32 and D34) · **Date:** 2026-12-14

**Decision.**
- **Green** (overland route, catch basin square) is rgb(46, 71, 40).
- **Blue** (storm sewers, storm outfalls, raindrop) is rgb(52, 120, 237).
- **No outline.** The cream outline around the route lines, the end marker and the map key's colour samples is removed.
- **Fonts.** The page now always uses Cardo for text and Libre Franklin bold for headings. It no longer tries Bembo or Franklin Gothic first, so every visitor sees the same thing.

**Trade-off.** Without an outline, the dark green overland section is hard to see against the dark satellite map, and its sample in the map key is hard to see too. A lighter green, or a thin outline on just that colour, would fix this if Terri wants.

*Student response:*

---

## D37: A lighter moss green for overland flow

**Context.** The dark green from D36 (rgb 46,71,40) disappeared against the satellite photo and the dark map, especially over parks. Terri asked for a green that is visible but still fits the poster styling.

**Decision.** `--dye` is now `#9cc25a` (rgb 156,194,90), a light moss/olive green. It keeps the warm, earthy feel of the coral, orange and olive palette and stands out from both the dark photo and the blue storm pipes. The water colour went back to `#3b3936` (charcoal) at Terri's request.

**Alternatives.** Keep the dark green and add a light outline (Terri had just removed the cream outline, D36). A brighter lime or mint (more visible, but clashes with the warm palette). A sage grey-green (fits better, but too close to the photo's vegetation).

**Trade-offs.** The line is now lighter than the other route colours, so overland flow is the most prominent part of a trace. It's the only part with no pipes under it, so that emphasis seems reasonable.

*Student response:*

## D38: Cream for the light-rain route and the slider handle

**Context.** Terri asked for the "Route in light rain" line and the middle of the rain slider to match the cream used across the page (`--ink`, #f6ecdc).

**Decision.** The dashed route for the other rain case (and its map-key swatch) is now cream, not the muted tan. I read "the middle of the slider" as the round handle. It is now a cream circle with a thin orange ring. The track to the left of the handle stays orange and the rest is dark. The browser's default slider can't colour the handle separately from the fill, so the slider is now drawn in CSS. The handle stays 16 px so the 5/15/67 mm marks still line up.

**Alternatives.** Make the whole slider cream (loses the orange accent the panel uses). Leave the browser's default slider (can't give the handle its own colour).

**Trade-offs.** The cream dashed line is now more visible on the map than before, so the inactive route stands out more. Its thin dashes still set it apart from the solid active route.

*Student response:*

## D39: Thin cream outline on the raindrop

**Context.** Terri asked for a thin cream outline on the blue raindrop (the click point). D34 had removed its white border.

**Decision.** The raindrop has a cream (`--ink`) outline about 1.2 px wide on screen. The small drop in the map key got the same outline, so the two still match.

**Alternatives.** A thicker outline (stands out more but makes the small drop look heavy). Pure white (doesn't match the cream used across the page).

**Trade-offs.** The outline is barely visible on the tiny key icon, but it clearly separates the drop from dark or green satellite areas on the map.

*Student response:*

## D40: index.html becomes a complete web page, and the map deploys from `web/`

**Context.** Terri is deploying the map as a website. `web/index.html` was a page fragment with no `<!DOCTYPE>`, `<head>` or viewport tag, because the claude.ai artifact host and `serve.py` added those. A normal web host serves the file as it is. Without the doctype the browser falls into "quirks mode", and without the viewport tag phones show a zoomed-out desktop page.

**Decision.** `index.html` now carries its own `<!DOCTYPE html>`, `<head>` (charset, viewport, title, fonts) and `<body>`, with the same small base styles `serve.py` used to add. `serve.py` passes a complete page through unchanged. The whole site is the `web/` folder (index.html plus `data/`, about 14 MB). It uses relative paths, so it works from any address. For GitHub Pages, which can only publish a repo's root or `docs/` folder directly, a workflow (`.github/workflows/pages.yml`) publishes `web/` on every push.

**Alternatives.** Copy `web/` into the repo root or `docs/` (duplicates 14 MB of data, and `docs/` already holds the records). Keep the fragment and add the wrapper at deploy time (two versions of the page to keep in sync).

**Trade-offs.** Republishing as a claude.ai artifact still works, since that host accepts a full page. The Pages workflow needs a one-time switch in the repo settings (Source: GitHub Actions).

*Student response:*
