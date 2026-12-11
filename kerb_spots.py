"""Find kerbside parking spots along the main road: clear of the driving lane, on the asphalt."""
import json, math, xml.etree.ElementTree as ET
import numpy as np
from shapely.geometry import LineString, Polygon
from shapely.ops import unary_union

D = '/downloads/sarabium/'
f = json.load(open(D + 'frame_fx.json'))
MX = 111320 * math.cos(math.radians((f['N'] + f['S']) / 2)); MY = 110574
def m(lat, lon): return ((lon - f['W']) * MX, (lat - f['S']) * MY)
root = ET.parse(D + 'osm_2km.osm').getroot()
nodes = {n.get('id'): (float(n.get('lat')), float(n.get('lon'))) for n in root.findall('node')}
RW = {'secondary': 12.0, 'tertiary': 10.0, 'primary': 12.0, 'trunk': 12.0,
      'residential': 9.0, 'unclassified': 6.5, 'service': 4.5, 'track': 4.0}
CX, CY = m(30.47593, 32.32099)
asp, lan = [], []
for w in root.findall('way'):
    tags = {g.get('k'): g.get('v') for g in w.findall('tag')}
    hw = tags.get('highway')
    if hw not in RW: continue
    nds = [nodes[x.get('ref')] for x in w.findall('nd') if x.get('ref') in nodes]
    if len(nds) < 2: continue
    P = [m(*q) for q in nds]
    near = min(math.hypot(x - CX, y - CY) for x, y in P)
    if near > 240: continue
    wd = RW[hw]
    if near < 8.0 and hw in ('secondary', 'tertiary', 'primary', 'trunk'): wd = 14.0
    ls = LineString(P)
    asp.append(ls.buffer(wd / 2.0, cap_style=2))
    lan.append(ls.buffer(max(1.6, wd / 2.0 - 2.5), cap_style=2))
asphalt = unary_union(asp); lane = unary_union(lan)
_C = np.array([1000.0, 1000.0]); _rd = np.array([0.749, 0.663]); _rn = np.array([-0.663, 0.749])
_rot = math.atan2(_rd[1], _rd[0])
def ring(s, t, L, W, rot):
    c = _C + _rd * s + _rn * t
    ca, sa = math.cos(rot), math.sin(rot)
    return Polygon([[c[0] + (ux * L / 2) * ca - (uy * W / 2) * sa,
                     c[1] + (ux * L / 2) * sa + (uy * W / 2) * ca]
                    for ux, uy in ((-1, -1), (1, -1), (1, 1), (-1, 1))])
taken = []
spots = []
for s in np.arange(-95.0, 125.01, 1.0):
    for t in (5.6, -5.6, 6.3, -6.3):
        L, W = 4.4, 1.85
        pg = ring(s, t, L, W, _rot)
        if pg.intersection(lane).area > 0.05: continue
        if pg.intersection(asphalt).area < 0.5: continue
        if any(pg.distance(q) < 6.0 for q in taken): continue
        taken.append(pg)
        spots.append((round(float(s), 1), round(float(t), 1), round(float(pg.intersection(asphalt).area), 2)))
        break
print('clear kerbside spots:', len(spots))
print('SPOTS =', spots)
