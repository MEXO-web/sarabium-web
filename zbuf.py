import pickle, math, sys, numpy as np
from PIL import Image

T = pickle.load(open('tris_web.pkl','rb'))
eye = np.array([float(v) for v in __import__('os').environ.get('EYE','959.2,967.6,1.7').split(',')])
tgt = np.array([float(v) for v in __import__('os').environ.get('TGT','992.0,990.4,1.7').split(',')])
W = int(__import__('os').environ.get('RW',1280)); H = int(__import__('os').environ.get('RH',720))
HF = math.radians(float(__import__('os').environ.get('FOV',66)))
SUN_EL = math.radians(float(__import__('os').environ.get('SUN_EL',17)))
SUN_AZ = math.radians(float(__import__('os').environ.get('SUN_AZ',54)))
EXPO = float(__import__('os').environ.get('EXPOSURE',1.0))
# The shipped engine closes fog at 190 m. This renderer defaulted to 900, so every frame
# it produced showed ground out to nearly a kilometre and the plain ended at a hard line
# against the sky. That hard line was this tool, not the map. Match the engine.
FOG = float(__import__('os').environ.get('FOG',190.0))
if __import__('os').environ.get('TOPDOWN') == '1':
    # straight down, north up: the view a map is judged from
    fwd = np.array([0.0,0.0,-1.0]); right = np.array([1.0,0.0,0.0]); up = np.array([0.0,1.0,0.0])
else:
    fwd = tgt - eye; fwd[2] = 0; fwd /= np.linalg.norm(fwd)
    up = np.array([0,0,1.0]); right = np.cross(fwd, up); right /= np.linalg.norm(right); up = np.cross(right, fwd)
fl = (W/2)/math.tan(HF/2)
# Engine light, verbatim from look.js: azimuth 145 deg clockwise from north, elevation 24.
# In this frame (x east, y north, z up) the direction toward the sun is:
L = np.array([0.524, -0.748, 0.407]); L = L/np.linalg.norm(L)
# Ambient and sun, fitted so a flat road matches the live engine build to three decimals:
# engine road (0.345, 0.369, 0.392) against this renderer (0.348, 0.369, 0.388).
_AMB = np.array([1.358, 1.506, 1.679])
_SUNC = np.array([0.50, 0.50, 0.50])

# Sky, from the engine rather than invented: the clear colour is #c2c9d2 and the sky reads
# blue at the zenith and pale at the horizon. The old sky painted a white glow fixed to the
# middle of the screen whatever direction the camera faced, which is why every frame had a
# blown-out blob and no frame agreed with the engine. This one is a function of the view
# ray's elevation, so it is right in every direction.
_yy, _xx = np.mgrid[0:H, 0:W].astype(np.float32)
_sx = (_xx + 0.5 - W*0.5)/fl
_sy = (H*0.5 - (_yy + 0.5))/fl
_D = (fwd[None,None,:] + right[None,None,:]*_sx[...,None] + up[None,None,:]*_sy[...,None])
_D /= np.maximum(1e-9, np.linalg.norm(_D, axis=2, keepdims=True))
_el = np.clip(_D[...,2], 0.0, 1.0)
_t = np.clip(_el/0.55, 0.0, 1.0)**0.65
_ZEN = np.array([0.545, 0.678, 0.784], np.float32)
_HOR = np.array([0.761, 0.788, 0.824], np.float32)
sky = (_HOR[None,None,:] + (_ZEN-_HOR)[None,None,:]*_t[...,None]).astype(np.float32)
img = sky.copy()
zb = np.full((H,W), 1e9, np.float32)

def proj(P):
    d = P - eye
    zc = d @ fwd
    return np.stack([(d @ right)/zc*fl*0.5*W + W*0.5, H*0.5 - (d @ up)/zc*fl*0.5*H, zc], axis=1)

ATL = None
_ap = T.get('TXT')
if _ap:
    from PIL import Image as _I
    ATL = np.asarray(_I.open(_ap[0][6]).convert('RGB'), np.float32)/255.0
    AH, AW = ATL.shape[:2]
    print('atlas', ATL.shape, flush=True)
tris = []
tlay = []
txs = []
if _ap:
    for e in _ap:
        txs.append((np.array([e[0],e[1],e[2]], float), np.array([e[3],e[4],e[5]], float)))
print('textured', len(txs), flush=True)
for k, v in T.items():
    if k == 'TXT': continue
    for e in v:
        P = np.array([e[0], e[1], e[2]], float)
        c = np.array(e[3], float) if not isinstance(e[3], str) else np.zeros(3)
        if c.size < 3: c = np.zeros(3)
        tris.append((P, np.clip(c,0,1))); tlay.append(k)
print('tris', len(tris), flush=True)

_LAYER_GRAIN = __import__('os').environ.get('GRAIN','1') != '0'
FOG_NEAR = float(__import__('os').environ.get('FOG_NEAR',130.0))
FOG_FAR = float(__import__('os').environ.get('FOG_FAR',380.0))
_FOGC = np.array([194.0/255.0, 201.0/255.0, 210.0/255.0])   # #c2c9d2, the engine's clear colour
_ACIN = np.array([[0.59719,0.35458,0.04823],[0.07600,0.90834,0.01566],[0.02840,0.13383,0.83777]])
_ACOUT = np.array([[1.60475,-0.53108,-0.07367],[-0.10208,1.10813,-0.00605],[-0.00327,-0.07276,1.07602]])
def aces(c):
    """ACESFilmicToneMapping, the curve three.js uses and the engine uses."""
    v = _ACIN @ np.asarray(c, float)
    v = (v*(v+0.0245786)-0.000090537)/(v*(0.983729*v+0.4329510)+0.238081)
    return np.clip(_ACOUT @ v, 0.0, 1.0)

n = 0
_split = [0]
_drop = [0]
pid = np.full((H,W), -1, np.int32)
_CURTI = [-1]

def _draw(P, c, depth=0):
    global n
    if (P[:,2] < -1.0).all(): return
    cam = P - eye
    zc = cam @ fwd
    if (zc < 0.55).all(): return
    zc = np.maximum(zc, 0.55)
    sx = (cam @ right)/zc*fl + W*0.5
    sy = H*0.5 - (cam @ up)/zc*fl
    x0 = max(0, int(np.floor(sx.min()))); x1 = min(W-1, int(np.ceil(sx.max())))
    y0 = max(0, int(np.floor(sy.min()))); y1 = min(H-1, int(np.ceil(sy.max())))
    if x1 < x0 or y1 < y0: return
    if (x1-x0+1)*(y1-y0+1) > 400000:
        # A big triangle must never be dropped silently: the frames this tool produces are
        # what the map gets judged on, and a quiet cutoff here once hid a whole footway for
        # an afternoon. Split the longest edge and draw both halves instead.
        _split[0] += 1
        if depth < 8:
            E=[np.linalg.norm(P[1]-P[0]),np.linalg.norm(P[2]-P[1]),np.linalg.norm(P[0]-P[2])]
            i=int(np.argmax(E)); a=P[i]; b=P[(i+1)%3]; o=P[(i+2)%3]; m=(a+b)*0.5
            _draw(np.array([a,m,o]), c, depth+1)
            _draw(np.array([m,b,o]), c, depth+1)
            return
        _drop[0] += 1
        print('zbuf: WARNING dropped a triangle still over the screen limit after 8 splits', flush=True)
        return
    nv = np.cross(P[1]-P[0], P[2]-P[0]); ln = np.linalg.norm(nv)
    if ln < 1e-12: return
    nz = nv/ln
    lam = max(0.0, float(nz @ L))
    # Calibrated against the live engine build, spawn view. The engine lights a flat road
    # at (0.345, 0.369, 0.392) from an asphalt colour of (0.295, 0.288, 0.278), so its
    # effective shade for a horizontal surface is (1.17, 1.28, 1.41): brighter than this
    # renderer by about 1.6x and strongly blue, because the sky is the main ambient. The
    # old 0.52 + 0.55*lam was neutral and far too dark.
    shade = _AMB + _SUNC*lam
    xs = np.arange(x0, x1+1) + 0.5; ys = np.arange(y0, y1+1) + 0.5
    X, Y = np.meshgrid(xs, ys)
    d = (sy[1]-sy[2])*(sx[0]-sx[2]) + (sx[2]-sx[1])*(sy[0]-sy[2])
    if abs(d) < 1e-9: return
    w1 = ((sy[1]-sy[2])*(X-sx[2]) + (sx[2]-sx[1])*(Y-sy[2]))/d
    w2 = ((sy[2]-sy[0])*(X-sx[2]) + (sx[0]-sx[2])*(Y-sy[2]))/d
    w3 = 1.0 - w1 - w2
    m = (w1 >= -1e-5) & (w2 >= -1e-5) & (w3 >= -1e-5)
    if not m.any(): return
    # perspective-correct depth: interpolate 1/z across the triangle, not z. A linear
    # interpolation of z in screen space is wrong for large triangles and made a 60 m
    # footway quad lose the depth test to the road beneath it, so a whole pavement
    # vanished from every frame while still being present in the file.
    _iz = w1/zc[0] + w2/zc[1] + w3/zc[2]
    z = 1.0/np.maximum(_iz, 1e-9)
    sub = zb[y0:y1+1, x0:x1+1]
    mm = m & (z < sub)
    if not mm.any(): return
    # Fog must be per pixel, not per triangle. Using the nearest pixel of the triangle
    # gave a 5 km ground quad a single near fog value, so the far ground never faded and
    # the plain ended at a hard line against the sky instead of dissolving into it.
    # Engine fog is THREE.Fog, linear from 130 to 380, clear colour #c2c9d2, with
    # ACESFilmic tone mapping at exposure 1.0. Matched here so a frame from this renderer
    # and a frame from the engine can be compared at all.
    _fz = np.clip((z[mm]-FOG_NEAR)/(FOG_FAR-FOG_NEAR), 0.0, 1.0)
    # ---- world-space grain on the paved layers -------------------------------------
    # The map's asphalt and footway carry a flat vertex colour and no texture, so at any
    # distance they read as painted sand. The block's road reads because its asphalt is
    # baked. This is the cheap equivalent for the procedural map: value noise keyed to the
    # world position of each pixel, so it costs no bytes, needs no UVs, and applies to all
    # 43 km of street at once. Same function as the GLSL handed to the engine.
    _c = np.asarray(c, float)
    if _LAYER_GRAIN and tlay[_ti] in (1, 2):
        _wp = eye[None, :] + _D[y0:y1+1, x0:x1+1][mm] * z[mm][:, None]
        _gx = _wp[:, 0]; _gy = _wp[:, 1]
        _near = np.clip(1.0 - z[mm] / 45.0, 0.0, 1.0)
        # the two finest octaves fade out with distance: a 6 cm aggregate is sub-pixel past
        # about 40 m, and unfaded it aliases into crawling noise as the camera moves. The
        # 1.6 m octave is the patching that survives to the fog, and that is the one that
        # keeps the far road from reading as painted sand.
        def _vn(x, y, s):
            i = np.floor(x / s).astype(np.int64); j = np.floor(y / s).astype(np.int64)
            h = (i * 374761393 + j * 668265263) & 0x7fffffff
            h = ((h ^ (h >> 13)) * 1274126177) & 0x7fffffff
            return (h & 0xffff) / 65535.0
        _g = (1.0 + 0.055 * (_vn(_gx, _gy, 1.60) - 0.5)
                  + _near * (0.085 * (_vn(_gx, _gy, 0.25) - 0.5)
                             + 0.075 * (_vn(_gx, _gy, 0.055) - 0.5)))
        _c = _c[None, :] * _g[:, None]
    if _c.ndim == 2:
        # per-pixel tone map: the same curve as aces(), applied to a whole block at once
        _v = (_c*shade*EXPO) @ _ACIN.T
        _v = (_v*(_v+0.0245786)-0.000090537)/(_v*(0.983729*_v+0.4329510)+0.238081)
        _base = np.clip(_v @ _ACOUT.T, 0.0, 1.0)
    else:
        _base = aces(_c*shade*EXPO)
    col = _base[None,:]*(1.0-_fz)[:,None] + _FOGC[None,:]*_fz[:,None]
    sub[mm] = z[mm]
    _pb = pid[y0:y1+1, x0:x1+1]
    _pb[mm] = _CURTI[0]
    pid[y0:y1+1, x0:x1+1] = _pb
    blk = img[y0:y1+1, x0:x1+1]
    blk[mm] = col
    img[y0:y1+1, x0:x1+1] = blk
    n += 1


for _ti,(P, c) in enumerate(tris):
    _CURTI[0] = _ti
    _draw(P, c)
if _split[0]:
    print("zbuf: SPLIT %d oversized triangles this frame (drawn %d)" % (_split[0], n), flush=True)
for P, UV in txs:
    cam = P - eye
    zc = cam @ fwd
    if (zc < 0.55).all(): continue
    zc = np.maximum(zc, 0.55)
    sx = (cam @ right)/zc*fl + W*0.5
    sy = H*0.5 - (cam @ up)/zc*fl
    x0 = max(0, int(np.floor(sx.min()))); x1 = min(W-1, int(np.ceil(sx.max())))
    y0 = max(0, int(np.floor(sy.min()))); y1 = min(H-1, int(np.ceil(sy.max())))
    if x1 < x0 or y1 < y0: continue
    if (x1-x0+1)*(y1-y0+1) > 400000: continue
    nv = np.cross(P[1]-P[0], P[2]-P[0]); ln = np.linalg.norm(nv)
    if ln < 1e-12: continue
    lam = abs(float((nv/ln) @ L)); shade = 0.58 + 0.50*lam
    xs = np.arange(x0, x1+1) + 0.5; ys = np.arange(y0, y1+1) + 0.5
    X, Y = np.meshgrid(xs, ys)
    d = (sy[1]-sy[2])*(sx[0]-sx[2]) + (sx[2]-sx[1])*(sy[0]-sy[2])
    if abs(d) < 1e-9: continue
    w1 = ((sy[1]-sy[2])*(X-sx[2]) + (sx[2]-sx[1])*(Y-sy[2]))/d
    w2 = ((sy[2]-sy[0])*(X-sx[2]) + (sx[0]-sx[2])*(Y-sy[2]))/d
    w3 = 1.0 - w1 - w2
    m = (w1 >= -1e-5) & (w2 >= -1e-5) & (w3 >= -1e-5)
    if not m.any(): continue
    # perspective-correct depth: interpolate 1/z across the triangle, not z. A linear
    # interpolation of z in screen space is wrong for large triangles and made a 60 m
    # footway quad lose the depth test to the road beneath it, so a whole pavement
    # vanished from every frame while still being present in the file.
    _iz = w1/zc[0] + w2/zc[1] + w3/zc[2]
    z = 1.0/np.maximum(_iz, 1e-9)
    sub = zb[y0:y1+1, x0:x1+1]
    mm = m & (z < sub)
    if not mm.any(): continue
    u = w1*UV[0][0] + w2*UV[1][0] + w3*UV[2][0]
    v = w1*UV[0][1] + w2*UV[1][1] + w3*UV[2][1]
    ui = np.clip((u*AW).astype(int), 0, AW-1)
    vi = np.clip((v*AH).astype(int), 0, AH-1)
    tex = ATL[vi, ui]
    fogf = 1.0 - math.exp(-(z[mm].min())/FOG)
    col = np.clip(tex*shade*EXPO, 0, 1)*(1-fogf) + np.array([0.60,0.70,0.80])*fogf
    sub[mm] = z[mm]
    blk = img[y0:y1+1, x0:x1+1]
    blk[mm] = col[mm]
    img[y0:y1+1, x0:x1+1] = blk
    n += 1
print('drawn', n, flush=True)
Image.fromarray((np.clip(img,0,1)*255).astype(np.uint8)).save('zb.jpg', quality=92)
print('wrote zb.jpg')

# ---- probe: what surface is at these pixels -------------------------------------------
_pv = __import__('os').environ.get('PROBE')
if _pv:
    for _tok in _pv.split(';'):
        _px, _py = [int(v) for v in _tok.split(',')]
        _ti = int(pid[_py, _px])
        if _ti < 0:
            print('probe %d,%d: nothing' % (_px,_py), flush=True); continue
        P = tris[_ti][0]; c = tris[_ti][1]
        d = fwd + right*((_px+0.5-W*0.5)/fl) + up*((H*0.5-(_py+0.5))/fl)
        d = d/np.linalg.norm(d)
        nv = np.cross(P[1]-P[0], P[2]-P[0]); nv = nv/np.linalg.norm(nv)
        den = float(nv @ d)
        if abs(den) < 1e-9:
            print('probe %d,%d: edge-on triangle' % (_px,_py), flush=True); continue
        tt = float(nv @ (P[0]-eye))/den
        pt = eye + d*tt
        print('probe %d,%d layer %s colour %s distance %.1f m point (%.2f, %.2f, %.3f) tri z %.3f..%.3f verts %s'
              % (_px,_py,tlay[_ti],np.round(c,3),tt,pt[0],pt[1],pt[2],
                 float(P[:,2].min()),float(P[:,2].max()),
                 [tuple(np.round(q,1)) for q in P]), flush=True)
