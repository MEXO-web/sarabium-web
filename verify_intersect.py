"""Re-run the carriageway intersection on the exported footprint set."""
import json, math, xml.etree.ElementTree as ET
from shapely.geometry import LineString, Polygon
from shapely.ops import unary_union

D = '/downloads/sarabium/'
W = '/downloads/sarabium_web/'
f = json.load(open(D + 'frame_fx.json'))
MX = 111320 * math.cos(math.radians((f['N'] + f['S']) / 2)); MY = 110574
def m(lat, lon): return ((lon - f['W']) * MX, (lat - f['S']) * MY)
CX, CY = m(30.47593, 32.32099)
RW = {'secondary': 12.0, 'tertiary': 10.0, 'primary': 12.0, 'trunk': 12.0,
      'residential': 9.0, 'unclassified': 6.5, 'service': 4.5, 'track': 4.0}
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
    near = min(math.hypot(x - CX, y - CY) for x, y in P)
    if near > 240: continue
    wd = RW[hw]
    if near < 8.0 and hw in ('secondary', 'tertiary', 'primary', 'trunk'): wd = 14.0
    ribbons.append(LineString(P).buffer(wd / 2.0 + 0.35, cap_style=2))
corr = unary_union(ribbons)
fp = json.load(open(W + 'sarabium_web_footprints.json'))
bld = [b for b in fp['buildings'] if b['id'].startswith('b')]
props = [b for b in fp['buildings'] if b['id'].startswith('p')]
def count(items, thr):
    n = 0; deep = 0
    for b in items:
        a = Polygon(b['ring_m']).intersection(corr).area
        if a > thr: n += 1
        if a > 2.0: deep += 1
    return n, deep
n1, d1 = count(bld, 0.5)
print('exported buildings', len(bld), 'props', len(props))
print('building footprints overlapping the carriageway by >0.5 m2:', n1, '(deeper than 2 m2:', d1, ')')
print('prop footprints overlapping by >0.5 m2:', count(props, 0.5)[0])
