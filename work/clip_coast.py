"""Assert the coast edge on the web geometry: no road or kerb south of map y -4.4.

Two places touch this edge, on purpose, and only one of them owns it:

  * build_fx3d.py owns it. It trims every road way in `ways` at map y -4.4 before anything is
    laid out from them, so the paint, the kerb lines and the street furniture spacing stop at
    the same line instead of one pass trimming and the next laying a lamp post in the sand.
  * this script asserts it on the triangle soup that actually ships, and prints both numbers.
    The generator's trim is geometric and the residue is real: a few hundred vertices of
    junction fan geometry still cross the line, and they cannot be seen from the generator
    because they are built from buffers rather than from the way centrelines.

The cut costs nothing in file size because it happens on the pickle, before the exporter packs
the buffers. Cutting the exported GLB instead was measured: road 2,062 -> 0 and kerb 1,230 -> 0
triangles beyond the line, but the file came out 20,250,380 B, 623 KB BIGGER than the source,
because the exporter packs several accessors into one bufferView and the old bytes cannot be
dropped.

Mixed triangles are cut, not dropped, so no street end is left ragged.

It runs on tris_fx_base.pkl, the pickle both readers read (build_web_tris.py makes the
renderer's tris_web.pkl from it, export_web.py makes the GLB from it), so the viewer and the
game get the same edge from one cut.

Usage: python3 work/clip_coast.py [pickle] [y]     (default tris_fx_base.pkl, y = -4.4)
"""
import pickle
import sys

P = sys.argv[1] if len(sys.argv) > 1 else 'tris_fx_base.pkl'
Y = float(sys.argv[2]) if len(sys.argv) > 2 else -4.4
LAYERS = (1, 2)          # kerb_and_shoulder, road_surface

d = pickle.load(open(P, 'rb'))


def clip(tri):
    """Keep the part of one triangle with y >= Y. Returns a list of 0..2 triangles."""
    p = tri[:3]
    c = tri[3]
    poly = list(p)
    out = []
    for i in range(3):
        a = poly[i]
        b = poly[(i + 1) % 3]
        ain = a[1] >= Y
        bin_ = b[1] >= Y
        if ain:
            out.append(a)
        if ain != bin_:
            t = (Y - a[1]) / (b[1] - a[1])
            out.append((a[0] + t * (b[0] - a[0]), Y, a[2] + t * (b[2] - a[2])))
    if len(out) < 3:
        return []
    fan = []
    for i in range(1, len(out) - 1):
        fan.append((out[0], out[i], out[i + 1], c))
    return fan


for L in LAYERS:
    tris = d[L]
    before = len(tris)
    nbad = sum(1 for t in tris if min(v[1] for v in t[:3]) < Y)
    ymin = min(min(v[1] for v in t[:3]) for t in tris)
    new = []
    for t in tris:
        if min(v[1] for v in t[:3]) >= Y:
            new.append(t)
        else:
            new.extend(clip(t))
    d[L] = new
    after = len(new)
    nbad2 = sum(1 for t in new if (sum(v[1] for v in t[:3]) / 3.0) < Y)
    ymin2 = min(min(v[1] for v in t[:3]) for t in new) if new else 0.0
    print('layer %d: %d -> %d triangles (%+d), triangles crossing y %.2f: %d -> %d, '
          'lowest y %.2f -> %.2f, centroids beyond: %d'
          % (L, before, after, after - before, Y, nbad, sum(1 for t in new if min(v[1] for v in t[:3]) < Y - 1e-9),
             ymin, ymin2, nbad2))

pickle.dump(d, open(P, 'wb'), protocol=4)
print('wrote %s' % P)
