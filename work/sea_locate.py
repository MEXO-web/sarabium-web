"""Where is the open sea in the shipping map?

The shipping map's water layer spans x 0..1972, z -2013..-12 at y -2.4..0.0. That bounding box
could be a canal running through town or the sea along one edge. This prints the water as a
coarse plan view so the shape is a picture rather than a guess, then measures the width of the
water band at several slices and reports which map edges the water reaches.

Coordinates are the glb's own: x, y up, z. The town occupies roughly x 0..2030, z -2040..0.
"""
import json
import struct

import numpy as np

PATH = '/downloads/sarabium_web/sarabium_web.glb'


def load(path):
    data = open(path, 'rb').read()
    off = 12
    js = None
    binb = None
    magic, ver, total = struct.unpack('<III', data[:12])
    while off < total:
        clen, ctype = struct.unpack('<II', data[off:off + 8])
        chunk = data[off + 8:off + 8 + clen]
        if ctype == 0x4E4F534A:
            js = json.loads(chunk)
        elif ctype == 0x004E4942:
            binb = chunk
        off += 8 + clen
    return data, js, binb


CT = {5121: ('B', 1), 5123: ('H', 2), 5125: ('I', 4), 5126: ('f', 4)}


def acc(g, binb, i):
    a = g['accessors'][i]
    bv = g['bufferViews'][a['bufferView']]
    fmt, sz = CT[a['componentType']]
    n = {'SCALAR': 1, 'VEC2': 2, 'VEC3': 3}[a['type']]
    st = bv.get('byteOffset', 0) + a.get('byteOffset', 0)
    stride = bv.get('byteStride') or sz * n
    out = np.empty((a['count'], n), dtype=np.float32 if fmt == 'f' else np.int64)
    for k in range(a['count']):
        out[k] = struct.unpack_from('<' + fmt * n, binb, st + k * stride)
    return out


def layer(g, binb, name):
    out = []
    for m in g['meshes']:
        if m.get('name') != name:
            continue
        for p in m['primitives']:
            pos = acc(g, binb, p['attributes']['POSITION'])
            if 'indices' in p:
                idx = acc(g, binb, p['indices']).ravel()
                out.append(pos[idx.reshape(-1, 3)])
            else:
                out.append(pos.reshape(-1, 3, 3))
    return np.concatenate(out)


def main():
    data, g, binb = load(PATH)
    W = layer(g, binb, 'water')
    G = layer(g, binb, 'ground')
    print('water tris %d   ground tris %d' % (len(W), len(G)))
    for nm, T in (('water', W), ('ground', G)):
        print('%s extent  x %.0f..%.0f   z %.0f..%.0f   y %.2f..%.2f' % (
            nm, T[:, :, 0].min(), T[:, :, 0].max(), T[:, :, 2].min(), T[:, :, 2].max(),
            T[:, :, 1].min(), T[:, :, 1].max()))

    def area(T):
        a = T[:, 1, :] - T[:, 0, :]
        b = T[:, 2, :] - T[:, 0, :]
        return 0.5 * np.linalg.norm(np.cross(a, b), axis=1)

    print('water area %.0f m2   ground area %.0f m2' % (area(W).sum(), area(G).sum()))

    # coarse plan view, 48 columns x 40 rows over the map bounds
    x0, x1 = -80.0, 2100.0
    z0, z1 = -2100.0, 120.0
    NC, NR = 48, 40
    grid = [[' '] * NC for _ in range(NR)]

    def mark(T, ch):
        c = T.mean(axis=1)
        for x, z in zip(c[:, 0], c[:, 2]):
            i = int((x - x0) / (x1 - x0) * NC)
            j = int((z - z0) / (z1 - z0) * NR)
            if 0 <= i < NC and 0 <= j < NR:
                if grid[j][i] == ' ':
                    grid[j][i] = ch

    # water last: the ground layer covers the whole square, so marking it first would hide
    # every water cell behind a '.' and the plan view would show no water at all.
    # water last, so a water cell is never hidden by the ground layer that covers the square
    grid = [[' '] * NC for _ in range(NR)]
    mark(W, '~')
    mark(G, '.')
    print('\nplan view, 48 x 40 cells, x %.0f..%.0f left to right, z %.0f..%.0f top to bottom'
          % (x0, x1, z0, z1))
    print('   . ground   ~ water')
    for j in range(NR):
        print('  |' + ''.join(grid[j]) + '|  z %6.0f' % (z0 + (j + 0.5) * (z1 - z0) / NR))

    # width of the water at slices
    print('\nwater width at slices (x range of water triangles whose centre is within 25 m of the slice):')
    for zs in (-2000, -1800, -1600, -1400, -1200, -1000, -800, -600, -400, -200, 0):
        c = W.mean(axis=1)
        sel = c[np.abs(c[:, 2] - zs) < 25.0]
        if len(sel) == 0:
            print('  z %6d   none' % zs)
            continue
        print('  z %6d   x %.0f..%.0f   width %.0f m   %d tris' % (
            zs, sel[:, 0].min(), sel[:, 0].max(), sel[:, 0].max() - sel[:, 0].min(), len(sel)))

    # does the water reach a map edge
    c = W.mean(axis=1)
    print('\nwater touching map edges: xmin %.0f  xmax %.0f  zmin %.0f  zmax %.0f' % (
        c[:, 0].min(), c[:, 0].max(), c[:, 2].min(), c[:, 2].max()))
    for nm, val, axis in (('west x<10', 10, 0), ('east x>2000', 2000, 0),
                          ('north z>0', 0, 2), ('south z<-2000', -2000, 2)):
        if axis == 0:
            n = int((c[:, 0] < val).sum() if 'west' in nm else (c[:, 0] > val).sum())
        else:
            n = int((c[:, 2] > val).sum() if 'north' in nm else (c[:, 2] < val).sum())
        print('  %-14s %d water tris' % (nm, n))


if __name__ == '__main__':
    main()
