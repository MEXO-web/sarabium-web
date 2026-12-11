import json, math
import numpy as np
from PIL import Image, ImageDraw
import xml.etree.ElementTree as ET

import os as _os
D = _os.environ.get('SARABIUM_DIR') or (_os.path.dirname(_os.path.abspath(__file__)) + '/')
f = json.load(open(D+'frame_fx.json'))
MX = 111320*math.cos(math.radians((f['N']+f['S'])/2)); MY = 110574
MPP = 0.2573
def m(lat, lon): return ((lon-f['W'])*MX, (lat-f['S'])*MY)

im = Image.open(D+'frame_fx_z19.jpg').convert('RGB')
FULLW, FULLH = im.size
DS = 2; pp = MPP*DS; GW, GH = FULLW//DS, FULLH//DS
a = np.asarray(im.resize((GW, GH), Image.BILINEAR), dtype=np.float32)/255.0
def px(x, y): return (x/pp, GH-y/pp)

bright = a.mean(2); mx = a.max(2); mn = a.min(2); sat = (mx-mn)/(mx+1e-4)
asph = (bright < 0.42) & (sat < 0.22)

t = ET.parse(D+'osm_2km.osm'); root = t.getroot()
nodes = {n.get('id'): (float(n.get('lat')), float(n.get('lon'))) for n in root.findall('node')}
cx, cy = m(30.47593, 32.32099)
bx, by = m(30.47610, 32.32144)

cands = []
for w in root.findall('way'):
    tags = {g.get('k'): g.get('v') for g in w.findall('tag')}
    hw = tags.get('highway')
    if hw not in ('secondary', 'tertiary', 'primary', 'trunk', 'residential', 'unclassified'):
        continue
    nds = [nodes[x.get('ref')] for x in w.findall('nd') if x.get('ref') in nodes]
    if len(nds) < 2: continue
    P = [m(*q) for q in nds]
    d = min(math.hypot(x-cx, y-cy) for x, y in P)
    cands.append((d, hw, P, tags.get('name', '')))
cands.sort(key=lambda z: z[0])
print("roads nearest the crossing:")
for d, hw, P, nm in cands[:5]:
    print("  %.1f m  %-12s %s" % (d, hw, nm))

d0, hw0, P0, nm0 = cands[0]
# walk the road, measure asphalt width across it
widths = []
for i in range(6, len(P0)-6, 2):
    p = np.array(P0[i]); q = np.array(P0[i+2]); d = q-p
    if np.linalg.norm(d) < 1e-6: continue
    d /= np.linalg.norm(d); n = np.array([-d[1], d[0]])
    row = []
    for s in np.arange(-14, 14.01, 0.25):
        X, Y = p+n*s
        c_, r_ = int(X/pp), int(GH-Y/pp)
        if 0 <= r_ < GH and 0 <= c_ < GW: row.append(asph[r_, c_])
        else: row.append(False)
    row = np.array(row)
    # longest run of asphalt containing the centre
    mid = len(row)//2
    if not row[mid]:
        idx = np.flatnonzero(row)
        if idx.size == 0: continue
        mid = idx[np.argmin(abs(idx-len(row)//2))]
    lo = mid
    while lo > 0 and row[lo-1]: lo -= 1
    hi = mid
    while hi < len(row)-1 and row[hi+1]: hi += 1
    widths.append((hi-lo+1)*0.25)
widths = np.array(widths)
print("road %s: %d stations, asphalt width median %.1f m  p25 %.1f  p75 %.1f" %
      (nm0 or hw0, len(widths), np.median(widths), np.percentile(widths, 25), np.percentile(widths, 75)))
