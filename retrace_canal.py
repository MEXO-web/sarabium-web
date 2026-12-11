import json, math
import numpy as np
from PIL import Image
from shapely.geometry import LineString

import os as _os
D = _os.environ.get('SARABIUM_DIR') or (_os.path.dirname(_os.path.abspath(__file__)) + '/')
f = json.load(open(D+'frame_fx.json'))
MX = 111320*math.cos(math.radians((f['N']+f['S'])/2)); MY = 110574
Wm = (f['E']-f['W'])*MX; Hm = (f['N']-f['S'])*MY
def m(lat, lon): return ((lon-f['W'])*MX, (lat-f['S'])*MY)
MPP = 0.2573; DS = 2; pp = MPP*DS
im = Image.open(D+'frame_fx_z19.jpg').convert('RGB')
GW, GH = im.size[0]//DS, im.size[1]//DS
a = np.asarray(im.resize((GW, GH), Image.BILINEAR), dtype=np.float32)/255.0
R, G, B = a[:, :, 0], a[:, :, 1], a[:, :, 2]
bright = a.mean(2)
water = (bright < 0.42) & (B > R*1.10) & (B > G*1.02) & (B > 0.16) & (R < 0.22)
print("water px", int(water.sum()), flush=True)
ys, xs = np.nonzero(water)
WX = xs*pp; WY = (GH-ys)*pp

# two seeded traces: the main canal through the bridge, and the east-west channel in the south
def mxy(lat, lon): return m(lat, lon)
bridge = m(30.47610, 32.32144)
cl0 = json.load(open(D+'canal_centerline.json'))
_old = {"S": 30.4740555, "N": 30.4793455, "W": 32.3188289, "E": 32.3231860}
_oMX = 111320*math.cos(math.radians((_old["N"]+_old["S"])/2)); _oMY = 110574
_oHm = (_old["N"]-_old["S"])*_oMY
_p0 = m(_old["S"]+(_oHm-cl0[0][1]*0.2575)/_oMY, _old["W"]+cl0[0][0]*0.2575/_oMX)
_p1 = m(_old["S"]+(_oHm-cl0[-1][1]*0.2575)/_oMY, _old["W"]+cl0[-1][0]*0.2575/_oMX)
_dA = np.array(_p1)-np.array(_p0); _dA /= np.linalg.norm(_dA)

def trace(seed, dirv, half_win=70.0, half_cor=40.0, wmin=4.0, wmax=26.0, step=25.0):
    dirv = np.array(dirv, float); dirv /= np.linalg.norm(dirv)
    nv = np.array([-dirv[1], dirv[0]])
    d0 = (WX-seed[0])*nv[0] + (WY-seed[1])*nv[1]
    sel = np.abs(d0) < half_win
    if sel.sum() < 500: return None
    u = (WX[sel]-seed[0])*dirv[0] + (WY[sel]-seed[1])*dirv[1]
    t = d0[sel]
    lo, hi = np.percentile(u, 0.3), np.percentile(u, 99.7)
    pts = []; ws = []
    for uu in np.arange(lo, hi, step):
        mm = (u >= uu) & (u < uu+step)
        if mm.sum() < 100: continue
        tt = t[mm]
        c_ = float(np.median(tt))
        near = np.abs(tt-c_) < half_cor
        if near.sum() < 80: continue
        c_ = float(np.median(tt[near]))
        half = (np.percentile(tt[near], 95)-np.percentile(tt[near], 5))/2.0
        if half < wmin or half > wmax: continue
        pts.append([seed[0]+dirv[0]*(uu+step/2)+nv[0]*c_, seed[1]+dirv[1]*(uu+step/2)+nv[1]*c_])
        ws.append(half*2)
    if len(pts) < 5: return None
    P = np.array(pts)
    for i2 in range(len(P)):
        s0 = max(0, i2-2); s1 = min(len(P), i2+3)
        P[i2] = P[s0:s1].mean(0)
    return {"pts": [[round(float(x), 2), round(float(y), 2)] for x, y in P],
            "width": round(float(np.median(ws)), 2)}

canals = []
# main canal: local PCA right at the bridge, then a straight run along it
_d2 = (WX-bridge[0])**2 + (WY-bridge[1])**2
_loc = _d2 < 250.0**2
if _loc.sum() > 500:
    LX = WX[_loc]; LY = WY[_loc]
    _c = np.cov(np.stack([LX-LX.mean(), LY-LY.mean()]))
    _w, _v = np.linalg.eigh(_c)
    _ax = _v[:, np.argmax(_w)]; _ax /= np.linalg.norm(_ax)
    _nv = np.array([-_ax[1], _ax[0]])
    _off = float(np.median((LX-bridge[0])*_nv[0] + (LY-bridge[1])*_nv[1]))
    _base = np.array(bridge) + _nv*_off
    _half = (np.percentile((LX-_base[0])*_nv[0]+(LY-_base[1])*_nv[1], 95) -
             np.percentile((LX-_base[0])*_nv[0]+(LY-_base[1])*_nv[1], 5))/2.0
    _main = {"pts": [[round(float(_base[0]+_ax[0]*u2), 2), round(float(_base[1]+_ax[1]*u2), 2)]
                     for u2 in np.arange(-1200, 1201, 40)],
             "width": round(float(min(34.0, max(12.0, _half*2))), 2)}
    print("main canal: dir", np.round(_ax, 3), "width %.1f m" % _main["width"], flush=True)
else:
    _main = None
for seed, dv, tag, kw in (((700.0, 520.0), (0.98, -0.20), "east-west", dict(half_win=55.0, half_cor=34.0)),):
    r = trace(seed, dv, **kw)
    if r is None:
        print("trace failed:", tag, flush=True); continue
    print("canal %s: %d pts, span %.0f m, width %.1f m" %
          (tag, len(r["pts"]), LineString(r["pts"]).length, r["width"]), flush=True)
    canals.append(r)
json.dump(canals, open(D+'canal2.json', 'w'))
print("saved canal2.json", len(canals), flush=True)

# check overlay
from PIL import ImageDraw
crop = im.crop((0, 0, im.size[0], im.size[1])).resize((1100, 1100), Image.LANCZOS)
dr = ImageDraw.Draw(crop, 'RGBA')
sc = 1100.0/Wm
for c in canals:
    poly = LineString(c["pts"]).buffer(c["width"]/2.0, cap_style=2)
    for g in ([poly] if poly.geom_type == 'Polygon' else list(poly.geoms)):
        dr.polygon([(q[0]*sc, 1100-q[1]*sc*Hm/Wm) for q in g.exterior.coords],
                   outline=(0, 220, 255, 255), fill=(0, 220, 255, 70))
crop.save(D+'chk_water2.jpg', quality=88)
print("saved chk_water2.jpg", flush=True)
