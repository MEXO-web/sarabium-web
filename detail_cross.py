import json, math, pickle, random, os
import numpy as np
from shapely.geometry import Point, LineString, Polygon
import xml.etree.ElementTree as ET

import os as _os
D = _os.environ.get('SARABIUM_DIR') or (_os.path.dirname(_os.path.abspath(__file__)) + '/')
f = json.load(open(D+'frame_fx.json'))
MX = 111320*math.cos(math.radians((f['N']+f['S'])/2)); MY = 110574
def m(lat, lon): return ((lon-f['W'])*MX, (lat-f['S'])*MY)
CX, CY = m(30.47593, 32.32099)

# --- the road through the crossing, as the "street" the facades face ---
t = ET.parse(D+'osm_2km.osm'); root = t.getroot()
nodes = {n.get('id'): (float(n.get('lat')), float(n.get('lon'))) for n in root.findall('node')}
best = None
for w in root.findall('way'):
    tags = {g.get('k'): g.get('v') for g in w.findall('tag')}
    if tags.get('highway') not in ('secondary', 'tertiary', 'primary', 'trunk'): continue
    nds = [nodes[x.get('ref')] for x in w.findall('nd') if x.get('ref') in nodes]
    if len(nds) < 2: continue
    P = [m(*q) for q in nds]
    d = min(math.hypot(x-CX, y-CY) for x, y in P)
    if best is None or d < best[0]: best = (d, P)
ST = LineString(best[1])
print("street line for facades: %d pts, nearest %.1f m, length %.0f m" % (len(best[1]), best[0], ST.length), flush=True)

# --- pull build_blk's detailed building generator in without running its block ---
src = open(D+'build_blk.py').read()
head = src[:src.index('# context massing')]
head = head.replace("B=json.load(open(D+'block_sel2.json')); P=B['polys']; hs=B['heights']",
                    "B={'polys':[],'heights':[],'street':[(0,0),(1,0)],'centre':(0,0)}; P=[]; hs=[]")
ns = {'__name__': 'blkmod', '__file__': D + 'build_blk.py'}
exec(head, ns)
ns['ST'] = ST
L = {}
ns['L'] = L

ALLP = json.load(open(D+'polys_x_m.json')); ALLH = np.load(D+'h_fx.npy')
R = 420.0
nb = 0
lods = {0: 0, 1: 0, 2: 0}
EYE = (961.7, 973.1)   # the v7_cross camera, frame metres
for i, ap in enumerate(ALLP):
    pg = Polygon([(float(a), float(b)) for a, b in ap])
    if not pg.is_valid: pg = pg.buffer(0)
    if pg.centroid.distance(Point(CX, CY)) > R: continue
    if pg.area < 12 or pg.area > 1500: continue
    _d = pg.centroid.distance(Point(EYE))
    _lod = 2 if _d < 85 else (1 if _d < 210 else 0)
    ns['bldg']([(float(a), float(b)) for a, b in ap], float(ALLH[i]), 9000+i, _lod)
    nb += 1; lods[_lod] += 1
print("detailed buildings near the crossing:", nb, "lod", lods, flush=True)
print("detail tris:", {k: len(v) for k, v in sorted(L.items())}, flush=True)

# --- merge into the frame model, dropping the sort bias the frame renderer does not read ---
FL = pickle.load(open(D+'tris_fx.pkl', 'rb'))
added = 0
for k, v in L.items():
    tgt = FL.setdefault(k, [])
    for tri_ in v:
        if len(tri_) == 5:
            p0, p1, p2, c, b = tri_
        else:
            p0, p1, p2, c = tri_
        tgt.append((p0, p1, p2, c)); added += 1
FL['TEX'] = ns.get('TEXQ', [])
print("textured sign boards:", len(FL['TEX']), flush=True)
pickle.dump(FL, open(D+'tris_fx.pkl', 'wb'))
print("added", added, "tris; total", sum(len(v) for v in FL.values()), flush=True)
