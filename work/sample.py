"""Phase 1 sample, second pass: massing.

One T junction where a 14 m inner street meets the 21 m four-lane coastal road, a
second 13 m inner street further along so the two widths can be compared side by side,
and a continuous beachfront walkway. Grey masses only, no materials.

Ahmed's numbers, every one a variable here (env-overridable), so a change of mind is a
number and a re-render:
  coastal road 21.0 curb to curb = 2.5 parking + 2x3.5 lanes x2 + 2.0 median
  inner streets 14.0 and 13.0
  pavements 4.0 beach side, 3.0 shop side, 3.0 inner, all 0.15 high
  boardwalk 5.0, sand run 45.0 falling 2.15 to the water plane
  frontage floor 4.0 m, 3-5 storeys; back row 3.5 m floors, 4-6 storeys; towers 9-12
  shopfronts 5-9 m wide; doors 2.2 x 1.0; mannequin 1.80; car box 4.4 x 1.8 x 1.45

Output: /tmp/grey/sample.pkl, alpha.npy, sh.npy (per-triangle sun visibility).
"""
import math, os, pickle, random
import numpy as np

V = []
G1 = (0.355, 0.355, 0.360)   # asphalt
G2 = (0.445, 0.438, 0.425)   # pavement, boardwalk, kerb, median
G3 = (0.465, 0.452, 0.435)   # building mass
G4 = (0.190, 0.190, 0.195)   # door opening
G5 = (0.520, 0.490, 0.420)   # sand
G6 = (0.230, 0.250, 0.310)   # car
G7 = (0.700, 0.680, 0.620)   # mannequin
WATER = (0.120, 0.290, 0.430)

ROAD_MAIN = float(os.environ.get('ROAD_MAIN', 21.0))
LANE_W = float(os.environ.get('LANE_W', 3.5))
PARK_W = float(os.environ.get('PARK_W', 2.5))
MEDIAN_W = float(os.environ.get('MEDIAN_W', 2.0))
ROAD_CROSS = float(os.environ.get('ROAD_CROSS', 14.0))
ROAD_CROSS2 = float(os.environ.get('ROAD_CROSS2', 13.0))
PAVE_MAIN = float(os.environ.get('PAVE_MAIN', 4.0))
PAVE_SHOP = float(os.environ.get('PAVE_SHOP', 3.0))
PAVE_CROSS = float(os.environ.get('PAVE_CROSS', 3.0))
KERB = float(os.environ.get('KERB', 0.15))
BOARDWALK = float(os.environ.get('BOARDWALK', 5.0))
SAND_RUN = float(os.environ.get('SAND_RUN', 45.0))
SEA_Z = float(os.environ.get('SEA_Z', -2.00))
MAN = float(os.environ.get('MAN', 1.80))
DOOR_H = float(os.environ.get('DOOR_H', 2.2))
DOOR_W = float(os.environ.get('DOOR_W', 1.0))
FLOOR_F = float(os.environ.get('FLOOR_F', 4.0))
FLOOR_B = float(os.environ.get('FLOOR_B', 3.5))

# --- x landmarks: sea west, corniche north-south, inner streets head east ----
BW_X0 = -105.0; BW_X1 = BW_X0 + BOARDWALK
PW_X0 = BW_X1; PW_X1 = PW_X0 + PAVE_MAIN
RM_X0 = PW_X1; RM_X1 = RM_X0 + ROAD_MAIN
PE_X0 = RM_X1; PE_X1 = PE_X0 + PAVE_SHOP
SAND_X1 = BW_X0; SAND_X0 = SAND_X1 - SAND_RUN
SEA_X1 = SAND_X0; SEA_X0 = SAND_X0 - 110.0
Y0, Y1 = -200.0, 200.0
RX1 = 150.0
MED_X0 = RM_X0 + PARK_W + 2 * LANE_W
MED_X1 = MED_X0 + MEDIAN_W
assert abs((RM_X1 - RM_X0) - (2 * PARK_W + 4 * LANE_W + MEDIAN_W)) < 1e-6, "road allocation must fill 21.0 m"


def tri(p0, p1, p2, col, a=1.0):
    V.append((p0, p1, p2, col, a))


def quad(p0, p1, p2, p3, col, a=1.0):
    tri(p0, p1, p2, col, a); tri(p0, p2, p3, col, a)


def flat(x0, x1, y0, y1, z, col, step=2.0, a=1.0):
    nx = max(1, int(round((x1 - x0) / step))); ny = max(1, int(round((y1 - y0) / step)))
    for i in range(nx):
        xa = x0 + (x1 - x0) * i / nx; xb = x0 + (x1 - x0) * (i + 1) / nx
        for j in range(ny):
            ya = y0 + (y1 - y0) * j / ny; yb = y0 + (y1 - y0) * (j + 1) / ny
            quad((xa, ya, z), (xb, ya, z), (xb, yb, z), (xa, yb, z), col, a)


def slope(x0, x1, z0, z1, y0, y1, col, step=3.0):
    nx = max(1, int(round((x1 - x0) / step))); ny = max(1, int(round((y1 - y0) / step)))
    for i in range(nx):
        xa = x0 + (x1 - x0) * i / nx; xb = x0 + (x1 - x0) * (i + 1) / nx
        za = z0 + (z1 - z0) * i / nx; zb = z0 + (z1 - z0) * (i + 1) / nx
        for j in range(ny):
            ya = y0 + (y1 - y0) * j / ny; yb = y0 + (y1 - y0) * (j + 1) / ny
            quad((xa, ya, za), (xb, ya, zb), (xb, yb, zb), (xa, yb, za), col)


def box(x0, x1, y0, y1, z0, z1, col):
    quad((x0, y0, z0), (x1, y0, z0), (x1, y0, z1), (x0, y0, z1), col)
    quad((x0, y1, z0), (x1, y1, z0), (x1, y1, z1), (x0, y1, z1), col)
    quad((x0, y0, z0), (x0, y1, z0), (x0, y1, z1), (x0, y0, z1), col)
    quad((x1, y0, z0), (x1, y1, z0), (x1, y1, z1), (x1, y0, z1), col)
    quad((x0, y0, z1), (x1, y0, z1), (x1, y1, z1), (x0, y1, z1), col)


# --- ground, sand, sea -------------------------------------------------------
flat(SEA_X0, SAND_X0, Y0, Y1, SEA_Z, G5, 8.0)
slope(SAND_X0, SAND_X1, SEA_Z, KERB, Y0, Y1, G5, 3.0)
flat(BW_X0, BW_X1, Y0, Y1, KERB, G2)                     # boardwalk 5.0
flat(PW_X0, PW_X1, Y0, Y1, KERB, G2)                     # beach-side pavement 4.0
flat(PE_X0, PE_X1, Y0, Y1, KERB, G2)                     # shop-side pavement 3.0, continuous
flat(RM_X0, RM_X1, Y0, Y1, 0.0, G1)                      # 21.0 m of asphalt

# the two inner streets: each a T into the coast road, so the walkway never breaks
STREETS = [(40.0, ROAD_CROSS), (-40.0, ROAD_CROSS2)]
gaps = []
for (cy, w) in STREETS:
    y0 = cy - w / 2; y1 = cy + w / 2
    flat(PE_X1, RX1, y0, y1, 0.0, G1)
    flat(PE_X1, RX1, y1, y1 + PAVE_CROSS, KERB, G2)
    flat(PE_X1, RX1, y0 - PAVE_CROSS, y0, KERB, G2)
    quad((PE_X1, y1, 0.0), (PE_X1, y0, 0.0), (PE_X1, y0, KERB), (PE_X1, y1, KERB), G2)
    gaps.append((y0 - PAVE_CROSS, y1 + PAVE_CROSS))
gaps.sort()
PC_Y1 = gaps[-1][1]

for xk in (RM_X0, RM_X1):
    quad((xk, Y0, 0.0), (xk, Y1, 0.0), (xk, Y1, KERB), (xk, Y0, KERB), G2)

# the planted median: a 2.0 m width reservation at kerb height, same grey, no planting.
# It breaks across each junction mouth, as a real one would.
edges = sorted([Y0] + [v for g in gaps for v in g] + [Y1])
for i in range(0, len(edges) - 1, 2):
    ya, yb = edges[i], edges[i + 1]
    if yb - ya > 1.0:
        box(MED_X0, MED_X1, ya, yb, 0.0, KERB, G2)

quad((BW_X0, Y0, KERB), (BW_X0, Y1, KERB), (BW_X0, Y1, KERB - 0.12), (BW_X0, Y0, KERB - 0.12), G2)

# --- massing: a continuous street wall, shops 5-9 m wide, stepped roofs ------
rng = random.Random(20261212)
FRONT_X = PE_X1
doors = []
segs = []
prev = -Y1 + 4.0
for (ga, gb) in gaps:
    if ga - prev > 8.0:
        segs.append((prev, ga))
    prev = gb
if (Y1 - 4.0) - prev > 8.0:
    segs.append((prev, Y1 - 4.0))
print("frontage runs", [(round(a), round(b)) for a, b in segs])


def shop_run(y_start, y_end, first_w):
    y = y_start
    first = True
    while y_end - y > 4.0:
        w = min(first_w if first else rng.uniform(5.0, 9.0), y_end - y)
        if w < 4.0:
            break
        nf = rng.choice([3, 4, 4, 5, 5, 3])
        h = nf * FLOOR_F
        setb = rng.choice([0.0, 0.0, 0.0, 0.35, 0.7, 1.1])
        depth = rng.uniform(13.0, 19.0)
        box(FRONT_X + setb, FRONT_X + setb + depth, y + 0.1, y + w - 0.1, 0.0, h, G3)
        if rng.random() < 0.45:                       # a stepped roof mass
            box(FRONT_X + setb + 2.0, FRONT_X + setb + depth - 2.0,
                y + 2.0, y + w - 2.0, h, h + rng.choice([1.2, 2.4, 3.6]), G3)
        for k in range(1, nf):                      # storey line: a 0.1 m band, 3 cm proud
            z = k * FLOOR_F
            box(FRONT_X + setb - 0.03, FRONT_X + setb + 0.001,
                y + 0.1, y + w - 0.1, z - 0.05, z + 0.05, G3)
        doors.append((FRONT_X + setb, y + w / 2))
        y += w
        first = False


for k, (ya, yb) in enumerate(segs):
    shop_run(ya, yb, 7.5 if k == 1 else 8.5)


def back_run(y_start, y_end):
    y = y_start
    while y_end - y > 12.0:
        w = min(rng.uniform(14.0, 26.0), y_end - y)
        if w < 10.0:
            break
        h = rng.choice([4, 5, 6]) * FLOOR_B
        d = rng.uniform(14.0, 22.0)
        x0 = FRONT_X + rng.uniform(24.0, 30.0)
        box(x0, x0 + d, y + 1.0, y + w - 1.0, 0.0, h, G3)
        y += w + rng.uniform(2.0, 5.0)


for (ya, yb) in segs:
    back_run(ya, yb)

for (ty, tyw, tf, th) in [(-120.0, 20.0, 20.0, 11), (-12.0, 22.0, 20.0, 12),
                          (72.0, 18.0, 18.0, 10), (150.0, 22.0, 22.0, 9)]:
    x0 = FRONT_X + rng.uniform(45.0, 62.0)
    box(x0, x0 + tf, ty, ty + tyw, 0.0, th * FLOOR_B, G3)

for (dx, dy) in doors:
    # 2 cm proud of the facade: a panel at dx+0.12 sits behind the wall face and is never
    # seen, which is why the first frames showed no door at all.
    quad((dx - 0.02, dy - DOOR_W / 2, KERB), (dx - 0.02, dy + DOOR_W / 2, KERB),
         (dx - 0.02, dy + DOOR_W / 2, KERB + DOOR_H), (dx - 0.02, dy - DOOR_W / 2, KERB + DOOR_H), G4)

# --- beach object massing: placement and scale only, no timber, no detail -----
def sand_z(x):
    return KERB + (SEA_Z - KERB) * (SAND_X1 - x) / SAND_RUN


def lifeguard(cx, cy):
    """Tower on stilts: deck 2.5 m up, cabin, roof. Top 5.35 m above the sand."""
    z0 = sand_z(cx)
    for sx in (-1.2, 1.2):
        for sy in (-1.2, 1.2):
            box(cx + sx - 0.15, cx + sx + 0.15, cy + sy - 0.15, cy + sy + 0.15, z0, z0 + 2.5, G3)
    box(cx - 1.6, cx + 1.6, cy - 1.6, cy + 1.6, z0 + 2.5, z0 + 2.75, G3)      # deck
    box(cx - 1.4, cx + 1.4, cy - 1.4, cy + 1.4, z0 + 2.75, z0 + 5.15, G3)     # cabin
    box(cx - 1.7, cx + 1.7, cy - 1.7, cy + 1.7, z0 + 5.15, z0 + 5.35, G3)     # roof


def kiosk(cx, cy, w=3.0, d=2.5, h=2.8):
    z0 = sand_z(cx)
    box(cx - w / 2, cx + w / 2, cy - d / 2, cy + d / 2, z0, z0 + h, G3)
    box(cx - w / 2 - 0.25, cx + w / 2 + 0.25, cy - d / 2 - 0.25, cy + d / 2 + 0.25,
        z0 + h, z0 + h + 0.15, G3)


def umbrella(cx, cy, dia=2.4, n=14, z_under=2.2, pole_r=0.05):
    """A flat disc at the canopy diameter on a thin pole, canopy underside 2.2 m above the
    sand. On the ground it read as a stain; lifted it reads as an object."""
    z0 = sand_z(cx); zc = z0 + z_under
    for i in range(4):
        a = 2 * math.pi * i / 4; b = 2 * math.pi * (i + 1) / 4
        quad((cx + pole_r * math.cos(a), cy + pole_r * math.sin(a), z0),
             (cx + pole_r * math.cos(b), cy + pole_r * math.sin(b), z0),
             (cx + pole_r * math.cos(b), cy + pole_r * math.sin(b), zc),
             (cx + pole_r * math.cos(a), cy + pole_r * math.sin(a), zc), G3)
    pts = [(cx + dia / 2 * math.cos(2 * math.pi * i / n), cy + dia / 2 * math.sin(2 * math.pi * i / n))
           for i in range(n)]
    for i in range(n):
        a = pts[i]; b = pts[(i + 1) % n]
        tri((cx, cy, zc + 0.12), (a[0], a[1], zc), (b[0], b[1], zc), G2)


lifeguard(-144.0, -26.0)
lifeguard(-133.0, 22.0)
kiosk(-112.5, -30.0)
kiosk(-112.5, 8.0)
kiosk(-113.5, 36.0)
UMB = []
for row, uy in enumerate((-15.0, -9.0, -3.0, 3.0)):
    for ux in (-140.0, -136.5, -133.0, -129.5, -126.0):
        umbrella(ux, uy)
        UMB.append((ux, uy))
print("beach objects: 2 towers, 3 kiosks, %d umbrellas at 2.4 m dia, 3.5 m apart in a row, rows 6 m apart" % len(UMB))

# --- car and mannequins ------------------------------------------------------
CAR = (-95.0, 4.0)
box(CAR[0] - 0.9, CAR[0] + 0.9, CAR[1] - 2.2, CAR[1] + 2.2, 0.0, 1.02, G6)
box(CAR[0] - 0.8, CAR[0] + 0.8, CAR[1] - 1.1, CAR[1] + 1.1, 1.02, 1.45, G6)


def mannequin(x, y, z0=KERB):
    box(x - 0.21, x + 0.21, y - 0.13, y + 0.13, z0, z0 + 1.50, G7)
    box(x - 0.10, x + 0.10, y - 0.10, y + 0.10, z0 + 1.56, z0 + MAN, G7)


d0 = min(doors, key=lambda d: abs(d[1]))
MANNEQUINS = [
    ('beside a shopfront door', d0[0] - 2.5, d0[1]),
    ('beside the parked car', PW_X1 - 1.6, 4.0),
    ('at the boardwalk edge', BW_X0 + 1.0, -14.0),
    ('at the junction corner', PE_X0 + 1.2, gaps[0][1] + 1.2),
]
for name, mx, my in MANNEQUINS:
    mannequin(mx, my)
print("door for the eye frame", [round(v, 2) for v in d0], "shops", len(doors))

# --- water: drawn last, translucent -----------------------------------------
flat(SEA_X0, SEA_X1, Y0, Y1, SEA_Z + 0.02, WATER, 8.0, 0.45)

T = {0: [(v[0], v[1], v[2], v[3]) for v in V]}
ALPHA = np.array([v[4] for v in V], np.float32)
print("triangles", len(V), "alpha<1:", int((ALPHA < 1).sum()))

# --- sun visibility per triangle, from a shadow map in the sun's own frame ---
L = np.array([float(x) for x in os.environ.get('SUN', '-0.923,-0.081,0.375').split(',')])
L = L / np.linalg.norm(L)
u = np.cross(L, np.array([0.0, 0.0, 1.0])); u /= np.linalg.norm(u)
w = np.cross(u, L)
P = np.array([[t[0], t[1], t[2]] for t in V], float)
UV = P @ np.stack([u, w], 1)
S = P @ L
RES = 0.30
lo = UV.reshape(-1, 2).min(0) - 2.0
hi = UV.reshape(-1, 2).max(0) + 2.0
GW = int((hi[0] - lo[0]) / RES) + 1; GH = int((hi[1] - lo[1]) / RES) + 1
grid = np.full((GH, GW), -1e9, np.float32)


def raster(uv, s):
    gx = (uv[:, 0] - lo[0]) / RES; gy = (uv[:, 1] - lo[1]) / RES
    x0 = max(0, int(np.floor(gx.min()))); x1 = min(GW - 1, int(np.ceil(gx.max())))
    y0 = max(0, int(np.floor(gy.min()))); y1 = min(GH - 1, int(np.ceil(gy.max())))
    if x1 < x0 or y1 < y0:
        return
    X, Y = np.meshgrid(np.arange(x0, x1 + 1) + 0.5, np.arange(y0, y1 + 1) + 0.5)
    d = (gy[1] - gy[2]) * (gx[0] - gx[2]) + (gx[2] - gx[1]) * (gy[0] - gy[2])
    if abs(d) < 1e-9:
        return
    a = ((gy[1] - gy[2]) * (X - gx[2]) + (gx[2] - gx[1]) * (Y - gy[2])) / d
    b = ((gy[2] - gy[0]) * (X - gx[2]) + (gx[0] - gx[2]) * (Y - gy[2])) / d
    c = 1.0 - a - b
    m = (a >= -1e-6) & (b >= -1e-6) & (c >= -1e-6)
    if not m.any():
        return
    sv = a * s[0] + b * s[1] + c * s[2]
    sub = grid[y0:y1 + 1, x0:x1 + 1]
    np.maximum(sub, np.where(m, sv, -1e9), out=sub)
    grid[y0:y1 + 1, x0:x1 + 1] = sub


for i in range(len(V)):
    raster(UV[i], S[i])

cen = (P + L * 0.40).mean(1)
cen_uv = cen @ np.stack([u, w], 1); cen_s = cen @ L
gx = np.clip(((cen_uv[:, 0] - lo[0]) / RES).astype(int), 0, GW - 1)
gy = np.clip(((cen_uv[:, 1] - lo[1]) / RES).astype(int), 0, GH - 1)
SH = np.where(grid[gy, gx] > cen_s + 0.45, 0.0, 1.0).astype(np.float32)
print("shadow map %dx%d, shadowed triangles %d of %d (%.0f%%)" % (
    GW, GH, (SH == 0).sum(), len(SH), 100 * (SH == 0).mean()))
print("sand %.1f m run, %.2f m fall, %.2f deg (1:%.1f)" % (
    SAND_RUN, KERB - SEA_Z, math.degrees(math.atan((KERB - SEA_Z) / SAND_RUN)), SAND_RUN / (KERB - SEA_Z)))
print("road allocation: park %.1f + 4x%.1f lanes + median %.1f = %.1f" % (
    PARK_W, LANE_W, MEDIAN_W, 2 * PARK_W + 4 * LANE_W + MEDIAN_W))
print("median x %.1f..%.1f ; frontage x %.1f ; streets %s" % (
    MED_X0, MED_X1, FRONT_X, [(cy, w) for cy, w in STREETS]))

os.makedirs('/tmp/grey', exist_ok=True)
pickle.dump(T, open('/tmp/grey/sample.pkl', 'wb'))
np.save('/tmp/grey/alpha.npy', ALPHA)
np.save('/tmp/grey/sh.npy', SH)
