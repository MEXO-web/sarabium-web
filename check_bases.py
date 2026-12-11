"""Does every building and prop have its base at ground level, in the exported GLB?

Reads the glb itself, not the build pickles. For each triangle in the buildings and signs
primitives it finds the footprint ring that contains it and records the lowest Y it reaches
in that ring. Ground is a flat plane at Y=0 in this frame, so:
  min Y > +0.05  -> the object's lowest geometry hangs above the ground: floating
  min Y < -0.05  -> it starts below the ground: sunk
Also reports the ground primitive's own Y range, so "the ground is flat" is measured, not assumed.
"""
import json, struct, sys
import numpy as np
from shapely.geometry import Polygon, Point
from shapely.strtree import STRtree

W = '/downloads/sarabium_web/'
d = open(W + 'sarabium_web.glb', 'rb').read()
jlen = struct.unpack('<I', d[12:16])[0]
J = json.loads(d[20:20 + jlen])
off = 20 + jlen
blen, btype = struct.unpack('<II', d[off:off + 8])
BIN = d[off + 8: off + 8 + blen]

CT = {5120: np.int8, 5121: np.uint8, 5122: np.int16, 5123: np.uint16, 5125: np.uint32, 5126: np.float32}
NC = {'SCALAR': 1, 'VEC2': 2, 'VEC3': 3, 'VEC4': 4}

def acc(i):
    a = J['accessors'][i]
    bv = J['bufferViews'][a['bufferView']]
    n = NC[a['type']]; dt = np.dtype(CT[a['componentType']])
    start = bv.get('byteOffset', 0) + a.get('byteOffset', 0)
    arr = np.frombuffer(BIN, dtype=dt, count=a['count'] * n, offset=start)
    return arr.reshape(a['count'], n) if n > 1 else arr

names = [n.get('name', 'node%d' % i) for i, n in enumerate(J['nodes'])]
print('nodes:', names)
tri = {}
for ni, node in enumerate(J['nodes']):
    mesh = J['meshes'][node['mesh']]
    P = []
    for p in mesh['primitives']:
        pos = acc(p['attributes']['POSITION']).astype(np.float64)
        if 'indices' in p:
            idx = acc(p['indices']).astype(np.int64)
        else:
            idx = np.arange(len(pos))
        P.append((pos, idx))
    nm = names[ni]
    if nm == 'ground':
        allp = np.vstack([p for p, _ in P])
        print('ground Y range: %.3f .. %.3f' % (allp[:, 1].min(), allp[:, 1].max()))
    allt = []
    for pos, idx in P:
        for k in range(0, len(idx), 3):
            t = idx[k:k + 3]
            if len(t) < 3: break
            allt.append(pos[t])
    if allt:
        A = np.array(allt)                     # (ntri, 3, 3)
        tri[nm] = A
        print('%-18s tris %7d  Y %.3f .. %.3f' % (nm, len(A), A[:, :, 1].min(), A[:, :, 1].max()))

fp = json.load(open(W + 'sarabium_web_footprints.json'))['buildings']
rings = []
for b in fp:
    rings.append((b['id'], b.get('kind', 'building'), b['height_m'], Polygon(b['ring_m'])))
tree = STRtree([r[3] for r in rings])
low = {}
for nm in ('buildings', 'signs', 'street_props'):
    if nm not in tri: continue
    A = tri[nm]
    cx = A[:, :, 0].mean(axis=1)
    cz = A[:, :, 2].mean(axis=1)
    fy = -cz                                  # frame y
    my = A[:, :, 1].min(axis=1)
    for k in range(len(A)):
        p = Point(cx[k], fy[k])
        for ri in tree.query(p):
            if rings[ri][3].contains(p):
                cur = low.get(ri)
                if cur is None or my[k] < cur: low[ri] = float(my[k])
                break
float_b, sink_b, empty = [], [], []
for ri, (bid, kind, h, pg) in enumerate(rings):
    v = low.get(ri)
    if v is None:
        empty.append((bid, kind, round(h, 2), round(pg.centroid.x, 1), round(pg.centroid.y, 1)))
    elif v > 0.05:
        float_b.append((bid, kind, round(h, 2), round(v, 2), round(pg.centroid.x, 1), round(pg.centroid.y, 1)))
    elif v < -0.05:
        sink_b.append((bid, kind, round(h, 2), round(v, 2), round(pg.centroid.x, 1), round(pg.centroid.y, 1)))
print()
print('rings checked:', len(rings), 'with geometry:', len(low))
print('FLOATING (lowest geometry above ground by >0.05 m):', len(float_b))
for r in float_b[:40]: print('   ', r)
print('SUNK (starts below ground by >0.05 m):', len(sink_b))
for r in sink_b[:20]: print('   ', r)
print('no geometry at all:', len(empty))
for r in empty[:20]: print('   ', r)
