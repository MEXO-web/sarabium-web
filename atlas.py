"""Build the single 2048x2048 atlas for the web export.

One page, one material. Left half: facade detail drawn procedurally in the palette the
renderer uses - wall courses, window rows with frames, sills, shutters, balcony rails,
shopfront bands and striped awnings. Right half: the Arabic shop sign artwork already
rendered by signs.py, packed as wide tiles.

Tile grid (all coordinates in the atlas, top-left origin):
  facade region  x 0..1023, y 0..2047, 2 columns x 8 rows of 512x256
  sign region    x 1024..2047, y 0..2047, 4 columns x 32 rows of 256x64 (128 faces)

Run:  python3 atlas.py   ->  atlas/sarabium_atlas.jpg
"""
import json, math, os, pickle, random
import numpy as np
from PIL import Image, ImageDraw

D = os.environ.get('SARABIUM_DIR') or (os.path.dirname(os.path.abspath(__file__)) + '/')
OUT = D + 'atlas/'
os.makedirs(OUT, exist_ok=True)

PAL = [(0.55, 0.31, 0.22), (0.68, 0.48, 0.27), (0.78, 0.70, 0.54), (0.52, 0.50, 0.46),
       (0.70, 0.43, 0.33), (0.46, 0.25, 0.19), (0.82, 0.75, 0.62), (0.58, 0.40, 0.24)]


def px(c, k=1.0):
    return tuple(max(0, min(255, int(255 * v * k))) for v in c)


def noise(dr, box, base, amp=0.06, n=900, seed=1):
    rnd = random.Random(seed)
    x0, y0, x1, y1 = box
    for _ in range(n):
        x = rnd.randint(x0, x1 - 1); y = rnd.randint(y0, y1 - 1)
        k = 1.0 + rnd.uniform(-amp, amp)
        dr.point((x, y), fill=px(base, k))


def wall_tile(dr, box, base, seed, floors=1, shop=False, shutters=False, balcony=False):
    """One facade tile: wall courses, window row, optional shopfront band."""
    x0, y0, x1, y1 = box
    w, h = x1 - x0, y1 - y0
    dr.rectangle(box, fill=px(base))
    noise(dr, box, base, 0.07, n=w * h // 40, seed=seed)
    # brick courses
    for y in range(y0, y1, 8):
        dr.line([(x0, y), (x1, y)], fill=px(base, 0.93), width=1)
    # grime at the bottom
    for i in range(h // 8):
        k = 0.90 - 0.10 * (i / max(1, h / 8))
        dr.line([(x0, y1 - 1 - i), (x1, y1 - 1 - i)], fill=px(base, k), width=1)
    wy = y0 + int(h * 0.18)
    wh = int(h * 0.46)
    nwin = 3
    gap = w // (nwin + 1)
    for k in range(nwin):
        cx = x0 + gap // 2 + k * gap
        ww = int(gap * 0.62)
        dr.rectangle([cx - ww // 2 - 3, wy - 3, cx + ww // 2 + 3, wy + wh + 3], fill=px(base, 0.80))
        dr.rectangle([cx - ww // 2, wy, cx + ww // 2, wy + wh], fill=px((0.055, 0.065, 0.085)))
        dr.line([(cx - ww // 2, wy), (cx - ww // 2, wy + wh)], fill=px((0.70, 0.72, 0.74)), width=3)
        dr.line([(cx - ww // 2, wy + wh // 2), (cx + ww // 2, wy + wh // 2)], fill=px((0.66, 0.68, 0.70)), width=2)
        # Sill highlight and its shadow, on the shopfront family only. On the plain family
        # this band sat at 65 percent of the storey (atlas rows 166-170) while the shopfront
        # cornice sits at 53 percent, so the facade line stepped at every ground floor.
        # Deleted rather than moved: there is nothing below it to move, and it cannot land
        # on a window. The window keeps its frame edge and its dark glass.
        if shop:
            dr.rectangle([cx - ww // 2 - 4, wy + wh + 3, cx + ww // 2 + 4, wy + wh + 8], fill=px(base, 1.16))
            dr.rectangle([cx - ww // 2 - 4, wy + wh + 8, cx + ww // 2 + 4, wy + wh + 12], fill=px(base, 0.62))
        if shutters and k % 2 == 0:
            dr.rectangle([cx - ww // 2 - 12, wy - 2, cx - ww // 2 - 2, wy + wh + 2], fill=px((0.30, 0.34, 0.38)))
            dr.rectangle([cx + ww // 2 + 2, wy - 2, cx + ww // 2 + 12, wy + wh + 2], fill=px((0.30, 0.34, 0.38)))
    if balcony:
        by = wy + wh + 12
        dr.line([(x0 + 6, by), (x1 - 6, by)], fill=px((0.34, 0.33, 0.31)), width=3)
        for bx in range(x0 + 6, x1 - 6, 9):
            dr.line([(bx, by), (bx, by + 16)], fill=px((0.34, 0.33, 0.31)), width=2)
        dr.line([(x0 + 6, by + 16), (x1 - 6, by + 16)], fill=px((0.34, 0.33, 0.31)), width=3)
    # cornice shadow at the top of the tile, so every floor line reads from the street
    dr.rectangle([x0, y0, x1, y0 + 12], fill=px(base, 0.70))
    dr.line([(x0, y0 + 12), (x1, y0 + 12)], fill=px(base, 1.14), width=2)
    if shop:
        sy = y0 + int(h * 0.62)
        dr.rectangle([x0, sy - 30, x1, sy], fill=px((0.36, 0.22, 0.18)))
        dr.rectangle([x0 + 10, sy - 26, x1 - 10, sy - 8], fill=px((0.80, 0.74, 0.60)))
        dr.rectangle([x0, sy, x1, sy + 7], fill=px((0.42, 0.40, 0.36)))
        dr.rectangle([x0, y1 - 20, x1, y1], fill=px((0.26, 0.24, 0.22)))
        bays = 4
        bw = (x1 - x0) // bays
        for b in range(bays):
            gx0 = x0 + b * bw + 5; gx1 = x0 + (b + 1) * bw - 5
            if b == 1:
                dr.rectangle([gx0, sy + 7, gx1, y1], fill=px((0.18, 0.15, 0.12)))
                dr.rectangle([gx0 + 4, sy + 12, gx1 - 4, y1 - 8], fill=px((0.055, 0.055, 0.06)))
                dr.rectangle([gx0 + 4, y1 - 10, gx1 - 4, y1 - 6], fill=px((0.55, 0.52, 0.46)))
                dr.line([(gx0 + 9, sy + 46), (gx0 + 9, sy + 52)], fill=px((0.78, 0.74, 0.62)), width=3)
                dr.line([(gx0, sy + 7), (gx0, y1)], fill=px((0.54, 0.52, 0.48)), width=3)
                dr.line([(gx1, sy + 7), (gx1, y1)], fill=px((0.54, 0.52, 0.48)), width=3)
                continue
            # A shopfront with a black hole behind it reads as a missing wall, not a shop.
            # The window now has a lit interior: a warmer, lighter back panel, a counter
            # band and a floor reflection, so the opening reads as a room from the street.
            dr.rectangle([gx0, sy + 7, gx1, y1 - 20], fill=px((0.16, 0.17, 0.19)))
            dr.rectangle([gx0 + 4, sy + 16, gx1 - 4, y1 - 34], fill=px((0.52, 0.47, 0.36)))
            dr.rectangle([gx0 + 6, sy + 30, gx1 - 6, y1 - 44], fill=px((0.68, 0.60, 0.44)))
            dr.rectangle([gx0 + 6, y1 - 52, gx1 - 6, y1 - 40], fill=px((0.42, 0.34, 0.24)))
            for sh in range(3):
                yy = sy + 28 + sh * 16
                dr.line([(gx0 + 6, yy), (gx1 - 6, yy)], fill=px((0.30, 0.28, 0.24)), width=2)
            dr.line([(gx0, sy + 7), (gx0, y1 - 20)], fill=px((0.56, 0.54, 0.50)), width=3)
            dr.line([(gx1, sy + 7), (gx1, y1 - 20)], fill=px((0.56, 0.54, 0.50)), width=3)
            dr.line([(gx0 + 4, y1 - 20), (gx1 - 4, y1 - 20)], fill=px((0.56, 0.54, 0.50)), width=3)


def awning_tile(dr, box, c1, c2):
    x0, y0, x1, y1 = box
    dr.rectangle(box, fill=px(c1))
    step = 32
    for i, x in enumerate(range(x0, x1, step)):
        dr.rectangle([x, y0, min(x + step, x1), y1], fill=px(c1 if i % 2 == 0 else c2))
    for i in range(0, x1 - x0, 4):
        dr.line([(x0 + i, y0), (x0 + i, y1)], fill=px(c1, 0.94), width=1)


atlas = Image.new('RGB', (2048, 2048), (128, 128, 128))
dr = ImageDraw.Draw(atlas)
tiles = {}
fmeta = {}

# ---- facade tiles: 2 x 8 of 512 x 256 ---------------------------------------------
# One plain tile and one shopfront tile per wall colour, so a building can use the plain
# tile above the ground floor and the shopfront tile at street level. Before this, only
# 4 of 16 tiles had a shopfront band, and the band repeated on every floor.
n = 0
for row in range(8):
    for col in range(2):
        box = [col * 512, row * 256, col * 512 + 512, row * 256 + 256]
        base = PAL[(row * 2 + col) % len(PAL)]
        shop = (col == 1)
        if row == 7:
            awning_tile(dr, box, (0.72, 0.30, 0.26), (0.90, 0.88, 0.84))
        else:
            wall_tile(dr, box, base, seed=row * 2 + col + 1,
                      shop=shop, shutters=(row % 2 == 1), balcony=(row % 4 == 1))
        tiles['facade_%d' % n] = [box[0] / 2048.0, box[1] / 2048.0, box[2] / 2048.0, box[3] / 2048.0]
        fmeta['facade_%d' % n] = {'base': (row * 2 + col) % len(PAL), 'shop': bool(shop),
                                  'awning': row == 7}
        n += 1

# ---- sign tiles: 2 x 16 of 512 x 128, the most used artwork first ------------------
signs = []
try:
    TEX = pickle.load(open(D + 'tris_fx.pkl', 'rb')).get('TEX', [])
    cnt = {}
    for q in TEX:
        cnt[q[4]] = cnt.get(q[4], 0) + 1
    signs = [p for p, _ in sorted(cnt.items(), key=lambda kv: -kv[1])]
except Exception as e:
    print('no sign list:', e)
signs = signs[:128]
STW, STH, SCOLS = 256, 64, 4
for i, pth in enumerate(signs):
    row, col = divmod(i, SCOLS)
    box = (1024 + col * STW, row * STH, 1024 + col * STW + STW, row * STH + STH)
    try:
        im = Image.open(pth).convert('RGB')
        r = min(STW / im.width, STH / im.height)
        im = im.resize((max(1, int(im.width * r)), max(1, int(im.height * r))), Image.LANCZOS)
        atlas.paste(im, (box[0] + (STW - im.width) // 2, box[1] + (STH - im.height) // 2))
    except Exception as e:
        dr.rectangle(box, fill=(90, 90, 90))
    tiles['sign_%02d' % i] = [box[0] / 2048.0, box[1] / 2048.0, box[2] / 2048.0, box[3] / 2048.0]

atlas.save(OUT + 'sarabium_atlas.jpg', quality=84)
json.dump({"size": 2048, "tiles": tiles, "facade_meta": fmeta, "sign_images": [os.path.basename(p) for p in signs]},
          open(OUT + 'sarabium_atlas.json', 'w'), indent=1)
print('atlas', OUT + 'sarabium_atlas.jpg', os.path.getsize(OUT + 'sarabium_atlas.jpg') // 1024, 'KB',
      'facade tiles', n, 'sign tiles', len(signs), flush=True)
