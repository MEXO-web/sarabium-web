"""Find stray oversized objects inside the street_props node of the exported glb."""
import json, struct
import numpy as np

d = open('/downloads/sarabium_web/sarabium_web.glb', 'rb').read()
jl = struct.unpack('<I', d[12:16])[0]
J = json.loads(d[20:20 + jl]); off = 20 + jl
blen = struct.unpack('<I', d[off:off + 4])[0]; BIN = d[off + 8:off + 8 + blen]
def acc(i):
    a = J['accessors'][i]; bv = J['bufferViews'][a['bufferView']]
    n = {'SCALAR': 1, 'VEC2': 2, 'VEC3': 3, 'VEC4': 4}[a['type']]
    dt = {5121: np.uint8, 5123: np.uint16, 5125: np.uint32, 5126: np.float32}[a['componentType']]
    st = bv.get('byteOffset', 0) + a.get('byteOffset', 0)
    arr = np.frombuffer(BIN, dtype=dt, count=a['count'] * n, offset=st)
    return arr.reshape(a['count'], n) if n > 1 else arr

for node in J['nodes']:
    if node.get('name') != 'street_props': continue
    m = J['meshes'][node['mesh']]
    print('street_props prims', len(m['primitives']))
    for pi, p in enumerate(m['primitives']):
        pos = acc(p['attributes']['POSITION']).astype(np.float64)
        idx = acc(p['indices']).astype(np.int64).reshape(-1, 3) if 'indices' in p else np.arange(len(pos)).reshape(-1, 3)
        # group triangles into objects by bounding-box clustering: simple union-find on shared vertices
        parent = np.arange(len(pos))
        def find(a):
            while parent[a] != a:
                parent[a] = parent[parent[a]]; a = parent[a]
            return a
        def uni(a, b):
            ra, rb = find(a), find(b)
            if ra != rb: parent[rb] = ra
        for t in idx:
            uni(t[0], t[1]); uni(t[1], t[2])
        roots = np.array([find(t[0]) for t in idx])
        objs = {}
        for k, r in enumerate(roots):
            objs.setdefault(int(r), []).append(k)
        print('  prim %d: %d tris in %d objects' % (pi, len(idx), len(objs)))
        big = []
        for r, ks in objs.items():
            t = pos[idx[ks]]
            lo = t.reshape(-1, 3).min(0); hi = t.reshape(-1, 3).max(0)
            ext = hi - lo
            if ext.max() > 40.0:
                col = acc(p['attributes']['COLOR_0'])[idx[ks][0][0]][:3] if 'COLOR_0' in p['attributes'] else None
                big.append((round(float(ext[0]), 1), round(float(ext[1]), 1), round(float(ext[2]), 1),
                            [round(float(v), 1) for v in lo], [round(float(v), 1) for v in hi],
                            len(t), col))
        big.sort(key=lambda r: -max(r[0], r[2]))
        print('  objects with an extent over 40 m:', len(big))
        for b in big[:8]:
            print('    extent x %.1f y %.1f z %.1f  from %s to %s  tris %d  colour %s' % (
                b[0], b[1], b[2], b[3], b[4], b[5], b[6]))
