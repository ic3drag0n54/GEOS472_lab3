"""Step 1: DEM -> 5 m conditioned DEM, D8 flow directions, ocean mask, hillshade.

Outputs (web/data/):
  flow.png      greyscale, one byte per 5 m cell: 0 = no data, 1-8 = D8 direction (N,NE,E,SE,S,SW,W,NW), 9 = ocean
  elev.png      RGB per 10 m cell: R*256+G = elevation in decimetres + 10000 (0 = no data)
  relief.png    shaded relief at 5 m, grey + alpha (transparent over ocean / no data)
  grid.json     georeferencing for the above
See docs/DECISIONS.md D5, D6, D10, D11.
"""
import gzip, json
from pathlib import Path

import numpy as np
import rasterio
from rasterio.enums import Resampling
from rasterio.features import rasterize
from rasterio.transform import Affine
import geopandas as gpd
from shapely.geometry import LineString, Polygon
from shapely.ops import linemerge
import heapq
from numba import njit
from PIL import Image
from scipy import ndimage

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT.parent
BUILD = ROOT / "build"; BUILD.mkdir(exist_ok=True)
OUT = ROOT / "web" / "data"; OUT.mkdir(parents=True, exist_ok=True)
FACTOR = 10  # 0.5 m -> 5 m

# ---------- 1. resample ----------
with rasterio.open(DATA / "DEM_2013_TIF" / "DEM_2013.tif") as src:
    rows, cols = src.height // FACTOR, src.width // FACTOR
    dem = src.read(1, out_shape=(rows, cols), resampling=Resampling.average,
                   masked=True).filled(np.nan).astype("float32")
    t0 = src.transform
    crs = src.crs
transform = Affine(t0.a * FACTOR, 0, t0.c, 0, t0.e * FACTOR, t0.f)
cell = transform.a
print(f"5 m grid: {rows} x {cols}, cell {cell} m")

# ---------- 2. land / ocean (D10) ----------
shore = gpd.read_file(DATA / "shoreline-2002.geojson").to_crs(crs)
line = linemerge(list(shore.geometry))
coords = list(line.coords)
# both line ends sit on the city's east edge; close the ring *outside* the grid so the
# last column is land, not ocean (D10)
ring = coords + [(coords[-1][0] + 2000, coords[-1][1]), (coords[0][0] + 2000, coords[0][1]), coords[0]]
land_poly = Polygon(ring).buffer(0)
land = rasterize([(land_poly, 1)], out_shape=(rows, cols), transform=transform,
                 fill=0, dtype="uint8").astype(bool)
ocean = ~land
# DEM water surface (-1.8 m) inside the land polygon that touches the ocean also counts
waterish = np.isnan(dem) | (dem <= -1.75)
lab, _ = ndimage.label(waterish | ocean)
ocean_labels = np.unique(lab[ocean])
ocean = np.isin(lab, ocean_labels[ocean_labels > 0]) & (ocean | (dem <= -1.75))
nodata_land = np.isnan(dem) & ~ocean
print(f"ocean {ocean.mean():.1%}, land without DEM {nodata_land.mean():.1%}")

# ---------- 3. condition + D8 (D11) ----------
# Small NoData holes inside the city: fill from the nearest valid cell so they don't act as sinks.
lab_nd, n_nd = ndimage.label(nodata_land)
border = np.unique(np.concatenate([lab_nd[0], lab_nd[-1], lab_nd[:, 0], lab_nd[:, -1]]))
holes = nodata_land & ~np.isin(lab_nd, border[border > 0])
if holes.any():
    _, (ir, ic) = ndimage.distance_transform_edt(np.isnan(dem) | ocean, return_indices=True)
    dem[holes] = dem[ir[holes], ic[holes]]
    nodata_land &= ~holes
print(f"filled {int(holes.sum())} interior no-data cells")

DR = np.array([-1, -1, 0, 1, 1, 1, 0, -1])
DC = np.array([0, 1, 1, 1, 0, -1, -1, -1])
DIST = np.array([1, 2**0.5, 1, 2**0.5, 1, 2**0.5, 1, 2**0.5])


@njit(cache=True)
def priority_flood(z, valid, seed):
    """Barnes et al. (2014) priority-flood + epsilon. Returns filled DEM and, for every
    valid cell, the D8 code (1-8) of the neighbour it drains to. Every cell is guaranteed
    a path to a seed cell (ocean edge, DEM edge or grid border)."""
    rows, cols = z.shape
    filled = z.astype(np.float64).copy()
    parent = np.zeros((rows, cols), np.uint8)
    done = np.zeros((rows, cols), np.bool_)
    heap = [(0.0, np.int64(0), np.int64(0))]
    heap.pop()
    for r in range(rows):
        for c in range(cols):
            if seed[r, c]:
                heapq.heappush(heap, (filled[r, c], np.int64(r), np.int64(c)))
                done[r, c] = True
    eps = 1e-4
    while len(heap) > 0:
        h, r, c = heapq.heappop(heap)
        for k in range(8):
            r2 = r + DR[k]; c2 = c + DC[k]
            if r2 < 0 or r2 >= rows or c2 < 0 or c2 >= cols:
                continue
            if done[r2, c2] or not valid[r2, c2]:
                continue
            done[r2, c2] = True
            if filled[r2, c2] <= h + eps:
                filled[r2, c2] = h + eps
            parent[r2, c2] = (k + 4) % 8 + 1   # direction from neighbour back to (r, c)
            heapq.heappush(heap, (filled[r2, c2], r2, c2))
    return filled, parent


@njit(cache=True)
def steepest_d8(filled, valid, parent):
    """D8 steepest descent on the filled surface; fall back to the flood parent on ties."""
    rows, cols = filled.shape
    out = parent.copy()
    for r in range(rows):
        for c in range(cols):
            if not valid[r, c] or parent[r, c] == 0:
                continue
            best = 0.0; bk = -1
            for k in range(8):
                r2 = r + DR[k]; c2 = c + DC[k]
                if r2 < 0 or r2 >= rows or c2 < 0 or c2 >= cols or not valid[r2, c2]:
                    continue
                s = (filled[r, c] - filled[r2, c2]) / DIST[k]
                if s > best:
                    best = s; bk = k
            if bk >= 0 and best > 2e-4:   # real slope, not just epsilon
                out[r, c] = bk + 1
    return out


land_valid = ~ocean & ~nodata_land
sink = ocean | nodata_land
# seeds: land cells next to the ocean / outside-coverage area, plus the grid border
seed = np.zeros_like(land_valid)
seed[0, :] = seed[-1, :] = True; seed[:, 0] = seed[:, -1] = True
seed |= ndimage.binary_dilation(sink, structure=np.ones((3, 3))) & land_valid
seed &= land_valid
filled, parent = priority_flood(np.nan_to_num(dem, nan=0.0), land_valid, seed)
code = steepest_d8(filled, land_valid, parent)
code[~land_valid] = 0
code[ocean] = 9
DR = list(DR); DC = list(DC)

# seed cells drain out of the land: point them at an adjacent ocean (or no-data) cell
stuck = land_valid & (code == 0)
for target in (ocean, nodata_land):
    for k in range(8):
        nb = np.zeros_like(ocean)
        src_r = slice(max(0, -DR[k]), rows - max(0, DR[k]))
        dst_r = slice(max(0, DR[k]), rows - max(0, -DR[k]))
        src_c = slice(max(0, -DC[k]), cols - max(0, DC[k]))
        dst_c = slice(max(0, DC[k]), cols - max(0, -DC[k]))
        nb[src_r, src_c] = target[dst_r, dst_c]
        fix = stuck & nb
        code[fix] = k + 1
        stuck &= ~fix
print(f"land cells with no outflow (grid border = leaves the map): {int(stuck.sum())}")

# also save a GeoTIFF of the conditioned DEM + flow codes for checking in QGIS
with rasterio.open(BUILD / "flow_codes_5m.tif", "w", driver="GTiff", height=rows, width=cols,
                   count=1, dtype="uint8", crs=crs, transform=transform) as dst:
    dst.write(code, 1)
np.save(BUILD / "flow_code.npy", code)
np.save(BUILD / "dem5.npy", dem)
np.save(BUILD / "ocean.npy", ocean)

# ---------- 4. check where every land cell ends up (pointer jumping) ----------
idx = np.arange(rows * cols).reshape(rows, cols)
rr, cc = np.divmod(idx, cols)
nxt = idx.copy()
for k in range(8):
    m = code == k + 1
    r2 = np.clip(rr + DR[k], 0, rows - 1); c2 = np.clip(cc + DC[k], 0, cols - 1)
    nxt[m] = (r2 * cols + c2)[m]
nxt = nxt.ravel()
end = nxt.copy()
for _ in range(25):  # 2^25 steps: far longer than any path
    end = end[end]
term = code.ravel()[end]
landmask = (code >= 1) & (code <= 8)
t = term[landmask.ravel()]
print("land cells ending in ocean: {:.2%}, at DEM edge/no-data: {:.2%}, elsewhere: {:.2%}".format(
    (t == 9).mean(), (t == 0).mean(), ((t >= 1) & (t <= 8)).mean()))

# ---------- 5. hillshade ----------
z = np.where(np.isnan(dem), np.nanmedian(dem), dem)
gy, gx = np.gradient(z, cell)
slope = np.arctan(np.hypot(gx, gy) * 2.0)  # 2x vertical exaggeration: Vancouver is gentle
aspect = np.arctan2(-gx, gy)
az, alt = np.radians(315), np.radians(45)
hs = np.sin(alt) * np.cos(slope) + np.cos(alt) * np.sin(slope) * np.cos(az - aspect)
hs = np.clip(hs, 0, 1)
grey = (hs * 255).astype(np.uint8)
alpha = np.where(ocean | np.isnan(dem), 0, 255).astype(np.uint8)
Image.fromarray(np.dstack([grey, alpha]), "LA").save(OUT / "relief.png", optimize=True)

# ---------- 6. write web files ----------
# Artifacts serve PNG but not .gz, so the grids are stored as lossless PNGs (D19).
Image.fromarray(code, "L").save(OUT / "flow.png", optimize=True)
e10 = dem[: rows // 2 * 2, : cols // 2 * 2].reshape(rows // 2, 2, cols // 2, 2)
with np.errstate(all="ignore"):
    e10 = np.nanmean(e10, axis=(1, 3))
# elevation in decimetres + 10000 as a 16-bit number split over red (high byte) and green (low byte); 0 = no data
e10u = np.where(np.isnan(e10), 0, np.round(e10 * 10) + 10000).astype(np.uint16)
rgb = np.dstack([(e10u >> 8).astype(np.uint8), (e10u & 255).astype(np.uint8), np.zeros_like(e10u, np.uint8)])
Image.fromarray(rgb, "RGB").save(OUT / "elev.png", optimize=True)
for old in ("flow.bin.gz", "elev.bin.gz"):
    (OUT / old).unlink(missing_ok=True)

meta = dict(crs="EPSG:26910", x0=transform.c, y0=transform.f, cell=cell, rows=rows, cols=cols,
            elev_cell=cell * 2, elev_rows=e10u.shape[0], elev_cols=e10u.shape[1],
            codes="0 nodata, 1-8 D8 N NE E SE S SW W NW, 9 ocean")
(OUT / "grid.json").write_text(json.dumps(meta, indent=1))
for p in sorted(OUT.iterdir()):
    print(f"{p.name:16s} {p.stat().st_size/1e6:6.2f} MB")
