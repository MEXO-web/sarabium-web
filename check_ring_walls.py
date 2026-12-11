"""For the rings check_bases flags, measure against a buffered ring instead of containment.

Walls of a building sit exactly ON its footprint ring, so a centroid-in-polygon test
throws them out and the ring looks like it has only a roof. This measures the lowest
geometry within `tol` metres of the ring boundary.
"""
import json, pickle, sys
import numpy as np
from shapely.geometry import Polygon, Point
from shapely.strtree import STRtree

TOL = float(sys.argv[1]) if len(sys.argv) > 1 else 0.5
T = pickle.load(open('tris_web.pkl', 'rb'))
bld = T.get('layers', T)
tri = []
for k in ('TXT',):
    v = bld.get(k) if isinstance(bld, dict) else None
    if v:
        tri += v
print('triangles scanned:', len(tri))

rings = []
for b in json.load(open('buildings_fx.json')):
    r = b['ring']
    if len(r) >= 3:
        rings.append((b.get('id') or b.get('bid') or b.get('name') or ('r%d'%len(rings)), float(b['h']), Polygon(r), r))
tree = STRtree([x[2] for x in rings])

low = {}
for t in tri:
    c = ((t[0][0]+t[1][0]+t[2][0])/3.0, (t[0][1]+t[1][1]+t[2][1])/3.0)
    z = min(t[0][2], t[1][2], t[2][2])
    p = Point(c)
    for i in tree.query(p.buffer(TOL)):
        if rings[i][2].buffer(TOL).contains(p):
            if z < low.get(i, 9e9):
                low[i] = z

flagged = [i for i in range(len(rings)) if low.get(i, 9e9) > 0.05]
print('rings with nothing within %.2f m of the ring reaching ground: %d' % (TOL, len(flagged)))
for i in flagged:
    b = rings[i]
    print('   ', b[0], 'h %.2f' % b[1], 'lowest %.2f' % low.get(i, -1), 'ring pts', len(b[3]))
