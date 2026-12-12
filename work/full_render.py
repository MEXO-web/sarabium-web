"""Render the full blockout with a real sky, sun, shadows and clear water.

Model, and where it comes from:
- Sun and shadows: a directional sun at azimuth 265, elevation 22 degrees (over the sea,
  lighting the boulevard), shadowed against a 2 m height field marched 84 m toward the sun.
  Reference: GTA V's own environment model uses a single directional sun plus a sky
  ambient (Courreges, GTA V graphics study; GTA V timecycle light_natural_amb_down).
- Sky: zenith to horizon gradient plus a sun disc, an aureole and horizon haze.
  Reference: GTA V timecycle sky colours are low saturation (GTAForums timecyc thread);
  the gradient shape follows the standard Rayleigh-ish fit used in three.js Sky.
- Water: Beer-Lambert absorption over the water column with the seabed visible through it,
  a Fresnel term, a sun specular and a foam band at the shoreline.
  Reference: three.js water implementations (threejs-worldgen, threejs-water-free) describe
  exactly this model: per-channel absorption over depth, refraction of the seabed, Fresnel
  reflection, shoreline foam.
- Ground colours: GTA V asphalt is dark (about 0.11 linear) and carries tone variation,
  pavement is a warm mid grey; my previous 0.35-0.45 greys were the washed-out look.
"""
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
COAST_X = float(os.environ.get('COAST_X', -625.0))     # waterline
WATER_Z = float(os.environ.get('WATER_Z', -0.05))
BED_DROP = 3.0                                         # seabed falls this far over 80 m
BED_RUN = 80.0

fwd = tgt - eye
fwd /= np.linalg.norm(fwd)
up0 = np.array([0, 0, 1.0])
right = np.cross(fwd, up0)
if np.linalg.norm(right) < 1e-6:
    right = np.array([1.0, 0.0, 0.0])
right /= np.linalg.norm(right); up = np.cross(right, fwd)
fl = (W / 2) / math.tan(HF / 2)

L = np.array([-0.923, -0.081, 0.375]); L /= np.linalg.norm(L)      # toward the sun
SUNCOL = np.array([1.55, 1.44, 1.22])                              # warm, low sun
AMB = np.array([0.42, 0.46, 0.56])                                 # sky ambient
_ACIN = np.array([[0.59719, 0.35458, 0.04823], [0.07600, 0.90834, 0.01566], [0.02840, 0.13383, 0.83777]])
_ACOUT = np.array([[1.60475, -0.53108, -0.07367], [-0.10208, 1.10813, -0.00605], [-0.00327, -0.07276, 1.07602]])
_FOGC = np.array([0.72, 0.76, 0.82])
_ZEN = np.array([0.16, 0.33, 0.62], np.float32)
_HOR = np.array([0.58, 0.66, 0.76], np.float32)
_DEEP = np.array([0.075, 0.190, 0.235])
# direction x, direction y, wavelength m, amplitude m, phase
_WAVES = ((0.94, 0.34, 9.0, 0.030, 0.0),
          (-0.42, 0.91, 5.2, 0.018, 1.7),
          (0.62, -0.78, 3.1, 0.011, 4.1),
          (0.15, 0.99, 1.7, 0.006, 2.3))
_ABS = np.array([0.42, 0.09, 0.07])          # per metre, red absorbed first
WATER_COL = (0.120, 0.290, 0.430)


def aces(c):
    v = _ACIN @ np.asarray(c, float)
    v = (v * (v + 0.0245786) - 0.000090537) / (v * (0.983729 * v + 0.4329510) + 0.238081)
    return np.clip(_ACOUT @ v, 0.0, 1.0)


_yy, _xx = np.mgrid[0:H, 0:W].astype(np.float32)
_sx = (_xx + 0.5 - W * 0.5) / fl
_sy = (H * 0.5 - (_yy + 0.5)) / fl
_D = (fwd[None, None, :] + right[None, None, :] * _sx[..., None] + up[None, None, :] * _sy[..., None])
_D /= np.maximum(1e-9, np.linalg.norm(_D, axis=2, keepdims=True))


def _hash2(a, b, seed):
    n = np.sin(a * 127.1 + b * 311.7 + seed) * 43758.5453
    return n - np.floor(n)


def _vnoise(x, y, seed):
    xi = np.floor(x); yi = np.floor(y)
    xf = x - xi; yf = y - yi
    u = xf * xf * (3.0 - 2.0 * xf); v = yf * yf * (3.0 - 2.0 * yf)
    a = _hash2(xi, yi, seed); b = _hash2(xi + 1.0, yi, seed)
    c_ = _hash2(xi, yi + 1.0, seed); d_ = _hash2(xi + 1.0, yi + 1.0, seed)
    return a * (1 - u) * (1 - v) + b * u * (1 - v) + c_ * (1 - u) * v + d_ * u * v


def skycol(D):
    el = np.clip(D[..., 2], 0.0, 1.0)
    t = np.clip(el / 0.55, 0.0, 1.0) ** 0.65
    base = _HOR[None, None, :] + (_ZEN - _HOR)[None, None, :] * t[..., None]
    cos = D @ L
    glow = np.exp((cos - 1.0) * 16.0)[..., None] * 0.20 + np.exp((cos - 1.0) * 2200.0)[..., None] * 3.2
    haze = np.exp(-el * 9.0)[..., None] * 0.10
    out = base + glow * SUNCOL + haze
    # a cheap scattered cloud layer: two octaves of value noise projected onto a plane at
    # unit height. A gradient sky with nothing in it reads as a wash in the top third of
    # every frame, and the upper third is what he compares against.
    el2 = np.clip(D[..., 2], 1e-3, 1.0)
    px = D[..., 0] / el2; py = D[..., 1] / el2
    n1 = _vnoise(px * 0.30 + 11.0, py * 0.30 + 7.0, 3.1)
    n2 = _vnoise(px * 0.95 + 3.0, py * 0.95 + 5.0, 9.7)
    dens = np.clip((n1 * 0.68 + n2 * 0.32 - 0.50) * 3.2, 0.0, 1.0)
    dens = dens * np.clip((el2 - 0.04) / 0.16, 0.0, 1.0) * 0.95
    cl = np.array([0.93, 0.94, 0.96])
    out = out * (1.0 - dens[..., None]) + cl[None, :] * dens[..., None] * (0.55 + 0.45 * SUNCOL[None, :] * 0.4)
    return out


img = skycol(_D).astype(np.float32)
zb = np.full((H, W), 1e9, np.float32)
n = 0


def _tri(sx, sy, zc, c, a, sh, lam):
    global n
    x0 = max(0, int(np.floor(sx.min()))); x1 = min(W - 1, int(np.ceil(sx.max())))
    y0 = max(0, int(np.floor(sy.min()))); y1 = min(H - 1, int(np.ceil(sy.max())))
    if x1 < x0 or y1 < y0:
        return
    shade = AMB + SUNCOL * lam * sh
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
    cc = np.asarray(c, float)
    _tone = None
    if abs(cc[0] - 0.520) < 1e-4 and abs(cc[1] - 0.478) < 1e-4:
        # SAND: tone comes from the surface position, not from the quad. Per-quad colour
        # quantises the beach into visible squares; grain and the wet/dry gradient are a
        # property of the surface, so they are evaluated per pixel here and the mesh stays
        # coarse. This is the same tone the shader will carry in the engine.
        _W = eye[None, None, :] + _D[y0:y1 + 1, x0:x1 + 1] * z[..., None]
        _wx = _W[..., 0]; _wy = _W[..., 1]
        _g = (_vnoise(_wx * 1.10, _wy * 1.10, 17.3) - 0.5) * 0.16
        _g = _g + (_vnoise(_wx * 4.3, _wy * 4.3, 41.9) - 0.5) * 0.07
        _d = np.clip((_wx - COAST_X) / 7.0, 0.0, 1.0)          # 0 at the waterline
        _wet = 1.0 - 0.20 * (1.0 - _d) ** 1.5                  # soaked sand darkens
        _dry = 1.0 + 0.07 * np.clip(((_wx - COAST_X) - 4.0) / 12.0, 0.0, 1.0)
        _tone = (1.0 + _g) * _wet * _dry
    base = aces(cc * shade * EXPO)
    col = base[None, :] * (1.0 - _fz)[:, None] + _FOGC[None, :] * _fz[:, None]
    if _tone is not None:
        col = col * np.clip(_tone[mm], 0.35, 2.0)[:, None]
    blk = img[y0:y1 + 1, x0:x1 + 1]
    if a < 1.0:
        blk[mm] = blk[mm] * (1.0 - a) + col * a
    else:
        blk[mm] = col
    img[y0:y1 + 1, x0:x1 + 1] = blk
    sub[mm] = z[mm]
    n += 1


def _tri_water(sx, sy, zc, Pw, sh):
    """Clear water: the seabed shows through a Beer-Lambert column, with Fresnel sky
    reflection, a sun specular and a foam band at the shoreline."""
    global n
    x0 = max(0, int(np.floor(sx.min()))); x1 = min(W - 1, int(np.ceil(sx.max())))
    y0 = max(0, int(np.floor(sy.min()))); y1 = min(H - 1, int(np.ceil(sy.max())))
    if x1 < x0 or y1 < y0:
        return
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
    z = 1.0 / np.maximum(w1 / zc[0] + w2 / zc[1] + w3 / zc[2], 1e-9)
    sub = zb[y0:y1 + 1, x0:x1 + 1]
    mm = m & (z < sub)
    if not mm.any():
        return
    lam1 = (w1 / zc[0]) * z; lam2 = (w2 / zc[1]) * z; lam3 = (w3 / zc[2]) * z
    wx = (lam1 * Pw[0][0] + lam2 * Pw[1][0] + lam3 * Pw[2][0])[mm]
    wy = (lam1 * Pw[0][1] + lam2 * Pw[1][1] + lam3 * Pw[2][1])[mm]
    Dx = _D[y0:y1 + 1, x0:x1 + 1, 0][mm]; Dy = _D[y0:y1 + 1, x0:x1 + 1, 1][mm]
    Dz = _D[y0:y1 + 1, x0:x1 + 1, 2][mm]
    # wave normal: FOUR trains running in different directions at incommensurate
    # wavelengths. A single offshore-running wave makes the surface a function of distance
    # from the shore only, which renders as evenly spaced parallel ribs - corrugated metal,
    # not water. Each train contributes a slope (A*k) along its own direction, and the sum
    # tilts the normal instead of stepping the height, so the glint breaks up along the
    # shore as well as out from it.
    nx = np.zeros_like(wx); ny = np.zeros_like(wy)
    for _dx, _dy, _lam, _amp, _ph in _WAVES:
        _k = 6.283185307179586 / _lam
        _sn = np.sin(_k * (_dx * wx + _dy * wy) + _ph)
        nx = nx - _amp * _k * _dx * _sn
        ny = ny - _amp * _k * _dy * _sn
    nz = np.ones_like(nx)
    ln = np.sqrt(nx * nx + ny * ny + nz * nz)
    nx, ny, nz = nx / ln, ny / ln, nz / ln
    # water column from the seabed plane under this point
    bed = np.clip((COAST_X - wx) / BED_RUN, 0.0, 1.0) * -BED_DROP
    col_m = np.maximum(0.02, WATER_Z - bed)
    Tt = np.exp(-_ABS[None, :] * col_m[:, None])
    blk = img[y0:y1 + 1, x0:x1 + 1]
    bedc = blk[mm]
    out = bedc * Tt + _DEEP[None, :] * (1.0 - Tt)
    # Fresnel against the sky, reflected direction
    cosv = np.clip(-(Dx * nx + Dy * ny + Dz * nz), 0.0, 1.0)
    F = (0.02 + 0.98 * (1.0 - cosv) ** 5) * 0.72
    Rx = Dx - 2.0 * (Dx * nx + Dy * ny + Dz * nz) * nx
    Ry = Dy - 2.0 * (Dx * nx + Dy * ny + Dz * nz) * ny
    Rz = Dz - 2.0 * (Dx * nx + Dy * ny + Dz * nz) * nz
    Rd = np.stack([Rx, Ry, Rz], 1)
    Rd /= np.maximum(1e-9, np.linalg.norm(Rd, axis=1, keepdims=True))
    refl = skycol(Rd)
    out = out * (1.0 - F[:, None]) + refl * F[:, None]
    # sun specular
    Hh = L[None, :] - np.stack([Dx, Dy, Dz], 1)
    Hh /= np.maximum(1e-9, np.linalg.norm(Hh, axis=1, keepdims=True))
    spec = np.maximum(0.0, Hh[:, 0] * nx + Hh[:, 1] * ny + Hh[:, 2] * nz) ** 90
    out = out + (spec * 1.1)[:, None] * SUNCOL[None, :]
    # foam at the shoreline
    # broken white edge where the water meets the sand. A straight seam reads as two
    # surfaces meeting, not as a shoreline. Two along-shore frequencies plus noise, a tight
    # crest line and a wider wash behind it, so it is visible from a standing height.
    _sw = np.sin(wy * 0.55 + wx * 0.22) * 0.5 + np.sin(wy * 1.7 - wx * 0.61) * 0.3
    _sw = _sw + (_vnoise(wx * 2.6, wy * 2.6, 5.5) - 0.5) * 0.9
    foam = np.exp(-col_m / 0.60) * (0.95 + 0.55 * _sw) + 0.42 * np.exp(-col_m / 2.0) * (0.5 + 0.5 * _sw)
    out = out + np.clip(foam, 0.0, 1.0)[:, None] * np.array([0.88, 0.90, 0.92])[None, :]
    # aerial perspective over water starts nearer than the land fog: the sea must lighten
    # toward the horizon, not darken into a hard band under the sky
    _fz = np.clip((z[mm] - FOG_NEAR * 0.25) / max(1.0, (FOG_FAR - FOG_NEAR) * 0.55), 0.0, 1.0)
    out = out * (1.0 - _fz)[:, None] + _FOGC[None, :] * _fz[:, None]
    blk[mm] = np.clip(out, 0.0, 4.0)
    img[y0:y1 + 1, x0:x1 + 1] = blk
    sub[mm] = z[mm]
    n += 1


def draw(P, c, a, sh):
    cam = P - eye
    zc = cam @ fwd
    if (zc < 0.5).all():
        return
    nv = np.cross(P[1] - P[0], P[2] - P[0]); ln = np.linalg.norm(nv)
    if ln < 1e-12:
        return
    lam = abs(float((nv / ln) @ L))
    if (zc >= 0.5).all():
        polys = [cam]
    else:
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
    water = (abs(c[0] - WATER_COL[0]) < 1e-6 and abs(c[1] - WATER_COL[1]) < 1e-6)
    for poly in polys:
        z = poly @ fwd
        sx = (poly @ right) / z * fl + W * 0.5
        sy = H * 0.5 - (poly @ up) / z * fl
        for k in range(1, len(poly) - 1):
            sxa = np.array([sx[0], sx[k], sx[k + 1]]); sya = np.array([sy[0], sy[k], sy[k + 1]])
            za = np.array([z[0], z[k], z[k + 1]])
            if water and os.environ.get('NOWATER') == '1':
                continue                      # NOWATER removes the water triangles. It used to
                                              # route them to the flat path, which still drew them.
            if water:
                Pw = np.array([poly[0] + eye, poly[k] + eye, poly[k + 1] + eye])
                _tri_water(sxa, sya, za, Pw, sh)
            else:
                _tri(sxa, sya, za, c, a, sh, lam)


for i, e in enumerate(T[0]):
    draw(np.array([e[0], e[1], e[2]], float), e[3], float(ALPHA[i]), float(SH[i]))

out = (np.clip(img, 0, 1) * 255).astype(np.uint8)
Image.fromarray(out).save(OUT, quality=92)
print("drew %d triangles of %d -> %s" % (n, len(T[0]), OUT), flush=True)
