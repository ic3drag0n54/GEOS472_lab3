"""Step 2: sewer pipes -> routed network with three downstream trees.

Trees (see docs/DECISIONS.md D8, D12-D14):
  S  storm-water tree   : catch-basin water heading for the nearest outfall (storm or CSO)
  C  combined overflow  : combined-sewer water in heavy rain -> nearest CSO outfall
  T  treatment          : combined/sanitary water in dry weather -> Iona Island WWTP
Outputs (web/data/): pipes.json, network.json, basins.json, places.json
"""
import heapq, json
from pathlib import Path

import numpy as np
import pandas as pd
import geopandas as gpd
import pyproj
from scipy import ndimage
from scipy.spatial import cKDTree
from shapely import STRtree

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT.parent
BUILD = ROOT / "build"
OUT = ROOT / "web" / "data"
grid = json.loads((OUT / "grid.json").read_text())
X0, Y0, CELL, ROWS, COLS = grid["x0"], grid["y0"], grid["cell"], grid["rows"], grid["cols"]

SNAP = 3.0        # m: pipe ends closer than this are the same junction (D7)
GAP = 20.0        # m: bridge small data gaps between separate pieces with a virtual pipe (D7)
OUTFALL_DIST = 30 # m: dangling pipe end this close to the ocean = outfall (D12)
UPHILL = 20.0     # cost per metre of ground rise in the flow direction (D8)
CAPTURE_PIPE = 40 # m: catch basin connects to a storm/combined pipe within this distance
IONA_EXIT = (485500, 5452200)            # south end of the Highbury Interceptor (D9)
IONA = (484650, 5451990)                 # Iona Island WWTP, approx.

TYPES = ["Storm", "Sanitary", "Combined", "Gap"]
# cost multipliers per tree for each pipe type (D13)
FACTOR = {
    "S": [1.0, 20.0, 1.5, 5.0],
    "C": [20.0, 3.0, 1.0, 5.0],
    "T": [30.0, 1.0, 1.0, 5.0],
}

# ---------- load pipes ----------
m = gpd.read_file(DATA / "sewer-mains.geojson").to_crs(26910); m["trunk"] = 0
t = gpd.read_file(DATA / "gvrd-sewer-trunk-mains.geojson").to_crs(26910); t["trunk"] = 1
pipes = gpd.GeoDataFrame(pd.concat([m, t], ignore_index=True), crs=26910)
pipes = pipes.explode(index_parts=False).reset_index(drop=True)
pipes["geometry"] = pipes.geometry.simplify(0.5)
pipes = pipes[pipes.length > 0.1].reset_index(drop=True)
ptype = pipes.effluent_type.map({k: i for i, k in enumerate(TYPES)}).to_numpy()
print(f"{len(pipes)} pipe segments")

# ---------- junctions: cluster pipe ends within SNAP ----------
ends = np.array([[g.coords[0][:2], g.coords[-1][:2]] for g in pipes.geometry]).reshape(-1, 2)
parent = np.arange(len(ends))
def find(a):
    while parent[a] != a:
        parent[a] = parent[parent[a]]; a = parent[a]
    return a
for a, b in cKDTree(ends).query_pairs(SNAP):
    ra, rb = find(a), find(b)
    if ra != rb: parent[ra] = rb
roots = np.array([find(i) for i in range(len(ends))])
uniq, node_of_end = np.unique(roots, return_inverse=True)
N = len(uniq)
nxy = np.zeros((N, 2)); np.add.at(nxy, node_of_end, ends)
nxy /= np.bincount(node_of_end, minlength=N)[:, None]
eu, ev = node_of_end[0::2], node_of_end[1::2]
elen = pipes.length.to_numpy()
keep = eu != ev
print(f"{N} junctions, {int((~keep).sum())} zero-length loops dropped")

edges = pd.DataFrame(dict(u=eu[keep], v=ev[keep], len=elen[keep], type=ptype[keep],
                          trunk=pipes.trunk.to_numpy()[keep], geom=np.flatnonzero(keep)))

# ---------- ground elevation + distance to ocean at each junction ----------
dem = np.load(BUILD / "dem5.npy"); ocean = np.load(BUILD / "ocean.npy")
valid = ~np.isnan(dem)
_, (ir, ic) = ndimage.distance_transform_edt(~valid, return_indices=True)
dem_f = dem[ir, ic]
d_ocean = ndimage.distance_transform_edt(~ocean) * CELL
def rc(xy):
    c = np.clip(((xy[:, 0] - X0) / CELL).astype(int), 0, COLS - 1)
    r = np.clip(((Y0 - xy[:, 1]) / CELL).astype(int), 0, ROWS - 1)
    return r, c
nr, nc = rc(nxy)
nz = dem_f[nr, nc]
nd_ocean = d_ocean[nr, nc]

# ---------- bridge small gaps between disconnected pieces (D7) ----------
def components(u, v, n):
    p = np.arange(n)
    def f(a):
        while p[a] != a:
            p[a] = p[p[a]]; a = p[a]
        return a
    for a, b in zip(u, v):
        ra, rb = f(a), f(b)
        if ra != rb: p[ra] = rb
    return np.array([f(i) for i in range(n)])
comp = components(edges.u.to_numpy(), edges.v.to_numpy(), N)
deg = np.bincount(np.r_[edges.u, edges.v], minlength=N)
tree = cKDTree(nxy)
gap_rows = []
for i in np.flatnonzero(deg == 1):
    for j in tree.query_ball_point(nxy[i], GAP):
        if comp[j] != comp[i]:
            d = float(np.hypot(*(nxy[i] - nxy[j])))
            gap_rows.append((i, j, max(d, 0.5), 3, 0, -1))
gaps = pd.DataFrame(gap_rows, columns=edges.columns).drop_duplicates(["u", "v"])
edges = pd.concat([edges, gaps], ignore_index=True)
comp2 = components(edges.u.to_numpy(), edges.v.to_numpy(), N)
print(f"pieces before gap bridging: {len(np.unique(comp))}, after: {len(np.unique(comp2))} "
      f"({len(gaps)} virtual links)")

# ---------- outlets ----------
adj_type = {}
for u, v, ty in zip(edges.u, edges.v, edges.type):
    if ty == 3: continue
    adj_type.setdefault(u, set()).add(ty); adj_type.setdefault(v, set()).add(ty)
deg_real = np.bincount(np.r_[edges.u[edges.type < 3], edges.v[edges.type < 3]], minlength=N)
cand = np.flatnonzero((deg_real == 1) & (nd_ocean <= OUTFALL_DIST))
# An outfall is a likely CSO if a combined pipe lies within CSO_REACH m along the network:
# overflow pipes from combined interceptors to the water are often typed "Storm" (D12).
CSO_REACH = 150.0
real = edges[edges.type < 3]
nbr = [[] for _ in range(N)]
for u, v, l, ty in zip(real.u, real.v, real.len, real.type):
    nbr[u].append((v, l, ty)); nbr[v].append((u, l, ty))
def near_combined(s):
    best = {s: 0.0}; h = [(0.0, s)]
    while h:
        d, a = heapq.heappop(h)
        if d > best.get(a, 1e18): continue
        for b, l, ty in nbr[a]:
            if ty == 2: return True
            if d + l <= CSO_REACH and d + l < best.get(b, 1e18):
                best[b] = d + l; heapq.heappush(h, (d + l, b))
    return False
outf = [i for i in cand if adj_type.get(i, set()) <= {0, 2}]
cso_out = [i for i in outf if near_combined(i)]
storm_out = [i for i in outf if i not in set(cso_out)]
# The data shows few overflow structures, so add *modelled* overflow points: combined
# junctions within 60 m of the water, thinned to one per 400 m of shoreline (D12).
near = [i for i in np.flatnonzero(nd_ocean <= 60) if 2 in adj_type.get(i, set())]
near.sort(key=lambda i: nd_ocean[i])
modelled = []
for i in near:
    if all(np.hypot(*(nxy[i] - nxy[j])) > 400 for j in modelled + cso_out):
        modelled.append(int(i))
cso_detected = list(cso_out)
cso_out = cso_detected + modelled
# storm pipes that leave the city eastward (Still Creek etc. -> Burnaby)
east_x = X0 + COLS * CELL
boundary_out = [int(i) for i in np.flatnonzero((deg_real == 1) & (nxy[:, 0] > east_x - 40))
                if adj_type.get(i, set()) <= {0}]
iona_node = int(tree.query(IONA_EXIT)[1])
print(f"outfalls: {len(storm_out)} storm, {len(cso_detected)} likely CSO + {len(modelled)} modelled overflow points, {len(boundary_out)} east boundary; "
      f"treatment exit node {iona_node} at {nxy[iona_node].round(0)}, "
      f"{np.hypot(*(nxy[iona_node]-IONA_EXIT)):.0f} m from target")

# receiving water body (rough rules in lon/lat; D14)
to_ll = pyproj.Transformer.from_crs(26910, 4326, always_xy=True)
def water_body(x, y):
    lon, lat = to_ll.transform(x, y)
    if lat < 49.24: return "Fraser River (North Arm)"
    if -123.139 < lon < -123.09 and 49.262 < lat < 49.278: return "False Creek"
    if lat > 49.302 or (lat > 49.282 and lon > -123.135): return "Burrard Inlet"
    if lon < -123.20: return "Strait of Georgia"
    return "English Bay"

# ---------- Dijkstra from outlets on the reversed graph ----------
U = edges.u.to_numpy(); V = edges.v.to_numpy(); L = edges.len.to_numpy(); TY = edges.type.to_numpy()
inc = [[] for _ in range(N)]
for k in range(len(edges)):
    inc[U[k]].append(k); inc[V[k]].append(k)

def route(sources, factor):
    """Least-cost tree toward `sources`. For each junction returns the next junction
    downstream, the pipe used, and the pipe distance (m) to the outlet."""
    cost = np.full(N, np.inf); dist = np.full(N, np.inf)
    nxt = np.full(N, -1, np.int32); via = np.full(N, -1, np.int32)
    h = []
    for s in sources:
        cost[s] = 0; dist[s] = 0; heapq.heappush(h, (0.0, s))
    while h:
        c, a = heapq.heappop(h)
        if c > cost[a]: continue
        for k in inc[a]:
            b = V[k] if U[k] == a else U[k]          # water would flow b -> a
            rise = max(0.0, nz[a] - nz[b])           # uphill from b to a is penalised
            cb = c + L[k] * factor[TY[k]] + UPHILL * rise
            if cb < cost[b]:
                cost[b] = cb; dist[b] = dist[a] + L[k]; nxt[b] = a; via[b] = k
                heapq.heappush(h, (cb, b))
    return nxt, via, dist

trees = {}
for name, src in [("S", storm_out + cso_out + boundary_out), ("C", cso_out), ("T", [iona_node])]:
    nxt, via, dist = route(src, FACTOR[name])
    trees[name] = (nxt, via, dist)
    print(f"tree {name}: {np.isfinite(dist).mean():.1%} of junctions reach an outlet, "
          f"median pipe distance {np.nanmedian(np.where(np.isfinite(dist), dist, np.nan)):.0f} m")

# ---------- catch basins -> entry junction ----------
cb = gpd.read_file(DATA / "sewer-catch-basins.geojson").to_crs(26910)
cbxy = np.c_[cb.geometry.x, cb.geometry.y]
sc = edges[(edges.type == 0) | (edges.type == 2)]
sc = sc[sc.geom >= 0]
str_tree = STRtree(pipes.geometry.to_numpy()[sc.geom.to_numpy()])
qi, ti = str_tree.query_nearest(cb.geometry.to_numpy(), max_distance=CAPTURE_PIPE, all_matches=False)
entry = np.full(len(cb), -1, np.int32)
entry_type = np.full(len(cb), -1, np.int8)
distS = trees["S"][2]
for q, k in zip(qi, ti):
    row = sc.iloc[k]
    a, b = int(row.u), int(row.v)
    entry[q] = a if distS[a] <= distS[b] else b
    entry_type[q] = int(row.type)
print(f"catch basins: {len(cb)}, connected to a pipe: {(entry >= 0).mean():.1%}")

# ---------- write web files ----------
def ints(a): return np.round(a).astype(int).tolist()
geoms = pipes.geometry.to_numpy()
edge_out = []
for k in range(len(edges)):
    g = int(edges.geom.iat[k])
    if g >= 0:
        xy = np.asarray(geoms[g].coords)[:, :2]
        # orient polyline from u to v
        if np.hypot(*(xy[0] - nxy[U[k]])) > np.hypot(*(xy[-1] - nxy[U[k]])): xy = xy[::-1]
    else:
        xy = nxy[[U[k], V[k]]]
    flat = np.round(xy * 10).astype(int)  # decimetres
    edge_out.append([int(TY[k]), int(edges.trunk.iat[k]), flat.ravel().tolist()])
(OUT / "pipes.json").write_text(json.dumps(dict(
    note="coords in decimetres, EPSG:26910; type 0 Storm 1 Sanitary 2 Combined 3 virtual gap link",
    types=TYPES, edges=edge_out), separators=(",", ":")))

outlets = []
for i in storm_out: outlets.append([int(i), "storm", water_body(*nxy[i])])
for i in cso_detected: outlets.append([int(i), "cso", water_body(*nxy[i])])
for i in modelled: outlets.append([int(i), "cso_model", water_body(*nxy[i])])
for i in boundary_out: outlets.append([int(i), "boundary", "Burnaby (leaves Vancouver)"])
outlets.append([iona_node, "treatment", "Iona Island WWTP"])
net = dict(
    x=ints(nxy[:, 0] * 10), y=ints(nxy[:, 1] * 10), z=ints(nz * 10),
    u=U.tolist(), v=V.tolist(), len=np.round(L, 1).tolist(), type=TY.tolist(),
    outlets=outlets, iona=list(IONA),
)
for name, (nxt, via, dist) in trees.items():
    net[name + "_next"] = nxt.tolist(); net[name + "_via"] = via.tolist()
(OUT / "network.json").write_text(json.dumps(net, separators=(",", ":")))
(OUT / "basins.json").write_text(json.dumps(dict(
    x=ints(cbxy[:, 0] * 10), y=ints(cbxy[:, 1] * 10), entry=entry.tolist(),
    entry_type=entry_type.tolist()), separators=(",", ":")))

places = (cb.assign(x=cbxy[:, 0], y=cbxy[:, 1]).groupby("geo_local_area")[["x", "y"]].median())
(OUT / "places.json").write_text(json.dumps(
    [[n, round(r.x), round(r.y)] for n, r in places.iterrows()]))

# also GeoPackage of outlets for QGIS checking
gpd.GeoDataFrame(dict(kind=[o[1] for o in outlets], water=[o[2] for o in outlets]),
                 geometry=gpd.points_from_xy(nxy[[o[0] for o in outlets], 0],
                                             nxy[[o[0] for o in outlets], 1]),
                 crs=26910).to_file(BUILD / "outlets.gpkg")
for p in ["pipes.json", "network.json", "basins.json"]:
    (OUT / (p + ".gz")).unlink(missing_ok=True)
    print(f"{p:14s} {(OUT / p).stat().st_size / 1e6:6.2f} MB")
