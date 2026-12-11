"""What does the ground mesh actually cover? Rasterise it at 5 m and check the edge rows."""
import json, struct
import numpy as np

RES = 5.0
N = int(2000 / RES)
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

node = [x for x in J['nodes'] if x.get('name') == 'ground'][0]
p = J['meshes'][node['mesh']]['primitives'][0]
pos = acc(p['attributes']['POSITION']).astype(np.float64)
idx = acc(p['indices']).astype(np.int64).reshape(-1, 3)
tri = pos[idx]
# frame coords: fx = X, fy = -Z
fx = tri[:, :, 0]; fy = -tri[:, :, 2]

mask = np.zeros((N, N), bool)      # [iy, ix]
for k in range(len(tri)):
    xs = fx[k]; ys = fy[k]
    i0 = max(0, int(np.floor(xs.min() / RES))); i1 = min(N - 1, int(np.ceil(xs.max() / RES)))
    j0 = max(0, int(np.floor(ys.min() / RES))); j1 = min(N - 1, int(np.ceil(ys.max() / RES)))
    if i1 < i0 or j1 < j0: continue
    cx = (np.arange(i0, i1 + 1) + 0.5) * RES
    cy = (np.arange(j0, j1 + 1) + 0.5) * RES
    CX, CY = np.meshgrid(cx, cy)
    x0, y0 = xs[0], ys[0]; x1, y1 = xs[1], ys[1]; x2, y2 = xs[2], ys[2]
    den = (y1 - y2) * (x0 - x2) + (x2 - x1) * (y0 - y2)
    if abs(den) < 1e-12: continue
    a = ((y1 - y2) * (CX - x2) + (x2 - x1) * (CY - y2)) / den
    b = ((y2 - y0) * (CX - x2) + (x0 - x2) * (CY - y2)) / den
    c = 1 - a - b
    ins = (a >= -1e-9) & (b >= -1e-9) & (c >= -1e-9)
    mask[j0:j1 + 1, i0:i1 + 1] |= ins

tot = N * N
print('ground rasterised at %.0f m over the 2 km frame' % RES)
print('covered cells: %d of %d = %.1f%% (%.0f m2 of 4,000,000)' % (mask.sum(), tot, 100 * mask.sum() / tot, mask.sum() * RES * RES))
print('edge rows, coverage by 100 m band of frame y:')
for j in range(0, 200):
    if j % 10: continue
    row = mask[j]
    print('   y %4d-%4d m : %5.1f%% of the row covered' % (j * int(RES), (j + 10) * int(RES), 100 * row.mean()))
print('columns near the frame edge (x 0-200 and 1800-2000):')
for i in list(range(0, 40, 10)) + list(range(360, 400, 10)):
    col = mask[:, i]
    print('   x %4d-%4d m : %5.1f%% of the column covered' % (i * int(RES), (i + 10) * int(RES), 100 * col.mean()))
def at(x, y):
    i = min(N - 1, int(x / RES)); j = min(N - 1, int(y / RES))
    return bool(mask[j, i])
for (x, y) in ((402.8, 14.5), (110.0, 2.0), (100.0, 0.0), (195.9, 49.0), (1000.0, 1000.0)):
    print('   point (%.1f, %.1f): ground %s' % (x, y, 'present' if at(x, y) else 'MISSING'))
np.save('/tmp/ground_mask.npy', mask)
