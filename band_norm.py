"""Align the facade tiles' cornice band bottoms to one V.

Measured, not scanned blind. The column-1 tiles (tx=1) all carry the band at rows 132-150,
which is V 0.414 at its bottom edge, and that is the reference. Three column-0 tiles
(rows 1, 3 and 5) carry the same feature at rows 166-170, V 0.336. The other column-0 tiles
have no full-width band at all, so there is nothing to align there.

Only the band rows move. The rows they vacate are filled with the wall colour taken from
just above the band, so windows, the storey edges and the shopfront are untouched. The
band keeps its own thickness: a thicker cornice on one building family is two building
types, not a defect.
"""
import numpy as np
from PIL import Image

ATLAS = 'atlas/sarabium_atlas.jpg'
TILE_H, TILE_W = 256, 512
REF_BOTTOM_Y = 150          # column-1 band bottom row inside a tile
BANDS = {1: (166, 170), 3: (166, 170), 5: (166, 170)}   # column-0 tile row -> band rows

A = np.asarray(Image.open(ATLAS).convert('RGB'), np.float32) / 255.0
OUT = A.copy()
moved = []
for ty, (y0, y1) in BANDS.items():
    tx = 0
    by, bx = ty*TILE_H, tx*TILE_W
    T = A[by:by+TILE_H, bx:bx+TILE_W]
    hgt = y1 - y0 + 1
    new_y1 = REF_BOTTOM_Y
    new_y0 = new_y1 - hgt + 1
    band = T[y0:y1+1].copy()
    fill = np.median(T[y0-16:y0-4].reshape(-1, 3), axis=0)
    OUT[by+y0:by+y1+1, bx:bx+TILE_W] = fill[None, None, :]
    OUT[by+new_y0:by+new_y1+1, bx:bx+TILE_W] = band
    moved.append((ty, y0, y1, new_y0, new_y1))
    print('tile row %d col 0: band %d-%d -> %d-%d  fill rgb %s' % (
        ty, y0, y1, new_y0, new_y1, np.round(fill, 3)))
print('bands moved:', len(moved))
Image.fromarray((np.clip(OUT, 0, 1)*255).astype(np.uint8)).save(ATLAS, quality=95)
