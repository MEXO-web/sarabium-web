"""Props against the carriageway.

asphalt = each OSM way buffered to its full nominal half width: touching it is fine,
          that is where kerbside parking and stalls belong.
lane    = the same way buffered to (half width - 2.5 m parking strip, floor 1.6 m):
          the driving surface. No prop footprint may touch it.
With NUDGE=1 the offenders are moved out along the shortest clear translation and the
new frame coordinates are printed so the placement in build_fx3d.py can be corrected.
"""
import json, math, os, sys, xml.etree.ElementTree as ET
import numpy as np
from shapely.geometry import LineString, Polygon, Point
from shapely.ops import unary_union
from shapely.affinity import translate
D = os.environ.get('SARABIUM_DIR') or (os.path.dirname(os.path.abspath(__file__)) + '/')
f = json.load(open(D + 'frame_fx.json'))
MX = 111320*math.cos(math.radians((f['N']+f['S'])/2)); MY = 110574
def m(lat, lon): return ((lon-f['W'])*MX, (lat-f['S'])*MY)
CX, CY = m(30.47593, 32.32099)
RW = {'secondary':12.0,'tertiary':10.0,'primary':12.0,'trunk':12.0,
      'residential':9.0,'unclassified':6.5,'service':4.5,'track':4.0}
root = ET.parse(D + 'osm_2km.osm').getroot()
nodes = {n.get('id'): (float(n.get('lat')), float(n.get('lon'))) for n in root.findall('node')}
asp, lan = [], []
for w in root.findall('way'):
    tags = {g.get('k'): g.get('v') for g in w.findall('tag')}
    hw = tags.get('highway')
    if hw not in RW: continue
    nds = [nodes[x.get('ref')] for x in w.findall('nd') if x.get('ref') in nodes]
    if len(nds) < 2: continue
    P = [m(*q) for q in nds]
    near = min(math.hypot(x-CX, y-CY) for x, y in P)
    if near > 240.0: continue
    wd = RW[hw]
    if near < 8.0 and hw in ('secondary','tertiary','primary','trunk'): wd = 14.0
    ls = LineString(P)
    asp.append(ls.buffer(wd/2.0, cap_style=2))
    lan.append(ls.buffer(max(1.6, wd/2.0-2.5), cap_style=2))
asphalt = unary_union(asp); lane = unary_union(lan)
props = json.load(open(D + 'props_fx.json'))
nudge = os.environ.get('NUDGE') == '1'
onlane = []; onasp = []
for i, p in enumerate(props):
    pg = Polygon(p['ring']); k = p.get('kind','?')
    ovl = pg.intersection(lane).area
    if ovl > 0.05: onlane.append((i, k, round(ovl, 2)))
    ova = pg.intersection(asphalt).area
    if ova > 0.05: onasp.append((i, k, round(ova, 2)))
    if nudge and ovl > 0.05:
        best = None
        for ang in range(0, 360, 10):
            dx, dy = math.cos(math.radians(ang)), math.sin(math.radians(ang))
            for step in np.arange(0.25, 14.01, 0.25):
                q = translate(pg, dx*step, dy*step)
                if q.intersection(lane).area <= 0.05:
                    if best is None or step < best[0]: best = (step, dx, dy)
                    break
        if best:
            c = pg.centroid; nx, ny = c.x+best[1]*best[0], c.y+best[2]*best[0]
            print('NUDGE %d %-12s move %5.2f m -> frame (%.1f, %.1f)' % (i, k, best[0], nx, ny))
        else:
            print('NUDGE %d %-12s no clear direction within 14 m' % (i, k))
from collections import Counter
print('props placed:', len(props), dict(Counter(p.get('kind','?') for p in props)))
print('on the driving lane (>0.05 m2):', len(onlane), onlane)
print('touching asphalt (kerbside, expected for parking):', len(onasp), onasp)
