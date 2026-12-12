"""Render the phase 1 sample. Same camera, sun, fog and tone curve as the engine frames
(zbuf.py), plus a per-triangle sun visibility so the shadows land on the ground, and an
alpha pass for the water plane."""
import math, os, pickle, sys
import numpy as np
from PIL import Image

T = pickle.load(open('/tmp/grey/full.pkl', 'rb'))
ALPHA = np.load('/tmp/grey/full_alpha.npy')
SH = np.load('/tmp/grey/full_sh.npy')
eye = np.array([float(v) for v in os.environ['EYE'].split(',')])
tgt = np.array([float(v) for v in os.environ['TGT'].split(',')])
W = int(os.environ.get('RW', 1280)); H = int(os.environ.get('RH', 720))
HF = math.radians(float(os.environ.get('FOV', 66)))
EXPO = float(os.environ.get('EXPOSURE', 1.0))
FOG_NEAR = float(os.environ.get('FOG_NEAR', 130.0)); FOG_FAR = float(os.environ.get('FOG_FAR', 380.0))
OUT = os.environ.get('OUT', '/tmp/grey/out.jpg')

fwd = tgt - eye
fwd /= np.linalg.norm(fwd)
up0 = np.array([0, 0, 1.0])
right = np.cross(fwd, up0)
if np.linalg.norm(right) < 1e-6:
    right = np.array([1.0, 0.0, 0.0])
right /= np.linalg.norm(right); up = np.cross(right, fwd)
fl = (W / 2) / math.tan(HF / 2)

L = np.array([-0.923, -0.081, 0.375]); L /= np.linalg.norm(L)
_AMB = np.array([1.358, 1.506, 1.679]); _SUNC = np.array([0.50, 0.50, 0.50])
_ACIN = np.array([[0.59719, 0.35458, 0.04823], [0.07600, 0.90834, 0.01566], [0.02840, 0.13383, 0.83777]])
_ACOUT = np.array([[1.60475, -0.53108, -0.07367], [-0.10208, 1.10813, -0.00605], [-0.00327, -0.07276, 1.07602]])
_FOGC = np.array([194.0 / 255, 201.0 / 255, 210.0 / 255])


def aces(c):
    v = _ACIN @ np.asarray(c, float)
    v = (v * (v + 0.0245786) - 0.000090537) / (v * (0.983729 * v + 0.4329510) + 0.238081)
    return np.clip(_ACOUT @ v, 0.0, 1.0)


_yy, _xx = np.mgrid[0:H, 0:W].astype(np.float32)
_sx = (_xx + 0.5 - W * 0.5) / fl
_sy = (H * 0.5 - (_yy + 0.5)) / fl
_D = (fwd[None, None, :] + right[None, None, :] * _sx[..., None] + up[None, None, :] * _sy[..., None])
_D /= np.maximum(1e-9, np.linalg.norm(_D, axis=2, keepdims=True))
_el = np.clip(_D[..., 2], 0.0, 1.0)
_t = np.clip(_el / 0.55, 0.0, 1.0) ** 0.65
_ZEN = np.array([0.545, 0.678, 0.784], np.float32); _HOR = np.array([0.761, 0.788, 0.824], np.float32)
img = (_HOR[None, None, :] + (_ZEN - _HOR)[None, None, :] * _t[..., None]).astype(np.float32)
zb = np.full((H, W), 1e9, np.float32)

n = 0


def _tri(sx, sy, zc, c, a, sh, lam):
    """Rasterise one already-projected triangle."""
    global n
    x0 = max(0, int(np.floor(sx.min()))); x1 = min(W - 1, int(np.ceil(sx.max())))
    y0 = max(0, int(np.floor(sy.min()))); y1 = min(H - 1, int(np.ceil(sy.max())))
    if x1 < x0 or y1 < y0:
        return
    if (x1 - x0 + 1) * (y1 - y0 + 1) > 900000:
        return
    shade = _AMB + _SUNC * lam * sh
    X, Y = np.meshgrid(np.arange(x0, x1 + 1) + 0.5, np.arange(y0, y1 + 1) + 0.5)
    d = (sy[1] - sy[2]) * (sx[0] - sx[2]) + (sx[2] - sx[1]) * (sy[0] - sy[2])
    if abs(d) < 1e-9:
        return
    w1 = ((sy[1] - sy[2]) * (X - sx[2]) + (sx[2] - sx[1]) * (Y - sy[2])) / d
    w2 = ((sy[2] - sy[0]) * (X - sx[2]) + (sx[0] - sx[2]) * (Y - sy[2])) / d
    w3 = 1.0 - w1 - w2
    m = (w1 >= -1e-5) & (w2 >= -1e-5) & (w3 >= -1e-5)
    if not m.any():
        return
    _iz = w1 / zc[0] + w2 / zc[1] + w3 / zc[2]
    z = 1.0 / np.maximum(_iz, 1e-9)
    sub = zb[y0:y1 + 1, x0:x1 + 1]
    mm = m & (z < sub)
    if not mm.any():
        return
    _fz = np.clip((z[mm] - FOG_NEAR) / (FOG_FAR - FOG_NEAR), 0.0, 1.0)
    base = aces(np.asarray(c, float) * shade * EXPO)
    col = base[None, :] * (1.0 - _fz)[:, None] + _FOGC[None, :] * _fz[:, None]
    blk = img[y0:y1 + 1, x0:x1 + 1]
    if a < 1.0:
        blk[mm] = blk[mm] * (1.0 - a) + col * a
    else:
        blk[mm] = col
    img[y0:y1 + 1, x0:x1 + 1] = blk
    sub[mm] = z[mm]
    n += 1


def draw(P, c, a, sh):
    cam = P - eye
    zc = cam @ fwd
    nv = np.cross(P[1] - P[0], P[2] - P[0]); ln = np.linalg.norm(nv)
    if ln < 1e-12:
        return
    lam = abs(float((nv / ln) @ L))
    if (zc >= 0.5).all():
        polys = [cam]
    elif (zc < 0.5).all():
        return
    else:
        # near-plane clip: dropping the triangle leaves a hole in the foreground, and
        # clamping the vertex smears it across the frame
        out = []
        for i in range(3):
            j = (i + 1) % 3
            if zc[i] >= 0.5:
                out.append(cam[i])
            if (zc[i] >= 0.5) != (zc[j] >= 0.5):
                t = (0.5 - zc[i]) / (zc[j] - zc[i])
                out.append(cam[i] + (cam[j] - cam[i]) * t)
        if len(out) < 3:
            return
        polys = [np.array(out)]
    for poly in polys:
        z = poly @ fwd
        sx = (poly @ right) / z * fl + W * 0.5
        sy = H * 0.5 - (poly @ up) / z * fl
        for k in range(1, len(poly) - 1):
            _tri(np.array([sx[0], sx[k], sx[k + 1]]), np.array([sy[0], sy[k], sy[k + 1]]),
                 np.array([z[0], z[k], z[k + 1]]), c, a, sh, lam)


for i, e in enumerate(T[0]):
    draw(np.array([e[0], e[1], e[2]], float), e[3], float(ALPHA[i]), float(SH[i]))

out = (np.clip(img, 0, 1) * 255).astype(np.uint8)
Image.fromarray(out).save(OUT, quality=92)
print("drew %d triangles of %d -> %s" % (n, len(T[0]), OUT), flush=True)
