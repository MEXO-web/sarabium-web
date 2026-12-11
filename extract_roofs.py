import json, math, sys, pickle, os
import numpy as np
from PIL import Image, ImageDraw
from shapely.geometry import Polygon, LineString, box as sbox, MultiPolygon
from shapely.ops import unary_union

import os as _os
D = _os.environ.get('SARABIUM_DIR') or (_os.path.dirname(_os.path.abspath(__file__)) + '/')
f = json.load(open(D+'frame_fx.json'))
MX = 111320*math.cos(math.radians((f['N']+f['S'])/2)); MY = 110574
MPP = 0.2573
def m(lat, lon): return ((lon-f['W'])*MX, (lat-f['S'])*MY)
Wm = (f['E']-f['W'])*MX; Hm = (f['N']-f['S'])*MY

im = Image.open(D+'frame_fx_z19.jpg').convert('RGB')
FULLW, FULLH = im.size
DS = 2                                   # downsample factor
pp = MPP*DS                              # metres per pixel in working grid
GW, GH = FULLW//DS, FULLH//DS
a = np.asarray(im.resize((GW, GH), Image.BILINEAR), dtype=np.float32)/255.0

def px(x, y): return (x/pp, GH - y/pp)   # metres -> (col,row)

R, G, B = a[:, :, 0], a[:, :, 1], a[:, :, 2]
mx = a.max(2); mn = a.min(2)
bright = a.mean(2)
sat = (mx-mn)/(mx+1e-4)
def boxf(A, k):
    p = k//2
    Ap = np.pad(A, ((p, k-1-p), (p, k-1-p)), mode='edge')
    c = np.cumsum(np.cumsum(Ap, 0), 1)
    c = np.pad(c, ((1, 0), (1, 0)))
    h, w = A.shape
    return (c[k:k+h, k:k+w]-c[0:h, k:k+w]-c[k:k+h, 0:w]+c[0:h, 0:w])/(k*k)
std5 = np.sqrt(np.maximum(boxf(a.mean(2)**2, 5)-boxf(a.mean(2), 5)**2, 0))
feats = np.stack([bright, sat, std5, a[:, :, 0]-a[:, :, 2]], -1)

# ---- masks of known stuff ----
polys = json.load(open(D+'polys_x_m.json'))
known = Image.new('L', (GW, GH), 0); dk = ImageDraw.Draw(known)
for P in polys:
    if len(P) < 3: continue
    dk.polygon([px(x, y) for x, y in P], fill=255)
known = np.asarray(known) > 0

import xml.etree.ElementTree as ET
t = ET.parse(D+'osm_2km.osm'); root = t.getroot()
nodes = {n.get('id'): (float(n.get('lat')), float(n.get('lon'))) for n in root.findall('node')}
roadm = Image.new('L', (GW, GH), 0); dr = ImageDraw.Draw(roadm)
railbuf = Image.new('L', (GW, GH), 0); drl = ImageDraw.Draw(railbuf)
RW = {'secondary': 12.0, 'tertiary': 10.0, 'primary': 12.0, 'trunk': 12.0,
      'residential': 9.0, 'unclassified': 6.5, 'service': 4.5, 'track': 4.0}
for w in root.findall('way'):
    tags = {g.get('k'): g.get('v') for g in w.findall('tag')}
    nds = [nodes[x.get('ref')] for x in w.findall('nd') if x.get('ref') in nodes]
    if len(nds) < 2: continue
    hw, rw = tags.get('highway'), tags.get('railway')
    if hw in RW:
        dr.line([px(*m(*q)) for q in nds], fill=255, width=int((RW[hw]+7.0)/pp))
    if rw == 'rail':
        drl.line([px(*m(*q)) for q in nds], fill=255, width=int(9.0/pp))
roadm = np.asarray(roadm) > 0
railbuf = np.asarray(railbuf) > 0

canal = json.load(open(D+'canal_centerline.json'))
old = {"S": 30.4740555, "N": 30.4793455, "W": 32.3188289, "E": 32.3231860}
oMX = 111320*math.cos(math.radians((old["N"]+old["S"])/2)); oMY = 110574
oHm = (old["N"]-old["S"])*oMY
cp = []
for x, y in canal:
    lat = old["S"]+(oHm-y*0.2575)/oMY; lon = old["W"]+x*0.2575/oMX
    cp.append(px(*m(lat, lon)))
canalm = Image.new('L', (GW, GH), 0); dc = ImageDraw.Draw(canalm)
dc.line(cp, fill=255, width=int(26.0/pp))
canalm = np.asarray(canalm) > 0

excl = known | roadm | railbuf | canalm

# ---- train a Fisher discriminant: known-roof pixels vs open ground ----
rng = np.random.default_rng(7)
def sample(mask, n):
    idx = np.flatnonzero(mask.ravel())
    return idx[rng.choice(idx.size, size=min(n, idx.size), replace=False)]
pos = sample(known, 200000)
neg_pool = (~excl) & (~known)
neg = sample(neg_pool, 200000)
Xp = feats.reshape(-1, 4)[pos]; Xn = feats.reshape(-1, 4)[neg]
m1, m0 = Xp.mean(0), Xn.mean(0)
S1 = np.cov(Xp.T)+np.eye(4)*1e-4; S0 = np.cov(Xn.T)+np.eye(4)*1e-4
wv = np.linalg.solve(S1+S0, m1-m0)
sc = feats.reshape(-1, 4)@wv
sp, sn = sc[pos], sc[neg]
thr = float(np.quantile(sn, float(os.environ.get('Q','0.85'))))
print("weights", np.round(wv, 3), "thr", round(thr, 3),
      "known pass", round(float((sp > thr).mean()), 3),
      "neg pass", round(float((sn > thr).mean()), 3), flush=True)
mask = (sc.reshape(GH, GW) > thr) & (~excl)

# ---- morphology (open then close) ----
def ero(A, k=1):
    o = A.copy()
    for dy in range(-k, k+1):
        for dx in range(-k, k+1):
            o &= np.roll(np.roll(A, dy, 0), dx, 1)
    return o
def dil(A, k=1):
    o = A.copy()
    for dy in range(-k, k+1):
        for dx in range(-k, k+1):
            o |= np.roll(np.roll(A, dy, 0), dx, 1)
    return o
mask = dil(ero(mask, 1), 1)
mask = ero(dil(mask, 1), 1)

# ---- connected components via row-run union-find ----
def label(A):
    lab = np.zeros(A.shape, np.int32); nxt = 1
    parent = [0]
    def find(x):
        while parent[x] != x:
            parent[x] = parent[parent[x]]; x = parent[x]
        return x
    def uni(x, y):
        x, y = find(x), find(y)
        if x != y: parent[max(x, y)] = min(x, y)
    prev = []
    for r in range(A.shape[0]):
        row = A[r]; runs = []
        if row.any():
            d = np.diff(np.concatenate(([0], row.view(np.int8), [0])))
            st = np.flatnonzero(d == 1); en = np.flatnonzero(d == -1)
            for s_, e_ in zip(st, en):
                runs.append((s_, e_))
        for (s_, e_) in runs:
            lab[r, s_:e_] = nxt; parent.append(nxt); nxt += 1
        i = j = 0
        while i < len(prev) and j < len(runs):
            ps, pe = prev[i]; cs, ce = runs[j]
            if pe <= cs: i += 1
            elif ce <= ps: j += 1
            else:
                uni(lab[r-1, ps], lab[r, cs]); 
                if pe < ce: i += 1
                else: j += 1
        prev = runs
    return lab, parent, find
lab, parent, find = label(mask)
flat = lab.ravel()
roots = np.array([find(i) for i in range(len(parent))])
flat2 = roots[flat].reshape(lab.shape)
flat2[~mask] = 0
ids, cnts = np.unique(flat2, return_counts=True)
print("components", len(ids)-1, flush=True)

keep = []; big = []
minA = float(os.environ.get('MINA','26.0')); maxA = float(os.environ.get('MAXA','2200.0'))
for i, c in zip(ids, cnts):
    if i == 0: continue
    area = c*pp*pp
    if area > maxA:
        big.append(int(i)); continue
    if area < minA: continue
    ys, xs = np.where(flat2 == i)
    wpx = xs.max()-xs.min()+1; hpx = ys.max()-ys.min()+1
    if max(wpx, hpx)/max(1, min(wpx, hpx)) > float(os.environ.get('ASP','8')): continue
    if c/(wpx*hpx) < float(os.environ.get('FILL','0.50')): continue
    keep.append((int(i), float(area), int(xs.min()), int(xs.max()), int(ys.min()), int(ys.max())))
print("kept", len(keep), flush=True)

def poly_of(i):
    ys, xs = np.where(flat2 == i)
    pts = []
    # boundary pixels only, subsampled
    edge = np.zeros((ys.max()-ys.min()+3, xs.max()-xs.min()+3), bool)
    sub = (flat2[ys.min():ys.max()+1, xs.min():xs.max()+1] == i)
    er = sub & ~np.pad(sub[1:-1, 1:-1], 1, constant_values=False)
    eys, exs = np.where(er)
    if len(eys) < 3: return None
    st = max(1, len(eys)//220)
    pts = [((xs.min()+exs[k])*pp, (GH-(ys.min()+eys[k]))*pp) for k in range(0, len(eys), st)]
    try:
        P = Polygon(pts).convex_hull.minimum_rotated_rectangle
    except Exception:
        return None
    if P.is_empty or P.area < minA*0.5: return None
    return P.simplify(0.3)

def ring_mean(i, x0, x1, y0, y1, pad=6):
    ys, xs = np.where(flat2[y0:y1+1, x0:x1+1] == i)
    if len(ys) == 0: return None, None
    inside = float(bright[ys+y0, xs+x0].mean())
    yy0 = max(0, y0-pad); yy1 = min(GH-1, y1+pad)
    xx0 = max(0, x0-pad); xx1 = min(GW-1, x1+pad)
    blk = bright[yy0:yy1+1, xx0:xx1+1]
    lbl = flat2[yy0:yy1+1, xx0:xx1+1]
    ring = (lbl != i) & (lbl == 0)
    if ring.sum() < 20: return inside, None
    return inside, float(blk[ring].mean())

newp = []
nrej = 0
for i, area, x0, x1, y0, y1 in keep:
    P = poly_of(i)
    if P is None: continue
    if P.area > maxA: continue
    inn, rng = ring_mean(i, x0, x1, y0, y1)
    if inn is None or rng is None or inn - rng < float(os.environ.get('CTR','0.025')):
        nrej += 1; continue
    newp.append([[round(x, 2), round(y, 2)] for x, y in list(P.exterior.coords)[:-1]])
print("new polys", len(newp), "rejected by contrast", nrej, flush=True)
# --- split big merged blobs into building-sized cells that are mostly roof ---
split = []
CH = max(4, int(8.0/pp)); CW = CH
for bi in big:
    ys, xs = np.where(flat2 == bi)
    if len(ys) < 200: continue
    y0, y1, x0, x1 = ys.min(), ys.max(), xs.min(), xs.max()
    sub = (flat2[y0:y1+1, x0:x1+1] == bi)
    for r0 in range(0, sub.shape[0]-CH+1, CH):
        for c0 in range(0, sub.shape[1]-CW+1, CW):
            if sub[r0:r0+CH, c0:c0+CW].mean() > 0.86:
                X0 = (x0+c0)*pp; X1 = (x0+c0+CW)*pp
                Y0 = (GH-(y0+r0))*pp; Y1 = (GH-(y0+r0+CH))*pp
                split.append([[round(X0, 2), round(Y0, 2)], [round(X1, 2), round(Y0, 2)],
                              [round(X1, 2), round(Y1, 2)], [round(X0, 2), round(Y1, 2)]])
print("split cells from", len(big), "big blobs:", len(split), flush=True)
newp = newp + split
json.dump(newp, open(D+os.environ.get('OUT','roofs_auto.json'), 'w'))
import gc
try:
    del feats, sc, mask, lab, flat2, roots, flat
except Exception:
    pass
gc.collect()

# ---- overlay for visual check ----
ov = Image.open(D+'frame_fx_z19.jpg').convert('RGB').resize((GW, GH), Image.BILINEAR)
dv = ImageDraw.Draw(ov, 'RGBA')
for P in polys:
    dv.polygon([px(x, y) for x, y in P], outline=(0, 120, 255, 255))
for P in newp:
    dv.polygon([px(x, y) for x, y in P], outline=(255, 40, 40, 255), fill=(255, 40, 40, 40))
cx, cy = m(30.47593, 32.32099)
half = int(210/pp)
ov.crop((int(cx/pp)-half, int(GH-cy/pp)-half, int(cx/pp)+half, int(GH-cy/pp)+half)).resize((1000, 1000), Image.LANCZOS).save(D+'ov_cross.jpg', quality=90)
ov.resize((1400, int(1400*GH/GW)), Image.LANCZOS).save(D+'ov_full.jpg', quality=88)
print("overlays saved", flush=True)
