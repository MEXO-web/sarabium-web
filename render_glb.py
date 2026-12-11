"""Rasterise a glb so the merged towers can be looked at instead of trusted.

A count of triangles and a list of materials says nothing about whether thirteen towers
came through the merge upright, at the right scale, and in the right place. This draws one
frame with a real z-buffer: textured materials use the mean colour of their texture, flat
materials use their base colour factor, one sun, no fog.

Usage:  EYE=x,y,z TGT=x,y,z FOV=70 RW=1280 RH=720 python3 render_glb.py file.glb out.jpg
"""
import io, json, math, os, struct, sys
import numpy as np
from PIL import Image

path = sys.argv[1]
outp = sys.argv[2] if len(sys.argv) > 2 else 'glb_frame.jpg'
b = open(path, 'rb').read()
total = struct.unpack('<III', b[:12])[2]
off, chunks = 12, []
while off < total:
    cl, ct = struct.unpack('<II', b[off:off + 8])
    chunks.append((ct, b[off + 8:off + 8 + cl]))
    off += 8 + cl
g = json.loads(chunks[0][1].decode('utf-8'))
BIN = chunks[1][1]

eye = np.array([float(v) for v in os.environ.get('EYE', '0,-800,90').split(',')])
tgt = np.array([float(v) for v in os.environ.get('TGT', '0,0,70').split(',')])
W = int(os.environ.get('RW', 1280)); H = int(os.environ.get('RH', 720))
HF = math.radians(float(os.environ.get('FOV', 70)))


def accessor(i):
    a = g['accessors'][i]
    bv = g['bufferViews'][a['bufferView']]
    nc = {'SCALAR': 1, 'VEC2': 2, 'VEC3': 3, 'VEC4': 4}[a['type']]
    dt = {5126: np.float32, 5125: np.uint32, 5123: np.uint16, 5121: np.uint8}[a['componentType']]
    start = bv.get('byteOffset', 0) + a.get('byteOffset', 0)
    isz = np.dtype(dt).itemsize * nc
    stride = bv.get('byteStride') or isz
    if stride == isz:
        return np.frombuffer(BIN, dtype=dt, count=a['count'] * nc, offset=start).reshape(a['count'], nc)
    out = np.empty((a['count'], nc), dtype=dt)
    for k in range(a['count']):
        out[k] = np.frombuffer(BIN, dtype=dt, count=nc, offset=start + k * stride)
    return out


# mean colour of each texture, so a textured facade does not render grey
tex_col = {}
for ti, t in enumerate(g.get('textures', [])):
    src = t.get('source')
    if src is None:
        continue
    im = g['images'][src]
    bv = g['bufferViews'][im['bufferView']]
    o = bv.get('byteOffset', 0)
    try:
        img = Image.open(io.BytesIO(BIN[o:o + bv['byteLength']])).convert('RGB')
        tex_col[ti] = np.asarray(img, np.float32).reshape(-1, 3).mean(0) / 255.0
    except Exception:
        tex_col[ti] = np.array([0.6, 0.6, 0.6], np.float32)

mat_col = []
for m in g['materials']:
    p = m.get('pbrMetallicRoughness', {})
    c = np.array(p.get('baseColorFactor', [0.8, 0.8, 0.8, 1])[:3], np.float32)
    bt = p.get('baseColorTexture', {}).get('index')
    if bt is not None and bt in tex_col:
        c = c * tex_col[bt]
    mat_col.append(np.clip(c, 0, 1))

fwd = tgt - eye
fwd /= np.linalg.norm(fwd)
upw = np.array([0, 1.0, 0])
if abs(float(fwd @ upw)) > 0.999:
    raise SystemExit('camera forward is parallel to the world up axis; pick a horizontal '
                     'view direction (this asset is Y-up)')
right = np.cross(fwd, upw); right /= np.linalg.norm(right)
up = np.cross(right, fwd)
fl = (W / 2) / math.tan(HF / 2)
L = np.array([0.45, 0.75, 0.48]); L /= np.linalg.norm(L)

img = np.zeros((H, W, 3), np.float32)
img[:] = np.array([0.62, 0.70, 0.82], np.float32)
img[int(H * 0.55):] *= 0.9
zb = np.full((H, W), 1e9, np.float32)

for node in g['nodes']:
    mesh = g['meshes'][node['mesh']]
    for pr in mesh['primitives']:
        P = np.asarray(accessor(pr['attributes']['POSITION']), np.float64)
        I = np.asarray(accessor(pr['indices']), np.int64).reshape(-1).reshape(-1, 3)
        col = mat_col[pr['material']]
        d = P - eye
        zc = d @ fwd
        sx = (d @ right) / zc * fl + W / 2
        sy = H / 2 - (d @ up) / zc * fl
        for tri in I:
            z = zc[tri]
            if (z <= 0.5).any():
                continue
            x0, x1, x2 = sx[tri]; y0, y1, y2 = sy[tri]
            minx = int(max(0, math.floor(min(x0, x1, x2)))); maxx = int(min(W - 1, math.ceil(max(x0, x1, x2))))
            miny = int(max(0, math.floor(min(y0, y1, y2)))); maxy = int(min(H - 1, math.ceil(max(y0, y1, y2))))
            if minx > maxx or miny > maxy:
                continue
            a, bb, c = P[tri[0]], P[tri[1]], P[tri[2]]
            n = np.cross(bb - a, c - a)
            ln = np.linalg.norm(n)
            if ln < 1e-9:
                continue
            n /= ln
            sh = 0.42 + 0.58 * max(0.0, abs(float(n @ L)))
            den = (y1 - y2) * (x0 - x2) + (x2 - x1) * (y0 - y2)
            if abs(den) < 1e-9:
                continue
            yy, xx = np.mgrid[miny:maxy + 1, minx:maxx + 1]
            w0 = ((y1 - y2) * (xx - x2) + (x2 - x1) * (yy - y2)) / den
            w1 = ((y2 - y0) * (xx - x2) + (x0 - x2) * (yy - y2)) / den
            w2 = 1 - w0 - w1
            m = (w0 >= -1e-6) & (w1 >= -1e-6) & (w2 >= -1e-6)
            if not m.any():
                continue
            zi = 1.0 / (w0 / z[0] + w1 / z[1] + w2 / z[2])
            sub = zb[miny:maxy + 1, minx:maxx + 1]
            hit = m & (zi < sub)
            if not hit.any():
                continue
            sub[hit] = zi[hit]
            img[miny:maxy + 1, minx:maxx + 1][hit] = np.clip(col * sh, 0, 1)

Image.fromarray((np.clip(img, 0, 1) * 255).astype(np.uint8)).save(outp, quality=90)
print('wrote', outp, W, 'x', H, 'nodes', len(g['nodes']), 'tris', sum(len(accessor(p['indices'])) // 3
      for m in g['meshes'] for p in m['primitives']))
