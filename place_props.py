"""Find clear placements for the street props.

Rules
  vehicle : must not touch the driving lane, may sit on the asphalt (kerbside parking)
  other   : must not touch asphalt at all
Prints the nearest legal (s,t) on the main road axis for each prop, in the frame
coordinates build_fx3d.py uses, so the placement lines can be corrected.
"""
import json, math, xml.etree.ElementTree as ET
import numpy as np
from shapely.geometry import LineString, Polygon
from shapely.ops import unary_union
from shapely.affinity import translate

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

# the main road frame: centre and axis as build_fx3d.py has it
_C = np.array([1000.0, 1000.0]); _rd = np.array([0.749, 0.663]); _rn = np.array([-0.663, 0.749])
def ring(s, t, L, W, rot):
    c = _C + _rd * s + _rn * t
    ca, sa = math.cos(rot), math.sin(rot)
    return Polygon([[c[0] + (ux * L / 2) * ca - (uy * W / 2) * sa,
                     c[1] + (ux * L / 2) * sa + (uy * W / 2) * ca]
                    for ux, uy in ((-1, -1), (1, -1), (1, 1), (-1, 1))])

_rot = math.atan2(_rd[1], _rd[0])
PROPS = [
    ('van',        -17.0, -5.5, 4.9, 1.85, _rot,          'vehicle'),
    ('dark car',   -23.0, -5.5, 4.4, 1.85, _rot,          'vehicle'),
    ('red car',     14.0,  5.2, 4.4, 1.85, _rot + math.pi, 'vehicle'),
    ('car A',      -44.0,  7.8, 4.2, 1.75, _rot + math.pi, 'vehicle'),
    ('car B',       38.0, -7.8, 4.2, 1.75, _rot + math.pi, 'vehicle'),
    ('car C',       88.0,  7.9, 4.2, 1.75, _rot + math.pi, 'vehicle'),
    ('kiosk',      -66.0, -10.6, 1.8, 2.2, _rot,          'other'),
    ('tuktuk',      -8.0,  8.4, 2.3, 1.35, _rot,          'other'),
]
for name, s0, t0, L, W, rot, kind in PROPS:
    best = None
    for s in np.arange(s0 - 40, s0 + 40.01, 1.0):
        for t in np.arange(-13.0, 13.01, 0.25):
            if abs(t) < 4.4: continue          # never in the lane, by construction
            pg = ring(s, t, L, W, rot)
            if pg.intersection(lane).area > 0.05: continue
            ova = pg.intersection(asphalt).area
            if kind == 'other' and ova > 0.05: continue
            if kind == 'vehicle' and ova < 0.5: continue   # parked on the tarmac edge
            d = math.hypot(s - s0, t - t0)
            if best is None or d < best[0]: best = (d, s, t, ova)
    if best:
        print('%-9s %-8s (%6.1f,%6.1f) -> (%6.1f,%6.1f)  shift %4.1f m  asphalt %5.2f m2'
              % (name, kind, s0, t0, best[1], best[2], best[0], best[3]))
    else:
        print('%-9s %-8s no clear spot found' % (name, kind))
