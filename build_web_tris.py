"""Turn the plain build into the web-geometry pickle the renderer and the web export share.

Every building becomes a textured triangle with per-vertex atlas UVs (walls: U along the
wall at a 4 m period, V at 3 m per floor; roofs: a flat patch of the page), and every sign
board becomes two textured triangles on its own atlas tile. Terrain keeps its flat colours.
Writes tris_web.pkl.
"""
import json, math, os, pickle
import wall_split
import numpy as np
from PIL import Image

D = os.environ.get('SARABIUM_DIR') or (os.path.dirname(os.path.abspath(__file__)) + '/')
B = pickle.load(open(D + 'tris_fx_base.pkl', 'rb'))
TEXD = pickle.load(open(D + 'tris_fx.pkl', 'rb')).get('TEX', [])
AJ = json.load(open(D + 'atlas/sarabium_atlas.json'))
TILES = AJ['tiles']; SI = AJ['sign_images']
ATLAS = os.path.abspath(D + 'atlas/sarabium_atlas.jpg')
A = np.asarray(Image.open(ATLAS).convert('RGB'), np.float32) / 255.0


def tmean(nm):
    t = TILES[nm]
    x0, y0, x1, y1 = [int(v * 2048) for v in t]
    return A[y0:y1:4, x0:x1:4].reshape(-1, 3).mean(0)


FAC = [(i, tmean('facade_%d' % i)) for i in range(16) if ('facade_%d' % i) in TILES]
ROOF = (0.004, 0.004)


FACM = AJ.get('facade_meta', {})
def _is_awning(i):
    return FACM.get('facade_%d' % i, {}).get('awning', False)


FAC = [(i, m) for i, m in FAC if not _is_awning(i)]
FAC_SHOP = [(i, m) for i, m in FAC if FACM.get('facade_%d' % i, {}).get('shop')]
FAC_PLAIN = [(i, m) for i, m in FAC if not FACM.get('facade_%d' % i, {}).get('shop')]
GROUND_Z = 3.35   # cells whose foot is below this are the ground floor and get a shopfront


def _nearest(pool, c):
    best = pool[0][0]; bd = 9e9
    for i, m in pool:
        d = (m[0] - c[0]) ** 2 + (m[1] - c[1]) ** 2 + (m[2] - c[2]) ** 2
        if d < bd: bd = d; best = i
    return TILES['facade_%d' % best]


def ftile(c):
    return _nearest(FAC, c)


def ftile_z(c, zbot):
    """Ground floor gets a shopfront tile, everything above a plain one of the same wall
    colour. Without this the shop band repeated on every floor and the street had no shops."""
    # Every band inside the ground storey takes the shopfront tile, not only the band that
    # touches the pavement. A wall cut into 0-0.44, 0.44-0.87, 0.87-2.51 ... gave its upper
    # bands the plain tile, and a plain tile at street level is a blank pale wall with its
    # window row high up: that is the blank white box in the ground frame.
    if zbot < GROUND_Z and FAC_SHOP:
        return _nearest(FAC_SHOP, c)
    if FAC_PLAIN:
        return _nearest(FAC_PLAIN, c)
    return _nearest(FAC, c)


# ---- sign UVs: which side of the board the street is on ----------------------------
# A board sits a couple of centimetres off a wall. Which of its two sides faces the street
# decides whether the artwork reads the right way round: from the street the artwork's left
# edge must appear on the viewer's left. Find the street side by testing a point just off
# each face of the board against the building footprints; the one outside every footprint
# is the street side.
_POLYS = None
_TREE = None


def _footprints():
    global _POLYS, _TREE
    if _POLYS is not None: return _POLYS, _TREE
    from shapely.geometry import Polygon as _P
    from shapely.strtree import STRtree as _T
    _POLYS = [_P([(float(p[0]), float(p[1])) for p in ap])
              for ap in json.load(open(D + 'polys_x_m.json')) if len(ap) > 2]
    _TREE = _T(_POLYS)
    return _POLYS, _TREE


def _inside(x, y):
    from shapely.geometry import Point as _PT
    polys, tree = _footprints()
    for k in tree.query(_PT(x, y)):
        if polys[k].contains(_PT(x, y)): return True
    return False


def sign_uv(quad, tile):
    p0, p1, p2, p3 = quad
    uvs = [(tile[0], tile[3]), (tile[2], tile[3]), (tile[2], tile[1]), (tile[0], tile[1])]
    n = np.cross(np.array(p1, float) - np.array(p0, float), np.array(p3, float) - np.array(p0, float))
    ln = np.linalg.norm(n)
    if ln > 1e-9:
        n = n / ln
        cx = sum(float(p[0]) for p in quad) / 4.0
        cy = sum(float(p[1]) for p in quad) / 4.0
        a_in = _inside(cx + n[0] * 0.6, cy + n[1] * 0.6)
        b_in = _inside(cx - n[0] * 0.6, cy - n[1] * 0.6)
        s = None
        if a_in and not b_in: s = -n
        elif b_in and not a_in: s = n
        if s is not None:
            right_v = np.array([-s[1], s[0], 0.0])
            if float((np.array(p0, float) - np.array([cx, cy, 0.0])) @ right_v) > 0.0:
                u0 = min(u[0] for u in uvs); u1 = max(u[0] for u in uvs)
                uvs = [(u0 + u1 - u[0], u[1]) for u in uvs]
    return uvs

TXT = []
# Walls are cut along the 4 m x 3 m tile grid so one tile covers one 4 m stretch of one
# floor instead of being stretched across a whole face (see wall_split.py).
_walls, _roofs = wall_split.split_layer2(B[7], ftile_z, ROOF)
_roofs = wall_split.recolour_roofs(_roofs)
for p0, p1, p2, uv0, uv1, uv2 in _walls:
    TXT.append((p0, p1, p2, uv0, uv1, uv2, ATLAS))

# Which sign face goes on which board. Picking per board is what made the same face appear
# a few metres apart, so each board takes the face whose last use is furthest away, and no
# face is reused within SIGN_SEP metres.
SIGN_SEP = 28.0
_SGN = sorted(k for k in TILES if k.startswith('sign'))
_SGN_LAST = {}


def _pick_sign(cx, cy):
    best = None; bestd = -1.0
    for k in _SGN:
        last = _SGN_LAST.get(k)
        d = 1e9 if last is None else math.hypot(cx - last[0], cy - last[1])
        if d < SIGN_SEP: continue
        if d > bestd: bestd = d; best = k
    if best is None:
        best = max(_SGN, key=lambda k: math.hypot(cx - _SGN_LAST.get(k, (cx, cy))[0],
                                                   cy - _SGN_LAST.get(k, (cx, cy))[1]))
    _SGN_LAST[best] = (cx, cy)
    return best


for q in TEXD:
    p0, p1, p2, p3 = q[:5][:4]
    base = os.path.basename(q[4])
    cx = (p0[0] + p1[0] + p2[0] + p3[0]) / 4.0
    cy = (p0[1] + p1[1] + p2[1] + p3[1]) / 4.0
    t = TILES[_pick_sign(cx, cy)]
    uv = sign_uv((p0, p1, p2, p3), t)
    TXT.append((p0, p1, p2, uv[0], uv[1], uv[2], ATLAS))
    TXT.append((p0, p2, p3, uv[0], uv[2], uv[3], ATLAS))

# ---- hanging shop boards, textured from the sign atlas -----------------------------
# These used to be vertex-coloured quads in the props layer, which can only ever read as a
# blank plate. build_fx3d writes their corners out and they are textured here with the same
# face pool the wall boards use, so every board in the street carries artwork.
try:
    _HQ = json.load(open(D + 'hang_signs.json'))
except Exception:
    _HQ = []
for _q in _HQ:
    p0, p1, p2, p3 = [tuple(map(float, v)) for v in _q]
    cx = (p0[0] + p1[0] + p2[0] + p3[0]) / 4.0
    cy = (p0[1] + p1[1] + p2[1] + p3[1]) / 4.0
    t = TILES[_pick_sign(cx, cy)]
    uv = sign_uv((p0, p1, p2, p3), t)
    TXT.append((p0, p1, p2, uv[0], uv[1], uv[2], ATLAS))
    TXT.append((p0, p2, p3, uv[0], uv[2], uv[3], ATLAS))
print('hanging boards textured:', len(_HQ), flush=True)

OUT = {k: v for k, v in B.items() if k != 7}
OUT['TXT'] = TXT
# roofs and sloped faces keep the plain concrete colour from the base build instead of a
# patch of the facade atlas, which used to paint them salmon
OUT[8] = _roofs
# ---- the block's footprint -----------------------------------------------------------
# The detailed block is placed rotated into the 27.39 degree grid, so the ground it needs is
# a rotated rectangle. Everything the procedural map draws inside it comes out, except the
# ground plane, which has to stay or the block sits on a hole. This lives here rather than
# in the exporter so the render and the export see the same geometry.
import math as _m
_BP = (405.60, 1089.50); _BR = _m.radians(27.390); _BH = (70.155, 25.10)
_BC, _BS = _m.cos(-_BR), _m.sin(-_BR)
def _in_block(x, y):
    dx = x - _BP[0]; dy = y - _BP[1]
    return (abs(dx*_BC - dy*_BS) <= _BH[0]) and (abs(dx*_BS + dy*_BC) <= _BH[1])
def _hits_block(_pts):
    """Bounding-box overlap with the footprint, not a centroid test. A triangle that
    straddles the rectangle edge with its centroid outside used to survive while the walls
    around it were removed, and those survivors were the roof slabs hanging over the street
    at eye level. Over-removing is the right error here: the block covers the rectangle, so
    anything left underneath is either invisible or a defect."""
    _xs = [float(p[0]) for p in _pts]; _ys = [float(p[1]) for p in _pts]
    _u0 = _v0 = 1e18; _u1 = _v1 = -1e18
    for _x in (min(_xs), max(_xs)):
        for _y in (min(_ys), max(_ys)):
            _dx = _x - _BP[0]; _dy = _y - _BP[1]
            _u = _dx*_BC - _dy*_BS; _v = _dx*_BS + _dy*_BC
            _u0 = min(_u0, _u); _u1 = max(_u1, _u); _v0 = min(_v0, _v); _v1 = max(_v1, _v)
    return not (_u1 < -_BH[0] or _u0 > _BH[0] or _v1 < -_BH[1] or _v0 > _BH[1])

# Two rules, because the layers are not the same shape. Buildings, roofs, the textured facade
# layer, street props and signs are compact and a bounding-box test is the right one: a wall
# or a roof slab that straddles the edge with its centroid outside would otherwise survive
# with its walls gone, and those were the slabs hanging over the street at eye level.
# Road, kerb, water and railway are long strips tens of metres long. A bounding-box test that
# merely touches the rectangle deletes the whole strip, which took the map's road and kerb
# 25 m either side of the join and left a hole in the street. A strip poking under the block
# is invisible because the block covers it; a strip deleted is not. So strips keep the
# centroid rule.
_BBOX_LAYERS = {6, 7, 8, 'TXT', 'TEX'}


def _fully_inside(_pts):
    """True only if the triangle's whole bounding box is inside the rectangle."""
    _xs = [float(p[0]) for p in _pts]; _ys = [float(p[1]) for p in _pts]
    for _x in (min(_xs), max(_xs)):
        for _y in (min(_ys), max(_ys)):
            if not _in_block(_x, _y):
                return False
    return True


_dropped = 0
_cut_report = []
for _k in list(OUT.keys()):
    if _k in (0, 9):
        continue      # ground cells and the world ground plate stay continuous: a bounding
                      # box test would take the whole 8 km plate, and a pinhole along the
                      # rectangle edge is worse than a leftover triangle
    _src = OUT[_k]
    _use_bbox = _k in _BBOX_LAYERS
    _keep = []
    _outside = 0
    for _t in _src:
        _cx = (float(_t[0][0]) + float(_t[1][0]) + float(_t[2][0])) / 3.0
        _cy = (float(_t[0][1]) + float(_t[1][1]) + float(_t[2][1])) / 3.0
        _hit = _hits_block(_t[:3]) if _use_bbox else _fully_inside(_t[:3])
        if _hit:
            _dropped += 1
            if not _in_block(_cx, _cy):
                _outside += 1        # removed although its own centre is outside the rectangle
            continue
        _keep.append(_t)
    OUT[_k] = _keep
    if len(_keep) != len(_src):
        _cut_report.append((_k, len(_src), len(_keep), _outside))
print('block footprint cleared: %d triangles, ground kept' % _dropped, flush=True)
for _k, _b, _a, _out in _cut_report:
    print('  cut layer %s: %d -> %d (-%d), of which %d removed although their own centre is '
          'outside the rectangle' % (_k, _b, _a, _b - _a, _out), flush=True)

pickle.dump(OUT, open(D + 'tris_web.pkl', 'wb'))
print('web tris', {k: len(v) for k, v in OUT.items()}, flush=True)
