"""Render a glb with its textures evaluated per pixel, so a material can be judged.

The scene renderer used for the joins approximates every material with one mean colour,
which is fine for geometry and useless for judging a facade. This one interpolates UVs and
samples the real texture, nearest-neighbour, with the same z-buffer.

Usage: EYE=x,y,z TGT=x,y,z FOV=66 python3 render_tex.py file.glb out.jpg
"""
import io, json, math, os, struct, sys
import numpy as np
from PIL import Image

path = sys.argv[1]
outp = sys.argv[2] if len(sys.argv) > 2 else 'tex_frame.jpg'
b = open(path, 'rb').read()
total = struct.unpack('<III', b[:12])[2]
off, chunks = 12, []
while off < total:
    cl, ct = struct.unpack('<II', b[off:off + 8])
    chunks.append((ct, b[off + 8:off + 8 + cl])); off += 8 + cl
g = json.loads(chunks[0][1].decode('utf-8'))
BIN = chunks[1][1]

eye = np.array([float(v) for v in os.environ.get('EYE', '0,-600,60').split(',')])
tgt = np.array([float(v) for v in os.environ.get('TGT', '0,0,60').split(',')])
W = int(os.environ.get('RW', 1280)); H = int(os.environ.get('RH', 720))
HF = math.radians(float(os.environ.get('FOV', 66)))
SKY = np.array([0.62, 0.70, 0.82], np.float32)


def acc(i):
    a = g['accessors'][i]; bv = g['bufferViews'][a['bufferView']]
    nc = {'SCALAR': 1, 'VEC2': 2, 'VEC3': 3, 'VEC4': 4}[a['type']]
    dt = {5126: np.float32, 5125: np.uint32, 5123: np.uint16, 5121: np.uint8}[a['componentType']]
    st = bv.get('byteOffset', 0) + a.get('byteOffset', 0)
    isz = np.dtype(dt).itemsize * nc
    stride = bv.get('byteStride') or isz
    if stride == isz:
        return np.frombuffer(BIN, dtype=dt, count=a['count'] * nc, offset=st).reshape(a['count'], nc)
    o = np.empty((a['count'], nc), dt)
    for k in range(a['count']):
        o[k] = np.frombuffer(BIN, dtype=dt, count=nc, offset=st + k * stride)
    return o


tex = {}
for ti, t in enumerate(g.get('textures', [])):
    s = t.get('source')
    if s is None:
        continue
    bv = g['bufferViews'][g['images'][s]['bufferView']]
    o = bv.get('byteOffset', 0)
    img = Image.open(io.BytesIO(BIN[o:o + bv['byteLength']])).convert('RGB')
    tex[ti] = np.asarray(img, np.float32) / 255.0

mats = []
for m in g['materials']:
    pbr = m.get('pbrMetallicRoughness', {})
    base = np.array(pbr.get('baseColorFactor', [1, 1, 1, 1])[:3], np.float32)
    mats.append((base, pbr.get('baseColorTexture', {}).get('index')))

fwd = tgt - eye; fwd /= np.linalg.norm(fwd)
upw = np.array([0, 1.0, 0])
right = np.cross(fwd, upw); right /= np.linalg.norm(right)
up = np.cross(right, fwd)
fl = (W / 2) / math.tan(HF / 2)
SUN = np.array([0.45, 0.75, 0.48]); SUN /= np.linalg.norm(SUN)

img = np.zeros((H, W, 3), np.float32); img[:] = SKY
zb = np.full((H, W), 1e9, np.float32)
ntri = 0

for node in g['nodes']:
    for pr in g['meshes'][node['mesh']]['primitives']:
        P = np.asarray(acc(pr['attributes']['POSITION']), np.float64)
        UV = np.asarray(acc(pr['attributes']['TEXCOORD_0']), np.float64) if 'TEXCOORD_0' in pr['attributes'] else None
        I = np.asarray(acc(pr['indices']), np.int64).reshape(-1, 3)
        base, ti = mats[pr['material']]
        T = tex.get(ti) if ti is not None else None
        d = P - eye
        zc = d @ fwd
        sx = (d @ right) / np.maximum(zc, 0.55) * fl + W / 2
        sy = H / 2 - (d @ up) / np.maximum(zc, 0.55) * fl
        for tri in I:
            z = zc[tri]
            if (z < 0.55).all():
                continue
            z = np.maximum(z, 0.55)
            x0, x1, x2 = sx[tri]; y0, y1, y2 = sy[tri]
            minx = int(max(0, math.floor(min(x0, x1, x2)))); maxx = int(min(W - 1, math.ceil(max(x0, x1, x2))))
            miny = int(max(0, math.floor(min(y0, y1, y2)))); maxy = int(min(H - 1, math.ceil(max(y0, y1, y2))))
            if minx > maxx or miny > maxy:
                continue
            den = (y1 - y2) * (x0 - x2) + (x2 - x1) * (y0 - y2)
            if abs(den) < 1e-9:
                continue
            a, bb, c = P[tri[0]], P[tri[1]], P[tri[2]]
            n = np.cross(bb - a, c - a); ln = np.linalg.norm(n)
            if ln < 1e-12:
                continue
            sh = 0.55 + 0.45 * max(0.0, abs(float((n / ln) @ SUN)))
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
            if T is not None and UV is not None:
                uu = (w0 * UV[tri[0], 0] + w1 * UV[tri[1], 0] + w2 * UV[tri[2], 0])
                vv = (w0 * UV[tri[0], 1] + w1 * UV[tri[1], 1] + w2 * UV[tri[2], 1])
                th, tw = T.shape[:2]
                tx = np.clip((uu[hit] % 1.0) * (tw - 1), 0, tw - 1).astype(np.int32)
                ty = np.clip((vv[hit] % 1.0) * (th - 1), 0, th - 1).astype(np.int32)
                col = T[ty, tx] * base
            else:
                col = np.tile(base, (int(hit.sum()), 1))
            sub[hit] = zi[hit]
            img[miny:maxy + 1, minx:maxx + 1][hit] = np.clip(col * sh, 0, 1)
            ntri += 1

Image.fromarray((np.clip(img, 0, 1) * 255).astype(np.uint8)).save(outp, quality=90)
print('wrote', outp, 'triangles drawn', ntri)
