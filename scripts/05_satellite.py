"""Satellite background for the map -> web/data/satellite.jpg and web/data/ubc.png

Sentinel-2 L2A true-colour image (10 m pixels), read straight from the public AWS archive: only the part
covering our grid is downloaded. Warped onto the DEM grid's extent (EPSG:26910) at 10 m, then brightened.
The page shades it with the DEM relief and hides it over the ocean.
ubc.png is the strip west of the DEM grid (UBC), at 5 m, transparent over the ocean using the shoreline file.
Credit required by the licence: "Contains modified Copernicus Sentinel data 2026".
Run: uv run python scripts/05_satellite.py [scene-url]
"""
import json, sys
from pathlib import Path
import numpy as np, rasterio
import geopandas as gpd
from PIL import Image
from rasterio.features import rasterize
from shapely.geometry import Polygon
from shapely.ops import linemerge
from rasterio.enums import Resampling
from rasterio.transform import from_origin
from rasterio.vrt import WarpedVRT

ROOT = Path(__file__).resolve().parents[1]
SCENE = ("https://sentinel-cogs.s3.us-west-2.amazonaws.com/sentinel-s2-l2a-cogs/10/U/DV/2026/5/"
         "S2A_10UDV_20260531_0_L2A/TCI.tif")
url = sys.argv[1] if len(sys.argv) > 1 else SCENE
out = Path(sys.argv[2]) if len(sys.argv) > 2 else ROOT / "web/data/satellite.jpg"
G = json.loads((ROOT / "web/data/grid.json").read_text())
PX = 10.0
w, h = round(G["cols"] * G["cell"] / PX), round(G["rows"] * G["cell"] / PX)
def read(x0, px, width, height):
    with rasterio.Env(GDAL_DISABLE_READDIR_ON_OPEN="EMPTY_DIR"), rasterio.open(url) as src, \
         WarpedVRT(src, crs="EPSG:26910", transform=from_origin(x0, G["y0"], px, px), width=width, height=height,
                   resampling=Resampling.cubic) as v:
        return v.read([1, 2, 3]).astype(float)
rgb = read(G["x0"], PX, w, h)
land = ~np.load(ROOT / "build/ocean.npy").astype(bool)[::2, ::2][:h, :w]
rgb = rgb[:, :land.shape[0], :land.shape[1]]
lo, hi = np.percentile(rgb[:, land], [1, 98])              # one stretch for all bands keeps the colour balance
def stretch(a): return (np.clip((a - lo) / (hi - lo), 0, 1) ** 0.8 * 255).astype(np.uint8)
img = stretch(rgb)
Image.fromarray(np.moveaxis(img, 0, -1)).save(out, quality=86, optimize=True)
print(url.split("/")[-2], img.shape, "stretch", lo, hi, f"{out.stat().st_size / 1e6:.2f} MB")

# ---------- UBC strip, west of the DEM grid ----------
WEST = 660                                                 # cells of 5 m = 3.3 km, just past Point Grey
shore = gpd.read_file(ROOT.parent / "shoreline-2002.geojson").to_crs(26910)
c = list(linemerge(list(shore.geometry)).coords)
land_poly = Polygon([q[:2] for q in c] + [(c[-1][0] + 2000, c[-1][1]), (c[0][0] + 2000, c[0][1])]).buffer(0)
wx0 = G["x0"] - WEST * G["cell"]
mask = rasterize([land_poly], out_shape=(G["rows"], WEST), transform=from_origin(wx0, G["y0"], G["cell"], G["cell"]))
ubc = np.moveaxis(stretch(read(wx0, G["cell"], WEST, G["rows"])), 0, -1) * mask[..., None]
f = out.with_name("ubc.png")
Image.fromarray(np.dstack([ubc, mask * 255]).astype(np.uint8), "RGBA").save(f, optimize=True)
print("UBC strip land share", round(mask.mean(), 3), f"{f.stat().st_size / 1e6:.2f} MB")
