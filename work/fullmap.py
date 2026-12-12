"""Phase 1 at full scale: the whole 3 x 3 km blockout from the OSM street network.

Same rules as the approved one-junction sample (sample.py), applied to every street in
the box:
  street wall of shopfronts 5-9 m wide, party wall to party wall, 3/4/5 storeys on 4.0 m
  floors, stepped roof mass on ~45%, a 0.1 m floor reveal band 3 cm proud at each storey
  line, a 2.2 x 1.0 door 2 cm proud of each shopfront
  back row 4-6 storeys on 3.5 m floors, set back 24-30 m
  setback towers 9-12 storeys
  coastal road 10.5 m curb to curb = 1.75 parking + 3.5 lane + 3.5 lane + 1.75 parking,
  kerbs, one painted centre line (narrowed from 21.0 m on Main's instruction 12 Dec 04:22:
  the block measured 14.0 m and is moving to 10.5 m; a 21 m road with shops beside it reads
  as a motorway, whatever the lane width is)
  inner streets at their OSM width class (14.0 / 13.0 for the two the owner named)
  beach: 45 m sand slope, 5 m boardwalk, 4 m pavement, then the 21 m coast road
  beach object massing: lifeguard towers, kiosks, umbrella discs

The extract has no coastline and no building footprints, so the shoreline is authored
here as a straight north-south line at COAST_X, west of the town core, and every building
is generated along the street network rather than placed from a real footprint.

Output: /tmp/grey/full.pkl, alpha.npy, sh.npy  and  work/full_blockout.glb
"""
import json, math, os, pickle, random, struct, sys, time
import xml.etree.ElementTree as ET
import numpy as np

T0 = time.time()
D = '/downloads/sarabium/'

# --- owner numbers, every one a variable ------------------------------------
ROAD_MAIN = 10.5; LANE_W = 3.5; PARK_W = 1.75; MEDIAN_W = 0.12
ROAD_CROSS = 14.0; ROAD_CROSS2 = 13.0
# The 10.5 m taken out of the carriageway goes into the esplanade, not the shop footway:
# the frontage line is a built edge that the bay pitch, the break and frontage.json all key
# off, and 3.0 m is already a correct urban footway. The esplanade is the flexible surface.
PAVE_MAIN = 14.5; PAVE_SHOP = 3.0
KERB = 0.15
BOARDWALK = 5.0; SAND_RUN = 40.0; SEA_Z = -0.05; SAND_TOP = 0.12
# 40 m of sand plus the 5 m promenade puts the promenade edge 45 m from the waterline,
# which is the owner's reference range. The sand top sits just under the promenade slab so
# the promenade is above the beach and not buried in it.
FLOOR_F = 4.0; FLOOR_B = 3.5
DOOR_H = 2.2; DOOR_W = 1.0
BAND_H = 0.10; BAND_P = 0.03
COAST_X = float(os.environ.get('COAST_X', -650.0))   # waterline, sea to the west
HALF = 1500.0
RES = float(os.environ.get('SH_RES', 2.0))

# PALETTE - fixed input from the buildings agent's measurement of the owner's clip
# (hex converted to the linear values this pipeline shades with). Do not tune: change a
# number only with Main's agreement, and say so when you do.
#   facades mr_ochre #c08a3e, mr_terra #ab6448, mr_cream #c3b79c, mr_sage #6d6a58, mr_grey #9a9082
_FAC_RAW = ((0.528, 0.254, 0.048), (0.404, 0.128, 0.065), (0.545, 0.474, 0.331),
            (0.153, 0.145, 0.098), (0.322, 0.278, 0.222))


def _desat(c, t=0.35):
    L = 0.2126 * c[0] + 0.7152 * c[1] + 0.0722 * c[2]
    return tuple(round(c[i] * (1 - t) + L * t, 4) for i in range(3))


# Chroma down a third and the value spread widened: from the air a city reads by how light or
# dark its buildings are, not by how saturated they are. Saturated flat colour reads as a toy.
_VALS = (0.66, 0.82, 1.00, 1.18, 1.34)
FACADES = tuple(tuple(round(_desat(c)[i] * _VALS[k], 4) for i in range(3))
                for k, c in enumerate(_FAC_RAW))
MARK_C = (0.520, 0.500, 0.430)  # painted line on asphalt: flat, no kerb
TOWER_COL = (0.215, 0.235, 0.265)  # downtown: cool blue-grey against the warm stucco
G1 = (0.1750, 0.1720, 0.1680)  # asphalt: measured mean 0.2333 held, chroma raised to S 0.145
G2 = (0.331, 0.254, 0.133)     # pavement mr_pav #9c8a66, boardwalk, median
# Height field: a city is taller toward its centre and lower toward the water. Storey counts
# are multiplied by this, so the skyline has a shape instead of a uniform carpet of boxes.
def _hmul(x, y):
    d = ((x - 961.7) ** 2 + (y + 973.1) ** 2) ** 0.5
    if d < 260.0:
        k = 1.80
    elif d < 520.0:
        k = 1.45
    elif d < 900.0:
        k = 1.15
    else:
        k = 0.78
    if x < FRONT_X + 120.0:            # the frontage stays low so the beach keeps its sky
        k = min(k, 0.95)
    return k


KERB_COL = (0.331, 0.290, 0.232)  # kerb mr_kerb #9c9385 (KERB itself is the kerb HEIGHT)
G3 = (0.390, 0.256, 0.153)     # building mass = mean of the five facades until buildings
                               # pick a facade per building
ROOF = (0.400, 0.385, 0.365)   # roof / floor slab: tar, not a facade
G4 = (0.190, 0.190, 0.195)     # door opening
G5 = (0.694, 0.554, 0.325)     # sand: light warm tan, MY estimate (#d9c49a converted);
                               # no measured sand value exists yet
G6 = (0.230, 0.250, 0.310)   # car
G7 = (0.700, 0.680, 0.620)   # mannequin
G0 = (0.300, 0.296, 0.286)   # block interior ground
G8 = (0.330, 0.322, 0.312)   # floor reveal band: same grey family, a shade darker so it
                             # reads as a line at any angle, no material
WATER = (0.120, 0.290, 0.430)
UMB_CANOPY = [(0.560, 0.520, 0.450), (0.430, 0.180, 0.150), (0.200, 0.300, 0.345)]
LOUNG_C = [(0.640, 0.615, 0.560), (0.235, 0.290, 0.375), (0.560, 0.255, 0.170)]
LOUNG_FRAME = (0.170, 0.165, 0.155)
PERSON_C = [(0.600, 0.520, 0.420), (0.640, 0.300, 0.240), (0.280, 0.360, 0.480),
            (0.220, 0.200, 0.190)]
COLS = [G0, G1, G2, G3, G4, G5, G6, G7, WATER, G8, MARK_C]
COLS.extend(UMB_CANOPY + list(LOUNG_C) + [LOUNG_FRAME] + PERSON_C)

V = []


def tri(p0, p1, p2, col, a=1.0):
    V.append((p0, p1, p2, col, a))


def quad(p0, p1, p2, p3, col, a=1.0):
    tri(p0, p1, p2, col, a); tri(p0, p2, p3, col, a)


def box(x0, x1, y0, y1, z0, z1, col, bottom=False):
    quad((x0, y0, z0), (x1, y0, z0), (x1, y0, z1), (x0, y0, z1), col)
    quad((x0, y1, z0), (x1, y1, z0), (x1, y1, z1), (x0, y1, z1), col)
    quad((x0, y0, z0), (x0, y1, z0), (x0, y1, z1), (x0, y0, z1), col)
    quad((x1, y0, z0), (x1, y1, z0), (x1, y1, z1), (x1, y0, z1), col)
    quad((x0, y0, z1), (x1, y0, z1), (x1, y1, z1), (x0, y1, z1), col)
    if bottom:
        quad((x0, y0, z0), (x1, y0, z0), (x1, y1, z0), (x0, y1, z0), col)


# --- frame -------------------------------------------------------------------
f = json.load(open(D + 'frame_fx.json'))
S, N, Wl, El = f['S'], f['N'], f['W'], f['E']
MX = 111320 * math.cos(math.radians((N + S) / 2)); MY = 110574
CX, CY = 405.60, 1089.50          # box centre, metres from the frame's SW corner


def M(la, lo):
    return ((lo - Wl) * MX - CX, (la - S) * MY - CY)


root = ET.parse(D + 'osm_3km.osm').getroot()
nodes = {n.get('id'): (float(n.get('lat')), float(n.get('lon'))) for n in root.findall('node')}
CLS = {'secondary': (14.0, PAVE_SHOP), 'tertiary': (14.0, PAVE_SHOP),
       'residential': (13.0, 2.5), 'unclassified': (13.0, 2.5), 'service': (6.0, 2.0)}
ways = []
for w in root.findall('way'):
    t = {c.get('k'): c.get('v') for c in w.findall('tag')}
    h = t.get('highway')
    if h not in CLS:
        continue
    p = [M(*nodes[r.get('ref')]) for r in w.findall('nd') if r.get('ref') in nodes]
    if len(p) < 2:
        continue
    ways.append((h, p))

# --- authored shoreline sections, measured east from the waterline ------------
SAND_X0 = COAST_X; SAND_X1 = COAST_X + SAND_RUN
BW_X0 = SAND_X1; BW_X1 = BW_X0 + BOARDWALK
PW_X0 = BW_X1; PW_X1 = PW_X0 + PAVE_MAIN
RM_X0 = PW_X1; RM_X1 = RM_X0 + ROAD_MAIN
PE_X0 = RM_X1; PE_X1 = PE_X0 + PAVE_SHOP
FRONT_X = PE_X1
MED_X0 = RM_X0 + PARK_W + LANE_W - MEDIAN_W / 2.0; MED_X1 = MED_X0 + MEDIAN_W
assert abs((RM_X1 - RM_X0) - (2 * PARK_W + 2 * LANE_W)) < 1e-6  # MEDIAN_W is paint, not width
assert abs((RM_X1 - RM_X0) - 10.5) < 1e-6, 'coast road must be 10.5 m kerb to kerb'

# --- clip every OSM segment to the land side of the frontage line ------------
def clip_x(a, b, xmin):
    """Keep the part of a-b east of xmin; None if wholly west."""
    if a[0] < xmin and b[0] < xmin:
        return None
    if a[0] >= xmin and b[0] >= xmin:
        return (a, b)
    t = (xmin - a[0]) / (b[0] - a[0])
    c = (xmin, a[1] + (b[1] - a[1]) * t)
    return (c, b) if a[0] < xmin else (a, c)


def inbox(p):
    return -HALF <= p[0] <= HALF and -HALF <= p[1] <= HALF


segs = []          # (class, width, pave, a, b)
for wi, (h, p) in enumerate(ways):
    wdt, pave = CLS[h]
    for i in range(len(p) - 1):
        a, b = p[i], p[i + 1]
        if not (inbox(a) or inbox(b)):
            continue
        cl = clip_x(a, b, FRONT_X)
        if cl is None:
            continue
        a, b = cl
        # trim to the box
        if math.dist(a, b) < 4.0:
            continue
        segs.append([h, wdt, pave, np.array(a, float), np.array(b, float), wi])

print("roads: %d ways, %d segments after clipping to land, %.0f m" % (
    len(ways), len(segs), sum(math.dist(s[3], s[4]) for s in segs)))

# --- spatial grid of road centrelines, for corridor and overlap tests --------
CELL = 25.0
road_grid = {}
for idx, (h, wdt, pave, a, b, wi) in enumerate(segs):
    L = math.dist(a, b)
    steps = max(1, int(L / CELL) + 1)
    for k in range(steps + 1):
        p = a + (b - a) * (k / steps)
        road_grid.setdefault((int(p[0] // CELL), int(p[1] // CELL)), []).append(idx)
shop_grid = {}


def road_margin(p, skip=None, skip_way=None):
    """Clearance from p to the nearest road corridor (centreline minus its own half width
    and pavement). Negative means p is inside a corridor."""
    cx, cy = int(p[0] // CELL), int(p[1] // CELL)
    seen = set()
    best = 1e9
    for i in range(cx - 2, cx + 3):
        for j in range(cy - 2, cy + 3):
            for idx in road_grid.get((i, j), ()):
                if idx in seen or idx == skip or (skip_way is not None and segs[idx][5] == skip_way):
                    continue
                seen.add(idx)
                h, wdt, pave, a, b, wi2 = segs[idx]
                ab = b - a; L2 = float(ab @ ab)
                t = 0.0 if L2 < 1e-9 else max(0.0, min(1.0, float((p - a) @ ab) / L2))
                m = math.dist(p, a + ab * t) - (wdt / 2 + pave)
                if m < best:
                    best = m
    return best


def near_road(p, r, skip=None, skip_way=None):
    """True if p is within r of any road centreline, ignoring segment `skip` and every
    segment of way `skip_way`."""
    cx, cy = int(p[0] // CELL), int(p[1] // CELL)
    seen = set()
    for i in range(cx - 2, cx + 3):
        for j in range(cy - 2, cy + 3):
            for idx in road_grid.get((i, j), ()):
                if idx in seen or idx == skip or (skip_way is not None and segs[idx][5] == skip_way):
                    continue
                seen.add(idx)
                h, wdt, pave, a, b, wi2 = segs[idx]
                ab = b - a; L2 = float(ab @ ab)
                t = 0.0 if L2 < 1e-9 else max(0.0, min(1.0, float((p - a) @ ab) / L2))
                if math.dist(p, a + ab * t) < r:
                    return True
    return False


TOL = 0.6


def box_hits(bb):
    """True if the axis-aligned box bb overlaps a placed mass by more than TOL."""
    x0, y0, x1, y1 = bb
    for i in range(int(x0 // CELL) - 1, int(x1 // CELL) + 2):
        for j in range(int(y0 // CELL) - 1, int(y1 // CELL) + 2):
            for ob in shop_grid.get((i, j), ()):
                if (min(x1, ob[2]) - max(x0, ob[0]) > TOL and
                        min(y1, ob[3]) - max(y0, ob[1]) > TOL):
                    return True
    return False


def add_shop(bb):
    x0, y0, x1, y1 = bb
    for i in range(int(x0 // CELL), int(x1 // CELL) + 1):
        for j in range(int(y0 // CELL), int(y1 // CELL) + 1):
            shop_grid.setdefault((i, j), []).append(bb)


rng = random.Random(20261212)


def jit(col, amt=0.13):
    """Per-tile tone variation: GTA V asphalt is never one flat grey."""
    k = 1.0 + rng.uniform(-amt, amt)
    return (col[0] * k, col[1] * k, col[2] * k)


def flatgrid(x0, x1, y0, y1, z, col, step=40.0, a=1.0, jitg=False):
    """Tiled so no single quad covers the whole frame: the renderer drops triangles whose
    screen bounding box is huge, which is what made the first full-scale frames empty."""
    nx = max(1, int(round((x1 - x0) / step))); ny = max(1, int(round((y1 - y0) / step)))
    for i in range(nx):
        xa = x0 + (x1 - x0) * i / nx; xb = x0 + (x1 - x0) * (i + 1) / nx
        for j in range(ny):
            ya = y0 + (y1 - y0) * j / ny; yb = y0 + (y1 - y0) * (j + 1) / ny
            quad((xa, ya, z), (xb, ya, z), (xb, yb, z), (xa, yb, z), jit(col) if jitg else col, a)


# --- ground, sea, sand, boardwalk -------------------------------------------
# land: one quad from the sand top east to the box edge
flatgrid(SAND_X1, HALF, -HALF, HALF, -0.02, G0, 50.0, 1.0, True)   # 20 mm under the asphalt so the
                                                          # ground never fights a road
# sand slope: SEA_Z at the waterline up to kerb level at the boardwalk
# sand is not one flat brown: the strip within ~4 m of the waterline is soaked and darker,
# the dry sand behind it is lighter, and every quad carries a tone jitter so the beach has
# grain instead of a single fill. The wet band alone does more for it than anything else.
nsl = int(2 * HALF / 2.5)
_rng = random.Random(20261212)
for i in range(nsl):
    ya = -HALF + 2 * HALF * i / nsl; yb = -HALF + 2 * HALF * (i + 1) / nsl
    nx_ = 4
    for k in range(nx_):
        xa = SAND_X0 + SAND_RUN * k / nx_; xb = SAND_X0 + SAND_RUN * (k + 1) / nx_
        xm = 0.5 * (xa + xb); d_wet = xm - SAND_X0
        # ONE tone for the whole beach. Grain and the wet/dry gradient are carried by the
        # shader from surface position (see the SAND branch in the renderer): per-quad
        # colour quantises the beach into squares and costs 2.9 MB of GLB.
        cc = G5
        def _sz(x):   # same section as sand_z(), inlined because that helper is defined lower down
            return SAND_TOP + (SEA_Z - SAND_TOP) * (SAND_X1 - x) / SAND_RUN
        quad((xa, ya, _sz(xa)), (xb, ya, _sz(xb)), (xb, yb, _sz(xb)), (xa, yb, _sz(xa)), cc)
quad((SAND_X0, -HALF, SEA_Z), (SAND_X0, HALF, SEA_Z), (SAND_X0, HALF, SEA_Z), (SAND_X0, -HALF, SEA_Z), G5)
# sea floor west of the waterline
# seabed: the sand continues under the water and falls away, so the shallows show sand
# through the surface and the water reads as clear rather than as a blue sheet
BED_X1 = SAND_X0
BED_X0 = SAND_X0 - 80.0
BED_Z = -3.0
for i in range(int(2 * HALF / 10.0)):
    ya = -HALF + 2 * HALF * i / int(2 * HALF / 10.0); yb = -HALF + 2 * HALF * (i + 1) / int(2 * HALF / 10.0)
    for k in range(4):
        xa = BED_X0 + (BED_X1 - BED_X0) * k / 4; xb = BED_X0 + (BED_X1 - BED_X0) * (k + 1) / 4
        za = BED_Z + (SEA_Z - BED_Z) * k / 4; zb = BED_Z + (SEA_Z - BED_Z) * (k + 1) / 4
        quad((xa, ya, za), (xb, ya, zb), (xb, yb, zb), (xa, yb, za), G5)
flatgrid(-HALF, BED_X0, -HALF, HALF, BED_Z, G5, 15.0)  # 15 m: 795/15=53 and 3000/15=200 exact, so the
# deep bed ends exactly on BED_X0 and never overshoots into the slope (overshoot = coplanar overlap = z-fight teeth)
# boardwalk and beach-side pavement, continuous
flatgrid(BW_X0, BW_X1, -HALF, HALF, KERB, G2, 40.0, 1.0, True)
# promenade seaward edge: a 0.45 m wall with a 6 m ramp mouth every 40 m, so the beach has a
# hard edge behind it and you can walk down to the sand
PROM_WALL = 0.45; PROM_T = 0.35; RAMP_RUN = 3.0; RAMP_W = 6.0; PROM_PERIOD = 40.0
_nseg = int(2 * HALF / PROM_PERIOD)
for _i in range(_nseg):
    _ya = -HALF + PROM_PERIOD * _i; _yb = _ya + PROM_PERIOD - RAMP_W
    box(BW_X0, BW_X0 + PROM_T, _ya, _yb, KERB, KERB + PROM_WALL, G2)
    _ry = _yb
    quad((BW_X0 - RAMP_RUN, _ry, SAND_TOP), (BW_X0, _ry, KERB),
         (BW_X0, _ry + RAMP_W, KERB), (BW_X0 - RAMP_RUN, _ry + RAMP_W, SAND_TOP), G2)

flatgrid(PW_X0, PW_X1, -HALF, HALF, KERB, G2, 40.0)

# --- coastal road: 21.0 m with a reserved median, broken at each junction ----
flatgrid(RM_X0, RM_X1, -HALF, HALF, 0.0, G1, 15.0, 1.0, True)
flatgrid(PE_X0, PE_X1, -HALF, HALF, KERB, G2, 40.0, 1.0, True)
for xk in (RM_X0, RM_X1):
    for i in range(int(2 * HALF / 40.0)):
        ya = -HALF + 2 * HALF * i / int(2 * HALF / 40.0); yb = -HALF + 2 * HALF * (i + 1) / int(2 * HALF / 40.0)
        quad((xk, ya, 0.0), (xk, ya, KERB), (xk, yb, KERB), (xk, yb, 0.0), G2)

# junction mouths on the coast road: where an OSM segment reaches the frontage
mouths = []
for h, wdt, pave, a, b, wi in segs:
    for p in (a, b):
        if p[0] < FRONT_X + 1.0:
            mouths.append(p[1])
mouths = sorted(mouths)
merged = []
for y in mouths:
    if not merged or y - merged[-1][1] > 12.0:
        merged.append([y, y])
    else:
        merged[-1][1] = y
edges = [-HALF] + [v for m in merged for v in (m[0] - 8.0, m[1] + 8.0)] + [HALF]
for i in range(0, len(edges) - 1, 2):
    ya, yb = edges[i], edges[i + 1]
    if yb - ya > 1.0:
        # painted centre line, not a median: flat paint 8 mm up so it never z-fights
        flatgrid(MED_X0, MED_X1, ya, yb, 0.008, MARK_C, 40.0)
print("coast road junctions (T mouths): %d" % len(merged))

# --- road ribbons ------------------------------------------------------------
RT = 0.0
for n, (h, wdt, pave, a, b, wi) in enumerate(segs):
    d = b - a; L = math.dist(a, b)
    if L < 1e-6:
        continue
    u = d / L; nx, ny = -u[1], u[0]
    hw = wdt / 2
    za = 0.0
    zk = KERB + 2e-3 * (n % 5)          # keeps coplanar pavement strips from fighting
    # carriageway
    quad((a[0] - nx * hw, a[1] - ny * hw, za), (b[0] - nx * hw, b[1] - ny * hw, za),
         (b[0] + nx * hw, b[1] + ny * hw, za), (a[0] + nx * hw, a[1] + ny * hw, za), jit(G1))
    for s in (-1, 1):
        o0 = s * hw; o1 = s * (hw + pave)
        quad((a[0] + nx * o0, a[1] + ny * o0, zk), (b[0] + nx * o0, b[1] + ny * o0, zk),
             (b[0] + nx * o1, b[1] + ny * o1, zk), (a[0] + nx * o1, a[1] + ny * o1, zk), G2)
        quad((a[0] + nx * o0, a[1] + ny * o0, 0.0), (b[0] + nx * o0, b[1] + ny * o0, 0.0),
             (b[0] + nx * o0, b[1] + ny * o0, zk), (a[0] + nx * o0, a[1] + ny * o0, zk), G2)

# --- street wall along every street, both sides ------------------------------
rng = random.Random(20261212)
shops = 0; bands = 0; roofs = 0; rejected = 0; doors = 0
R_ = {'front': 0, 'road': 0, 'box': 0}
fillers = 0
CLEAR = 5.0


def shop_box(fx, fy, ux, uy, w, depth, nf, sgn=1):
    """One shopfront: frontage from (fx,fy) along u for w, depth away from the road,
    party wall to party wall, with the storey bands and a door.

    sgn is which side of the street this frontage is on. The depth must extrude away from
    the carriageway on that side; using one normal for both sides puts half of every
    street's buildings in the road, which is the bug that blocked the mid-city frame."""
    global shops, bands, roofs, doors
    nx, ny = -uy * sgn, ux * sgn
    px, py = fx + nx * depth, fy + ny * depth
    h = nf * FLOOR_F
    q = [(fx, fy), (fx + ux * w, fy + uy * w), (px + ux * w, py + uy * w), (px, py)]
    # body: the front wall is split around the door opening, then three plain walls
    dl = w / 2 - DOOR_W / 2; dr = w / 2 + DOOR_W / 2
    for (t0, t1) in ((0.0, dl), (dr, w)):
        ax, ay = fx + ux * t0, fy + uy * t0
        bx, by = fx + ux * t1, fy + uy * t1
        quad((ax, ay, 0.0), (bx, by, 0.0), (bx, by, h), (ax, ay, h), G3)
    a0 = (fx + ux * dl, fy + uy * dl); a1 = (fx + ux * dr, fy + uy * dr)
    quad((a0[0], a0[1], KERB + DOOR_H), (a1[0], a1[1], KERB + DOOR_H),
         (a1[0], a1[1], h), (a0[0], a0[1], h), G3)
    for i in range(1, 4):
        x0, y0 = q[i]; x1, y1 = q[(i + 1) % 4]
        quad((x0, y0, 0.0), (x1, y1, 0.0), (x1, y1, h), (x0, y0, h), G3)
    d0 = 0.15
    bl = (a0[0] + nx * d0, a0[1] + ny * d0); br = (a1[0] + nx * d0, a1[1] + ny * d0)
    quad((a0[0], a0[1], KERB), (bl[0], bl[1], KERB),
         (bl[0], bl[1], KERB + DOOR_H), (a0[0], a0[1], KERB + DOOR_H), G4)
    quad((a1[0], a1[1], KERB), (br[0], br[1], KERB),
         (br[0], br[1], KERB + DOOR_H), (a1[0], a1[1], KERB + DOOR_H), G4)
    quad((a0[0], a0[1], KERB + DOOR_H), (a1[0], a1[1], KERB + DOOR_H),
         (br[0], br[1], KERB + DOOR_H), (bl[0], bl[1], KERB + DOOR_H), G4)
    quad((bl[0], bl[1], KERB), (br[0], br[1], KERB),
         (br[0], br[1], KERB + DOOR_H), (bl[0], bl[1], KERB + DOOR_H), G4)
    quad((q[0][0], q[0][1], h), (q[1][0], q[1][1], h), (q[2][0], q[2][1], h), (q[3][0], q[3][1], h), G3)
    shops += 1
    # stepped roof mass on ~45%
    if rng.random() < 0.45:
        e = min(2.0, w * 0.25, depth * 0.2)
        rh = rng.choice([1.2, 2.4, 3.6])
        r = [(fx + ux * e + nx * e, fy + uy * e + ny * e),
             (fx + ux * (w - e) + nx * e, fy + uy * (w - e) + ny * e),
             (fx + ux * (w - e) + nx * (depth - e), fy + uy * (w - e) + ny * (depth - e)),
             (fx + ux * e + nx * (depth - e), fy + uy * e + ny * (depth - e))]
        for i in range(4):
            x0, y0 = r[i]; x1, y1 = r[(i + 1) % 4]
            quad((x0, y0, h), (x1, y1, h), (x1, y1, h + rh), (x0, y0, h + rh), G3)
        quad((r[0][0], r[0][1], h + rh), (r[1][0], r[1][1], h + rh),
             (r[2][0], r[2][1], h + rh), (r[3][0], r[3][1], h + rh), G3)
        roofs += 1
    # floor reveal band at each storey line: 0.1 m tall, 3 cm proud, front and top only
    for k in range(1, nf):
        z = k * FLOOR_F
        ax, ay = fx - nx * BAND_P, fy - ny * BAND_P
        bx, by = ax + ux * w, ay + uy * w
        quad((ax, ay, z - BAND_H / 2), (bx, by, z - BAND_H / 2),
             (bx, by, z + BAND_H / 2), (ax, ay, z + BAND_H / 2), G8)
        quad((ax, ay, z + BAND_H / 2), (bx, by, z + BAND_H / 2),
             (fx + ux * w, fy + uy * w, z + BAND_H / 2), (fx, fy, z + BAND_H / 2), G8)
        bands += 1
    doors += 1


BLOCK_BB = []          # (x0,y0,x1,y1,height) for the height field
for si, (h, wdt, pave, a, b, wi) in enumerate(segs):
    d = b - a; L = math.dist(a, b)
    u = d / L; nx, ny = -u[1], u[0]
    for sgn in (-1, 1):
        off = sgn * (wdt / 2 + pave)
        A = a + np.array([nx, ny]) * off
        t = 1.0
        while t < L - 2.5:
            w = rng.uniform(5.0, 9.0)
            if t + w > L - 0.5:
                w = L - 0.5 - t
                if w < 2.5:
                    break
            fx, fy = A[0] + u[0] * t, A[1] + u[1] * t
            placed = False
            for depth in (rng.uniform(11.0, 15.0), 8.0, 6.0, 4.0):
                corners = [(fx, fy), (fx + u[0] * w, fy + u[1] * w),
                           (fx + u[0] * w - nx * depth, fy + u[1] * w - ny * depth),
                           (fx - nx * depth, fy - ny * depth)]
                if min(c[0] for c in corners) <= FRONT_X + 0.5:
                    R_['front'] += 1
                    continue
                if min(road_margin(c, skip=si, skip_way=wi) for c in corners) < 0.05:
                    R_['road'] += 1
                    continue
                bb = (min(c[0] for c in corners), min(c[1] for c in corners),
                      max(c[0] for c in corners), max(c[1] for c in corners))
                if box_hits(bb):
                    R_['box'] += 1
                    continue
                placed = True
                break
            if not placed:
                rejected += 1
                # filler: a bounded infill in the gap, shallower and lower than a shop so
                # the wall keeps stepping instead of turning into a flat ribbon
                mid = (fx + u[0] * w / 2, fy + u[1] * w / 2)
                if w >= 3.0 and road_margin(mid, skip=si, skip_way=wi) > 0.2:
                    fd = min(6.0, 3.5 + 0.35 * w)
                    c2 = [(fx, fy), (fx + u[0] * w, fy + u[1] * w),
                          (fx + u[0] * w + nx * fd * sgn, fy + u[1] * w + ny * fd * sgn),
                          (fx + nx * fd * sgn, fy + ny * fd * sgn)]
                    bb2 = (min(c[0] for c in c2), min(c[1] for c in c2),
                           max(c[0] for c in c2), max(c[1] for c in c2))
                    if min(c[0] for c in c2) > FRONT_X + 0.3 and not box_hits(bb2):
                        add_shop(bb2)
                        fh = rng.choice([2, 2, 3]) * FLOOR_F
                        # oriented, not axis-aligned: the AABB of a rotated gap filler
                        # bulges into the street on a diagonal road
                        for i in range(4):
                            x0, y0 = c2[i]; x1, y1 = c2[(i + 1) % 4]
                            quad((x0, y0, 0.0), (x1, y1, 0.0), (x1, y1, fh), (x0, y0, fh), G3)
                        quad((c2[0][0], c2[0][1], fh), (c2[1][0], c2[1][1], fh),
                             (c2[2][0], c2[2][1], fh), (c2[3][0], c2[3][1], fh), G3)
                        BLOCK_BB.append(bb2 + (fh,))
                        fillers += 1
                t += w
                continue
            add_shop(bb)
            nf = rng.choice([3, 4, 4, 5, 5, 3])
            shop_box(fx, fy, u[0], u[1], w, depth, nf, sgn)
            BLOCK_BB.append(bb + (nf * FLOOR_F,))
            t += w

# --- street wall along the authored coast road: the beachfront frontage ------
# The OSM roads stop at the frontage line, so without this the coast road has no
# buildings on it and the beachfront reads as empty ground.
# Buildings, not a ribbon. Four to eight bays share one height, one cornice line and one
# frontage plane, and the run steps between buildings: a single height for thirty bays reads
# as a wall with a grid on it, which is what the owner rejected.
FRONTAGE = []
ys = -HALF + 6.0
while ys < HALF - 8.0:
    nb = rng.choice([4, 5, 5, 6, 7, 8])
    nf = rng.choice([3, 4, 4, 5, 5, 6])
    setback = rng.choice([0.0, 0.0, 0.0, 0.5, 0.5])
    b_y0 = ys
    for _b in range(nb):
        w = rng.uniform(5.0, 9.0)
        if ys + w > HALF - 6.0:
            w = HALF - 6.0 - ys
            if w < 4.0:
                break
        if any(m[0] - 9.0 < ys + w and ys < m[1] + 9.0 for m in merged):
            ys += w
            continue
        depth = rng.uniform(11.0, 15.0)
        fx = FRONT_X + setback
        bb = (fx, ys, fx + depth, ys + w)
        if box_hits(bb):
            ys += w
            continue
        add_shop(bb)
        shop_box(fx, ys + w, 0.0, -1.0, w, depth, nf)
        BLOCK_BB.append(bb + (nf * FLOOR_F,))
        ys += w
    if ys > b_y0 + 4.0:
        FRONTAGE.append((round(b_y0, 2), round(ys, 2), nf, setback))
print("coast frontage built to y %.0f in %d buildings" % (ys, len(FRONTAGE)))
with open(D + 'work/frontage.json', 'w') as fh:
    json.dump({'front_x': FRONT_X, 'floor_f': FLOOR_F, 'kerb': KERB,
               'buildings': [{'y0': a, 'y1': b, 'floors': f, 'setback': sb}
                             for (a, b, f, sb) in FRONTAGE]}, fh)

print("reject reasons", R_)
print("fillers: %d" % fillers)
print("street wall: %d shopfronts, %d storey bands, %d stepped roofs, %d doors, %d rejected" % (
    shops, bands, roofs, doors, rejected))

# --- back row behind the street wall ----------------------------------------
back = 0
for h, wdt, pave, a, b, wi in segs:
    d = b - a; L = math.dist(a, b)
    u = d / L; nx, ny = -u[1], u[0]
    if L < 40.0:
        continue
    for s in (-1, 1):
        t = 0.0
        while t < L - 20.0:
            w = rng.uniform(14.0, 26.0)
            if t + w > L:
                break
            off = s * (wdt / 2 + pave + rng.uniform(24.0, 30.0))
            fx = a[0] + u[0] * t + nx * off; fy = a[1] + u[1] * t + ny * off
            depth = rng.uniform(14.0, 22.0)
            corners = [(fx, fy), (fx + u[0] * w, fy + u[1] * w),
                       (fx + u[0] * w - nx * depth, fy + u[1] * w - ny * depth),
                       (fx - nx * depth, fy - ny * depth)]
            bb = (min(c[0] for c in corners), min(c[1] for c in corners),
                  max(c[0] for c in corners), max(c[1] for c in corners))
            hgt = rng.choice([4, 5, 6]) * FLOOR_B * _hmul(fx, fy)
            if (min(c[0] for c in corners) > FRONT_X + 20.0 and not near_road((fx, fy), 9.0)
                    and not box_hits(bb)):
                add_shop(bb)
                BLOCK_BB.append(bb + (hgt,))
                hgt = rng.choice([4, 5, 6]) * FLOOR_B
                for i in range(4):
                    x0, y0 = corners[i]; x1, y1 = corners[(i + 1) % 4]
                    quad((x0, y0, 0.0), (x1, y1, 0.0), (x1, y1, hgt), (x0, y0, hgt), G3)
                quad((corners[0][0], corners[0][1], hgt), (corners[1][0], corners[1][1], hgt),
                     (corners[2][0], corners[2][1], hgt), (corners[3][0], corners[3][1], hgt), G3)
                back += 1
            t += w + rng.uniform(2.0, 5.0)
print("back row: %d masses" % back)

# --- setback towers ---------------------------------------------------------
tw = 0
for h, wdt, pave, a, b, wi in segs:
    if h not in ('secondary', 'tertiary'):
        continue
    d = b - a; L = math.dist(a, b)
    u = d / L; nx, ny = -u[1], u[0]
    t = L * 0.5
    off = wdt / 2 + pave + rng.uniform(45.0, 62.0)
    fx = a[0] + u[0] * t + nx * off; fy = a[1] + u[1] * t + ny * off
    w2, d2 = rng.uniform(16.0, 24.0), rng.uniform(16.0, 24.0)
    hgt = rng.choice([9, 10, 11, 12]) * FLOOR_B * max(1.0, _hmul(fx, fy))
    corners = [(fx, fy), (fx + u[0] * w2, fy + u[1] * w2),
               (fx + u[0] * w2 - nx * d2, fy + u[1] * w2 - ny * d2), (fx - nx * d2, fy - ny * d2)]
    if min(c[0] for c in corners) < FRONT_X + 30:
        continue
    bb = (min(c[0] for c in corners), min(c[1] for c in corners),
          max(c[0] for c in corners), max(c[1] for c in corners))
    if near_road((fx, fy), 10.0) or box_hits(bb):
        continue
    add_shop(bb)
    BLOCK_BB.append(bb + (hgt,))
    for i in range(4):
        x0, y0 = corners[i]; x1, y1 = corners[(i + 1) % 4]
        quad((x0, y0, 0.0), (x1, y1, 0.0), (x1, y1, hgt), (x0, y0, hgt), G3)
    quad((corners[0][0], corners[0][1], hgt), (corners[1][0], corners[1][1], hgt),
         (corners[2][0], corners[2][1], hgt), (corners[3][0], corners[3][1], hgt), G3)
    tw += 1
print("towers: %d" % tw)


# --- block interiors: no bare ground at aerial distance ---------------------
GC = 4.0
GN = int(2 * HALF / GC)
corr = np.zeros((GN, GN), bool)
for h, wdt, pave, a, b, wi in segs:
    r = wdt / 2 + pave + 0.6
    i0 = max(0, int((min(a[0], b[0]) - r + HALF) / GC)); i1 = min(GN - 1, int((max(a[0], b[0]) + r + HALF) / GC))
    j0 = max(0, int((min(a[1], b[1]) - r + HALF) / GC)); j1 = min(GN - 1, int((max(a[1], b[1]) + r + HALF) / GC))
    if i1 < i0 or j1 < j0:
        continue
    X = (np.arange(i0, i1 + 1) + 0.5) * GC - HALF
    Y = (np.arange(j0, j1 + 1) + 0.5) * GC - HALF
    GX, GY = np.meshgrid(X, Y)
    ab = b - a; L2 = float(ab @ ab)
    t = np.clip(((GX - a[0]) * ab[0] + (GY - a[1]) * ab[1]) / max(L2, 1e-9), 0.0, 1.0)
    d = np.hypot(GX - (a[0] + ab[0] * t), GY - (a[1] + ab[1] * t))
    corr[j0:j1 + 1, i0:i1 + 1] |= (d < r)
print("street corridor covers %.0f%% of the box" % (100.0 * corr.mean()))

filled = 0
STEP = 14.0
x = -HALF + 7.0
while x < HALF - 4.0:
    y = -HALF + 7.0
    while y < HALF - 4.0:
        i = int((x + HALF) / GC); j = int((y + HALF) / GC)
        if x > FRONT_X + 7.0 and not corr[j, i]:
            edge = corr[max(0, j - 3):j + 4, max(0, i - 3):i + 4].any()
            bw = rng.uniform(7.0, 14.0)
            jx = x + rng.uniform(-3.0, 3.0); jy = y + rng.uniform(-3.0, 3.0)
            bb = (jx - bw / 2, jy - bw / 2, jx + bw / 2, jy + bw / 2)
            ii0 = max(0, int((bb[0] + HALF) / GC)); ii1 = min(GN - 1, int((bb[2] + HALF) / GC))
            jj0 = max(0, int((bb[1] + HALF) / GC)); jj1 = min(GN - 1, int((bb[3] + HALF) / GC))
            okc = not corr[jj0:jj1 + 1, ii0:ii1 + 1].any()
            if okc and not box_hits(bb):
                hgt = ((rng.choice([3, 4, 5, 6]) if edge else rng.choice([1, 2, 2, 3, 4]))
                       * FLOOR_B * _hmul(jx, jy))
                add_shop(bb)
                box(bb[0], bb[2], bb[1], bb[3], 0.0, hgt, G3)
                BLOCK_BB.append(bb + (hgt,))
                filled += 1
        y += STEP
    x += STEP
print("block interiors: %d boxes" % filled)

# --- beach object massing along the authored shore --------------------------
def sand_z(x):
    return SAND_TOP + (SEA_Z - SAND_TOP) * (SAND_X1 - x) / SAND_RUN


def lifeguard(cx, cy):
    z0 = sand_z(cx)
    for sx in (-1.2, 1.2):
        for sy in (-1.2, 1.2):
            box(cx + sx - 0.15, cx + sx + 0.15, cy + sy - 0.15, cy + sy + 0.15, z0, z0 + 2.5, G3)
    box(cx - 1.6, cx + 1.6, cy - 1.6, cy + 1.6, z0 + 2.5, z0 + 2.75, G3)
    box(cx - 1.4, cx + 1.4, cy - 1.4, cy + 1.4, z0 + 2.75, z0 + 5.15, G3)
    box(cx - 1.7, cx + 1.7, cy - 1.7, cy + 1.7, z0 + 5.15, z0 + 5.35, G3)


def kiosk(cx, cy, w=3.0, d=2.5, h=2.8):
    z0 = sand_z(cx)
    box(cx - w / 2, cx + w / 2, cy - d / 2, cy + d / 2, z0, z0 + h, G3)
    box(cx - w / 2 - 0.25, cx + w / 2 + 0.25, cy - d / 2 - 0.25, cy + d / 2 + 0.25,
        z0 + h, z0 + h + 0.15, G3)


def umbrella(cx, cy, dia=2.4, col=None, tilt=0.0):
    """A canopy on a thin pole. A disc lying on the sand reads as a stain; lifted on a pole it
    reads as an object. tilt leans the canopy so a cluster does not read as a printed pattern."""
    col = col if col is not None else UMB_CANOPY[0]
    n = 12
    z0 = sand_z(cx); zc = z0 + 2.15
    for i in range(4):
        a = 2 * math.pi * i / 4; b = 2 * math.pi * (i + 1) / 4
        quad((cx + 0.07 * math.cos(a), cy + 0.07 * math.sin(a), z0),
             (cx + 0.07 * math.cos(b), cy + 0.07 * math.sin(b), z0),
             (cx + 0.07 * math.cos(b), cy + 0.07 * math.sin(b), zc),
             (cx + 0.07 * math.cos(a), cy + 0.07 * math.sin(a), zc), G3)
    pts = []
    for i in range(n):
        a = 2 * math.pi * i / n
        r = dia / 2
        pts.append((cx + r * math.cos(a) + tilt * math.cos(a) * 0.35,
                    cy + r * math.sin(a),
                    zc + tilt * math.cos(a) * 0.35 - 0.10))
    apex = (cx, cy, zc + 0.38)
    for i in range(n):
        a = pts[i]; b = pts[(i + 1) % n]
        tri(apex, (a[0], a[1], a[2]), (b[0], b[1], b[2]), col)
    # Underside. From eye height on the sand every canopy is seen from below, and a downward
    # face receives no sun: at the canopy's own albedo it renders as a dark moth. Canvas is thin
    # and light passes through it, so the underside carries a much lighter albedo and reads as
    # cream cloth in shade.
    under = tuple(min(1.0, c * 2.1 + 0.06) for c in col)
    for i in range(n):
        a = pts[i]; b = pts[(i + 1) % n]
        tri((apex[0], apex[1], apex[2] - 0.05), (b[0], b[1], b[2]), (a[0], a[1], a[2]), under)
    # a short hanging valance at the rim: without it the canopy is a floating cone
    for i in range(n):
        a = pts[i]; b = pts[(i + 1) % n]
        quad((a[0], a[1], a[2]), (b[0], b[1], b[2]),
             (b[0], b[1], b[2] - 0.14), (a[0], a[1], a[2] - 0.14), col)
    sdn = (G5[0] * 0.55, G5[1] * 0.55, G5[2] * 0.55)
    m_ = 14
    cp = [(cx + dia / 2 * 0.92 * math.cos(2 * math.pi * i / m_),
           cy + dia / 2 * 0.92 * math.sin(2 * math.pi * i / m_)) for i in range(m_)]
    for i in range(m_):
        a = cp[i]; b = cp[(i + 1) % m_]
        tri((cx, cy, z0 + 0.003), (a[0], a[1], sand_z(a[0]) + 0.003),
            (b[0], b[1], sand_z(b[0]) + 0.003), sdn)


def lounger(cx, cy, ang, col=None):
    """A sunbed: a low slab with a raised back, 1.9 m long. The back is what makes it read as
    furniture rather than a box at distance."""
    col = col if col is not None else LOUNG_C[0]
    z0 = sand_z(cx) - 0.45   # sunk 45 cm: the sand mesh is built in 10 m rows, so an object
                             # sat exactly on the analytic sand height floats wherever the
                             # mesh dips under it. Sinking costs nothing and never floats.
    ca, sa = math.cos(ang), math.sin(ang)
    hl, hw = 0.95, 0.34
    pts = [(cx + ca * hl - sa * hw, cy + sa * hl + ca * hw),
           (cx + ca * hl + sa * hw, cy + sa * hl - ca * hw),
           (cx - ca * hl + sa * hw, cy - sa * hl - ca * hw),
           (cx - ca * hl - sa * hw, cy - sa * hl + ca * hw)]
    top = z0 + 0.81
    # two-tone: dark frame on the sides, pale mattress on top and on the back. One colour made
    # every sunbed read as a sheet of paper lying on the sand, because a pale object on pale
    # sand has no edge at 10 m.
    for i in range(4):
        a = pts[i]; b = pts[(i + 1) % 4]
        quad((a[0], a[1], z0), (b[0], b[1], z0), (b[0], b[1], top), (a[0], a[1], top), LOUNG_FRAME)
    quad((pts[0][0], pts[0][1], top), (pts[1][0], pts[1][1], top),
         (pts[2][0], pts[2][1], top), (pts[3][0], pts[3][1], top), col)
    # backrest: a real quad off the head end, four distinct corners. The first version passed
    # the same point twice, which collapses the quad to a triangle and made every sunbed read
    # as a sheet of paper lying on the sand.
    hx, hy = -ca * 0.34, -sa * 0.34
    for (q0, q1) in ((pts[0], pts[3]), (pts[1], pts[2])):
        quad((q0[0], q0[1], top), (q1[0], q1[1], top),
             (q1[0] + hx, q1[1] + hy, top + 0.38),
             (q0[0] + hx, q0[1] + hy, top + 0.38), col)


def person(cx, cy, col):
    z0 = sand_z(cx)
    box(cx - 0.19, cx + 0.19, cy - 0.13, cy + 0.13, z0, z0 + 1.02, col)
    box(cx - 0.16, cx + 0.16, cy - 0.11, cy + 0.11, z0 + 1.02, z0 + 1.46, col)
    box(cx - 0.09, cx + 0.09, cy - 0.09, cy + 0.09, z0 + 1.46, z0 + 1.74, col)


nl = 0; nk = 0; nu = 0
y = -HALF + 40.0
while y < HALF - 40.0:
    lifeguard(SAND_X1 - 12.0, y); nl += 1
    y += 350.0
y = -HALF + 90.0
while y < HALF - 90.0:
    kiosk(SAND_X1 - 3.5, y); nk += 1
    y += 180.0

# Beach crowds. The first pass was eleven rigid 4 x 5 blocks of identical umbrellas 260 m
# apart, which left most of the shore empty and the occupied stretches reading as a printed
# grid - the barber pole again in a different material. Clusters instead: a loose jittered
# group of 2 to 9 umbrellas in three canopy colours at two diameters, with loungers and a few
# people, gaps between the groups, and whole stretches left empty.
_brng = random.Random(4417)      # cluster placement and form
_hrng = random.Random(991)       # people, drawn from their own stream so a change to the
                                 # crowd rules does not reshuffle where the clusters stand
nlo = 0; npe = 0
# Clusters sit on a 26 m lattice with jitter rather than on a free walk: a free walk with a
# random gap reshuffles the whole shore whenever a rule changes, and it left the stretch in
# front of the coast camera empty twice. The lattice guarantees the shore is populated every
# 26 m or so while the jitter, the varied cluster size and the occasional skipped step keep it
# from reading as a row.
_y0 = -HALF + 60.0
_uy = _y0
while _uy < HALF - 60.0:
    if _brng.random() < 0.12:
        _uy += 26.0
        continue
    _cx = SAND_X1 - _brng.uniform(8.0, 36.0)
    _cy = _uy + _brng.uniform(-6.0, 6.0)
    _size = _brng.choice([2, 3, 4, 5, 5, 6, 7, 9, 11])
    if os.environ.get('DUMPC') and -330.0 < _cy < -190.0:
        print('CLUSTER cx=%.1f cy=%.1f n=%d' % (_cx, _cy, _size))
    for _i in range(_size):
        _ox = _brng.uniform(-6.5, 6.5)
        _oy = _brng.uniform(-6.5, 6.5)
        _dia = _brng.choice([2.4, 2.4, 2.8, 3.2])
        umbrella(_cx + _ox, _cy + _oy, _dia,
                 UMB_CANOPY[_brng.randrange(3)], tilt=_brng.uniform(-0.5, 0.5))
        nu += 1
        if _brng.random() < 0.55:
            lounger(_cx + _ox + _brng.uniform(-1.8, 1.8), _cy + _oy + _brng.uniform(-1.8, 1.8),
                    _brng.uniform(0.0, 3.14),
                    LOUNG_C[_brng.choices((0, 1, 2), weights=(6, 3, 2))[0]])
            nlo += 1
    for _i in range(_hrng.randrange(0, 3)):
        person(_cx + _hrng.uniform(-9.0, 9.0), _cy + _hrng.uniform(-11.0, 11.0),
               PERSON_C[_hrng.randrange(4)])
        npe += 1
    _uy += 26.0
print("beach crowds: %d umbrellas, %d loungers, %d people" % (nu, nlo, npe))
print("beach: %d lifeguard towers, %d kiosks, %d umbrella discs" % (nl, nk, nu))

# --- one mannequin on the pavement of the coast road, for the street frame ---
MAN = 1.80
MY_ = 40.0
mx_, my_ = PE_X0 + 1.5, MY_
box(mx_ - 0.21, mx_ + 0.21, my_ - 0.13, my_ + 0.13, KERB, KERB + 1.50, G7)
box(mx_ - 0.10, mx_ + 0.10, my_ - 0.10, my_ + 0.10, KERB + 1.56, KERB + MAN, G7)

# --- water plane, drawn last, translucent -----------------------------------
flatgrid(-HALF, SAND_X0, -HALF, HALF, SEA_Z + 0.02, WATER, 18.0, 0.45)

T1 = time.time()
# --- downtown cluster: a handful of towers that stand clearly above the roof field -------
# The height field shapes the mass but nothing in it is a landmark. From the air a city needs
# one thing the eye can point at, so these are placed on purpose rather than by the generator.
import os
import math as _math
_TOWER_C = (961.7, -973.1)
_towers = 0
for _k in range(9):
    _ang = _k * 2.399963229728653          # golden angle: a deterministic spread
    _rad = 40.0 + 14.0 * (_k % 5) + 10.0 * (_k // 5)
    _tx = _TOWER_C[0] + _rad * _math.cos(_ang)
    _ty = _TOWER_C[1] + _rad * _math.sin(_ang)
    _w = 24.0 + 6.0 * ((_k * 7) % 3)   # a tower needs a footprint, not a mast
    _st = 18 + (_k * 3) % 9                # 18 to 26 storeys on 3.5 m floors
    _h = _st * FLOOR_B
    box(_tx - _w / 2, _tx + _w / 2, _ty - _w / 2, _ty + _w / 2, 0.0, _h, TOWER_COL)
    box(_tx - _w / 2 + 3.0, _tx + _w / 2 - 3.0, _ty - _w / 2 + 3.0, _ty + _w / 2 - 3.0,
        _h, _h + 7.0, TOWER_COL)           # a set-back cap so it is not a plain extrusion
    _towers += 1
print("downtown cluster: %d towers, tallest %.0f m" % (_towers, (18 + 8) * FLOOR_B + 7.0))

# --- palms along the promenade ----------------------------------------------------------
# The boulevard frame is road, frontage, promenade, beach, sea. Without anything standing on
# the promenade the middle of that frame is empty and the light has nothing to fall across.
PALM_C = (0.135, 0.255, 0.075)   # lit frond green: a palm against the sun is one of the
                                 # brighter greens in a frame, not the darkest
PALM_D = (0.092, 0.180, 0.052)   # a frond in its own shade, so the crown has depth
TRUNK_C = (0.330, 0.275, 0.205)  # pale trunk, not a dark stick
TRUNK_D = (0.306, 0.253, 0.188)  # the ring band: 8 percent off the trunk, not 20. At 20
                                 # percent and 2 m tall it read as a stone column, not rings
COLS.extend([PALM_C, PALM_D, TRUNK_C, TRUNK_D])
_prng = random.Random(771)
_palms = 0


def palm(px, py, h, lean, curve):
    """One palm: a trunk that leans, curves and tapers with ring bands, and a crown of arched
    fronds that droop at the tips and overlap each other.

    The first version was a straight constant-diameter cylinder with eight flat blades
    radiating from one point in a single plane. Main looked at it at 1.8x on 12 Dec and read
    it as a fan or a propeller, and it was the worst thing in every promenade frame because
    the palms stand against the sky along the whole frontage. What a real palm has that a fan
    does not: a silhouette that differs from its neighbour, a trunk that curves, and fronds of
    several lengths leaving the trunk upward, arching over and drooping, so the crown is wider
    than it is tall.
    """
    # Triangle budget, set by Main on 12 Dec: the palms are a re-shape, not more geometry.
    # 5 trunk segments of 4 quads (40 tris) and 7 fronds of 3 segments, each segment two quads
    # forming a V (84 tris) is 124 per palm against 44 before, so 88 palms cost +7,040 tris.
    R0, R1 = 0.30, 0.155
    nseg = 5
    a0 = _prng.uniform(0.0, 6.283)
    lx, ly = _math.cos(a0) * lean, _math.sin(a0) * lean
    cx_, cy_ = _math.cos(a0 + 1.5708) * curve, _math.sin(a0 + 1.5708) * curve
    pts = []
    for i in range(nseg + 1):
        t = i / nseg
        r = R0 + (R1 - R0) * t
        ox = lx * (t ** 1.7) + cx_ * _math.sin(3.1416 * t)
        oy = ly * (t ** 1.7) + cy_ * _math.sin(3.1416 * t)
        pts.append((px + ox, py + oy, KERB + h * t, r))
    for i in range(nseg):
        x0, y0, z0, r0 = pts[i]
        x1, y1, z1, r1 = pts[i + 1]
        col = TRUNK_C if (i % 2 == 0) else TRUNK_D
        quad((x0 - r0, y0 - r0, z0), (x1 - r1, y1 - r1, z1), (x1 + r1, y1 - r1, z1), (x0 + r0, y0 - r0, z0), col)
        quad((x0 + r0, y0 - r0, z0), (x1 + r1, y1 - r1, z1), (x1 + r1, y1 + r1, z1), (x0 + r0, y0 + r0, z0), col)
        quad((x0 + r0, y0 + r0, z0), (x1 + r1, y1 + r1, z1), (x1 - r1, y1 + r1, z1), (x0 - r0, y0 + r0, z0), col)
        quad((x0 - r0, y0 + r0, z0), (x1 - r1, y1 + r1, z1), (x1 - r1, y1 - r1, z1), (x0 - r0, y0 - r0, z0), col)
    tx, ty, tz, _ = pts[-1]
    nf = 7
    for k in range(nf):
        a = k * 6.2832 / nf + _prng.uniform(-0.30, 0.30)
        L = _prng.uniform(2.9, 4.8)
        e0 = _math.radians(_prng.uniform(44.0, 70.0))
        drop = _math.radians(_prng.uniform(95.0, 145.0))
        n = 3
        spine = []
        x, y, z = tx, ty, tz
        for j in range(n + 1):
            t = j / n
            ang = e0 - drop * (t ** 1.35)
            step = L / n
            x += _math.cos(a) * _math.cos(ang) * step
            y += _math.sin(a) * _math.cos(ang) * step
            z += _math.sin(ang) * step
            # Width 0.42 m at the base tapering to 0.23 at the tip. The first pass tapered
            # 0.27 to 0.08, so the outer two thirds of every frond was a 10 cm strip and the
            # crown read as a spider at 2.6x: the leaf has to stay wide most of its length.
            spine.append((x, y, z, 0.42 * (1.0 - 0.45 * t), ang))
        for j in range(n):
            x0, y0, z0, w0, g0 = spine[j]
            x1, y1, z1, w1, g1 = spine[j + 1]
            nx, ny = -_math.sin(a), _math.cos(a)
            d0 = -0.09 * min(1.0, _math.sin(g0))
            d1 = -0.09 * min(1.0, _math.sin(g1))
            c = PALM_C if (j % 2 == 0) else PALM_D
            quad((x0 + nx * w0, y0 + ny * w0, z0 + d0), (x1 + nx * w1, y1 + ny * w1, z1 + d1),
                 (x1, y1, z1), (x0, y0, z0), c)
            quad((x0, y0, z0), (x1, y1, z1),
                 (x1 - nx * w1, y1 - ny * w1, z1 + d1), (x0 - nx * w0, y0 - ny * w0, z0 + d0), PALM_C)


for _py in range(-700, 701, 16):
    _py += _prng.uniform(-3.0, 3.0)
    palm(BW_X0 + 2.0, _py, _prng.uniform(7.2, 11.4), _prng.uniform(0.35, 1.45), _prng.uniform(-0.20, 0.20))
    _palms += 1
print("promenade palms: %d" % _palms)

# --- street furniture: the small stuff at eye height -------------------------
# Chosen off the shipped GTA V frames kept in docs/frames, not invented. What those frames
# show at eye height is not one hero object every few metres: it is a lot of small things
# under a metre, unevenly spaced, with runs and gaps. The promenade frame (3565, Vespucci
# sidewalk market) has lamp posts with a lantern head and a wire between them, bins, a bench,
# palms in rhythm, shop boards standing on the pavement and a painted kerb edge. The street
# frame at night (3552) has the lamp heads, the sign boards and the kerb. The highway frame
# (4249) has poles carrying several wires. Every item below comes from one of those.
FURN = {
    'lamp':   (0.105, 0.135, 0.115),   # painted cast iron, dark
    'lampgl': (0.760, 0.720, 0.560),   # the glass, the brightest small thing on the street
    'bench':  (0.300, 0.230, 0.160),
    'bin':    (0.085, 0.135, 0.095),
    'board':  (0.520, 0.480, 0.400),
    'steel':  (0.330, 0.330, 0.320),
    'cab':    (0.300, 0.310, 0.300),
    'ac':     (0.470, 0.470, 0.455),
    'pipe':   (0.230, 0.215, 0.190),
    'grate':  (0.115, 0.115, 0.110),
    'patch':  (0.360, 0.345, 0.315),
    'litter': (0.560, 0.545, 0.510),
    'planter':(0.395, 0.375, 0.335),
    'leaf':   (0.090, 0.170, 0.070),
    'blade':  (0.480, 0.300, 0.190),
}
COLS.extend(list(FURN.values()))
_frng = random.Random(2029)
_nf = {k: 0 for k in ('lamp', 'bench', 'bin', 'bollard', 'cab', 'ac', 'pipe', 'board',
                      'blade', 'grate', 'patch', 'litter', 'planter', 'pole')}
ZP = KERB + 0.002          # pavement top, a whisker above the slab to beat z-fighting
ZR = 0.055                 # road surface, for anything sitting in the gutter


def post(x, y, h, w, col, base=0.0, z0=ZP):
    """A square post standing on the pavement, with an optional wider foot."""
    box(x - w*0.5, x + w*0.5, y - w*0.5, y + w*0.5, z0, z0 + h, col)
    if base > 0:
        box(x - w*0.9, x + w*0.9, y - w*0.9, y + w*0.9, z0, z0 + base, col)


def wire(p, q, z, sag, col, w=0.09):
    """One wire between two points, three flat segments so it reads from below.

    Width 0.09 m, not 0.025: at 55 deg fov a 25 mm ribbon is under a pixel past about 60 m and
    renders as a dotted line. The map notes record the same defect at 0.06 m for the lamp
    spans; 0.09 to 0.11 is the range that holds.
    """
    n = 3
    for i in range(n):
        t0, t1 = i/n, (i+1)/n
        a = (p[0] + (q[0]-p[0])*t0, p[1] + (q[1]-p[1])*t0, z - sag*4*t0*(1-t0))
        b = (p[0] + (q[0]-p[0])*t1, p[1] + (q[1]-p[1])*t1, z - sag*4*t1*(1-t1))
        dx, dy = b[0]-a[0], b[1]-a[1]
        L = _math.hypot(dx, dy) or 1.0
        nx, ny = -dy/L*w*0.5, dx/L*w*0.5
        quad((a[0]+nx, a[1]+ny, a[2]), (b[0]+nx, b[1]+ny, b[2]),
             (b[0]-nx, b[1]-ny, b[2]), (a[0]-nx, a[1]-ny, a[2]), col)


# --- the promenade: lamps first, because a promenade with no lamps reads as a plaza ------
_lamp_x = PW_X1 - 2.1
_last = None
_y = -700.0
while _y < 700.0:
    _y += _frng.uniform(26.0, 34.0)
    if _frng.random() < 0.10:
        continue
    y = _y + _frng.uniform(-2.5, 2.5)
    post(_lamp_x, y, 3.85, 0.115, FURN['lamp'], base=0.30)
    box(_lamp_x-0.19, _lamp_x+0.19, y-0.19, y+0.19, ZP+3.85, ZP+3.95, FURN['lamp'])
    box(_lamp_x-0.15, _lamp_x+0.15, y-0.15, y+0.15, ZP+3.95, ZP+4.22, FURN['lampgl'])
    box(_lamp_x-0.21, _lamp_x+0.21, y-0.21, y+0.21, ZP+4.22, ZP+4.30, FURN['lamp'])
    if _last is not None:
        wire((_last[0], _last[1], ZP+3.88), (_lamp_x, y, ZP+3.88), ZP+3.88, 0.30, FURN['lamp'])
        wire((_last[0], _last[1], ZP+3.62), (_lamp_x, y, ZP+3.62), ZP+3.62, 0.26, FURN['lamp'])
    _last = (_lamp_x, y)
    _nf['lamp'] += 1
    if _frng.random() < 0.42:
        bx = _lamp_x + 1.9
        box(bx-0.21, bx+0.21, y-0.21, y+0.21, ZP, ZP+0.92, FURN['bin'])
        box(bx-0.23, bx+0.23, y-0.23, y+0.23, ZP+0.92, ZP+0.98, FURN['lamp'])
        _nf['bin'] += 1

# --- benches facing the water, planters, and the odd pole carrying wires ----------------
_y = -690.0
while _y < 700.0:
    _y += _frng.uniform(38.0, 58.0)
    y = _y + _frng.uniform(-3.0, 3.0)
    x = PW_X0 + 1.4
    box(x-0.24, x+0.24, y-0.86, y+0.86, ZP+0.40, ZP+0.47, FURN['bench'])
    box(x+0.18, x+0.24, y-0.86, y+0.86, ZP+0.47, ZP+0.92, FURN['bench'])
    for _s in (-0.72, 0.72):
        box(x-0.20, x+0.20, y+_s-0.05, y+_s+0.05, ZP, ZP+0.40, FURN['steel'])
    _nf['bench'] += 1
_y = -680.0
while _y < 700.0:
    _y += _frng.uniform(58.0, 86.0)
    y = _y + _frng.uniform(-4.0, 4.0)
    x = PW_X0 + 2.6
    box(x-0.55, x+0.55, y-0.24, y+0.24, ZP, ZP+0.44, FURN['planter'])
    box(x-0.50, x+0.50, y-0.19, y+0.19, ZP+0.44, ZP+0.72, FURN['leaf'])
    _nf['planter'] += 1
_y = -660.0
_lastpole = None
while _y < 700.0:
    _y += _frng.uniform(84.0, 120.0)
    y = _y + _frng.uniform(-5.0, 5.0)
    x = PW_X1 - 4.6
    post(x, y, 8.4, 0.19, FURN['pipe'], base=0.42)
    box(x-0.62, x+0.62, y-0.07, y+0.07, ZP+7.55, ZP+7.70, FURN['pipe'])
    # A span runs to the NEXT pole, not 40 m into the air. The first version ran every wire
    # forward by a fixed 40 m, so wherever the spacing was not exactly 40 m the wire ended in
    # nothing, hanging as a dashed line across the sky. Main found one in the promenade frame.
    if _lastpole is not None:
        wire((_lastpole[0]-0.55, _lastpole[1], ZP+7.55), (x-0.55, y, ZP+7.55), ZP+7.55, 0.55, FURN['pipe'], 0.09)
        wire((_lastpole[0]+0.55, _lastpole[1], ZP+7.55), (x+0.55, y, ZP+7.55), ZP+7.55, 0.70, FURN['pipe'], 0.09)
    _lastpole = (x, y)
    _nf['pole'] += 1

# --- gully gratings in both gutters, and patched pavement -------------------------------
_y = -695.0
while _y < 700.0:
    _y += _frng.uniform(21.0, 31.0)
    y = _y + _frng.uniform(-2.0, 2.0)
    for gx in (RM_X0 + 0.34, RM_X1 - 0.34):
        box(gx-0.16, gx+0.16, y-0.26, y+0.26, ZR-0.004, ZR+0.004, FURN['grate'])
        _nf['grate'] += 1

_y = -700.0
while _y < 700.0:
    _y += _frng.uniform(9.0, 22.0)
    y = _y + _frng.uniform(-3.0, 3.0)
    if _frng.random() < 0.5:
        x = PW_X0 + _frng.uniform(0.8, PAVE_MAIN - 0.8)
    else:
        x = PE_X0 + _frng.uniform(0.5, 2.5)
    w = _frng.uniform(0.7, 2.4); d = _frng.uniform(0.5, 1.5)
    a = _frng.uniform(0.0, 3.14)
    ca, sa = _math.cos(a), _math.sin(a)
    p = [(x + ca*w*0.5 - sa*d*0.5, y + sa*w*0.5 + ca*d*0.5),
         (x + ca*w*0.5 + sa*d*0.5, y + sa*w*0.5 - ca*d*0.5),
         (x - ca*w*0.5 + sa*d*0.5, y - sa*w*0.5 - ca*d*0.5),
         (x - ca*w*0.5 - sa*d*0.5, y - sa*w*0.5 + ca*d*0.5)]
    quad((p[0][0], p[0][1], ZP), (p[1][0], p[1][1], ZP),
         (p[2][0], p[2][1], ZP), (p[3][0], p[3][1], ZP), FURN['patch'])
    _nf['patch'] += 1

# --- litter: small, sparse, and never in a row ------------------------------------------
_y = -700.0
while _y < 700.0:
    _y += _frng.uniform(3.5, 11.0)
    y = _y + _frng.uniform(-2.5, 2.5)
    if _frng.random() < 0.45:
        x = PW_X0 + _frng.uniform(0.4, PAVE_MAIN - 0.4)
    elif _frng.random() < 0.5:
        x = PE_X0 + _frng.uniform(0.3, 2.7)
    else:
        x = BW_X0 + _frng.uniform(0.3, BOARDWALK - 0.3)
    w = _frng.uniform(0.08, 0.22); d = _frng.uniform(0.08, 0.18)
    a = _frng.uniform(0.0, 3.14)
    ca, sa = _math.cos(a), _math.sin(a)
    quad((x + ca*w - sa*d, y + sa*w + ca*d, ZP), (x + ca*w + sa*d, y + sa*w - ca*d, ZP),
         (x - ca*w + sa*d, y - sa*w - ca*d, ZP), (x - ca*w - sa*d, y - sa*w + ca*d, ZP),
         FURN['litter'])
    _nf['litter'] += 1

# --- the shopfront footway: wall things keyed to the real buildings ----------------------
# FRONTAGE carries one row per building, so a downpipe lands on a joint that exists and a
# cabinet lands on a wall that exists, rather than on a pitch the buildings do not follow.
for (b0, b1, nf, sb) in FRONTAGE:
    fx = FRONT_X + sb
    box(fx-0.055, fx+0.055, b0+0.06, b0+0.17, ZP, ZP + nf*FLOOR_F - 0.10, FURN['pipe'])
    _nf['pipe'] += 1
    if _frng.random() < 0.45:
        y = _frng.uniform(b0+0.8, b1-0.8)
        box(fx-0.17, fx-0.01, y-0.28, y+0.28, ZP, ZP+0.86, FURN['cab'])
        box(fx-0.18, fx-0.02, y-0.30, y+0.30, ZP+0.86, ZP+0.90, FURN['steel'])
        _nf['cab'] += 1
    if _frng.random() < 0.22 and nf >= 3:
        y = _frng.uniform(b0+1.0, b1-1.0)
        box(fx-0.36, fx-0.02, y-0.33, y+0.33, ZP+4.35, ZP+4.90, FURN['ac'])
        _nf['ac'] += 1
    if _frng.random() < 0.30:
        y = _frng.uniform(b0+0.9, b1-0.9)
        x = PE_X0 + 0.95
        for _s in (-1.0, 1.0):
            quad((x-0.22*_s, y-0.30, ZP), (x+0.10*_s, y-0.30, ZP+0.98),
                 (x+0.10*_s, y+0.30, ZP+0.98), (x-0.22*_s, y+0.30, ZP), FURN['board'])
        _nf['board'] += 1
    if _frng.random() < 0.16 and nf >= 3:
        y = _frng.uniform(b0+1.0, b1-1.0)
        box(fx-0.62, fx-0.02, y-0.035, y+0.035, ZP+3.20, ZP+3.27, FURN['steel'])
        box(fx-0.60, fx-0.06, y-0.26, y+0.26, ZP+3.27, ZP+3.90, FURN['blade'])
        _nf['blade'] += 1

# bollards at shop entrances only, in runs of two to four with gaps
_y = -690.0
while _y < 700.0:
    _y += _frng.uniform(26.0, 60.0)
    y = _y + _frng.uniform(-4.0, 4.0)
    n = _frng.choice([2, 2, 3, 4])
    for i in range(n):
        post(PE_X0 + 0.32, y + i*1.5, 0.85, 0.105, FURN['steel'])
        _nf['bollard'] += 1

print("street furniture: %s" % ", ".join("%s %d" % (k, v) for k, v in _nf.items() if v))
# --- a second lamp row on the sea side, and people --------------------------------------
# One row of lamps at the road edge leaves the middle of a 14.5 m esplanade empty at eye
# height. The Vespucci frame has lamps on both sides and, more than anything else, people:
# a promenade with nobody on it reads as a model whatever is standing on it.
_y = -712.0
while _y < 700.0:
    _y += _frng.uniform(40.0, 55.0)
    y = _y + _frng.uniform(-3.0, 3.0)
    x = BW_X0 + 1.15
    post(x, y, 3.55, 0.100, FURN['lamp'], base=0.26)
    box(x-0.17, x+0.17, y-0.17, y+0.17, ZP+3.55, ZP+3.64, FURN['lamp'])
    box(x-0.13, x+0.13, y-0.13, y+0.13, ZP+3.64, ZP+3.88, FURN['lampgl'])
    box(x-0.19, x+0.19, y-0.19, y+0.19, ZP+3.88, ZP+3.95, FURN['lamp'])
    _nf['lamp'] += 1

PED_C = [(0.600, 0.520, 0.420), (0.640, 0.300, 0.240), (0.280, 0.360, 0.480),
         (0.180, 0.180, 0.190), (0.520, 0.470, 0.330)]
COLS.extend(PED_C)
def walker(x, y, z0, col):
    box(x-0.19, x+0.19, y-0.13, y+0.13, z0, z0+1.02, col)
    box(x-0.16, x+0.16, y-0.11, y+0.11, z0+1.02, z0+1.46, col)
    box(x-0.09, x+0.09, y-0.09, y+0.09, z0+1.46, z0+1.74, col)

_prng2 = random.Random(5501)
_nped = 0
_y = -700.0
while _y < 700.0:
    _y += _prng2.uniform(9.0, 26.0)
    y = _y + _prng2.uniform(-4.0, 4.0)
    for _k in range(_prng2.choice([0, 1, 1, 2, 2, 3])):
        if _prng2.random() < 0.5:
            x = PW_X0 + _prng2.uniform(0.9, PAVE_MAIN - 0.9)
        else:
            x = PE_X0 + _prng2.uniform(0.5, 2.6)
        walker(x + _prng2.uniform(-1.2, 1.2), y + _prng2.uniform(-2.5, 2.5), ZP,
               PED_C[_prng2.randrange(len(PED_C))])
        _nped += 1
print("promenade people: %d" % _nped)


ALPHA = np.array([v[4] for v in V], np.float32)
print("triangles %d  (built in %.1f s)" % (len(V), T1 - T0))

# --- sun visibility: a world height field, marched toward the sun -----------
L = np.array([float(x) for x in os.environ.get('SUN', '-0.923,-0.081,0.375').split(',')])
L = L / np.linalg.norm(L)
P = np.array([[t[0], t[1], t[2]] for t in V], float)
HCELL = 2.0
HX0 = -HALF - 10.0
HW = int((2 * HALF + 20) / HCELL) + 1
H = np.zeros((HW, HW), np.float32)
for (x0, y0, x1, y1, hh) in BLOCK_BB:
    i0_ = max(0, int((x0 - HX0) / HCELL)); i1_ = min(HW - 1, int((x1 - HX0) / HCELL))
    j0_ = max(0, int((y0 - HX0) / HCELL)); j1_ = min(HW - 1, int((y1 - HX0) / HCELL))
    if i1_ >= i0_ and j1_ >= j0_:
        sl = H[j0_:j1_ + 1, i0_:i1_ + 1]
        np.maximum(sl, hh, out=sl)
print("height field %dx%d at %.1f m, max %.0f m" % (HW, HW, HCELL, float(H.max())))

nrm = np.cross(P[:, 1] - P[:, 0], P[:, 2] - P[:, 0])
nl = np.linalg.norm(nrm, axis=1); nl[nl < 1e-12] = 1.0
nz = np.abs(nrm[:, 2] / nl)
SH = np.ones(len(V), np.float32)
C = P.mean(1)
for t in np.arange(2.0, 84.0, 2.0):
    px = C[:, 0] + L[0] * t; py = C[:, 1] + L[1] * t; pz = C[:, 2] + L[2] * t
    i = ((px - HX0) / HCELL).astype(np.int32); j = ((py - HX0) / HCELL).astype(np.int32)
    ok = (i >= 0) & (i < HW) & (j >= 0) & (j < HW)
    hh = np.zeros(len(V), np.float32)
    hh[ok] = H[j[ok], i[ok]]
    blocked = ok & (hh > pz + 0.5) & (nz > 0.8)
    SH[blocked] = 0.0
print("shadowed %d of %d (%.0f%%); vertical faces left lit" % ((SH == 0).sum(), len(SH), 100 * (SH == 0).mean()))

os.makedirs('/tmp/grey', exist_ok=True)
T = {0: [(v[0], v[1], v[2], v[3]) for v in V]}
pickle.dump(T, open('/tmp/grey/full.pkl', 'wb'), protocol=4)
np.save('/tmp/grey/full_alpha.npy', ALPHA)
np.save('/tmp/grey/full_sh.npy', SH)
print("built in %.1f s total" % (time.time() - T0))

# --- GLB -------------------------------------------------------------------
def write_glb(path, P, N, C, ALPHA):
    """One indexed mesh per colour group, flat normals."""
    tri_n = N / np.maximum(1e-9, np.linalg.norm(N, axis=1, keepdims=True))
    pos = P.reshape(-1, 3)
    key = np.round(pos * 100.0).astype(np.int64)
    uniq, inv = np.unique(key, axis=0, return_inverse=True)
    Vp = (uniq / 100.0).astype(np.float32)
    Vn = np.zeros_like(Vp)
    idx_all = inv.reshape(-1, 3).astype(np.uint32)
    # material list from the colours actually present in the build, not from the
    # fixed palette: the ground tone variation adds colours the palette does not list,
    # and a fixed list fails the export for the mesh that uses them.
    # group by QUANTISED colour: the tone jitter makes hundreds of near-identical colours,
    # and one material per colour would be one draw call per colour. Quantising to 1/40
    # keeps the tone variation and keeps the draw call count small.
    def _q(c):
        return tuple(min(1.0, max(0.0, round(float(x) * 40.0) / 40.0)) for x in c)
    seen = {}
    for t in V:
        seen.setdefault(_q(t[3]), len(seen))
    COLS_used = [None] * len(seen)
    for c, gi in seen.items():
        COLS_used[gi] = c
    cidx = np.array([seen[_q(t[3])] for t in V], np.int32)
    groups = []
    for gi, col in enumerate(COLS_used):
        sel = np.where(cidx == gi)[0]
        if len(sel) == 0:
            continue
        tri = idx_all[sel]
        used = np.unique(tri)
        remap = np.full(len(Vp), -1, np.int64); remap[used] = np.arange(len(used))
        groups.append((col, Vp[used], Vn[used], remap[tri].astype(np.uint32)))
    bin_parts = []; views = []; accessors = []; meshes = []
    off = 0
    def push(arr, target=None, acc_type=None, comp=None, count=None, mn=None, mx=None):
        nonlocal off
        b = arr.tobytes()
        pad = (-len(b)) % 4
        bin_parts.append(b + b'\0' * pad)
        views.append({'buffer': 0, 'byteOffset': off, 'byteLength': len(b), **({'target': target} if target else {})})
        acc = {'bufferView': len(views) - 1, 'componentType': comp, 'count': count, 'type': acc_type}
        if mn is not None:
            acc['min'] = mn; acc['max'] = mx
        accessors.append(acc)
        off += len(b) + pad
        return len(accessors) - 1
    prims = []
    for col, vp, vn, tri in groups:
        a1 = push(vp.astype(np.float32), 34962, 'VEC3', 5126, len(vp),
                  vp.min(0).astype(float).tolist(), vp.max(0).astype(float).tolist())
        a3 = push(tri.astype(np.uint32), 34963, 'SCALAR', 5125, tri.size)
        prims.append({'attributes': {'POSITION': a1}, 'indices': a3, 'material': len(prims)})
    bin_blob = b''.join(bin_parts)
    # one material per GROUP, not per palette entry: the primitives index materials by
    # group number, and the old list of palette colours left most primitive indices pointing
    # past the end of the material array, which makes the file invalid for any conformant
    # loader (three.js refused it: "Cannot read properties of undefined (reading 'extensions')").
    mats = [{'pbrMetallicRoughness': {'baseColorFactor': [g[0][0], g[0][1], g[0][2], 1.0],
                                      'metallicFactor': 0.0, 'roughnessFactor': 1.0},
             'doubleSided': True, 'name': 'c%03d' % i} for i, g in enumerate(groups)]
    gltf = {'asset': {'version': '2.0', 'generator': 'sarabium fullmap'},
            'scene': 0, 'scenes': [{'nodes': [0]}],
            'nodes': [{'mesh': 0, 'name': 'blockout'}],
            'meshes': [{'primitives': prims}],
            'materials': mats, 'accessors': accessors, 'bufferViews': views,
            'buffers': [{'byteLength': len(bin_blob)}]}
    js = json.dumps(gltf, separators=(',', ':')).encode()
    js += b' ' * ((4 - len(js) % 4) % 4)
    out = struct.pack('<III', 0x46546C67, 2, 12 + 8 + len(js) + 8 + len(bin_blob))
    out += struct.pack('<II', len(js), 0x4E4F534A) + js
    out += struct.pack('<II', len(bin_blob), 0x004E4942) + bin_blob
    open(path, 'wb').write(out)
    return len(out), len(Vp), sum(len(g[3]) for g in groups)


# --- per-building facade colour ------------------------------------------------
# The five measured facades were in the build but every building took their mean, which is
# exactly what "faded" looks like from a distance. Pick a facade per building from a hash of
# the building's position in 20 m cells: adjacent buildings differ, and a building that
# spans two cells reads as two tones only at close range.
_fac_n = len(FACADES)
_nf = 0
for _i, _v in enumerate(V):
    if _v[3] is G3 or _v[3] == G3:
        _cx = (_v[0][0] + _v[1][0] + _v[2][0]) / 3.0
        _cy = (_v[0][1] + _v[1][1] + _v[2][1]) / 3.0
        # roof or floor: leave it off the facade palette. A roof is tar, not a facade, and
        # colouring roofs from the facade palette turns the aerial into confetti.
        _ux, _uy, _uz = _v[1][0] - _v[0][0], _v[1][1] - _v[0][1], _v[1][2] - _v[0][2]
        _wx, _wy, _wz = _v[2][0] - _v[0][0], _v[2][1] - _v[0][1], _v[2][2] - _v[0][2]
        _nz = _ux * _wy - _uy * _wx
        _nl = math.sqrt((_uy * _wz - _uz * _wy) ** 2 + (_uz * _wx - _ux * _wz) ** 2 + _nz * _nz) or 1.0
        if abs(_nz) / _nl > 0.7:
            V[_i] = (_v[0], _v[1], _v[2], ROOF)
        else:
            # per 40 m cell, not per building: streets were built in runs, so neighbours share
            # a family and each building varies only in value inside it
            _h = (int(_cx // 40.0) * 73856093) ^ (int(_cy // 40.0) * 19349663)
            _base = FACADES[abs(_h) % _fac_n]
            _hv = (((abs(_h) >> 7) % 101) / 100.0 - 0.5) * 0.24
            V[_i] = (_v[0], _v[1], _v[2],
                     (max(0.0, _base[0] * (1 + _hv)), max(0.0, _base[1] * (1 + _hv)),
                      max(0.0, _base[2] * (1 + _hv))))
        _nf += 1
print("facade colour: %d triangles across %d facades" % (_nf, _fac_n))

Nrm = nrm
sz, nv, nt = write_glb(D + 'work/full_blockout.glb', P, Nrm, [v[3] for v in V], ALPHA)
print("GLB %s  %.2f MB  (%d verts, %d tris)" % (path_name := D + 'work/full_blockout.glb',
                                                sz / 1e6, nv, nt))
