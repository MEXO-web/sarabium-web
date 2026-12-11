"""Structural check and preview render of the web export.

Parses sarabium_web.glb, decodes every accessor, checks the indices stay inside their
vertex buffer, and draws a preview from the same eye-level camera as the big export so the
file can be looked at before it goes to the browser build.
"""
import json, math, os, struct, sys
import numpy as np
from PIL import Image, ImageDraw

D = os.environ.get('SARABIUM_DIR') or (os.path.dirname(os.path.abspath(__file__)) + '/')
GLB = os.environ.get('WEB_GLB') or '/downloads/sarabium_web/sarabium_web.glb'
OUTP = os.environ.get('WEB_PREVIEW') or '/downloads/web_preview.jpg'
W, H = 1280, 720

raw = open(GLB, 'rb').read()
magic, ver, total = struct.unpack('<III', raw[:12])
assert magic == 0x46546C67 and ver == 2 and total == len(raw), 'bad GLB header'
jlen, jtype = struct.unpack('<II', raw[12:20])
J = json.loads(raw[20:20 + jlen])
boff = 20 + jlen + 8
BIN = raw[boff:]
print('GLB ok', round(len(raw) / 1e6, 2), 'MB  meshes', len(J['meshes']), 'nodes', len(J['nodes']))

CT = {5120: ('b', 1), 5121: ('B', 1), 5122: ('h', 2), 5123: ('H', 2), 5125: ('I', 4), 5126: ('f', 4)}
NC = {'SCALAR': 1, 'VEC2': 2, 'VEC3': 3, 'VEC4': 4}


def read_acc(i):
    a = J['accessors'][i]
    v = J['bufferViews'][a['bufferView']]
    fmt, size = CT[a['componentType']]
    n = NC[a['type']]
    off = v.get('byteOffset', 0) + a.get('byteOffset', 0)
    cnt = a['count'] * n
    arr = np.frombuffer(BIN, dtype=np.dtype(fmt), count=cnt, offset=off)
    return arr.reshape(a['count'], n) if n > 1 else arr


f = json.load(open(D + 'frame_fx.json')); S, N, Wl, El = f['S'], f['N'], f['W'], f['E']
MX = 111320 * math.cos(math.radians((N + S) / 2)); MY = 110574


def m(lat, lon): return ((lon - Wl) * MX, (lat - S) * MY)


TEXIMG = None
if J.get('images'):
    _iv = J['bufferViews'][J['images'][0]['bufferView']]
    _b = BIN[_iv.get('byteOffset', 0):_iv.get('byteOffset', 0) + _iv['byteLength']]
    import io
    TEXIMG = np.asarray(Image.open(io.BytesIO(_b)).convert('RGB'), np.float32) / 255.0
    print('embedded texture', TEXIMG.shape)

tris_all = []
lo = np.array([1e9] * 3); hi = np.array([-1e9] * 3)
for nd in J['nodes']:
    me = J['meshes'][nd['mesh']]
    for pr in me['primitives']:
        P = read_acc(pr['attributes']['POSITION']).astype(np.float64)
        lo = np.minimum(lo, P.min(0)); hi = np.maximum(hi, P.max(0))
        if 'COLOR_0' in pr['attributes']:
            C = read_acc(pr['attributes']['COLOR_0'])
            if C.dtype != np.uint8: C = (C * 255).astype(np.uint8)
            C = C.astype(np.float64)[:, :3] / 255.0
        else:
            b = J['materials'][pr['material']]['pbrMetallicRoughness']['baseColorFactor']
            C = np.tile(np.array(b[:3], np.float64), (len(P), 1))
        idx = read_acc(pr['indices'])
        if TEXIMG is not None and 'TEXCOORD_0' in pr['attributes']:
            UV = read_acc(pr['attributes']['TEXCOORD_0']).astype(np.float64)
            ui = np.clip((UV[:, 0] * TEXIMG.shape[1]).astype(int), 0, TEXIMG.shape[1] - 1)
            vi = np.clip(((1 - UV[:, 1]) * TEXIMG.shape[0]).astype(int), 0, TEXIMG.shape[0] - 1)
            C = TEXIMG[vi, ui]
            print('%-18s textured, mean uv %s' % (nd['name'], np.round(UV.mean(0), 3)))
        assert idx.max() < len(P), 'index out of range in %s' % nd['name']
        assert len(idx) % 3 == 0, 'index count not a multiple of 3 in %s' % nd['name']
        tri = P[idx.reshape(-1, 3)]
        col = C[idx.reshape(-1, 3)].mean(1)
        tris_all.append((tri, col, nd['name']))
        print('%-18s %7d tris %7d verts  y %.2f..%.2f' % (nd['name'], len(tri), len(P), P[:, 1].min(), P[:, 1].max()))
print('bounds', np.round(lo, 2), np.round(hi, 2))

# ---- preview: same camera as v7_cross, in glTF space ----
cx_, cy_ = m(30.47593, 32.32099)
eye = np.array([959.2, 1.70, -967.6])
tgt = np.array([cx_, 3.90, -cy_])
fwd = tgt - eye; fwd /= np.linalg.norm(fwd)
right = np.cross(fwd, np.array([0, 1.0, 0])); right /= np.linalg.norm(right)
up = np.cross(right, fwd)
fl = 1.0 / math.tan(math.radians(66) / 2)
img = Image.new('RGB', (W, H), (216, 220, 226))
dr = ImageDraw.Draw(img)
flat = []
for tri, col, nm in tris_all:
    d = tri - eye
    z = d @ fwd
    keep = (z > 0.4).all(1)
    if not keep.any(): continue
    tri = tri[keep]; col = col[keep]; d = d[keep]; z = z[keep]
    sx = ((d @ right) / z * fl + 1) * 0.5 * W
    sy = (1 - (d @ up) / z * fl) * 0.5 * H
    for i in range(len(tri)):
        pts = [(float(sx[i][k]), float(sy[i][k])) for k in range(3)]
        flat.append((float(z[i].mean()), pts, col[i], nm))
flat.sort(key=lambda t: -t[0])
n = 0
for dsum, p, c, nm in flat:
    xs = [q[0] for q in p]; ys = [q[1] for q in p]
    if max(xs) < 0 or min(xs) > W or max(ys) < 0 or min(ys) > H: continue
    shade = 0.80 if nm in ('ground', 'road_surface', 'kerb_and_shoulder') else 1.0
    col = tuple(int(255 * min(1.0, float(c[k]) * shade)) for k in range(3))
    dr.polygon(p, fill=col)
    n += 1
img.save(OUTP, quality=90)
print('preview', OUTP, 'triangles drawn', n)
