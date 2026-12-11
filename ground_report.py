import json, struct
from collections import Counter
import numpy as np

for f in ('/downloads/sarabium_web/sarabium_web.glb', '/downloads/sarabium_export/sarabium_block.glb'):
    d = open(f, 'rb').read()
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
    print('===', f.split('/')[-1], len(d), 'bytes')
    print('  nodes:', [n.get('name') for n in J['nodes']])
    for node in J['nodes']:
        if node.get('name') != 'ground': continue
        p = J['meshes'][node['mesh']]['primitives'][0]
        pos = acc(p['attributes']['POSITION']).astype(np.float64)
        idx = acc(p['indices']).astype(np.int64).reshape(-1, 3)
        t = pos[idx]
        a = 0.5 * np.abs(np.cross(t[:, 1] - t[:, 0], t[:, 2] - t[:, 0]))
        print('  ground: %d tris, %.0f m2 = %.1f%% of 4,000,000 m2, Y %.3f..%.3f' % (
            len(t), a.sum(), 100 * a.sum() / 4e6, pos[:, 1].min(), pos[:, 1].max()))
        if 'COLOR_0' in p['attributes']:
            c = acc(p['attributes']['COLOR_0'])
            cc = Counter(map(tuple, (c[:, :3] // 4 * 4).tolist()))
            print('  ground colours (quantised, count):', cc.most_common(4))
