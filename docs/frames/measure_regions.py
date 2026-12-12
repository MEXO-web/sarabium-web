import numpy as np
from PIL import Image

def load(p):
    return np.asarray(Image.open(p).convert('RGB')).astype(np.float32)

def lum(a):
    return 0.2126*a[...,0] + 0.7152*a[...,1] + 0.0722*a[...,2]

def region(a, y0, y1, x0, x1):
    h, w, _ = a.shape
    return a[int(h*y0):int(h*y1), int(w*x0):int(w*x1)].reshape(-1, 3)

def stat(name, px):
    L = 0.2126*px[:,0] + 0.7152*px[:,1] + 0.0722*px[:,2]
    m = px.mean(0)
    print('%-28s n=%7d  meanRGB %s  lum p2 %.1f p50 %.1f p98 %.1f  maxRGB %s' % (
        name, len(px), np.round(m, 1), np.percentile(L, 2), np.percentile(L, 50),
        np.percentile(L, 98), np.round(px.max(0), 0)))
    if m.max() > 0:
        print('%-28s normalised to B=1: %.3f %.3f %.3f' % ('', m[0]/m[2], m[1]/m[2], 1.0))

print('### 4270 city at night')
a = load('4270-gta5-observing-the-city-at-night.jpg')
city = region(a, 0.15, 0.45, 0.05, 0.95)
L = 0.2126*city[:,0] + 0.7152*city[:,1] + 0.0722*city[:,2]
lit = city[L > 120]
warm = lit[lit[:,0] > lit[:,2]]
cool = lit[lit[:,0] <= lit[:,2]]
print('lit city pixels (lum>120): %d of %d = %.2f%%' % (len(lit), len(city), 100*len(lit)/len(city)))
print('  warm (R>B) %d = %.1f%%  mean RGB %s' % (len(warm), 100*len(warm)/len(lit), np.round(warm.mean(0), 1)))
print('  cool (R<=B) %d = %.1f%%  mean RGB %s' % (len(cool), 100*len(cool)/len(lit), np.round(cool.mean(0), 1)))
stat('city mid-tones', city)
dark = a.reshape(-1, 3)
Ls = lum(a).ravel()
stat('frame darkest 20%', dark[Ls < np.percentile(Ls, 20)])
stat('frame brightest 2%', dark[Ls > np.percentile(Ls, 98)])

print()
print('### 4258 vinewood at night')
a = load('4258-gta5-flying-by-vinewood-at-night.jpg')
stat('hillside terrain', region(a, 0.44, 0.56, 0.02, 0.28))
stat('hillside upper', region(a, 0.30, 0.38, 0.02, 0.20))
stat('sky top band', region(a, 0.0, 0.06, 0.05, 0.95))
stat('sky mid band', region(a, 0.12, 0.20, 0.05, 0.35))
stat('sky above horizon', region(a, 0.26, 0.32, 0.05, 0.30))
stat('city glow band', region(a, 0.30, 0.36, 0.35, 0.75))

print()
print('### 3552 street at midnight')
a = load('3552-gta5-midnight-street-chase.jpg')
stat('lamp pools (lum>190)', region(a, 0.0, 1.0, 0.0, 1.0)[lum(region(a, 0.0, 1.0, 0.0, 1.0)) > 190])
stat('road between lamps', region(a, 0.80, 0.92, 0.30, 0.52))
stat('kerb / lower left', region(a, 0.70, 0.85, 0.02, 0.14))
stat('sky slot top left', region(a, 0.0, 0.05, 0.28, 0.45))

print()
print('### 3761 dusk with moon')
a = load('3761-gta5-big-moon-is-big.jpg')
stat('sky top', region(a, 0.02, 0.08, 0.05, 0.35))
stat('sky near horizon', region(a, 0.30, 0.36, 0.05, 0.30))
stat('dusk cloud pink', region(a, 0.28, 0.34, 0.60, 0.95))
