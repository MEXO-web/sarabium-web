"""Choose thirteen tower plots in the existing Sarabium street grid.

Constraints, all from the owner through main:
  - the street layout and street widths stay as they are, so a plot must clear the roadway
  - towers do not sit in the roadway, and a plot that needs map buildings removed says so
  - it is a downtown, so the towers cluster, with L (165.79 m) at the centre and the rest
    falling away from it
  - the authored block and its street stay clear: nothing straddles them

Method: rasterise the map's road and kerb triangles into a 1 m mask, walk a lattice aligned
to the 27.39 degree street grid, and keep the lattice points where a tower footprint plus a
margin touches no road cell, sits clear of the block rectangle, and has a road within reach
for frontage. Then pick the thirteen nearest the downtown centre, enforce spacing, and give
the tallest towers the innermost plots.
"""
import json, math, pickle
import numpy as np

CELL = 1.0
X0, X1 = 0, 1020
Y0, Y1 = 600, 1600
NX = int((X1 - X0) / CELL); NY = int((Y1 - Y0) / CELL)
BP = (405.60, 1089.50)
BR = math.radians(27.390)
BH = (70.0, 25.70)
C, S = math.cos(BR), math.sin(BR)
DOWNTOWN = (525.0, 1250.0)

fp = json.load(open('/downloads/sarabium_web/sarabium_web_footprints.json'))
BUILD = fp['buildings']
BCEN = np.array([b['centroid_m'] for b in BUILD])

T = pickle.load(open('tris_web.pkl', 'rb'))
road = np.zeros((NY, NX), bool)
for layer in (1, 2):
    for t in T[layer]:
        try:
            xs = np.array([float(t[0][0]), float(t[1][0]), float(t[2][0])])
            ys = np.array([float(t[0][1]), float(t[1][1]), float(t[2][1])])
        except Exception:
            continue
        if xs.max() < X0 or xs.min() > X1 or ys.max() < Y0 or ys.min() > Y1:
            continue
        i0 = max(0, int((xs.min() - X0) / CELL)); i1 = min(NX - 1, int((xs.max() - X0) / CELL))
        j0 = max(0, int((ys.min() - Y0) / CELL)); j1 = min(NY - 1, int((ys.max() - Y0) / CELL))
        if i1 < i0 or j1 < j0:
            continue
        # only the cells whose centre is inside the triangle, not its bounding box: a road
        # strip at 27 degrees has a bounding box many times its own area, and filling that
        # made 52 percent of the map read as roadway
        px = X0 + (np.arange(i0, i1 + 1) + 0.5) * CELL
        py = Y0 + (np.arange(j0, j1 + 1) + 0.5) * CELL
        gx, gy = np.meshgrid(px, py)
        x0, y0 = xs[0], ys[0]; x1, y1 = xs[1], ys[1]; x2, y2 = xs[2], ys[2]
        den = (y1 - y2) * (x0 - x2) + (x2 - x1) * (y0 - y2)
        if abs(den) < 1e-12:
            continue
        w0 = ((y1 - y2) * (gx - x2) + (x2 - x1) * (gy - y2)) / den
        w1 = ((y2 - y0) * (gx - x2) + (x0 - x2) * (gy - y2)) / den
        w2 = 1 - w0 - w1
        road[j0:j1 + 1, i0:i1 + 1] |= (w0 >= -1e-9) & (w1 >= -1e-9) & (w2 >= -1e-9)

print('road mask: %d of %d cells' % (int(road.sum()), road.size), flush=True)

# tower base footprints from the merge table, longest side
TOWERS = [('L', 35.72, 35.86, 165.79), ('M', 33.50, 33.55, 128.25), ('I', 33.76, 33.02, 118.10),
          ('G', 31.36, 30.62, 110.90), ('A', 32.16, 31.42, 109.70), ('F', 33.36, 32.62, 108.70),
          ('K', 32.16, 31.42, 108.30), ('B', 32.16, 31.42, 105.02), ('C', 32.16, 31.42, 103.00),
          ('H', 32.16, 31.42, 102.82), ('J', 32.16, 31.42, 101.50), ('E', 32.16, 31.42, 97.50),
          ('D', 32.16, 31.42, 95.62)]


def local(x, y):
    dx = x - BP[0]; dy = y - BP[1]
    return dx * C + dy * S, -dx * S + dy * C


def clear_of_block(x, y, half):
    u, v = local(x, y)
    return abs(u) > BH[0] + half + 12.0 or abs(v) > BH[1] + half + 12.0


def road_hits(x, y, half):
    """Count road cells under a square footprint of half-size `half`, sampled every metre."""
    n = 0
    for dx in np.arange(-half, half + 0.01, 1.0):
        for dy in np.arange(-half, half + 0.01, 1.0):
            gx = int((x + dx - X0) / CELL); gy = int((y + dy - Y0) / CELL)
            if 0 <= gx < NX and 0 <= gy < NY and road[gy, gx]:
                n += 1
    return n


def road_near(x, y, half, reach=14.0):
    r = half + reach
    gx0 = max(0, int((x - r - X0) / CELL)); gx1 = min(NX - 1, int((x + r - X0) / CELL))
    gy0 = max(0, int((y - r - Y0) / CELL)); gy1 = min(NY - 1, int((y + r - Y0) / CELL))
    return bool(road[gy0:gy1 + 1, gx0:gx1 + 1].any())


def displaced(x, y, half):
    m = (np.abs(BCEN[:, 0] - x) < half) & (np.abs(BCEN[:, 1] - y) < half)
    return int(m.sum())


cands = []
step = 39.0
fail_road = fail_block = fail_near = 0
for iu in range(-11, 12):
    for iv in range(-11, 12):
        # lattice aligned to the street grid, centred on downtown
        u = iu * step; v = iv * step
        x = DOWNTOWN[0] + u * C - v * S
        y = DOWNTOWN[1] + u * S + v * C
        if not (30 < x < 1990 and 30 < y < 1990):
            continue
        d = math.hypot(x - DOWNTOWN[0], y - DOWNTOWN[1])
        if d > 430:
            continue
        half = 20.0                     # generous: widest base is 35.86 m, so half 17.93
        if not clear_of_block(x, y, half):
            fail_block += 1
            continue
        if road_hits(x, y, half):
            fail_road += 1
            continue
        if not road_near(x, y, half):
            fail_near += 1
            continue
        cands.append({'x': x, 'y': y, 'd': d, 'disp': displaced(x, y, half)})

cands.sort(key=lambda c: (c['d'], c['disp']))
print('lattice points rejected: %d on a road, %d too close to the block, %d with no road '
      'within reach; %d kept' % (fail_road, fail_block, fail_near, len(cands)), flush=True)

chosen = []
for c in cands:
    if len(chosen) == 13:
        break
    ok = True
    for o in chosen:
        if math.hypot(c['x'] - o['x'], c['y'] - o['y']) < 52.0:
            ok = False; break
    if ok:
        chosen.append(c)

# innermost plot gets the tallest tower
chosen.sort(key=lambda c: c['d'])
out = []
for (name, fx, fz, top), c in zip(TOWERS, chosen):
    out.append({'tower': name, 'height_m': top, 'footprint_m': [fx, fz],
                'x': round(c['x'], 2), 'y': round(c['y'], 2),
                'from_downtown_m': round(c['d'], 1),
                'displaced_buildings': c['disp']})

print('\n%-6s %8s %9s %9s %10s %10s' % ('tower', 'height', 'x', 'y', 'from ctr', 'displaces'))
tot = 0
for r in out:
    tot += r['displaced_buildings']
    print('%-6s %8.2f %9.2f %9.2f %10.1f %10d' % (r['tower'], r['height_m'], r['x'], r['y'],
                                                  r['from_downtown_m'], r['displaced_buildings']))
print('total map buildings displaced: %d' % tot)
json.dump({'rotation_deg': 27.390, 'downtown_centre': list(DOWNTOWN), 'plots': out},
          open('/downloads/sarabium_web/tower_plots.json', 'w'), indent=1)
print('wrote /downloads/sarabium_web/tower_plots.json')
