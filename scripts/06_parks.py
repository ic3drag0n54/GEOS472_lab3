"""Park boundaries for the map's park layer and automatic surface choice -> web/data/parks.json

Source: City of Vancouver Open Data, "Parks - polygon representation" (../parks-polygon-representation.geojson).
Urban plazas are left out: they are paved, so rain there behaves like a road, not a park.
Output: [[name, [ring, ring, ...]], ...]; each ring is a flat list x0,y0,x1,y1,... in whole metres, EPSG:26910.
Run: uv run python scripts/06_parks.py
"""
import json
from pathlib import Path
import geopandas as gpd

ROOT = Path(__file__).resolve().parents[1]
d = gpd.read_file(ROOT.parent / "parks-polygon-representation.geojson").to_crs(26910)
n_all = len(d)
d = d[d.classification != "Urban Plaza"]
d["geometry"] = d.geometry.simplify(1.0)                     # 1 m: well below the 5 m DEM cell

def rings(g):
    out = []
    for p in getattr(g, "geoms", [g]):
        for r in [p.exterior, *p.interiors]:                 # holes are kept: a point in a hole isn't in the park
            out.append([round(v) for xy in r.coords for v in xy[:2]])
    return out

parks = [[r.park_name, rings(r.geometry)] for r in d.itertuples()]
f = ROOT / "web/data/parks.json"
f.write_text(json.dumps(parks, separators=(",", ":")))
print(f"{n_all} parks, {len(parks)} kept (no urban plazas), {d.area.sum() / 1e6:.2f} km2, {f.stat().st_size / 1e6:.2f} MB")
