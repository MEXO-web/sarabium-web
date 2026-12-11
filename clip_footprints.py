"""Pull every building footprint off the carriageway before anything is extruded."""
import json, math, os, shutil, xml.etree.ElementTree as ET
import numpy as np
from shapely.geometry import LineString, Polygon
from shapely.ops import unary_union

D = os.environ.get('SARABIUM_DIR') or (os.path.dirname(os.path.abspath(__file__)) + '/')
MARGIN = float(os.environ.get('KERB_MARGIN', '0.35'))
f = json.load(open(D + 'frame_fx.json'))
MX = 111320*math.cos(math.radians((f['N']+f['S'])/2)); MY = 110574
def m(lat, lon): return ((lon-f['W'])*MX, (lat-f['S'])*MY)
CX, CY = m(30.47593, 32.32099)
RW = {'secondary':12.0,'tertiary':10.0,'primary':12.0,'trunk':12.0,
      'residential':9.0,'unclassified':6.5,'service':4.5,'track':4.0}
root = ET.parse(D + 'osm_2km.osm').getroot()
nodes = {n.get('id'): (float(n.get('lat')), float(n.get('lon'))) for n in root.findall('node')}
ribbons = []
for w in root.findall('way'):
    tags = {g.get('k'): g.get('v') for g in w.findall('tag')}
    hw = tags.get('highway')
    if hw not in RW: continue
    nds = [nodes[x.get('ref')] for x in w.findall('nd') if x.get('ref') in nodes]
    if len(nds) < 2: continue
    P = [m(*q) for q in nds]
    near = min(math.hypot(x-CX, y-CY) for x, y in P)
    wd = RW[hw]
    if near < 8.0 and hw in ('secondary','tertiary','primary','trunk'): wd = 14.0
    ribbons.append(LineString(P).buffer(wd/2.0 + MARGIN, cap_style=2))
corr = unary_union(ribbons)
print('carriageway polygons', len(ribbons), flush=True)
P = json.load(open(D + 'polys_x_m.json'))
H = np.load(D + 'h_fx.npy')
if not os.path.exists(D + 'polys_x_m_orig.json'):
    shutil.copyfile(D + 'polys_x_m.json', D + 'polys_x_m_orig.json')
    np.save(D + 'h_fx_orig.npy', H)
out_p = []; out_h = []
clipped = dropped = 0; worst = 0.0
for i, ring in enumerate(P):
    pg = Polygon([(float(a), float(b)) for a, b in ring])
    if not pg.is_valid: pg = pg.buffer(0)
    if pg.is_empty: continue
    ov = pg.intersection(corr).area
    if ov > 1.0:
        clipped += 1; worst = max(worst, ov)
    rest = pg.difference(corr)
    if rest.is_empty: dropped += 1; continue
    parts = [rest] if rest.geom_type == 'Polygon' else list(rest.geoms)
    parts = [q for q in parts if q.area > 1.0]
    if not parts: dropped += 1; continue
    best = max(parts, key=lambda q: q.area)
    if best.area < 8.0: dropped += 1; continue
    out_p.append([[round(float(c[0]), 3), round(float(c[1]), 3)] for c in best.exterior.coords[:-1]])
    out_h.append(float(H[i]))
json.dump(out_p, open(D + 'polys_x_m.json', 'w'))
np.save(D + 'h_fx.npy', np.array(out_h, np.float32))
print('footprints: %d in, %d clipped off the carriageway, %d dropped, %d out' % (len(P), clipped, dropped, len(out_p)), flush=True)
print('largest single overlap removed: %.0f m2' % worst, flush=True)

if os.path.exists(D + 'roofs_auto.json'):
    R = json.load(open(D + 'roofs_auto.json'))
    if not os.path.exists(D + 'roofs_auto_orig.json'):
        shutil.copyfile(D + 'roofs_auto.json', D + 'roofs_auto_orig.json')
    out_r = []; rclip = rdrop = 0
    for ring in R:
        if len(ring) < 3: continue
        pg = Polygon([(float(a), float(b)) for a, b in ring])
        if not pg.is_valid: pg = pg.buffer(0)
        if pg.is_empty: rdrop += 1; continue
        if pg.intersection(corr).area > 1.0: rclip += 1
        rest = pg.difference(corr)
        if rest.is_empty: rdrop += 1; continue
        parts = [rest] if rest.geom_type == 'Polygon' else list(rest.geoms)
        parts = [q for q in parts if q.area > 1.0]
        if not parts: rdrop += 1; continue
        best = max(parts, key=lambda q: q.area)
        if best.area < 8.0: rdrop += 1; continue
        out_r.append([[round(float(c[0]), 3), round(float(c[1]), 3)] for c in best.exterior.coords[:-1]])
    json.dump(out_r, open(D + 'roofs_auto.json', 'w'))
    print('imagery roofs: %d in, %d clipped, %d dropped, %d out' % (len(R), rclip, rdrop, len(out_r)), flush=True)

