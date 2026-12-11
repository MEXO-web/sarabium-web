"""Web-light glTF 2.0 export for the three.js build.

Same block, same coordinates as export_glb.py, but built for a browser: no textures, no
UVs, no normals, plain building prisms instead of the detailed facades. The 84 sign images
are dropped and each sign board becomes a flat quad in the sign's dominant colour.

Colour is carried in the cheapest way per layer: terrain keeps per-triangle colours (the
ground has tens of thousands of them), the nearly-flat layers use one material per colour,
and buildings and signs use vertex colours.

Output: sarabium_web/sarabium_web.glb plus sarabium_web/sarabium_web.json (bounds, spawn,
crossing, layer names). The big export is untouched.
"""
import json, math, os, pickle, struct, subprocess, sys, time
import wall_split
import numpy as np
from PIL import Image

D = os.environ.get('SARABIUM_DIR') or (os.path.dirname(os.path.abspath(__file__)) + '/')
OUT = os.environ.get('SARABIUM_OUT') or (os.path.dirname(D.rstrip('/')) + '/sarabium_web/')
os.makedirs(OUT, exist_ok=True)

f = json.load(open(D + 'frame_fx.json'))
MX = 111320 * math.cos(math.radians((f['N'] + f['S']) / 2)); MY = 110574
Wm = (f['E'] - f['W']) * MX; Hm = (f['N'] - f['S']) * MY

names = {-1: 'water', 0: 'ground', 1: 'kerb_and_shoulder', 2: 'road_surface', 3: 'railway',
         4: 'crossing_furniture', 5: 'water', 6: 'street_props', 7: 'buildings',
         9: 'backstop_plane'}

BASE = D + 'tris_fx_base.pkl'
if not os.path.exists(BASE):
    env = dict(os.environ); env['FX_OUT'] = 'tris_fx_base.pkl'; env.setdefault('CROSS_EXCL', '0')
    print('building plain geometry', flush=True)
    subprocess.run([sys.executable, D + 'build_fx3d.py'], env=env, check=True)
B = pickle.load(open(BASE, 'rb'))

TEX = []
try:
    TEX = pickle.load(open(D + 'tris_fx.pkl', 'rb')).get('TEX', [])
except Exception as e:
    print('no detailed pickle for signs:', e, flush=True)

_SC = {}
def sign_colour(path):
    if path in _SC: return _SC[path]
    c = (0.72, 0.70, 0.66)
    try:
        a = np.asarray(Image.open(path).convert('RGB').resize((48, 24))).reshape(-1, 3).astype(np.int32)
        q = a // 24
        keys, counts = np.unique(q, axis=0, return_counts=True)
        k = keys[counts.argmax()]
        sel = (q == k).all(1)
        c = tuple(float(x) for x in a[sel].mean(0) / 255.0)
    except Exception:
        pass
    _SC[path] = c
    return c

bin_parts = []
GLO_MIN = np.array([1e9, 1e9, 1e9]); GLO_MAX = np.array([-1e9, -1e9, -1e9])
buffer_views = []
accessors = []
meshes = []
nodes = []
materials = []


def add_view(data, target=None):
    off = sum(len(p) for p in bin_parts)
    pad = (4 - (len(data) % 4)) % 4
    if pad: data = data + b'\x00' * pad
    bin_parts.append(data)
    v = {"buffer": 0, "byteOffset": off, "byteLength": len(data) - pad}
    if target: v["target"] = target
    buffer_views.append(v)
    return len(buffer_views) - 1


def add_acc(view, ctype, count, atype, mn=None, mx_=None, norm=False):
    a = {"bufferView": view, "componentType": ctype, "count": count, "type": atype}
    if mn is not None: a["min"] = mn; a["max"] = mx_
    if norm: a["normalized"] = True
    accessors.append(a)
    return len(accessors) - 1


def flat_material(name, c):
    materials.append({"name": name, "doubleSided": True,
                      "pbrMetallicRoughness": {"baseColorFactor": [float(c[0]), float(c[1]), float(c[2]), 1.0],
                                               "metallicFactor": 0.0, "roughnessFactor": 0.95}})
    return len(materials) - 1


def encode(tris, with_colour, quant=100):
    """Indexed mesh data: positions deduplicated on a 1 cm grid, colours 8-bit."""
    vmap = {}
    P = []
    C = []
    idx = []
    for p0, p1, p2, c in tris:
        ck = (int(round(c[0] * 255)), int(round(c[1] * 255)), int(round(c[2] * 255))) if with_colour else 0
        for p in (p0, p1, p2):
            k = (int(round(p[0] * quant)), int(round(p[1] * quant)), int(round(p[2] * quant)), ck)
            j = vmap.get(k)
            if j is None:
                j = len(P)
                vmap[k] = j
                P.append((k[0] / quant, k[1] / quant, k[2] / quant))
                if with_colour: C.append(ck)
            idx.append(j)
    P = np.asarray(P, np.float64)
    P = np.stack([P[:, 0], P[:, 2], -P[:, 1]], 1).astype(np.float32)   # glTF: X=x, Y=z, Z=-y
    return P, (np.asarray(C, np.uint8) if with_colour else None), np.asarray(idx, np.uint32)


def add_primitive(P, C, idx, material, UV=None):
    global GLO_MIN, GLO_MAX
    GLO_MIN = np.minimum(GLO_MIN, P.min(0)); GLO_MAX = np.maximum(GLO_MAX, P.max(0))
    vp = add_view(P.tobytes(), 34962)
    ap = add_acc(vp, 5126, len(P), "VEC3",
                 [float(P[:, 0].min()), float(P[:, 1].min()), float(P[:, 2].min())],
                 [float(P[:, 0].max()), float(P[:, 1].max()), float(P[:, 2].max())])
    prim = {"attributes": {"POSITION": ap}, "material": material}
    if C is not None:
        Cc = np.concatenate([C, np.full((len(C), 1), 255, np.uint8)], 1)
        vc = add_view(Cc.tobytes(), 34962)
        prim["attributes"]["COLOR_0"] = add_acc(vc, 5121, len(Cc), "VEC4", norm=True)
    if UV is not None:
        vu = add_view(UV.tobytes(), 34962)
        prim["attributes"]["TEXCOORD_0"] = add_acc(vu, 5126, len(UV), "VEC2")
    if len(P) <= 65535:
        IA = idx.astype(np.uint16); vi = add_view(IA.tobytes(), 34963)
        prim["indices"] = add_acc(vi, 5123, len(IA), "SCALAR")
    else:
        vi = add_view(idx.tobytes(), 34963)
        prim["indices"] = add_acc(vi, 5125, len(idx), "SCALAR")
    return prim


def add_mesh(prims, name, ntris, nverts):
    meshes.append({"name": name, "primitives": prims})
    nodes.append({"name": name, "mesh": len(meshes) - 1,
                  "extras": {"layer": name, "triangles": ntris, "vertices": nverts}})
    print('%-18s %7d tris %7d verts %2d primitives' % (name, ntris, nverts, len(prims)), flush=True)


# ---- one atlas page, one material for the buildings and the signs ------------------
ATLAS_JPG = os.environ.get('ATLAS') or (D + 'atlas/sarabium_atlas.jpg')
if not os.path.exists(ATLAS_JPG):
    subprocess.run([sys.executable, D + 'atlas.py'], check=True)
_AJ = json.load(open(D + 'atlas/sarabium_atlas.json'))
TILES = _AJ['tiles']
FACADE_META = _AJ.get('facade_meta', {})
SIGN_IMAGES = json.load(open(D + 'atlas/sarabium_atlas.json'))['sign_images']
_AIMG = np.asarray(Image.open(ATLAS_JPG).convert('RGB'), np.float32) / 255.0


def tile_mean(name):
    t = TILES[name]
    x0 = int(t[0] * 2048); y0 = int(t[1] * 2048); x1 = int(t[2] * 2048); y1 = int(t[3] * 2048)
    return _AIMG[y0:y1:4, x0:x1:4].reshape(-1, 3).mean(0)


FACADE = [(i, tile_mean('facade_%d' % i)) for i in range(16) if ('facade_%d' % i) in TILES]
ROOF_UV = (0.003, 0.997)


# the striped awning tile is not a wall: by mean colour it sits right on the red-brown
# walls and used to paint whole buildings in red and white stripes
FACADE = [(i, m) for i, m in FACADE
          if not FACADE_META.get('facade_%d' % i, {}).get('awning', False)]
_SHOP_ALL = [(i, m) for i, m in FACADE if FACADE_META.get('facade_%d' % i, {}).get('shop')]
# The shopfront row is what the eye reads at street level, and the atlas holds two families
# of shop tile whose cornice sits at different heights inside the tile: the odd columns
# carry it at V 0.414 with shutters below, the even columns carry a thin sill at V 0.336
# with taller windows. Buildings pick a tile by wall colour, so a street mixing the two
# families shows the cornice stepping at every party wall. Restrict the shopfront row to
# the family whose cornice sits at one height and the line runs continuous.
_SHOP = [(i, m) for i, m in _SHOP_ALL if i % 2 == 1] or _SHOP_ALL
_PLAIN = [(i, m) for i, m in FACADE if not FACADE_META.get('facade_%d' % i, {}).get('shop')]


_GFSTAT = {}
def facade_tile(c, zbot=0.0):
    """Ground-floor cells take a shopfront tile, cells above take a plain one of the same
    wall colour, so the shop band stops repeating on every floor."""
    # Ground floor means the element that sits on the pavement, not "whatever starts
    # under 3.35 m": a 2.91 m storey band starts at 2.92 m and used to take a shopfront
    # tile at first-floor height, which is how a whole storey came out as blank shutter
    # or blank wall. Only an element starting at ground level is a shopfront.
    pool = _SHOP if (zbot < 0.5 and _SHOP) else (_PLAIN or FACADE)
    if __import__('os').environ.get('GFTILE') == '1':
        _k = 'ground_shop' if (zbot < 0.5 and pool is _SHOP) else ('ground_PLAIN' if zbot < 0.5 else 'upper')
        _GFSTAT[_k] = _GFSTAT.get(_k, 0) + 1
    best = pool[0][0]; bd = 9e9
    for i, m in pool:
        d = (m[0] - c[0]) ** 2 + (m[1] - c[1]) ** 2 + (m[2] - c[2]) ** 2
        if d < bd: bd = d; best = i
    return TILES['facade_%d' % best]


def encode_atlas(tris, tile_for=None, fixed_tile=None, uvf=None):
    """Buildings: U runs along the wall at a 4 m period, V climbs at 3 m per floor, so the
    shopfront band of the tile lands at street level. Roofs take a flat patch of the page."""
    P = []; UV = []; idx = []
    for p0, p1, p2, c in tris:
        a = np.array(p0, float); b = np.array(p1, float); d = np.array(p2, float)
        n = np.cross(b - a, d - a); L = np.linalg.norm(n)
        n = n / L if L > 1e-9 else np.array([0, 0, 1.0])
        if uvf is not None:
            uvs = uvf(p0, p1, p2, c)
        elif abs(n[2]) > 0.6:
            uvs = [ROOF_UV, ROOF_UV, ROOF_UV]
        else:
            t = np.array([-n[1], n[0], 0.0]); tn = np.linalg.norm(t)
            t = t / tn if tn > 1e-9 else np.array([1.0, 0, 0])
            tl = tile_for(c) if tile_for else fixed_tile
            uvs = []
            for p in (p0, p1, p2):
                u = (p[0] * t[0] + p[1] * t[1]) / 4.0
                v = p[2] / 3.0
                uf = u - math.floor(u); vf = v - math.floor(v)
                uu = tl[0] + uf * (tl[2] - tl[0])
                vv = tl[3] - vf * (tl[3] - tl[1])
                uvs.append((uu, vv))
        for p, uv in zip((p0, p1, p2), uvs):
            idx.append(len(P)); P.append(p); UV.append(uv)
    P = np.asarray(P, np.float64)
    P = np.stack([P[:, 0], P[:, 2], -P[:, 1]], 1).astype(np.float32)
    return P, np.asarray(UV, np.float32), np.asarray(idx, np.uint32)


_img_bv = add_view(open(ATLAS_JPG, 'rb').read())
IMAGES = [{"bufferView": _img_bv, "mimeType": "image/jpeg", "name": "sarabium_atlas"}]
SAMPLERS = [{"magFilter": 9729, "minFilter": 9987, "wrapS": 33071, "wrapT": 33071}]
TEXTURES = [{"sampler": 0, "source": 0}]
materials.append({"name": "sarabium_atlas", "doubleSided": True,
                  "pbrMetallicRoughness": {"baseColorFactor": [1, 1, 1, 1], "metallicFactor": 0.0,
                                           "roughnessFactor": 0.92, "baseColorTexture": {"index": 0}}})
ATLAS_MAT = len(materials) - 1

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

MARGIN = 60.0
def in_frame(t):
    cx = (t[0][0] + t[1][0] + t[2][0]) / 3.0
    cy = (t[0][1] + t[1][1] + t[2][1]) / 3.0
    return -MARGIN <= cx <= Wm + MARGIN and -MARGIN <= cy <= Hm + MARGIN



def encode_uv_list(items, quant=100):
    """Indexed mesh for the split facade pieces: vertices deduplicated on position + UV."""
    vmap = {}; P = []; UV = []; idx = []
    for p0, p1, p2, uv0, uv1, uv2 in items:
        for p, uv in ((p0, uv0), (p1, uv1), (p2, uv2)):
            k = (int(round(p[0] * quant)), int(round(p[1] * quant)), int(round(p[2] * quant)),
                 int(round(uv[0] * 100000)), int(round(uv[1] * 100000)))
            j = vmap.get(k)
            if j is None:
                j = len(P); vmap[k] = j
                P.append((p[0], p[1], p[2])); UV.append(uv)
            idx.append(j)
    P = np.asarray(P, np.float64)
    P = np.stack([P[:, 0], P[:, 2], -P[:, 1]], 1).astype(np.float32)
    return P, np.asarray(UV, np.float32), np.asarray(idx, np.uint32)


report = {}
# ---- the block's footprint -----------------------------------------------------------
# Same rectangle as build_web_tris.py applies, because the exporter reads a different pickle
# (tris_fx_base.pkl) from the one the renderer reads (tris_web.pkl). One rect, two readers.
import math as _m
_BP = (405.60, 1089.50); _BR = _m.radians(27.390); _BH = (70.155, 25.10)
_BC, _BS = _m.cos(-_BR), _m.sin(-_BR)
def _in_block(x, y):
    dx = x - _BP[0]; dy = y - _BP[1]
    return (abs(dx*_BC - dy*_BS) <= _BH[0]) and (abs(dx*_BS + dy*_BC) <= _BH[1])
def _hits_block(_pts):
    """Bounding-box overlap with the footprint, not a centroid test. A triangle that
    straddles the rectangle edge with its centroid outside survives a centroid test with the
    walls around it gone, and those survivors were the roof slabs hanging over the street at
    eye level. Over-removing is the right error here."""
    _xs = [float(p[0]) for p in _pts]; _ys = [float(p[1]) for p in _pts]
    _u0 = _v0 = 1e18; _u1 = _v1 = -1e18
    for _x in (min(_xs), max(_xs)):
        for _y in (min(_ys), max(_ys)):
            _dx = _x - _BP[0]; _dy = _y - _BP[1]
            _u = _dx*_BC - _dy*_BS; _v = _dx*_BS + _dy*_BC
            _u0 = min(_u0, _u); _u1 = max(_u1, _u); _v0 = min(_v0, _v); _v1 = max(_v1, _v)
    return not (_u1 < -_BH[0] or _u0 > _BH[0] or _v1 < -_BH[1] or _v0 > _BH[1])

# Two rules, because the layers are not the same shape. Buildings, roofs and street props are
# compact, and a bounding-box test is right for them: a wall or roof slab that straddles the
# edge with its centroid outside would otherwise survive with the walls gone, and those were
# the slabs hanging over the street at eye level. Road, kerb, water and railway are long
# strips tens of metres long; a bounding-box test that merely touches the rectangle deletes
# the whole strip, which took the map's road and kerb 25 m either side of the join and left a
# hole in the street. A strip poking under the block is invisible, a strip deleted is not.
_BBOX_LAYERS = {6, 7, 8, 'TEX'}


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
for _k in list(B.keys()):
    if _k in (0, 9):
        continue      # ground cells and the world ground plate stay continuous: a bounding
                      # box test would remove the whole 8 km plate, and a pinhole along the
                      # rectangle edge is worse than a leftover triangle
    _src = B[_k]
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
                _outside += 1
            continue
        _keep.append(_t)
    B[_k] = _keep
    if len(_keep) != len(_src):
        _cut_report.append((_k, len(_src), len(_keep), _outside))
print('block footprint cleared in export: %d triangles, ground kept' % _dropped, flush=True)
for _k, _b, _a, _out in _cut_report:
    print('  cut layer %s %s: %d -> %d (-%d), of which %d removed although their own centre '
          'is outside the rectangle' % (_k, names.get(_k, ''), _b, _a, _b - _a, _out), flush=True)
# Sign boards are their own list, read straight from tris_fx.pkl, so they need the same test
# or a shop sign from the procedural map hangs in the air inside the block.
_TEXb = len(TEX)
TEX = [q for q in TEX if not _hits_block(q[:4])]
if len(TEX) != _TEXb:
    print('  cut signs: %d -> %d (-%d)' % (_TEXb, len(TEX), _TEXb - len(TEX)), flush=True)

for lay in sorted([k for k in B if k != 'TEX']):
    # layer 0 keeps triangles whose centroid falls outside the frame: the backstop plate is
    # two huge triangles that straddle it, and a centroid test would throw the whole world
    # plate away (it did, in 9a73a6cb, which is why that build's ground was 2020 m a side).
    tris = [t for t in B[lay] if (lay == 9 or in_frame(t))]
    if not tris: continue
    nm = names.get(lay, 'layer%d' % lay)
    cols = {tuple(round(float(x), 3) for x in t[3][:3]) for t in tris}
    prims = []
    nv = 0
    if lay == 7:
        # Thin horizontal bands - sills, plinths, mouldings, the 0.44 m strips a detailed
        # building is cut into - were being handed a whole facade tile each. A 0.44 m strip
        # can only show the tile's bottom edge, so a stack of them paints as dark and pale
        # stripes, and on a corner return the stripes shear into a chevron. They keep their
        # own flat colour instead: at 2 m a plain band is invisible, a chevron is not.
        def _band(t):
            _z = [float(q[2]) for q in t[:3]]
            if max(_z) - min(_z) >= 0.60:
                return False
            _a = np.array(t[0], float); _b = np.array(t[1], float); _d = np.array(t[2], float)
            _n = np.cross(_b - _a, _d - _a); _L = float(np.linalg.norm(_n))
            return (_L > 1e-9) and (abs(_n[2]) / _L < 0.6)
        _bands = [t for t in tris if _band(t)]
        if _bands:
            tris = [t for t in tris if not _band(t)]
        # one tile per 4 m x 3 m cell, so the facade pattern keeps its scale on long walls
        sub, roofs = wall_split.split_layer2(tris, facade_tile, ROOF_UV)
        # Anything that is not near-horizontal is a wall, whatever the splitter decided.
        # A wall that slips into the roof set is drawn in flat concrete with no facade, and
        # that is the blank white/green box standing beside the road: a massing box with no
        # windows. Recover them by normal, not by trusting the classification.
        def _nz(t):
            _a = np.array(t[0], float); _b = np.array(t[1], float); _d = np.array(t[2], float)
            _n = np.cross(_b - _a, _d - _a); _L = np.linalg.norm(_n)
            return abs(_n[2]) / _L if _L > 1e-9 else 1.0
        _back = [t for t in roofs if _nz(t) < 0.6]
        if _back:
            roofs = [t for t in roofs if _nz(t) >= 0.6]
            sub = list(sub) + _back
            print('walls recovered from the flat roof set:', len(_back), flush=True)
        roofs = wall_split.recolour_roofs(roofs)
        P, UV, idx = encode_uv_list(sub)
        prims = [add_primitive(P, None, idx, ATLAS_MAT, UV=UV)]
        if roofs:
            Pr, Cr, idxr = encode(roofs, True)
            mr = flat_material('roof_concrete', (1, 1, 1))
            prims.append(add_primitive(Pr, Cr, idxr, mr))
            report['roofs'] = len(roofs)
        if _bands:
            Pb, Cb, idxb = encode(_bands, True)
            mb = flat_material('wall_band', (1, 1, 1))
            prims.append(add_primitive(Pb, Cb, idxb, mb))
            report['wall_bands'] = len(_bands)
            print('thin wall bands kept flat:', len(_bands), flush=True)
        add_mesh(prims, nm, len(sub) + len(roofs), len(P))
        report[nm] = len(sub)
        continue
    if len(cols) > 48:
        P, C, idx = encode(tris, True)
        m = flat_material(nm + '_vertex_colour', (1, 1, 1))
        prims.append(add_primitive(P, C, idx, m))
        nv = len(P)
    else:
        groups = {}
        for t in tris:
            groups.setdefault(tuple(round(float(x), 3) for x in t[3][:3]), []).append(t)
        for gi, (c, ts) in enumerate(sorted(groups.items(), key=lambda kv: -len(kv[1]))):
            P, C, idx = encode(ts, False)
            m = flat_material('%s_%d' % (nm, gi), c)
            prims.append(add_primitive(P, C, idx, m))
            nv += len(P)
    add_mesh(prims, nm, len(tris), nv)
    report[nm] = len(tris)

# ---- sign boards: mapped onto their own tiles in the atlas --------------------------
sign_tris = []
for q in TEX:
    p0, p1, p2, p3 = q[:5][:4]
    base = os.path.basename(q[4])
    nm = 'sign_%02d' % SIGN_IMAGES.index(base) if base in SIGN_IMAGES else 'sign_00'
    t = TILES.get(nm) or TILES['sign_00']
    sign_tris.append(((p0, p1, p2, p3), sign_uv((p0, p1, p2, p3), t)))
if sign_tris:
    P = []; UV = []; idx = []
    for quad, uv in sign_tris:
        for tri, uvs in (((quad[0], quad[1], quad[2]), (uv[0], uv[1], uv[2])),
                         ((quad[0], quad[2], quad[3]), (uv[0], uv[2], uv[3]))):
            for pt, u in zip(tri, uvs):
                idx.append(len(P)); P.append(pt); UV.append(u)
    P = np.asarray(P, np.float64)
    P = np.stack([P[:, 0], P[:, 2], -P[:, 1]], 1).astype(np.float32)
    UV = np.asarray(UV, np.float32); idx = np.asarray(idx, np.uint32)
    add_mesh([add_primitive(P, None, idx, ATLAS_MAT, UV=UV)], 'signs', len(P) // 3, len(P))
    report['signs'] = len(P) // 3
print('sign boards', len(TEX), 'colours', len(_SC), flush=True)

gltf = {
    "asset": {"version": "2.0", "generator": "sarabium chain - export_web.py"},
    "scene": 0,
    "scenes": [{"name": "sarabium_block", "nodes": list(range(len(nodes)))}],
    "nodes": nodes, "meshes": meshes, "materials": materials,
    "accessors": accessors, "bufferViews": buffer_views, "buffers": [{"byteLength": 0}],
    "images": IMAGES, "textures": TEXTURES, "samplers": SAMPLERS,
}
js = json.dumps(gltf, separators=(',', ':')).encode('utf-8')
js += b' ' * ((4 - len(js) % 4) % 4)
binblob = b''.join(bin_parts)
gltf["buffers"][0]["byteLength"] = len(binblob)
js = json.dumps(gltf, separators=(',', ':')).encode('utf-8')
js += b' ' * ((4 - len(js) % 4) % 4)
total = 12 + 8 + len(js) + 8 + len(binblob)
glb = OUT + 'sarabium_web.glb'
with open(glb, 'wb') as fh:
    fh.write(struct.pack('<III', 0x46546C67, 2, total))
    fh.write(struct.pack('<II', len(js), 0x4E4F534A)); fh.write(js)
    fh.write(struct.pack('<II', len(binblob), 0x004E4942)); fh.write(binblob)
print('wrote', glb, round(total / 1e6, 2), 'MB', flush=True)

bx, by = 959.2, 967.6
_cx = (32.32099 - f['W']) * (Wm / (f['E'] - f['W']))
_cy = (30.47593 - f['S']) * (Hm / (f['N'] - f['S']))
side = {
    "meta": {
        "name": "sarabium_web",
        "generated": time.strftime('%Y-%m-%dT%H:%M:%S'),
        "units": "metres", "up": "+Y (glTF)",
        "origin": {"lat": f['S'], "lon": f['W'],
                   "note": "SW corner of the 2 km frame at ground level; frame x east, y north, z up"},
        "axis_convention": {
            "model_frame": "x east, y north, z up, metres, origin at the frame SW corner",
            "gltf_file": "X = frame x (east), Y = frame z (up), Z = -frame y (south)",
            "three_js": "already Y-up right-handed, load as-is; north is -Z"},
        "frame": {"S": f['S'], "N": f['N'], "W": f['W'], "E": f['E'],
                  "width_m": round(Wm, 1), "height_m": round(Hm, 1)},
        "layers": report,
        "nodes": [n["name"] for n in nodes],
        "notes": ["no vertex normals are written: renderers derive flat per-face normals from the triangle winding",
                  "one atlas page (sarabium_atlas.jpg, 759 KB) carries the building facades, the crossing deck and the sign boards",
                  "building walls are cut to one 4 m x 3 m atlas tile per cell; roofs use a flat concrete colour",
                  "street_props (parked vehicles, kiosk, tuk-tuk, poles, palms, people, road markings) keep per-vertex colour and are not textured",
                  "ground, road surface and street props carry COLOR_0; the textured nodes carry TEXCOORD_0 instead",
                  "collision rings are the building and prop footprints, in the separate collider and footprints files"],
    },
    "bounds": {
        "gltf": {"min": [round(float(v), 2) for v in GLO_MIN], "max": [round(float(v), 2) for v in GLO_MAX]},
        "frame_m": {"min": [0.0, 0.0], "max": [round(Wm, 1), round(Hm, 1)]},
    },
    "spawn": {"frame_m": [bx, by], "gltf": [round(bx, 2), 1.70, round(-by, 2)],
              "lat": 30.475691, "lon": 32.320594, "eye_m": 1.70,
              "bearing_deg": 55.2, "note": "the reference eye-level camera; north is -Z in the file"},
    "level_crossing": {"frame_m": [round(_cx, 1), round(_cy, 1)],
                       "gltf": [round(_cx, 1), 0.0, round(-_cy, 1)],
                       "game_xz": [round(_cx, 1), round(-_cy, 1)],
                       "note": "centre of the road/rail crossing, where the main road crosses the railway; the deck spans 12 m along the road and 10.4 m across it"},
    "collision": {"layers": ["ground", "road_surface", "kerb_and_shoulder", "buildings"],
                  "note": "build collision from those node meshes; the rest is decoration"},
}
# ---- per-building footprints, for circle-against-polygon collision -----------------
_BLD = []
try:
    _BLD = json.load(open(D + 'buildings_fx.json'))
except Exception as _e:
    print('no buildings_fx.json, footprints omitted:', _e, flush=True)
_fp = []
try:
    from shapely.geometry import Polygon as _PG
except Exception:
    _PG = None
for _i, _b in enumerate(_BLD):
    _r = _b["ring"]
    if len(_r) < 3: continue
    _pg = _PG(_r) if _PG else None
    _fp.append({
        "id": "b%04d" % _i,
        "ring_m": [[round(float(x), 3), round(float(y), 3)] for x, y in _r],
        "ring_gltf_xz": [[round(float(x), 3), round(float(-y), 3)] for x, y in _r],
        "area_m2": round(float(_pg.area), 2) if _pg else None,
        "valid": bool(_pg.is_valid) if _pg else None,
        "height_m": round(float(_b["h"]), 2),
        "centroid_m": [round(float(sum(x for x, _ in _r) / len(_r)), 3),
                       round(float(sum(y for _, y in _r) / len(_r)), 3)],
    })
side["footprints"] = {
    "count": len(_fp),
    "frame": "ring_m is frame metres (x east, y north), the same frame the glb geometry is built in",
    "gltf_use": "ring_gltf_xz is [X, Z] as written in the glb: X = frame x, Z = -frame y. Collision is 2D on the XZ plane; ignore Y.",
    "source": "buildings_fx.json, written by build_fx3d.py from the same polygons and heights the walls are extruded from, so each ring is the wall base of the building in the glb",
    "one_ring_per_building": True,
    "holes": "none; every footprint is a single simple outer ring",
    "files": {"colliders": "sarabium_web_colliders.json",
              "rings_with_ids": "sarabium_web_footprints.json"},
    "order": "entries 0..N-1 of the colliders file are building id b%04d; any trailing entries are vehicle props p%04d (kind prop_vehicle)",
}
# the collider wants exactly this shape: [{poly: [x0,y0,x1,y1,...], h}] in glTF metres (X,Z)
_coll = [{"poly": [round(float(c), 3) for xy in b["ring_gltf_xz"] for c in xy],
          "h": round(float(b["height_m"]), 2)} for b in _fp]
# vehicle props carry their own rings, appended after the buildings so building ids do not move
_PRP = []
try:
    _PRP = json.load(open(D + 'props_fx.json'))
except Exception as _e:
    print('no props_fx.json, prop colliders omitted:', _e, flush=True)
for _i, _p in enumerate(_PRP):
    _r = _p["ring"]
    if len(_r) < 3: continue
    _fp.append({"id": "p%04d" % _i, "kind": "prop_vehicle",
                "ring_m": [[round(float(x), 3), round(float(y), 3)] for x, y in _r],
                "ring_gltf_xz": [[round(float(x), 3), round(float(-y), 3)] for x, y in _r],
                "area_m2": round(abs((_r[1][0]-_r[0][0])*(_r[2][1]-_r[1][1])-(_r[2][0]-_r[1][0])*(_r[1][1]-_r[0][1])), 2),
                "valid": True, "height_m": round(float(_p["h"]), 2),
                "centroid_m": [round(sum(x for x, _ in _r)/len(_r), 3), round(sum(y for _, y in _r)/len(_r), 3)]})
    _coll.append({"poly": [round(float(c), 3) for xy in _r for c in (xy[0], -xy[1])], "h": round(float(_p["h"]), 2)})
print('prop colliders', len(_PRP), flush=True)
json.dump(_coll, open(OUT + 'sarabium_web_colliders.json', 'w'), separators=(',', ':'))
print('wrote colliders', len(_coll), flush=True)
json.dump({"count": len(_fp),
           "frame": "ring_m is frame metres (x east, y north); ring_gltf_xz is [X, Z] in the glb: X = frame x, Z = -frame y",
           "buildings": _fp}, open(OUT + 'sarabium_web_footprints.json', 'w'), indent=1)
print('wrote footprints', len(_fp), flush=True)
json.dump(side, open(OUT + 'sarabium_web.json', 'w'), indent=1)
# per-vehicle rows for the game's parked-car colliders, next to the glb
try:
    import shutil as _sh
    _sh.copyfile(D + 'parked_vehicles.json', OUT + 'parked_vehicles.json')
    print('wrote parked_vehicles.json', OUT + 'parked_vehicles.json',
          len(json.load(open(OUT + 'parked_vehicles.json'))), 'rows', flush=True)
except Exception as _e:
    print('no parked_vehicles.json:', _e, flush=True)
print('wrote sidecar', OUT + 'sarabium_web.json', flush=True)

if __import__('os').environ.get('GFTILE') == '1':
    print('tile family by storey:', _GFSTAT, flush=True)
