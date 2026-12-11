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
for nm in ('ground', 'road_surface'):
    node = [x for x in J['nodes'] if x.get('name') == nm][0]
    p = J['meshes'][node['mesh']]['primitives'][0]
    pos = acc(p['attributes']['POSITION']).astype(np.float64)
    idx = acc(p['indices']).astype(np.int64).reshape(-1, 3)
    t = pos[idx]
    a = 0.5 * np.abs(np.cross(t[:, 1] - t[:, 0], t[:, 2] - t[:, 0]))
    print('%-12s tris %6d  area %9.0f m2  = %.1f%% of the 4,000,000 m2 frame' % (nm, len(t), a.sum(), 100 * a.sum() / 4e6))
    if nm == 'ground':
        g = np.zeros((10, 10), bool); c = t.mean(axis=1)
        for q in c:
            g[min(9, int((-q[2]) // 200)), min(9, int(q[0] // 200))] = True
        print('  200 m cells with any ground triangle:', int(g.sum()), 'of 100')
        print('  coverage map (rows north to south):')
        for r in range(9, -1, -1):
            print('   ', ''.join('#' if g[r][k] else '.' for k in range(10)))
