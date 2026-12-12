"""Probe the promenade flights: riser heights, and the two joins at the ends.

A stair is a run of deliberate 15 cm steps, so a "biggest jump between samples" test says
nothing about it. What matters is that every riser is the same height, that the top landing is
level with the deck, and that the bottom landing meets the sand - those three are where a lip
actually appears, and the bottom one is the join nobody has tested yet.

For each flight this walks a line up its centre at 2 cm and reports the plateaus it finds in
order: the deck, each tread, the bottom landing and the sand beyond. From those it prints the
riser heights, the join at the top and the join at the bottom.

Usage: python3 work/probe_stairs.py [strip.glb]
"""
import sys

import numpy as np

sys.path.insert(0, 'work')
import probe_mouths as pm   # glb_tris, town_tris, flat_tris, surface_at

STRIP = sys.argv[1] if len(sys.argv) > 1 else 'work/coast_strip.glb'
DECK_Y = 1.20
Z_ESP1, Z_BOARD1 = 29.4, 34.4
SAND_FLIGHTS = [
    78.3, 195.5, 209.0, 323.5, 438.0, 552.4, 616.6, 658.8, 759.2, 859.6,
    960.0, 1082.6, 1205.1, 1327.6, 1450.2, 1572.7, 1628.2, 1731.0, 1833.8, 1936.5,
]
ESP_FLIGHTS = [(73.22 + 83.41) / 2, (187.43 + 203.66) / 2, (204.98 + 213.01) / 2,
               (546.85 + 558.04) / 2, (612.07 + 621.22) / 2, (654.31 + 663.27) / 2,
               (954.92 + 965.17) / 2, (1564.35 + 1581.05) / 2, (1622.01 + 1634.43) / 2,
               (1922.80 + 1950.25) / 2]
STEP = 0.02
TOL = 0.004          # two samples within this are on the same plateau


def profile(A, x, z0, z1):
    # Filter to the flight's own neighbourhood once: surface_at is a full pass over the array,
    # and 340 samples times 204k triangles is minutes.
    m = (A[:, :, 0].max(1) > x - 6.0) & (A[:, :, 0].min(1) < x + 6.0)
    B = A[m]
    zs = np.arange(z0, z1 + 1e-9, STEP)
    return [(float(z), pm.surface_at(B, x, float(z))) for z in zs]


def plateaus(prof):
    """Runs of consecutive samples at the same height, in order along z."""
    out = []
    for z, y in prof:
        if y is None:
            continue
        if out and abs(y - out[-1][2]) <= TOL:
            out[-1][1] = z
            out[-1][2] = (out[-1][2] * out[-1][3] + y) / (out[-1][3] + 1)
            out[-1][3] += 1
        else:
            out.append([z, z, y, 1])
    return [p for p in out if p[1] - p[0] >= 0.05]      # ignore slivers


def main():
    GROUND = ('ground_pavement', 'ground_sand', 'road_surface_coast', 'water_coast',
              'kerb_and_shoulder', 'street_props_seawall')
    A = pm.flat_tris(pm.glb_tris(STRIP, GROUND) + pm.town_tris('tris_fx_base.pkl', (0, 1, 2)))
    print('near-horizontal triangles: %d' % len(A))
    worst_riser = 0.0
    worst_top = 0.0
    worst_bot = 0.0
    for label, xs, z0, z1, top_plateau in (('sand', SAND_FLIGHTS, Z_BOARD1 - 1.2, Z_BOARD1 + 5.6, DECK_Y),
                                           ('esp ', ESP_FLIGHTS, Z_ESP1 - 5.6, Z_ESP1 + 1.2, DECK_Y)):
        for x in xs:
            pl = plateaus(profile(A, x, z0, z1))
            if not pl:
                print('%s x %8.1f  NO SURFACE' % (label, x))
                continue
            hs = [p[2] for p in pl]
            if label == 'esp ':
                hs = list(reversed(hs))
            risers = [hs[i] - hs[i + 1] for i in range(len(hs) - 1)]
            inner = [r for r in risers if r > 0.05]
            top = abs(hs[0] - top_plateau)
            bot = abs(hs[-1] - hs[-2]) if len(hs) > 1 else 0.0
            worst_riser = max([worst_riser] + [abs(r - 0.15) for r in inner])
            worst_top = max(worst_top, top)
            worst_bot = max(worst_bot, bot)
            print('%s x %8.1f  plateaus %d  heights %s' % (label, x, len(hs),
                  ' '.join('%.3f' % h for h in hs)))
            print('              risers %s   top join %.3f  bottom join %.3f'
                  % (' '.join('%.3f' % r for r in inner), top, bot))
    print('worst riser error from 0.150: %.3f m; worst top join %.3f m; worst bottom join %.3f m'
          % (worst_riser, worst_top, worst_bot))


main()
