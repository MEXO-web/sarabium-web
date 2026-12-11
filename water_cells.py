import json, math
import numpy as np
from PIL import Image, ImageDraw
import xml.etree.ElementTree as ET

import os as _os
D = _os.environ.get('SARABIUM_DIR') or (_os.path.dirname(_os.path.abspath(__file__)) + '/')
f = json.load(open(D+'frame_fx.json'))
MX = 111320*math.cos(math.radians((f['N']+f['S'])/2)); MY = 110574
Wm = (f['E']-f['W'])*MX; Hm = (f['N']-f['S'])*MY
def m(lat, lon): return ((lon-f['W'])*MX, (lat-f['S'])*MY)
import os
SHEET = D+'frame_fx_z19.jpg' if os.path.exists(D+'frame_fx_z19.jpg') else D+'frame_sheet_z18.jpg'
DS = 2
MPP = Wm/Image.open(SHEET).size[0]; pp = MPP*DS
im = Image.open(SHEET).convert('RGB')
GW, GH = im.size[0]//DS, im.size[1]//DS
a = np.asarray(im.resize((GW, GH), Image.BILINEAR), dtype=np.float32)/255.0
R, G, B = a[:, :, 0], a[:, :, 1], a[:, :, 2]
br = a.mean(2)
def px(x, y): return (x/pp, GH-y/pp)

known = Image.new('L', (GW, GH), 0); dk = ImageDraw.Draw(known)
for P in json.load(open(D+'polys_x_m.json')):
    if len(P) < 3: continue
    dk.polygon([px(x, y) for x, y in P], fill=255)
known = np.asarray(known) > 0

t = ET.parse(D+'osm_2km.osm'); root = t.getroot()
nodes = {n.get('id'): (float(n.get('lat')), float(n.get('lon'))) for n in root.findall('node')}
roadm = Image.new('L', (GW, GH), 0); dr = ImageDraw.Draw(roadm)
RW = {'secondary': 12.0, 'tertiary': 10.0, 'primary': 12.0, 'trunk': 12.0,
      'residential': 9.0, 'unclassified': 6.5, 'service': 4.5, 'track': 4.0}
for w in root.findall('way'):
    tags = {g.get('k'): g.get('v') for g in w.findall('tag')}
    nds = [nodes[x.get('ref')] for x in w.findall('nd') if x.get('ref') in nodes]
    if len(nds) < 2: continue
    hw = tags.get('highway')
    if hw in RW:
        dr.line([px(*m(*q)) for q in nds], fill=255, width=int((RW[hw]+6.0)/pp))
roadm = np.asarray(roadm) > 0

# dark blue-green, minus buildings and roads, then keep only solid clusters
water = (br < 0.50) & (B > R*1.00) & (B > G*0.97) & (G < 0.46) & (~known) & (~roadm)
print("water px", int(water.sum()), flush=True)
CS = 4.0
cw = max(1, int(round(CS/pp)))
cells = []
ny = GH//cw; nx = GW//cw
for j in range(ny):
    for i in range(nx):
        blk = water[j*cw:(j+1)*cw, i*cw:(i+1)*cw]
        if blk.mean() >= 0.45:
            cells.append((i, j))
# keep only cells that sit in a solid cluster: kill scattered dark fields
S = set(cells)
def nb(c):
    n = 0
    for dx in (-1, 0, 1):
        for dy in (-1, 0, 1):
            if dx == 0 and dy == 0: continue
            if (c[0]+dx, c[1]+dy) in S: n += 1
    return n
solid = set(c for c in cells if nb(c) >= 5)
grown = set(solid)
for c in solid:
    for dx in (-1, 0, 1):
        for dy in (-1, 0, 1):
            k = (c[0]+dx, c[1]+dy)
            if k in S: grown.add(k)
cells = [[round((i+0.5)*cw*pp, 1), round((GH-(j+0.5)*cw)*pp, 1)] for i, j in sorted(grown)]
print("water cells", len(cells), "solid", len(solid), flush=True)
import os as _os
_prev = None
if _os.path.exists(D+'water_cells.json'):
    try: _prev = len(json.load(open(D+'water_cells.json'))['cells'])
    except Exception: _prev = None
if len(cells) < 200 and _prev:
    print("only %d water cells found with this sheet (%d committed) - the colour thresholds were tuned on the"
          " z19 sheet, so the committed water_cells.json is kept" % (len(cells), _prev), flush=True)
else:
    json.dump({"cs": CS, "cells": cells}, open(D+'water_cells.json', 'w'))
    print("water_cells.json written with %d cells" % len(cells), flush=True)

ov = im.resize((1100, 1100), Image.LANCZOS)
dv = ImageDraw.Draw(ov, 'RGBA')
sc = 1100.0/Wm
for x, y in cells:
    dv.rectangle([x*sc-2.2, 1100-y*sc*Hm/Wm-2.2, x*sc+2.2, 1100-y*sc*Hm/Wm+2.2], fill=(0, 220, 255, 200))
ov.save(D+'chk_water3.jpg', quality=88)
print("saved chk_water3.jpg", flush=True)
