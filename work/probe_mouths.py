"""Probe each junction mouth for a lip.

A mouth is where a town street crosses the coast footway band (z 1.4 to 4.4, map coordinates)
and joins the coast road. The surfaces there come from two files: the town's carriageway from
tris_fx_base.pkl and the footway, the coast road and the kerbs from work/coast_strip.glb.

The probe walks a line, not a raster: three lines per mouth (the centre and 1 m in from each
side), sampled every 5 cm from the seam at z 1.4 into the coast road at z 5.4. What it reports
is the largest jump between two samples, which is the number a pram wheel or a foot feels. A
raster cell would report a 0.10 m "step" wherever it happened to land on either side of a kerb
face, and a 0.35 m dropped kerb reads as a step to it purely because of cell size.

Vertical faces are excluded: a kerb face is a wall, not a step in the surface being walked.

Usage: python3 work/probe_mouths.py
"""
import json
import pickle
import sys
import struct

import numpy as np

MOUTH_SPANS = [
    (73.22, 83.41), (187.43, 203.66), (204.98, 213.01), (546.85, 558.04),
    (612.07, 621.22), (654.31, 663.27), (954.92, 965.17), (1564.35, 1581.05),
    (1622.01, 1634.43), (1922.80, 1950.25),
]
STEP = 0.05
Z0, Z1 = 1.4, 5.4
FLAT_NY = 0.55       # a triangle whose normal is at least this vertical is a surface


def glb_tris(path, only=None):
    """(x, height, map z) triangles from the coast strip's GLB, optionally only some layers."""
    d = open(path, 'rb').read()
    ln = struct.unpack('<I', d[12:16])[0]
    g = json.loads(d[20:20 + ln])
    acc, bv = g['accessors'], g['bufferViews']
    base = 20 + ln + 8
    out = []
    for me in g['meshes']:
        if only is not None and me.get('name') not in only:
            continue
        for pr in me['primitives']:
            ai = pr['attributes'].get('POSITION')
            ii = pr.get('indices')
            if ai is None or ii is None:
                continue
            a = acc[ai]
            v = bv[a['bufferView']]
            off = base + v.get('byteOffset', 0) + a.get('byteOffset', 0)
            st = v.get('byteStride') or 12
            P = np.array([struct.unpack_from('<fff', d, off + i * st) for i in range(a['count'])],
                         np.float32)
            ia = acc[ii]
            iv = bv[ia['bufferView']]
            ioff = base + iv.get('byteOffset', 0) + ia.get('byteOffset', 0)
            fmt = {5121: 'B', 5123: 'H', 5125: 'I'}[ia['componentType']]
            sz = {'B': 1, 'H': 2, 'I': 4}[fmt]
            istride = iv.get('byteStride') or sz
            I = np.array([struct.unpack_from('<' + fmt, d, ioff + k * istride)[0]
                          for k in range(ia['count'])], np.int64)
            out.append(P[I.reshape(-1, 3)])
    return out


def town_tris(path, layers):
    """The town pickle stores (x, map y, height); normalise to (x, height, map z)."""
    d = pickle.load(open(path, 'rb'))
    out = []
    for L in layers:
        ts = d.get(L, [])
        if ts:
            A = np.array([t[:3] for t in ts], np.float32)
            out.append(A[:, :, [0, 2, 1]])
    return out


def flat_tris(groups):
    """Keep the surfaces: triangles whose normal is within about 57 degrees of vertical.

    The old test kept triangles whose three vertices were within 6 cm in height, which threw
    away the sand itself - a 6 m cell on a 0.75 per cent beach with a 4.8 cm swell varies by
    more than that - and quietly measured something else instead. A normal test keeps every
    walkable surface and drops every wall, whatever its size."""
    A = np.concatenate(groups, 0)
    e1 = A[:, 1, :] - A[:, 0, :]
    e2 = A[:, 2, :] - A[:, 0, :]
    n = np.cross(e1, e2)
    ln = np.linalg.norm(n, axis=1)
    ln[ln == 0] = 1.0
    return A[(np.abs(n[:, 1]) / ln) >= FLAT_NY]


def surface_at(A, x, z):
    """Height of the highest near-horizontal triangle covering (x, z), or None."""
    m = ((A[:, :, 0].min(1) <= x) & (A[:, :, 0].max(1) >= x) &
         (A[:, :, 2].min(1) <= z) & (A[:, :, 2].max(1) >= z))
    C = A[m]
    if not len(C):
        return None
    xa, xb, xc = C[:, 0, 0], C[:, 1, 0], C[:, 2, 0]
    za, zb, zc = C[:, 0, 2], C[:, 1, 2], C[:, 2, 2]
    den = (zb - zc) * (xa - xc) + (xc - xb) * (za - zc)
    ok = np.abs(den) > 1e-9
    if not ok.any():
        return None
    den = np.where(ok, den, 1.0)
    a = ((zb - zc) * (x - xc) + (xc - xb) * (z - zc)) / den
    b = ((zc - za) * (x - xc) + (xa - xc) * (z - zc)) / den
    c = 1.0 - a - b
    ins = ok & (a >= -0.02) & (b >= -0.02) & (c >= -0.02)
    if not ins.any():
        return None
    # Interpolate. The triangle's mean is not the surface height at the point: on a 6 m sand
    # cell that error is several centimetres, which is the same size as the joins being tested.
    ya, yb2, yc2 = C[:, 0, 1], C[:, 1, 1], C[:, 2, 1]
    h = a * ya + b * yb2 + c * yc2
    return float(h[ins].max())


def main():
    # The furniture is excluded: a canopy is a near-horizontal surface 2.5 m up, and a probe
    # that takes the highest surface at a point would measure the umbrella instead of the beach.
    GROUND = ('ground_pavement', 'ground_sand', 'road_surface_coast', 'water_coast',
              'kerb_and_shoulder', 'street_props_seawall')
    strip_path = sys.argv[1] if len(sys.argv) > 1 else 'work/coast_strip.glb'
    A = flat_tris(glb_tris(strip_path, GROUND) + town_tris('tris_fx_base.pkl', (0, 1, 2)))
    print('near-horizontal triangles in play: %d' % len(A))
    worst = 0.0
    for k, (a, b) in enumerate(MOUTH_SPANS, 1):
        rows = []
        for xl in ((a + b) / 2.0, a + 1.0, b - 1.0):
            zs = np.arange(Z0, Z1 + 1e-9, STEP)
            ys = [surface_at(A, xl, float(z)) for z in zs]
            jumps = [abs(ys[i + 1] - ys[i]) for i in range(len(ys) - 1)
                     if ys[i] is not None and ys[i + 1] is not None]
            gaps = sum(1 for v in ys if v is None)
            j = max(jumps) if jumps else 0.0
            rows.append((round(j, 3), gaps))
            worst = max(worst, j)
        print('mouth %2d  x %7.2f..%7.2f  biggest jump along a walking line: %s  '
              '(jump m, samples with no surface)' % (k, a, b, rows))
    print('worst jump on any of the thirty lines: %.3f m' % worst)


if __name__ == '__main__':
    main()
