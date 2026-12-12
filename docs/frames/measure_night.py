import sys, json
import numpy as np
from PIL import Image

def load(p):
    im = Image.open(p).convert('RGB')
    a = np.asarray(im).astype(np.float32)
    return a

def lum(a):
    return 0.2126*a[...,0] + 0.7152*a[...,1] + 0.0722*a[...,2]

def pct(a, q):
    return float(np.percentile(a, q))

def comps(mask):
    """simple 4-connected component labelling, returns list of (area, y0,y1,x0,x1, ys, xs)"""
    h, w = mask.shape
    seen = np.zeros_like(mask, dtype=bool)
    out = []
    idx = np.argwhere(mask)
    for (y, x) in idx:
        if seen[y, x]:
            continue
        stack = [(y, x)]
        seen[y, x] = True
        pts = []
        while stack:
            cy, cx = stack.pop()
            pts.append((cy, cx))
            for dy, dx in ((1,0),(-1,0),(0,1),(0,-1),(1,1),(1,-1),(-1,1),(-1,-1)):
                ny, nx = cy+dy, cx+dx
                if 0 <= ny < h and 0 <= nx < w and mask[ny, nx] and not seen[ny, nx]:
                    seen[ny, nx] = True
                    stack.append((ny, nx))
        pts = np.array(pts)
        out.append((len(pts), pts[:,0].min(), pts[:,0].max(), pts[:,1].min(), pts[:,1].max(), pts))
    out.sort(key=lambda t: -t[0])
    return out

def report(path, sky_frac=0.30, label=''):
    a = load(path)
    h, w, _ = a.shape
    L = lum(a)
    print('=' * 70)
    print('%s  %s  %dx%d' % (label or path, path.split('/')[-1], w, h))
    flat = L.ravel()
    for q in (0.5, 2, 5, 25, 50, 75, 95, 98, 99.5):
        print('  lum p%-5s %7.1f' % (q, np.percentile(flat, q)))
    sky = L[:int(h*sky_frac), :]
    print('  sky(top %.0f%%) mean RGB %s  lum p2 %.1f p50 %.1f p98 %.1f' % (
        sky_frac*100,
        np.round(a[:int(h*sky_frac)].reshape(-1,3).mean(0), 1),
        np.percentile(sky,2), np.percentile(sky,50), np.percentile(sky,98)))
    # vertical gradient down the middle, avoiding edges
    for f in (0.01, 0.03, 0.06, 0.10, 0.15, 0.20, 0.25, 0.30, 0.35):
        row = int(h*f)
        band = a[row:row+3, int(w*0.35):int(w*0.55)].reshape(-1,3)
        print('   y=%.0f%%  RGB %s' % (f*100, np.round(np.median(band, 0), 1)))
    return a, L

def find_moon(path, thr=110, label=''):
    a = load(path); L = lum(a)
    h, w, _ = a.shape
    m = np.zeros_like(L, dtype=bool)
    m[:int(h*0.6), :] = L[:int(h*0.6), :] > thr
    cs = comps(m)
    print('-' * 70)
    print('moon search %s thr=%.0f -> %d comps' % (path.split('/')[-1], thr, len(cs)))
    for c in cs[:5]:
        area, y0, y1, x0, x1, pts = c
        sel = a[pts[:,0], pts[:,1]]
        bright = sel[sel.mean(1) > thr]
        print('   area %5d  bbox y %d-%d x %d-%d  (%d x %d px)  mean RGB %s  max %s' % (
            area, y0, y1, x0, x1, x1-x0+1, y1-y0+1,
            np.round(bright.mean(0), 1) if len(bright) else '-',
            np.round(sel.max(0), 1)))
    return a, L, cs

def stars(path, thr=42, label=''):
    a = load(path); L = lum(a)
    h, w, _ = a.shape
    m = np.zeros_like(L, dtype=bool)
    m[:int(h*0.45), :] = L[:int(h*0.45), :] > thr
    cs = comps(m)
    small = [c for c in cs if 1 <= c[0] <= 12]
    print('-' * 70)
    print('star search %s thr=%.0f: %d small comps in top 45%% (%d x %d px), %.1f per megapixel' % (
        path.split('/')[-1], thr, len(small), w, h, len(small)/((w*h*0.45)/1e6)))
    if small:
        areas = [c[0] for c in small]
        print('   star areas: mean %.2f px, max %d' % (np.mean(areas), max(areas)))

for p in sys.argv[1:]:
    report(p)
    find_moon(p)
    stars(p)
