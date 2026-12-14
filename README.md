# Vancouver Runoff Tracer

*GEOS 472, Lab 3. Terri Mackean*

Code and records: https://github.com/ic3drag0n54/GEOS472_lab3

Working Map: https://ic3drag0n54.github.io/GEOS472_lab3/

Enter an address or click anywhere in the City of Vancouver to see where its rainwater goes. The water flows downhill over the ground (from a LiDAR DEM) to a catch basin, through the city's storm, sanitary and combined sewers, and out to False Creek, English Bay, Burrard Inlet or the Fraser River. If it ends up in a combined sewer, the map shows both possible fates: the Iona Island treatment plant in dry weather, or an untreated combined sewer overflow (CSO) in heavy rain. A rain and pollution panel estimates how much rain a spot needs before it produces runoff, how much water and pollution leaves a 100 m² patch, and whether the storm triggers an overflow.

## Use of the LLM
Using Claude Pro for this project was incredibly eye opening to the power and ability that modern LLM's have. Claude was able to create this map with (fairly) minimal input on things. The raindrop trace code was completed in one prompt after I uploaded a DEM, sewer trunk and main network data, manholes, and shoreline data, Claude pretty much handled it all from there. That was the largest and most time-consuming prompt, and after it completed the network, I mostly just offered styling suggestions (ex. adding a searchable address bar, changing colors and fonts, moving information around on the legend). Claude created the map in maybe 15 minutes. It was actually somewhat mind-blowing to see how fast it created things, especially the hydrologic network shaping. 

Claude used the DEM and the existing sewer network to a. link the network together as the sewers are displayed in small pieces on the dataset, b. create a flow model of the direction of flow based on the DEM, c. connect this to existing outflow locations and estimate locations of other outflows that are hidden on the Vancouver website. Then, tracking on the map was used with the DEM, sewer intake (manholes and grate) locations, and the hydrologic network to analyze where a click on the map would flow. Claude also ran into errors (outlined below) with its hydrologic network analysis and how it fixed them. I am not sure that I would've caught the problems, or known how to fix them. 

However, the website it came up with was only OK. The styling, overall information and presentation of information left much to be desired. The back end works well, and Claude is definitely good at site building (at least to the layman) and analysis, but design elements seem to be better when completed by a person. One of the things that I had to change many times was the order of items on the page. I would ask Claude to insert something and the order/layout of items wouldn't make sense. It definitely required some human input to make sure that the information presented was readable and understandable. It also wanted to put everything in the right side bar, and also didn't label things like the outflow locations, which I had to add in. 

Overall however, AI is a very powerful tool for coding and analysis. Using it in tandem with human input allowed me to stretch the limits of my coding and site design, and was fun to work with. I don't know if I would use this map for actual sewer or hydrologic network planning, as there are places where the inputs seem to get funky, but overall it is pretty interesting and gives a fun and different look at the city. 



## Running it (claude instructions)

```bash
cd "472 Lab 3/runoff_map"
uv run python scripts/serve.py        # opens http://localhost:8000
```

The page has to be served over HTTP, not opened as a file, because it loads its data with `fetch`.

To rebuild the data from the raw downloads (about 30 seconds):

```bash
uv run python scripts/01_terrain.py   # DEM -> flow directions, relief, ocean mask
uv run python scripts/02_network.py   # pipes -> routed network, outfalls, catch basins
uv run python scripts/03_addresses.py # property addresses -> search index
uv run python scripts/04_rain_stats.py # daily weather records -> typical rain
uv run python scripts/05_satellite.py  # Sentinel-2 image -> map background (needs internet)
uv run python scripts/06_parks.py      # park boundaries -> park layer
```

`uv` installs Python 3.12 and all libraries (geopandas, rasterio, numba, scipy, …) from `pyproject.toml` on first run.

## Data

From the City of Vancouver Open Data portal, saved in the parent folder `472 Lab 3/`:

| Dataset | Notes |
|---|---|
| DEM 2013 (GeoTIFF) | 0.5 m LiDAR, UTM 10N; includes some buildings |
| Sewer mains | 39,936 segments typed Storm / Sanitary / Combined |
| GVRD sewer trunk mains | 1,657 Metro Vancouver trunk segments |
| Sewer catch basins | 45,031 points, "location approximate" |
| Sewer manholes | Inspected; cover elevations only, not used |
| Shoreline 2002 | Used to separate land from ocean |
| Property addresses | 92,603 unique addresses, for the search box (primary addresses only) |
| Parks (polygon representation) | 243 park boundaries (urban plazas left out); not drawn, used only to set the surface to park automatically |
| Daily precipitation, Vancouver Intl Airport | Environment and Climate Change Canada, 2014–2025; not from the City portal. Used for typical rainy-season amounts |
| Sentinel-2 satellite image, 31 May 2026 | 10 m pixels, map background only. Contains modified Copernicus Sentinel data 2026 |

## How it works

1. **Overland flow** (`01_terrain.py`). The DEM is averaged to 5 m. Hollows are filled with a priority-flood algorithm (Barnes et al., 2014), and each cell gets a D8 steepest-descent direction. The check at the end of the script traces every land cell: 89.5% reach the ocean and 10.5% leave the map (into Burnaby, or the edge of UBC).
2. **Pipe network** (`02_network.py`). All pipes are joined into one network (ends within 3 m snap together, and gaps ≤ 20 m are bridged with virtual links). The data has no flow direction, so a least-cost search from each kind of outlet decides which way water moves. The search penalises running uphill and entering unlikely pipe types. Three routing trees result: storm water to outfalls, combined sewage to overflow points, and combined sewage to the Highbury Interceptor and Iona.
3. **In the browser** (`web/index.html`). Clicking or entering an address follows the D8 directions until the path passes within 12 m of a catch basin, then follows the routing trees. All of this runs in the browser with no server-side code.
4. **Rain and pollution.** SCS curve-number runoff by surface type, and typical stormwater and CSO pollutant concentrations.

Every design choice, with the alternatives considered and the trade-offs, is in **[docs/DECISIONS.md](docs/DECISIONS.md)**. The sequence of work is in **[docs/SESSION_LOG.md](docs/SESSION_LOG.md)**.

## Limitations

- **About 3.6% of addresses drain to a storm pipe that is disconnected in the data.** Their route continues over the ground and is flagged as unreliable (D23).
- **Pipe flow direction is inferred, not known.** Real sewers sometimes run against the ground slope or use pump stations.
- **16 of the 23 overflow points are modelled** (combined pipes near the shore), not surveyed CSO outfalls. Metro Vancouver's CSO reports would fix this.
- **Rain thresholds and pollutant concentrations are generic literature values**, and the 15 mm overflow trigger is a placeholder (D16).
- **The 5 m DEM smooths out curbs and gutters.** Roofs are treated as flowing off their edges rather than down downspouts.
- **Data dates differ:** DEM 2013, shoreline 2002, sewers current. Areas outside the DEM (most of UBC) are shown on the map but can't be traced.

## Files

```
runoff_map/
  scripts/01_terrain.py    DEM processing
  scripts/02_network.py    sewer network routing
  scripts/03_addresses.py  address search index
  scripts/04_rain_stats.py typical rainy-season rain
  scripts/05_satellite.py  satellite background
  scripts/06_parks.py      park boundaries
  scripts/serve.py         local web server
  web/index.html           the map
  web/data/                generated data the map loads (~13 MB: PNG grids + JSON)
  build/                   intermediate files (GeoTIFF of flow codes, outlets.gpkg) for checking in QGIS
  docs/DECISIONS.md        LLM decision log, with space for my responses
  docs/SESSION_LOG.md      chronological log of the work
  docs/CHAT_TRANSCRIPT_session1.md   readable export of the session 1 chat
  docs/CHAT_TRANSCRIPT_session2.md   readable export of the session 2 chat
  scripts/export_chat.py   re-export a chat: uv run python scripts/export_chat.py <session-id>
```

### What the LLM was and how it was used

- **Model and tool:** Claude Pro (Opus 5.5) in Claude Code, the VS Code extension. It could read files, run Python and shell commands on my computer, and write code. I approved its commands as it worked.
- **Division of labour:** I chose the topic and the goal (click a point, see where its runoff reaches the ocean, with a pollution component), downloaded the data, decided to do all four phases, and required a decision log. The LLM designed the method, wrote code, ran and tested it, and kept the logs.

### Where the LLM got things wrong and caught them

These are recorded in DECISIONS.md:
- The pysheds hydrology library left 46% of the land draining to nowhere. The LLM found this by mapping every cell's end point and replaced the library with its own algorithm (D11).
- Its first land/ocean polygon turned the city's east edge into "ocean", which created 14 fake outfalls on Boundary Road. It caught this by plotting the results (D10).
- Its first CSO method found only 7 overflow points in the data. It recognised this was unrealistic and added modelled points, labelled as such (D12).

### Session 2 (2026-12-12): changes I asked for

Each is logged with its reasoning in DECISIONS.md:
- An address search box (D20)
- Removing the elevation profile (D21)
- Route colours that match the panel (D22)
- Light and Heavy rain buttons (D24)
- Typical rainfall information (D25)
- No line when rain soaks in (D26)
- A satellite background (D27)
- Lighter water and a raindrop marker (D28)
- UBC back on the map (D29)
- A park layer that sets the surface automatically (D30)

### Session 2: things the LLM found while testing

- Testing addresses showed some routes labelled "Never enters a pipe" when they did. They were storm pipes not connected to anything in the data, about 3.6% of addresses. The LLM fixed the label and added a warning, but left the routing unchanged for me to decide (D23).
- Screenshots exposed a list that jumped when buttons were clicked, a dashed route hidden by the photo, and park outlines first too loud and then too faint. All were fixed before I saw them.
- The LLM chose data I didn't specify: the City's property addresses, Environment Canada airport rainfall, a Sentinel-2 satellite image and the City's park boundaries. It also chose some numbers I didn't: 5 mm and 25 mm for the rain buttons (D24), and leaving urban plazas out of the parks (D30).

### Where the LLM made unsourced assumptions

- The 15 mm overflow threshold, the pollutant concentrations, the flow speeds and the routing penalty weights are judgment calls or generic values, flagged as provisional in D8, D13 and D16.
- Treating every park as "Park or forest" (curve number 70), although many parks are mostly lawn (D30).
