"""Fill the ring around the detailed block with map-style plots.

The block's own street was cut out of the map, which left a 140 x 50 m rectangle whose
surroundings are the emptiest part of the district: frontages start 8 to 66 m off the
rectangle edge where the rest of the map has them 0 to 10 m apart. This writes new
footprints into polys_x_m.json and heights into h_fx.npy so the ordinary build pipeline
extrudes them as walls, facades, roofs and colliders, exactly like every other building.

Two things it must never do: put a plot on a carriageway, or put one on top of a building
that is already there. Both are checked before a plot is kept.

Idempotent: injected plots are recorded in ring_fill.json and removed before re-injection,
so running it twice does not double the buildings.
"""
import json, math, os, sys
import numpy as np
from shapely.geometry import Polygon, LineString, Point
from shapely.strtree import STRtree
import xml.etree.ElementTree as ET

D = os.path.dirname(os.path.abspath(__file__)) + '/'
BLOCK = (405.60, 1089.50)
HX, HY = 70.155, 25.10          # block rectangle half extents
BR = math.radians(27.390)       # block bearing, and the district grid it sits on
CLEAR_BLD = 1.2                 # metres of air between a new plot and an existing ring
CLEAR_ROAD = 6.0                # metres between a new plot and a carriageway edge
INNER = 7.0                     # start this far off the rectangle edge
OUTER = 78.0                    # and stop here
MARK = D + 'ring_fill.json'

f = json.load(open(D + 'frame_fx.json'))
S, N, Wl, El = f['S'], f['N'], f['W'], f['E']
MX = 111320 * math.cos(math.radians((N + S) / 2)); MY = 110574
Wm = (El - Wl) * MX; Hm = (N - S) * MY


def m(lat, lon):
    return ((lon - Wl) * MX, (lat - S) * MY)


def tolocal(p):
    x, y = p[0] - BLOCK[0], p[1] - BLOCK[1]
    return (x * math.cos(BR) + y * math.sin(BR), -x * math.sin(BR) + y * math.cos(BR))


def toworld(p):
    x, y = p
    return (BLOCK[0] + x * math.cos(BR) - y * math.sin(BR),
            BLOCK[1] + x * math.sin(BR) + y * math.cos(BR))


# ---- carriageway buffers, from the same OSM parse the build uses ---------------------
RW = {'secondary': 12.0, 'tertiary': 10.0, 'primary': 12.0, 'trunk': 12.0,
      'residential': 9.0, 'unclassified': 6.5, 'service': 4.5, 'track': 4.0}
root = ET.parse(D + 'osm_2km.osm').getroot()
nodes = {n.get('id'): (float(n.get('lat')), float(n.get('lon'))) for n in root.findall('node')}
road_buf = []
for w in root.findall('way'):
    tags = {tg.get('k'): tg.get('v') for tg in w.findall('tag')}
    hw = tags.get('highway')
    if hw not in RW:
        continue
    pts = [m(*nodes[x.get('ref')]) for x in w.findall('nd') if x.get('ref') in nodes]
    if len(pts) < 2:
        continue
    road_buf.append(LineString(pts).buffer(RW[hw] / 2.0 + CLEAR_ROAD))
road_tree = STRtree(road_buf)
print('road buffers', len(road_buf), flush=True)

# ---- existing buildings ------------------------------------------------------------
polys = json.load(open(D + 'polys_x_m.json'))
hs = np.load(D + 'h_fx.npy')
assert len(polys) == len(hs), (len(polys), len(hs))

# drop a previous injection so this is safe to re-run
if os.path.exists(MARK):
    old = set(tuple(round(c, 2) for c in r['c']) for r in json.load(open(MARK)))
    keep = [(p, float(h)) for p, h in zip(polys, hs)
            if tuple(round(c, 2) for c in
                     (sum(q[0] for q in p) / len(p), sum(q[1] for q in p) / len(p))) not in old]
    print('removed previous injection:', len(polys) - len(keep), flush=True)
    polys = [p for p, h in keep]; hs = np.array([h for p, h in keep])
    os.remove(MARK)

rings = [Polygon(p) for p in polys if len(p) >= 3]
rings = [r for r in rings if r.is_valid and r.area > 1.0]
btree = STRtree(rings)

# district height: the storeys of the buildings already within 150 m of the block
near_h = [float(h) for p, h in zip(polys, hs)
          if math.hypot(sum(q[0] for q in p) / len(p) - BLOCK[0],
                        sum(q[1] for q in p) / len(p) - BLOCK[1]) < 150.0]
BASE_H = float(np.median(near_h)) if near_h else 9.0
print('district median height %.1f m from %d buildings' % (BASE_H, len(near_h)), flush=True)

# ---- candidate plots on the district grid ------------------------------------------
# Real frontages are not one plot size. Three shapes, drawn by plot position so the run is
# reproducible: a plain rectangle, one with a chamfered street corner, and an L with a
# back extension. Depth 11 to 16 m, width 9 to 19 m, which is the rhythm of the district.
def plot(cx, cy, w, d, kind):
    hw, hd = w / 2.0, d / 2.0
    if kind == 0:
        q = [(-hw, -hd), (hw, -hd), (hw, hd), (-hw, hd)]
    elif kind == 1:
        c = min(w, d) * 0.30
        q = [(-hw + c, -hd), (hw, -hd), (hw, hd), (-hw, hd), (-hw, -hd + c)]
    else:
        q = [(-hw, -hd), (hw, -hd), (hw, hd), (0.15 * hw, hd),
             (0.15 * hw, hd * 0.15), (-hw, hd * 0.15)]
    return [toworld((cx + a, cy + b)) for a, b in q]


def fits(poly):
    if not poly.is_valid or poly.area < 40.0:
        return False
    b = poly.bounds
    if b[0] < 8 or b[1] < 8 or b[2] > Wm - 8 or b[3] > Hm - 8:
        return False
    for k in btree.query(poly.buffer(CLEAR_BLD)):
        if poly.buffer(CLEAR_BLD).intersects(rings[k]):
            return False
    for k in road_tree.query(poly.buffer(0.1)):
        if poly.intersects(road_buf[k]):
            return False
    return True


new = []
# march along the block's own street axis in both directions, then along the two side
# streets, so the new frontages face the block across the road instead of ringing it at
# random. Local frame: u along the street, v across it.
u = -HX - INNER
step = 0
while u > -OUTER:
    for side in (-1, 1):
        v = side * (HY + 13.0)
        if abs(u) < HX + 2.0:
            pass
        w = 11.0 + (step * 3.7) % 8.0
        d = 12.0 + (step * 5.1) % 5.0
        hgt = BASE_H * (0.85 + 0.30 * (((step * 7) % 5) / 4.0))
        p = plot(u, v, w, d, step % 3)
        poly = Polygon(p)
        if fits(poly):
            new.append((p, round(float(hgt), 2)))
    u -= 13.0
    step += 1
u = HX + INNER
while u < OUTER:
    for side in (-1, 1):
        v = side * (HY + 13.0)
        w = 11.0 + (step * 3.7) % 8.0
        d = 12.0 + (step * 5.1) % 5.0
        hgt = BASE_H * (0.85 + 0.30 * (((step * 7) % 5) / 4.0))
        p = plot(u, v, w, d, step % 3)
        poly = Polygon(p)
        if fits(poly):
            new.append((p, round(float(hgt), 2)))
    u += 13.0
    step += 1
# the two ends, facing down the street
for su in (-1, 1):
    for off in (-16.0, 0.0, 16.0):
        p = plot(su * (HX + 14.0), off, 14.0, 12.0, 2)
        poly = Polygon(p)
        if fits(poly):
            new.append((p, round(float(BASE_H * 0.95), 2)))

print('ring plots accepted', len(new), flush=True)
if not new:
    print('nothing accepted; leaving the map untouched', flush=True)
    sys.exit(0)

polys = polys + [[[round(float(a), 3), round(float(b), 3)] for a, b in p] for p, h in new]
hs = np.concatenate([hs, np.array([h for p, h in new])])
json.dump(polys, open(D + 'polys_x_m.json', 'w'))
np.save(D + 'h_fx.npy', hs)
json.dump([{'c': [round(sum(q[0] for q in p) / len(p), 2), round(sum(q[1] for q in p) / len(p), 2)],
            'h': h} for p, h in new], open(MARK, 'w'))
print('polys now %d, heights %d, wrote %s' % (len(polys), len(hs), MARK), flush=True)
