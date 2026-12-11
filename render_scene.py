"""Render the map and the authored block together, so a join can be looked at.

The map lives in tris_web.pkl with per-triangle colours and an atlas; the block lives in a
glb with its own materials. Neither renderer alone can show a join, so this one rasterises
both into one z-buffer after placing the block on the map's own transform: rotate by 27.390
degrees about the vertical, glTF z negated onto the map's y, translated to the block pivot.

Usage: EYE=x,y,z TGT=x,y,z FOV=66 python3 render_scene.py out.jpg [block.glb]
"""
import json, math, os, pickle, struct, sys
import numpy as np
from PIL import Image

OUT = sys.argv[1] if len(sys.argv) > 1 else 'scene.jpg'
BLOCK = sys.argv[2] if len(sys.argv) > 2 else '/downloads/SarabiumBlock_Street_23-d4d9699f.glb'
D = os.path.dirname(os.path.abspath(__file__)) + '/'
BP = np.array([405.60, 1089.50]); TH = math.radians(27.390)
R = np.array([[math.cos(TH), -math.sin(TH)], [math.sin(TH), math.cos(TH)]])

eye = np.array([float(v) for v in os.environ.get('EYE', '340,1060,1.7').split(',')])
tgt = np.array([float(v) for v in os.environ.get('TGT', '460,1120,1.7').split(',')])
W = int(os.environ.get('RW', 1280)); H = int(os.environ.get('RH', 720))
HF = math.radians(float(os.environ.get('FOV', 66)))
SUN = np.array([0.45, 0.75, 0.48]); SUN /= np.linalg.norm(SUN)

fwd = tgt - eye; fwd[2] = 0; fwd /= np.linalg.norm(fwd)
right = np.array([fwd[1], -fwd[0], 0.0])
up = np.array([0, 0, 1.0])
fl = (W / 2) / math.tan(HF / 2)

T = pickle.load(open(D + 'tris_web.pkl', 'rb'))
AJ = json.load(open(D + 'atlas/sarabium_atlas.json'))
ATL = np.asarray(Image.open(D + 'atlas/sarabium_atlas.jpg').convert('RGB'), np.float32) / 255.0
AH, AW = ATL.shape[:2]

# one mean colour per atlas tile, so a facade triangle takes its wall colour and not the
# single texel under its UV centroid: sampling one texel per triangle shatters a facade into
# window-dark and wall-light shards, which is a renderer artefact and not the map
TILE_COL = []
for nm, box in AJ['tiles'].items():
    x0 = int(box[0] * AW); y0 = int(box[1] * AH); x1 = int(box[2] * AW); y1 = int(box[3] * AH)
    if x1 - x0 < 2 or y1 - y0 < 2:
        continue
    TILE_COL.append((box, ATL[y0:y1, x0:x1].reshape(-1, 3).mean(axis=0)))


def tile_colour(uv):
    for box, c in TILE_COL:
        if box[0] - 1e-6 <= uv[0] <= box[2] + 1e-6 and box[1] - 1e-6 <= uv[1] <= box[3] + 1e-6:
            return c
    return ATL[int(np.clip(uv[1], 0, 0.9999) * AH), int(np.clip(uv[0], 0, 0.9999) * AW)]


tris = []      # (p0,p1,p2, colour)
for k, v in T.items():
    if k in ():
        continue
    if k == 'TXT':
        for t in v:
            try:
                P = np.array([t[0], t[1], t[2]], float)
                uv = np.array([t[3], t[4], t[5]], float).mean(axis=0)
            except Exception:
                continue
            tris.append((P[0], P[1], P[2], tile_colour(uv)))
        continue
    for t in v:
        try:
            P = np.array([t[0], t[1], t[2]], float)
            c = np.array(t[3][:3], float)
        except Exception:
            continue
        tris.append((P[0], P[1], P[2], np.clip(c, 0, 1)))
print('map triangles', len(tris), flush=True)

# ---- block -------------------------------------------------------------------------
if BLOCK and os.path.exists(BLOCK):
    b = open(BLOCK, 'rb').read()
    total = struct.unpack('<III', b[:12])[2]
    off, chunks = 12, []
    while off < total:
        cl, ct = struct.unpack('<II', b[off:off + 8])
        chunks.append((ct, b[off + 8:off + 8 + cl])); off += 8 + cl
    g = json.loads(chunks[0][1].decode('utf-8')); BIN = chunks[1][1]

    def acc(i):
        a = g['accessors'][i]; bv = g['bufferViews'][a['bufferView']]
        nc = {'SCALAR': 1, 'VEC2': 2, 'VEC3': 3, 'VEC4': 4}[a['type']]
        dt = {5126: np.float32, 5125: np.uint32, 5123: np.uint16, 5121: np.uint8}[a['componentType']]
        st = bv.get('byteOffset', 0) + a.get('byteOffset', 0)
        isz = np.dtype(dt).itemsize * nc
        stride = bv.get('byteStride') or isz
        if stride == isz:
            return np.frombuffer(BIN, dtype=dt, count=a['count'] * nc, offset=st).reshape(a['count'], nc)
        out = np.empty((a['count'], nc), np.float64)
        for k in range(a['count']):
            out[k] = np.frombuffer(BIN, dtype=dt, count=nc, offset=st + k * stride)
        return out

    tex_col = {}
    for ti, t in enumerate(g.get('textures', [])):
        src = t.get('source')
        if src is None:
            continue
        bv = g['bufferViews'][g['images'][src]['bufferView']]
        o = bv.get('byteOffset', 0)
        try:
            import io
            img = Image.open(io.BytesIO(BIN[o:o + bv['byteLength']])).convert('RGB')
            tex_col[ti] = np.asarray(img, np.float32).reshape(-1, 3).mean(0) / 255.0
        except Exception:
            tex_col[ti] = np.array([0.6, 0.6, 0.6])
    nblock = 0
    for pr in g['meshes'][0]['primitives']:
        m = g['materials'][pr['material']]
        pbr = m.get('pbrMetallicRoughness', {})
        col = np.array(pbr.get('baseColorFactor', [0.8, 0.8, 0.8, 1])[:3], np.float32)
        bt = pbr.get('baseColorTexture', {}).get('index')
        if bt is not None and bt in tex_col:
            col = col * tex_col[bt]
        col = np.clip(col, 0, 1)
        P = acc(pr['attributes']['POSITION']).astype(np.float64)
        I = acc(pr['indices']).astype(np.int64).reshape(-1)
        xy = np.stack([P[:, 0], -P[:, 2]], axis=1) @ R.T + BP[None, :]
        Wpts = np.column_stack([xy[:, 0], xy[:, 1], P[:, 1]])
        for i in range(0, len(I), 3):
            tris.append((Wpts[I[i]], Wpts[I[i + 1]], Wpts[I[i + 2]], col))
            nblock += 1
    print('block triangles', nblock, flush=True)

# ---- towers, already baked to world space -------------------------------------------
TOWERS = os.environ.get('TOWERS', '/downloads/sarabium_web/sarabium_towers_placed.glb')
if os.path.exists(TOWERS):
    b = open(TOWERS, 'rb').read()
    total = struct.unpack('<III', b[:12])[2]
    off, chunks = 12, []
    while off < total:
        cl, ct = struct.unpack('<II', b[off:off + 8])
        chunks.append((ct, b[off + 8:off + 8 + cl])); off += 8 + cl
    tg = json.loads(chunks[0][1].decode('utf-8')); TB = chunks[1][1]

    def tacc(i):
        a = tg['accessors'][i]; bv = tg['bufferViews'][a['bufferView']]
        nc = {'SCALAR': 1, 'VEC2': 2, 'VEC3': 3, 'VEC4': 4}[a['type']]
        dt = {5126: np.float32, 5125: np.uint32, 5123: np.uint16, 5121: np.uint8}[a['componentType']]
        st = bv.get('byteOffset', 0) + a.get('byteOffset', 0)
        return np.frombuffer(TB, dtype=dt, count=a['count'] * nc, offset=st).reshape(a['count'], nc)

    import io as _io
    tcol = {}
    for ti, t in enumerate(tg.get('textures', [])):
        src = t.get('source')
        if src is None:
            continue
        bv = tg['bufferViews'][tg['images'][src]['bufferView']]
        o = bv.get('byteOffset', 0)
        try:
            im2 = Image.open(_io.BytesIO(TB[o:o + bv['byteLength']])).convert('RGB')
            tcol[ti] = np.asarray(im2, np.float32) / 255.0
        except Exception:
            tcol[ti] = np.zeros((4, 4, 3), np.float32) + 0.6
    nt = 0
    for nd in tg['nodes']:
        for pr in tg['meshes'][nd['mesh']]['primitives']:
            m = tg['materials'][pr['material']]
            pbr = m.get('pbrMetallicRoughness', {})
            col = np.array(pbr.get('baseColorFactor', [0.8, 0.8, 0.8, 1])[:3], np.float32)
            bt = pbr.get('baseColorTexture', {}).get('index')
            col = np.clip(col, 0, 1)   # texture is sampled per pixel below, not averaged here
            P = tacc(pr['attributes']['POSITION']).astype(np.float64)
            UVt = tacc(pr['attributes']['TEXCOORD_0']).astype(np.float64) if 'TEXCOORD_0' in pr['attributes'] else None
            I = tacc(pr['indices']).astype(np.int64).reshape(-1)
            TEXARR = tcol.get(bt) if bt is not None else None
            for i in range(0, len(I), 3):
                if TEXARR is not None and UVt is not None:
                    tris.append((P[I[i]], P[I[i + 1]], P[I[i + 2]], col, TEXARR,
                                 (UVt[I[i]], UVt[I[i + 1]], UVt[I[i + 2]])))
                else:
                    tris.append((P[I[i]], P[I[i + 1]], P[I[i + 2]], col))
                nt += 1
    print('tower triangles', nt, flush=True)

img = np.zeros((H, W, 3), np.float32)
img[:] = np.array([0.62, 0.70, 0.82], np.float32)
zb = np.full((H, W), 1e9, np.float32)

for tri in tris:
    a, b_, c, col = tri[0], tri[1], tri[2], tri[3]
    texarr = tri[4] if len(tri) > 4 else None
    uvt = tri[5] if len(tri) > 5 else None
    d0 = a - eye; d1 = b_ - eye; d2 = c - eye
    z0 = d0 @ fwd; z1 = d1 @ fwd; z2 = d2 @ fwd
    if z0 < 0.55 and z1 < 0.55 and z2 < 0.55:
        continue
    # clamp rather than discard: a ground triangle that straddles the camera plane still
    # has visible area in front of it, and discarding it left the near ground unpainted
    z0 = max(z0, 0.55); z1 = max(z1, 0.55); z2 = max(z2, 0.55)
    x0 = (d0 @ right) / z0 * fl + W / 2; x1 = (d1 @ right) / z1 * fl + W / 2; x2 = (d2 @ right) / z2 * fl + W / 2
    y0 = H / 2 - (d0 @ up) / z0 * fl; y1 = H / 2 - (d1 @ up) / z1 * fl; y2 = H / 2 - (d2 @ up) / z2 * fl
    minx = int(max(0, math.floor(min(x0, x1, x2)))); maxx = int(min(W - 1, math.ceil(max(x0, x1, x2))))
    miny = int(max(0, math.floor(min(y0, y1, y2)))); maxy = int(min(H - 1, math.ceil(max(y0, y1, y2))))
    if minx > maxx or miny > maxy:
        continue
    n = np.cross(b_ - a, c - a); ln = np.linalg.norm(n)
    if ln < 1e-9:
        continue
    n /= ln
    sh = 0.45 + 0.55 * max(0.0, abs(float(n @ SUN)))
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
    zi = 1.0 / (w0 / z0 + w1 / z1 + w2 / z2)
    sub = zb[miny:maxy + 1, minx:maxx + 1]
    hit = m & (zi < sub)
    if not hit.any():
        continue
    if texarr is not None and uvt is not None:
        uu = w0 * uvt[0][0] + w1 * uvt[1][0] + w2 * uvt[2][0]
        vv = w0 * uvt[0][1] + w1 * uvt[1][1] + w2 * uvt[2][1]
        th, tw = texarr.shape[:2]
        tx = np.clip((uu[hit] % 1.0) * (tw - 1), 0, tw - 1).astype(np.int32)
        ty = np.clip((vv[hit] % 1.0) * (th - 1), 0, th - 1).astype(np.int32)
        out = texarr[ty, tx] * col
    else:
        out = np.tile(col, (int(hit.sum()), 1))
    sub[hit] = zi[hit]
    img[miny:maxy + 1, minx:maxx + 1][hit] = np.clip(out * sh, 0, 1)

Image.fromarray((np.clip(img, 0, 1) * 255).astype(np.uint8)).save(OUT, quality=90)
print('wrote', OUT)
