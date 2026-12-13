"""Build the offline address index for the map's search box.

property-addresses.geojson (City of Vancouver Open Data) -> web/data/addresses.json
{"STREET NAME": [number, x, y, number, x, y, ...]}  sorted by number; x/y in whole metres, EPSG:26910.
Run: uv run python scripts/03_addresses.py
"""
import json
from pathlib import Path
import geopandas as gpd

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "web" / "data" / "addresses.json"

a = gpd.read_file(ROOT.parent / "property-addresses.geojson")
n_all = len(a)
a = a[a.std_street.notna() & a.civic_number.notna()].to_crs(26910)   # parcels without an address
n_named = len(a)
a = a.assign(num=a.civic_number.astype(int), x=a.geometry.x.round().astype(int), y=a.geometry.y.round().astype(int))
# the same address can appear on several parcels; keep one real parcel point, not an average between them
a = a.sort_values(["std_street", "num", "x", "y"]).drop_duplicates(["std_street", "num"])
index = {s: g[["num", "x", "y"]].to_numpy().ravel().tolist() for s, g in a.groupby("std_street")}
OUT.write_text(json.dumps(index, separators=(",", ":")))
print(f"{n_all} rows, {n_named} with an address, {len(a)} unique, {len(index)} streets, {OUT.stat().st_size / 1e6:.2f} MB")
