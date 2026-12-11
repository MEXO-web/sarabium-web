"""Stacked-surface survey.

Two horizontal surfaces at different heights that overlap in plan are the class of bug that
put a 25 cm ballast crown over the carriageway and a car on the railway. This measures them
on the exported layers, and it reports the overlap by how far it reaches INTO the lower
surface, because a 15 cm kerb band that touches the road edge by design and a pavement lying
a metre out on the tarmac are not the same defect and must not be added together.

Grid is 0.5 m. A 2 m grid inflated the pavement-over-road figure from 13,431 to 23,100 m2,
because it counted a whole 4 m2 cell for any touch. Use 0.5 m, and always report the depth
breakdown, not the total alone.
"""
import pickle, sys
import numpy as np

G = 0.5
T = pickle.load(open('tris_web.pkl', 'rb'))


def mask(A):
    NX, NY = int(2000 / G), int(2200 / G)
    m = np.zeros((NY, NX), bool)
    for tri in A:
        a = tri[:, :2]
        xa = max(0, int(a[:, 0].min() / G)); xb = min(NX - 1, int(a[:, 0].max() / G))
        ya = max(0, int(a[:, 1].min() / G)); yb = min(NY - 1, int(a[:, 1].max() / G))
        if xb < xa or yb < ya:
            continue
        xs = (np.arange(xa, xb + 1) + 0.5) * G; ys = (np.arange(ya, yb + 1) + 0.5) * G
        X, Y = np.meshgrid(xs, ys)
        v0 = a[1] - a[0]; v1 = a[2] - a[0]
        den = v0[0] * v1[1] - v0[1] * v1[0]
        if abs(den) < 1e-9:
            continue
        w1 = ((X - a[0, 0]) * v1[1] - (Y - a[0, 1]) * v1[0]) / den
        w2 = ((Y - a[0, 1]) * v0[0] - (X - a[0, 0]) * v0[1]) / den
        m[ya:yb + 1, xa:xb + 1] |= (w1 >= -0.02) & (w2 >= -0.02) & (w1 + w2 <= 1.0)
    return m


def layer(lay, z, tol=0.0015):
    A = np.array([np.array(r[:3], np.float64) for r in T[lay]])
    return A[np.abs(A[:, :, 2].max(1) - z) < tol]


def report(upper, lower, name):
    mu, ml = mask(upper), mask(lower)
    ov = mu & ml
    inner = ml.copy()
    for dy, dx in ((1, 0), (-1, 0), (0, 1), (0, -1)):
        inner &= np.roll(np.roll(ml, dy, 0), dx, 1)
    inner2 = inner.copy()
    for dy, dx in ((2, 0), (-2, 0), (0, 2), (0, -2)):
        inner2 &= np.roll(np.roll(inner, dy, 0), dx, 1)
    edge = int((ov & ~inner).sum()); mid = int((ov & inner & ~inner2).sum()); deep = int((ov & inner2).sum())
    print('%-28s total %7.0f m2 | at the edge %7.0f | 0.5-1.0 m in %6.0f | >1.0 m in %6.0f'
          % (name, ov.sum() * G * G, edge * G * G, mid * G * G, deep * G * G))


if __name__ == '__main__':
    report(layer(1, 0.145), layer(2, 0.050), 'pavement over road')
    report(layer(3, 0.300), layer(2, 0.050), 'ballast crown over road')
    report(layer(1, 0.145), layer(3, 0.300), 'pavement under crown')
