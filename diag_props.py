import json, math, os, xml.etree.ElementTree as ET
from shapely.geometry import LineString, Polygon
D = '/downloads/sarabium/'
f = json.load(open(D + 'frame_fx.json'))
MX = 111320*math.cos(math.radians((f['N'] + f['S']) / 2)); MY = 110574
def m(lat, lon): return ((lon - f['W']) * MX, (lat - f['S']) * MY)
root = ET.parse(D + 'osm_2km.osm').getroot()
nodes = {n.get('id'): (float(n.get('lat')), float(n.get('lon'))) for n in root.findall('node')}
RW = {'secondary': 12.0, 'tertiary': 10.0, 'primary': 12.0, 'trunk': 12.0,
      'residential': 9.0, 'unclassified': 6.5, 'service': 4.5, 'track': 4.0}
CX, CY = m(30.47593, 32.32099)
ways = []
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
    ways.append((LineString(P), wd, hw, tags.get('name', '')))
props = json.load(open(D + 'props_fx.json'))
for i in (0, 7):
    pg = Polygon(props[i]['ring']); c = pg.centroid
    print('--- prop', i, props[i]['kind'], 'centroid %.1f %.1f' % (c.x, c.y))
    for ls, wd, hw, nm in ways:
        d = ls.distance(c)
        if d < wd / 2.0 + 3.0:
            lh = max(1.6, wd / 2.0 - 2.5)
            print('   way %-12s w=%4.1f name=%-22s centre-dist %5.2f lane-half %.2f overlap %.2f' % (
                hw, wd, nm, d, lh, pg.intersection(ls.buffer(lh, cap_style=2)).area))
