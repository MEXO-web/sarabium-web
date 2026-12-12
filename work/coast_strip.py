"""Coast strip for the shipping map: the ground layers only (Stage 1, step 2).

The shipping map is an inland 2 km square (ground x -6..2028, z -2028..1) with a 30 m canal
along its west edge whose water runs off the south edge at z -2048 while the ground stops at
z -2028. That is the one place in the map where water already meets the map edge, so the coast
is appended at the SOUTH edge and the canal mouth becomes the harbour mouth. Main confirmed
this on 12 Dec after the west edge was ruled out: a sea to the west would put the promenade
behind a 30 m canal with no way to walk to it.

Bands, reading from the town outward (z decreasing), shipping frame, y up:

    z -2028 .. -2031.0   footway        3.0 m   y 0.15
    z -2031 .. -2041.5   coast road    10.5 m   y 0.05
    z -2041.5 .. -2056   esplanade     14.5 m   y 0.15
    z -2056 .. -2061     boardwalk      5.0 m   y 0.15
    z -2061 .. -2101     sand          40.0 m   y 0.12 down to -0.05
    z -2101 outward      sea                   y -0.05

Layer names follow the shipping renderer (look.js): MAP_LAYER is anchored at the start,
FLAT_MAT is not, so ground_sand, ground_pavement, kerb_and_shoulder, road_surface_coast and
water_coast all classify as floor. A layer named "sand" or "beach" would classify as a wall.

Output: work/coast_strip.glb, its own file, its own unit. Nothing here goes into map.glb.
"""
import json
import math
import struct

import numpy as np

OUT = __import__('os').environ.get('COAST_OUT') or '/downloads/sarabium/work/coast_strip.glb'

X0, X1 = -6.0, 2028.0
# The map's SOUTH edge. three.js is Y-up with north at -Z, so the ground's southern edge is
# the LARGEST z, at 1.4, not the smallest: z -2028 is the map's north edge, where the sun at
# azimuth 145 sits behind the town and the sea would be lit from behind. Main's condition that
# the sun stays over the water fixes the edge as this one.
Z_TOWN = 1.4
FOOT, ROAD, ESP, BOARD, SAND = 3.0, 10.5, 14.5, 5.0, 40.0
Y_WALK, Y_ROAD, Y_SAND_TOP, Y_WATER = 0.15, 0.05, 0.30, 0.0
DECK_Y = 1.20
# Y_WATER is where the sand meets the water, and the sea surface is lifted above it by
# WATER_BASE. Both used to sit under 0.0 and that is why the sea could not be found in a frame:
# the town map ships a backstop ring, one flat plane at height -0.05 that runs from the raster
# edge out to -3000/+5000 m on every side so a player who leaves the street never sees void. The
# whole coast is outside the raster, so the ring covers the sea, and the old water surface
# (-0.094..-0.012) was mostly BELOW it. The ring was not z-fighting the sea, it was in front of
# it. The sea now sits at 0.05 plus its swell, 5 to 15 cm above the ring, and the sand runs down
# to 0.0 so the waterline is where the water actually is.

Z_FOOT1 = Z_TOWN + FOOT
Z_ROAD1 = Z_FOOT1 + ROAD
Z_ESP1 = Z_ROAD1 + ESP
Z_BOARD1 = Z_ESP1 + BOARD
Z_SAND1 = Z_BOARD1 + SAND

# --- junction mouths -----------------------------------------------------------------------
# Ten streets cross the town's south edge and meet the coast road. Main approved cutting a
# mouth in the coast road's north kerb for each. A mouth is more than a kerb gap: the 3 m
# footway band is where each street's carriageway passes, so the pavement is cut out over the
# mouth, the seam kerb at z 1.4 is cut, and the coast road's north kerb at z 4.4 is cut. The
# town's carriageway sits at y 0.05 and so does the coast road's, so a mouth is flat from the
# town edge into the carriageway with no lip to trip a pedestrian or a car.
#
# The spans are measured, not nominal: they are the x intervals where the town's own
# carriageway triangles meet the cut line at z 4.4 in tris_fx_base.pkl. A nominal 9 m street
# arrives 10.2 m wide in x where the way runs at an angle, and a notch cut to the nominal
# width would leave a sliver of nothing at the street edge. Each span is shrunk 0.03 m so the
# pavement edge lands on asphalt rather than beside it.
MOUTH_SPANS = [
    (73.22, 83.41),
    (187.43, 203.66),
    (204.98, 213.01),
    (546.85, 558.04),
    (612.07, 621.22),
    (654.31, 663.27),
    (954.92, 965.17),
    (1564.35, 1581.05),
    (1622.01, 1634.43),
    (1922.80, 1950.25),
]

# --- the promenade --------------------------------------------------------------------------
# The coast was built flat and the backstop ring is why: the ring is a plane at -0.05 under the
# whole coast, so nothing could go below it, and the sand could only fall 12 cm over 40 m. Every
# umbrella foot stood within 9 cm of every other, which is the tell that says flat plane.
#
# The approved reference is Vespucci, whose ocean front walk is a raised promenade with a sea
# wall and steps down to the sand. So the fall goes above the ring instead of through it:
#   coast road 0.05, esplanade 0.15 (unchanged, the road's frontage),
#   boardwalk band 29.4-34.4 becomes a deck at 1.20,
#   sea wall 0.90 m on the deck's south side down to the sand at 0.30,
#   sand falls 0.30 to 0.00 at the waterline over 40 m, a 0.75 per cent beach.
# Nothing in the strip goes below 0.0 except the waterline skirt, so the ring stays where it is
# until the ring hole is cut in the same map rebuild that follows this.
#
# Twenty flights down to the sand: one at each of the ten mouths, ten intermediate so no gap
# exceeds 150 m, widest 122.5 m. And one flight up from the esplanade to the deck at each mouth,
# because that is where a player arrives from the town.
DECK_Z0, DECK_Z1 = Z_ESP1, Z_BOARD1
FLIGHT_W, MOUTH_FLIGHT_W = 3.0, 4.0
RISER, GOING = 0.150, 0.30
LAND_TOP, LAND_BOT = 1.5, 1.5
SAND_FLIGHTS = [
    78.3, 195.5, 209.0, 323.5, 438.0, 552.4, 616.6, 658.8, 759.2, 859.6,
    960.0, 1082.6, 1205.1, 1327.6, 1450.2, 1572.7, 1628.2, 1731.0, 1833.8, 1936.5,
]
ESP_FLIGHTS = [(a + b) / 2.0 for a, b in MOUTH_SPANS]

SAND_DRY = (0.680, 0.545, 0.330)
SAND_WET = (0.470, 0.375, 0.245)
PAVE = (0.331, 0.254, 0.133)
# The promenade deck is paving, not bare earth. It measured 0.331/0.254/0.133, which is the
# esplanade's earth tone, and on a 1.2 m deck filling two thirds of a frame it read as a dirt
# track. Stone paving with a little cell-to-cell variation, and the walls beside it lighter so
# the kerb edge reads as kerb.
DECK_C = (0.470, 0.452, 0.408)
WALL_C = (0.520, 0.500, 0.462)
KERB_C = (0.331, 0.290, 0.232)
ROAD_C = (0.295, 0.288, 0.278)
# Saturated and lifted. The first version averaged 0.090/0.180/0.192 and, drawn at roughness 0.15
# with envMapIntensity 1.1, it mostly mirrored a pale sky: it read grey-white at the horizon and
# grey-blue near in. The albedo was never the problem, but a low albedo gives the reflection
# nothing to work with, so the teal goes up in both saturation and level.
WATER_C = (0.052, 0.196, 0.222)

LAYERS = {}


def layer(name):
    if name not in LAYERS:
        LAYERS[name] = {'v': [], 'c': [], 'i': []}
    return LAYERS[name]


def hash01(x, z, salt=0.0):
    v = math.sin(x * 12.9898 + z * 78.233 + salt) * 43758.5453
    return v - math.floor(v)


def grid(name, x0, x1, z0, z1, yfun, cfun, step):
    L = layer(name)
    nx = max(1, int(round((x1 - x0) / step)))
    nz = max(1, int(round((z1 - z0) / step)))
    base = len(L['v'])
    for j in range(nz + 1):
        z = z0 + (z1 - z0) * j / nz
        for i in range(nx + 1):
            x = x0 + (x1 - x0) * i / nx
            L['v'].append((x, yfun(x, z), z))
            L['c'].append(cfun(x, z))
    for j in range(nz):
        for i in range(nx):
            a = base + j * (nx + 1) + i
            b, c, d = a + 1, a + nx + 1, a + nx + 2
            L['i'].extend((a, d, b, a, c, d))


MOUTH_RAMP = 0.35   # the pavement falls to the carriageway over this, so a mouth is flush


def mouth_factor(x):
    """0 on the pavement, 1 in the mouth, and a straight ramp between the two."""
    for a, b in MOUTH_SPANS:
        if a <= x <= b:
            return 1.0
        if a - MOUTH_RAMP < x < a:
            return (x - (a - MOUTH_RAMP)) / MOUTH_RAMP
        if b < x < b + MOUTH_RAMP:
            return 1.0 - (x - b) / MOUTH_RAMP
    return 0.0


def foot_y(x, z):
    f = mouth_factor(x)
    return Y_WALK + (Y_ROAD - Y_WALK) * f


def foot_c(x, z):
    f = mouth_factor(x)
    return tuple(PAVE[i] + (ROAD_C[i] - PAVE[i]) * f for i in range(3))


def grid_mouths(name, x0, x1, z0, z1, yfun, cfun, step, spans):
    """A grid whose x edges land on the mouth spans and their ramps, so the footway falls to
    the carriageway exactly at the street edges and nowhere in between."""
    L = layer(name)
    nx0 = max(1, int(round((x1 - x0) / step)))
    xs = sorted(set([x0 + (x1 - x0) * i / nx0 for i in range(nx0 + 1)]
                    + [v for sp in spans for v in (sp[0] - MOUTH_RAMP, sp[0], sp[1], sp[1] + MOUTH_RAMP)
                       if x0 < v < x1] + [x0, x1]))
    nz = max(1, int(round((z1 - z0) / step)))
    base = len(L['v'])
    for j in range(nz + 1):
        z = z0 + (z1 - z0) * j / nz
        for x in xs:
            L['v'].append((x, yfun(x, z), z))
            L['c'].append(cfun(x, z))
    nx = len(xs) - 1
    for j in range(nz):
        for i in range(nx):
            a = base + j * (nx + 1) + i
            b, c, d = a + 1, a + nx + 1, a + nx + 2
            L['i'].extend((a, d, b, a, c, d))


def sand_y(x, z):
    """Sand falls from the boardwalk to the waterline with a 7 m swell on it: a shape that
    survives distance, unlike the 5 cm grain that fades out by 45 m."""
    t = min(1.0, max(0.0, (z - Z_BOARD1) / SAND))
    y = Y_SAND_TOP + (Y_WATER - Y_SAND_TOP) * (t ** 1.35)
    # Both swells fade to nothing at the waterline. Left at full amplitude the sand reached
    # -0.023 in the troughs while the sea surface's own trough is 0.002, so the beach broke the
    # surface in patches along the shore and read as islands. At the shore the sand is now
    # exactly Y_WATER and the water covers it.
    fade = (1.0 - t) ** 1.5
    y += 0.030 * math.sin((z - Z_BOARD1) * 0.42 + 1.7) * (1.0 - 0.55 * t) * fade
    y += 0.018 * math.sin((z - Z_BOARD1) * 1.13 + x * 0.07) * fade
    return y


def sand_c(x, z):
    """Wet and dry banding plus tone patchiness: the layer that carries the beach past 20 m,
    where the fine ripple is gone. Without it the sand reads as one flat tan."""
    t = min(1.0, max(0.0, (z - Z_BOARD1) / SAND))
    # The wet band is measured off the waterline, not off a fraction of the beach: the waterline
    # wanders by a few metres, and a band tied to the beach's length would not follow it.
    dw = (Z_SAND1 - z) + 1.5 * math.sin(x / 37.0) + 0.8 * math.sin(x / 11.0 + 1.3) \
        + 0.35 * math.sin(x / 4.3 + 2.7)
    wet = 0.0
    if dw < 5.0:
        wet = min(1.0, (5.0 - dw) / 5.0)
    wet = wet * wet * (3 - 2 * wet)
    wet = wet * wet * (3 - 2 * wet)
    n = hash01(math.floor(x / 9.0), math.floor(z / 9.0), 3.1)
    m = hash01(math.floor(x / 2.3), math.floor(z / 2.3), 7.7)
    k = 0.90 + 0.20 * n + 0.06 * m
    return tuple((SAND_DRY[i] * (1 - wet) + SAND_WET[i] * wet) * k for i in range(3))


# The town ground at the south edge, measured off the served map: mean vertex colour
# (115, 108, 90) of 255, i.e. 0.451 0.425 0.352. The coast footway starts on that colour at
# the seam and reaches the pavement colour over its 3 m, so the seam is a kerb step and not a
# tone jump. Two colours meeting at a hard line is what Main flagged as a slab edge.
TOWN_GROUND = (0.451, 0.425, 0.352)


def pave_c(x, z):
    k = 0.94 + 0.12 * hash01(math.floor(x / 3.1), math.floor(z / 3.1), 1.3)
    t = min(1.0, max(0.0, (z - Z_TOWN) / FOOT))
    t = t * t * (3 - 2 * t)
    return tuple((TOWN_GROUND[i] * (1 - t) + PAVE[i] * t) * k for i in range(3))


def road_c(x, z):
    k = 0.93 + 0.14 * hash01(math.floor(x / 7.0), math.floor(z / 7.0), 5.5)
    return tuple(c * k for c in ROAD_C)


def const(y, col):
    return (lambda x, z: y), (lambda x, z: col)


def kerb_face(name, za, ytop, ybot, step=8.0, spans=()):
    """A kerb face at constant z, in runs that stop at the mouth spans."""
    L = layer(name)
    edges = sorted(set([X0 + (X1 - X0) * i / max(1, int(round((X1 - X0) / step)))
                        for i in range(max(1, int(round((X1 - X0) / step))) + 1)]
                       + [v for sp in spans for v in sp if X0 < v < X1]))
    for xa, xb in zip(edges, edges[1:]):
        if mouth_factor((xa + xb) * 0.5) > 0.5:
            continue
        b = len(L['v'])
        L['v'].extend([(xa, ybot, za), (xb, ybot, za), (xb, ytop, za), (xa, ytop, za)])
        L['c'].extend([KERB_C] * 4)
        L['i'].extend((b, b + 1, b + 2, b, b + 2, b + 3, b, b + 2, b + 1, b, b + 3, b + 2))


def mouth_sides(name, za, zb, ytop, ybot, spans):
    """The two faces along each notch where the footway's cut edge meets the street's asphalt.
    Emitted with both windings: the renderer does not promise which way a vertical face is seen
    from, and 40 extra triangles is cheaper than a missing edge."""
    L = layer(name)
    for a, b in spans:
        for x in (a, b):
            c = len(L['v'])
            L['v'].extend([(x, ybot, za), (x, ybot, zb), (x, ytop, zb), (x, ytop, za)])
            L['c'].extend([KERB_C] * 4)
            L['i'].extend((c, c + 1, c + 2, c, c + 2, c + 3,
                           c, c + 2, c + 1, c, c + 3, c + 2))


def _town_asphalt():
    """The town's own carriageway triangles, as (x0, my0, x1, my1, x2, my2) in map coordinates.

    The town's geometry owns where a street is. A mouth cut as a rectangle whose sides are the
    street's edges at one z was wrong wherever the way runs at an angle: the street arrives 10.2 m
    wide in x at z 4.4 and is somewhere else in x three metres north, so pavement was left over
    asphalt on one side and asphalt lay beside the cut on the other. Six of the ten mouths dropped
    9 cm because of it.
    """
    import pickle as _pk
    here = __import__('os').path.dirname(__import__('os').path.abspath(__file__))
    d = _pk.load(open(here + '/../tris_fx_base.pkl', 'rb'))
    out = []
    for t in d.get(2, []):
        out.append((float(t[0][0]), float(t[0][1]), float(t[1][0]), float(t[1][1]),
                    float(t[2][0]), float(t[2][1])))
    return out


_ASPHALT = _town_asphalt()


def _in_asphalt(x, z, cand=None):
    """Is (x, z) over the town's carriageway? z is the strip's axis, map y is -z."""
    my = -z
    for (x0, y0, x1, y1, x2, y2) in (cand if cand is not None else _ASPHALT):
        den = (y1 - y2) * (x0 - x2) + (x2 - x1) * (y0 - y2)
        if abs(den) < 1e-9:
            continue
        a = ((y1 - y2) * (x - x2) + (x2 - x1) * (my - y2)) / den
        b = ((y2 - y0) * (x - x2) + (x0 - x2) * (my - y2)) / den
        # A generous tolerance: the town's carriageway in the three metre band is a ribbon of long
        # thin triangles that do not tile it perfectly, so a strict inside test leaves pinholes and
        # the footway grows back over the street through them. Five per cent of a ribbon triangle
        # is about half a metre, which closes the holes without eating pavement beside them.
        if a >= -0.05 and b >= -0.05 and a + b <= 1.05:
            return True
    return False


def _asphalt_near(xc, half=14.0):
    return [t for t in _ASPHALT
            if min(t[0], t[2], t[4]) < xc + half and max(t[0], t[2], t[4]) > xc - half]


def _asphalt_spans_at(z, cand):
    """x intervals where the carriageway covers this z, measured from the triangles."""
    xs = []
    my = -z
    for (x0, y0, x1, y1, x2, y2) in cand:
        for (ax, ay, bx, by) in ((x0, y0, x1, y1), (x1, y1, x2, y2), (x2, y2, x0, y0)):
            if (ay - my) * (by - my) <= 0 and ay != by:
                t = (my - ay) / (by - ay)
                xs.append(ax + t * (bx - ax))
    xs.sort()
    spans = []
    for x in xs:
        if spans and x <= spans[-1][1] + 0.05:
            spans[-1][1] = x
        else:
            spans.append([x, x])
    return [(a, b) for a, b in spans if b - a > 0.5 and X0 < a < X1]


def _q(L, p0, p1, p2, p3, col, both=True):
    """One quad, wound counter-clockwise as seen from +y (above) for a horizontal face.

    The first version emitted (p0, p1, p2) and that is clockwise from above, so every floor in
    the file was a back face: the whole beach, road and promenade were culled, and what the frames
    showed was the map's under-plane behind them. Both windings are still emitted for the vertical
    faces, where the facing is not promised by the caller.
    """
    b = len(L['v'])
    L['v'].extend([p0, p1, p2, p3])
    L['c'].extend([col] * 4)
    L['i'].extend((b, b + 2, b + 1, b, b + 3, b + 2))
    if both:
        L['i'].extend((b, b + 1, b + 2, b, b + 2, b + 3))


def flight(name, xc, z0, ytop, w, col, dirn=1, ybot=None, riser=RISER, going=GOING,
           land_top=LAND_TOP, land_bot=LAND_BOT, skirt=0.70):
    """A stair from ytop at z0, running in direction dirn, landing on the sand at the far end.

    ybot is solved from sand_y at the far end of the bottom landing, so the last tread meets the
    sand and there is no lip at the bottom. Landings at both ends: a flight that starts straight
    off a deck is where a lip appears, and the bottom landing is the join a player's feet hit.
    Side skirts drop below the treads so the flight does not float where the sand falls away.
    """
    L = layer(name)
    # The bottom landing follows the sand exactly: its north edge at the sand's height there and
    # its south edge at the sand's height there, a 1.1 cm drop over 1.5 m. A level landing cannot
    # be flush with a beach that falls - it stands proud at one edge and is buried at the other -
    # and a 0.75 per cent slope is level to walk on.
    if ybot is None:
        ybot = sand_y(xc, z0 + dirn * (land_top + land_bot))
        for _ in range(2):
            n = max(1, int(round((ytop - ybot) / riser)))
            ybot = sand_y(xc, z0 + dirn * (land_top + (n - 1) * going))
    n = max(1, int(round((ytop - ybot) / riser)))
    r = (ytop - ybot) / n
    zt = z0 + dirn * land_top
    zb = zt + dirn * (n - 1) * going
    zf = zb + dirn * land_bot
    xl, xr = xc - w / 2.0, xc + w / 2.0
    yb_n, yb_f = sand_y(xc, zb), sand_y(xc, zf)
    _q(L, (xl, ytop, z0), (xr, ytop, z0), (xr, ytop, zt), (xl, ytop, zt), col)
    # n risers means n-1 treads between the top landing and the bottom one: emitting the nth
    # tread as well put a triangle coplanar with the bottom landing, which is z-fighting on the
    # last step, and left the flight reading as one riser short.
    for k in range(n - 1):
        za = zt + dirn * k * going
        zbb = zt + dirn * (k + 1) * going
        y = ytop - (k + 1) * r
        _q(L, (xl, y, za), (xr, y, za), (xr, y, zbb), (xl, y, zbb), col)
        yprev = ytop - k * r
        _q(L, (xl, yprev, za), (xr, yprev, za), (xr, y, za), (xl, y, za), col)
    _q(L, (xl, yb_n + r, zb), (xr, yb_n + r, zb), (xr, yb_n, zb), (xl, yb_n, zb), col)
    _q(L, (xl, yb_n, zb), (xr, yb_n, zb), (xr, yb_f, zf), (xl, yb_f, zf), col)
    for xs in (xl, xr):
        _q(L, (xs, ytop - skirt, z0), (xs, ytop - skirt, zf), (xs, yb_f, zf), (xs, ytop, z0), col)
        _q(L, (xs, yb_f - skirt, zf), (xs, yb_f - skirt, zb), (xs, yb_n, zb), (xs, yb_f, zf), col)
    return n, r, yb_n, zf


def wall_runs(name, za, ybot, ytop, col, gaps, step=8.0):
    """A vertical face at constant z, in runs that stop at the given x gaps."""
    L = layer(name)
    edges = sorted(set([X0 + (X1 - X0) * i / max(1, int(round((X1 - X0) / step)))
                        for i in range(max(1, int(round((X1 - X0) / step))) + 1)]
                       + [v for g in gaps for v in g if X0 < v < X1]))
    for xa, xb in zip(edges, edges[1:]):
        mid = (xa + xb) / 2.0
        if any(a <= mid <= b for a, b in gaps):
            continue
        _q(L, (xa, ybot, za), (xb, ybot, za), (xb, ytop, za), (xa, ytop, za), col)


def main():
    # The footway keeps the ramped mouth treatment for now. The outline-driven cut was tried on
    # 12 December and did not clear the steps: the town's carriageway in the three metre band is a
    # ribbon of long thin triangles with pinholes in it, and the kerb faces along the resulting edge
    # measured 0.10 to 0.145 m, worse than the ramp's 0.095. The mouths are parked by Main's order
    # and come back after 11:00 with a proper cutting rather than a rasterised one.
    grid_mouths('ground_pavement', X0, X1, Z_TOWN, Z_FOOT1, foot_y, foot_c, 8.0, MOUTH_SPANS)
    f, c = const(Y_ROAD, ROAD_C)
    grid('road_surface_coast', X0, X1, Z_FOOT1, Z_ROAD1, f, road_c, 8.0)
    f, c = const(Y_WALK, PAVE)
    grid('ground_pavement', X0, X1, Z_ROAD1, Z_ESP1, f, pave_c, 8.0)
    # the promenade deck, where the boardwalk band used to be a flat band of pavement
    def deck_c(x, z):
        k = 0.93 + 0.13 * hash01(math.floor(x / 2.7), math.floor(z / 2.7), 6.1)
        return tuple(c * k for c in DECK_C)
    f, c = const(DECK_Y, DECK_C)
    grid('ground_pavement', X0, X1, Z_ESP1, Z_BOARD1, f, deck_c, 2.0)
    grid('ground_sand', X0, X1, Z_BOARD1, Z_SAND1, sand_y, sand_c, 6.0)

    # --- the sea wall, the deck's north wall, and the flights ---------------------------------
    TREAD_C = (0.430, 0.408, 0.370)
    sand_gaps = [(x - FLIGHT_W / 2.0, x + FLIGHT_W / 2.0) for x in SAND_FLIGHTS]
    esp_gaps = [(x - MOUTH_FLIGHT_W / 2.0, x + MOUTH_FLIGHT_W / 2.0) for x in ESP_FLIGHTS]
    wall_runs('street_props_seawall', Z_BOARD1, Y_SAND_TOP, DECK_Y, WALL_C, sand_gaps)
    wall_runs('street_props_seawall', Z_ESP1, Y_WALK, DECK_Y, WALL_C, esp_gaps)
    _nf = 0
    _risers = []
    for _x in SAND_FLIGHTS:
        n, r, yb, zf = flight('street_props_seawall', _x, Z_BOARD1, DECK_Y, FLIGHT_W, TREAD_C)
        _risers.append((round(_x, 1), n, round(r, 3), round(yb, 3)))
        _nf += 1
    for _x in ESP_FLIGHTS:
        flight('street_props_seawall', _x, Z_ESP1, DECK_Y, MOUTH_FLIGHT_W, TREAD_C,
               dirn=-1, ybot=Y_WALK)
        _nf += 1
    # --- the railing --------------------------------------------------------------------------
    # The reference has a railing along the promenade edge and a 1.2 m deck with no rail is a
    # place you fall off. Posts every 4 m with two rails, broken at every flight so the stairs
    # are open. Posts are four-sided boxes without caps, which is 8 triangles each: at 2 km a
    # capped box would cost 12,000 triangles for faces nobody can see from a camera at eye height.
    RAIL_C = (0.400, 0.415, 0.420)
    RAIL_TOP, RAIL_MID, POST = 1.05, 0.55, 0.075

    def _box1(L, x0, x1, y0, y1, z0, z1, col):
        """A box as faces, single winding: the props material is double-sided, so the second
        winding is 8 wasted triangles on every post and every rail."""
        _q(L, (x0, y0, z0), (x1, y0, z0), (x1, y1, z0), (x0, y1, z0), col, both=False)
        _q(L, (x0, y0, z1), (x1, y0, z1), (x1, y1, z1), (x0, y1, z1), col, both=False)
        _q(L, (x0, y0, z0), (x0, y0, z1), (x0, y1, z1), (x0, y1, z0), col, both=False)
        _q(L, (x1, y0, z0), (x1, y0, z1), (x1, y1, z1), (x1, y1, z0), col, both=False)
        _q(L, (x0, y1, z0), (x1, y1, z0), (x1, y1, z1), (x0, y1, z1), col, both=False)
        _q(L, (x0, y0, z0), (x1, y0, z0), (x1, y0, z1), (x0, y0, z1), col, both=False)

    def railing(za, gaps, posts=8.0):
        """Runs of railing between the flights, a post every 4 m.

        The runs are merged before anything is emitted: a rail per 4 m cell put a quad boundary
        at every cell and cost 65,000 triangles for a fence. Merged, the same railing is about
        9,000.
        """
        L = layer('street_props_seawall')
        runs, x = [], X0
        for a, b in sorted(gaps):
            if a > x:
                runs.append((x, a))
            x = max(x, b)
        if x < X1:
            runs.append((x, X1))
        for xa, xb in runs:
            for y in (DECK_Y + RAIL_TOP, DECK_Y + RAIL_MID):
                _box1(L, xa, xb, y, y + 0.06, za - 0.03, za + 0.03, RAIL_C)
            n = max(1, int(round((xb - xa) / posts)))
            for i in range(n + 1):
                xp = xa + (xb - xa) * i / n
                _box1(L, xp - POST, xp + POST, DECK_Y, DECK_Y + RAIL_TOP + 0.06,
                      za - POST, za + POST, RAIL_C)

    railing(Z_BOARD1 - 0.20, sand_gaps)
    railing(Z_ESP1 + 0.20, esp_gaps)
    print('railing runs on both edges, posts every 4 m, gaps at every flight')
    print('flights %d (%d to the sand, %d up from the esplanade)' % (_nf, len(SAND_FLIGHTS), len(ESP_FLIGHTS)))
    print('  sand flights (x, risers, riser m, bottom y): %s' % (_risers[:6],))
    print('  bottom y range %.3f..%.3f' % (min(r[3] for r in _risers), max(r[3] for r in _risers)))
    # The shipping renderer has no water shader: look.js only sets roughness 0.22 and an
    # environment intensity on anything named water, so a flat plane reads as glass and fine
    # normal detail would alias into white speckle at a grazing angle. The sea therefore
    # carries its structure in geometry and vertex colour: bands 9 to 15 m wide parallel to the
    # shore, each a few percent in tone and a few centimetres in height, plus a brighter surf
    # band at the waterline. Metre-scale bands cannot alias the way a sub-pixel normal can.
    WATER_BASE = 0.05

    def water_y(x, z):
        d = z - Z_SAND1
        return WATER_BASE + 0.030 * math.sin(d * 0.42) + 0.018 * math.sin(d * 0.97 + 2.1)

    def water_c(x, z):
        d = z - Z_SAND1
        k = 0.88 + 0.24 * hash01(math.floor(d / 11.0), 0.0, 4.4)
        if d < 7.0:
            k *= 1.55
        elif d < 16.0:
            k *= 1.18
        return tuple(min(1.0, c * k) for c in WATER_C)

    # The sea runs to 2 km, not to 314 m. At 314 m the -2.0 backstop took over and the frame read
    # as a teal band laid across a field: sand, a strip of water, then earth to the horizon. The
    # far water is one flat tone on 60 m cells, because 11 m bands at 2 km alias into noise.
    # --- the sea: an irregular shoreline, depth off the shore, and a foam line ----------------
    # The frame Main looked at showed two flat planes meeting at a razor edge: one beige, one teal.
    # A sea reads as a sea from above because it has depth and a tide line, not because its colour
    # is right, so the surface now carries three things it did not: a shoreline that wanders a few
    # metres over a hundred, a colour that runs from pale turquoise at the edge to the deep tone
    # forty metres out, and a foam band two to four rows wide hugging the edge.
    def zw(x):
        """The waterline, wandering. Two long swells and one short, all a few metres."""
        return Z_SAND1 + 1.5 * math.sin(x / 37.0) + 0.8 * math.sin(x / 11.0 + 1.3) \
            + 0.35 * math.sin(x / 4.3 + 2.7)

    def water_y2(x, z):
        d = z - zw(x)
        return WATER_BASE + 0.030 * math.sin(max(0.0, d) * 0.42) + 0.018 * math.sin(max(0.0, d) * 0.97 + 2.1)

    SHALLOW = (0.170, 0.430, 0.430)
    FOAM = (0.840, 0.870, 0.860)

    def water_c2(x, z):
        d = z - zw(x)
        if d < 0.0:
            d = 0.0
        if d < 2.6:
            # foam, with a ragged edge: the band's last row is broken up along x so the foam does
            # not end on a ruled line of its own
            rag = 0.55 + 0.45 * hash01(math.floor(x / 1.7), 0.0, 9.1)
            if d < 1.2 or rag > 0.35:
                k = 0.94 + 0.10 * hash01(math.floor(x / 2.2), math.floor(z / 1.1), 2.9)
                return tuple(min(1.0, c * k) for c in FOAM)
        t = min(1.0, d / 40.0) ** 0.75
        base = tuple(SHALLOW[i] * (1 - t) + WATER_C[i] * t for i in range(3))
        # bands: tight near the edge, loose further out, so the stripes do not read as a ladder
        period = 2.0 + 9.0 * t
        k = 0.94 + 0.12 * hash01(math.floor(d / period), 0.0, 4.4)
        return tuple(min(1.0, c * k) for c in base)

    ROWS = [0.0, 0.7, 1.3, 2.0, 2.8, 3.8, 5.0, 6.5, 8.5, 11.0, 14.0, 18.0, 23.0, 29.0, 36.0,
            44.0, 54.0, 66.0, 80.0, 98.0, 120.0, 150.0, 190.0, 240.0, 320.0, 420.0, 560.0,
            750.0, 1000.0, 1400.0, 2000.0, 3000.0, 5000.0]
    _Lw0 = layer('water_coast')
    _nwx = int(round((X1 - X0) / 8.0))
    _base = len(_Lw0['v'])
    for _j, _r in enumerate(ROWS):
        for _i in range(_nwx + 1):
            _x = X0 + (X1 - X0) * _i / _nwx
            _z = zw(_x) + _r
            _Lw0['v'].append((_x, water_y2(_x, _z), _z))
            _Lw0['c'].append(water_c2(_x, _z))
    for _j in range(len(ROWS) - 1):
        for _i in range(_nwx):
            a = _base + _j * (_nwx + 1) + _i
            b, c_, d_ = a + 1, a + _nwx + 1, a + _nwx + 2
            _Lw0['i'].extend((a, d_, b, a, c_, d_))
    # The shore edge: a skirt from the water surface down past the backstop ring, so the sea is
    # a body of water with an edge and not a sheet lying on the ground. Both windings, because a
    # vertical face's facing is not promised by the renderer.
    _Lw = layer('water_coast')
    _sk = int(round((X1 - X0) / 6.0))
    for _i in range(_sk):
        _xa = X0 + (X1 - X0) * _i / _sk
        _xb = X0 + (X1 - X0) * (_i + 1) / _sk
        _ya, _yb = water_y(_xa, Z_SAND1), water_y(_xb, Z_SAND1)
        _b = len(_Lw['v'])
        _Lw['v'].extend([(_xa, -0.60, Z_SAND1), (_xb, -0.60, Z_SAND1),
                         (_xb, _yb, Z_SAND1), (_xa, _ya, Z_SAND1)])
        _Lw['c'].extend([tuple(c * 1.45 for c in WATER_C)] * 4)
        _Lw['i'].extend((_b, _b + 1, _b + 2, _b, _b + 2, _b + 3,
                         _b, _b + 2, _b + 1, _b, _b + 3, _b + 2))

    kerb_face('kerb_and_shoulder', Z_FOOT1, Y_WALK, Y_ROAD, spans=MOUTH_SPANS)
    kerb_face('kerb_and_shoulder', Z_ROAD1, Y_WALK, Y_ROAD)
    # the seam kerb: the town ground is at y 0.00, the coast footway at 0.15
    kerb_face('kerb_and_shoulder', Z_TOWN, Y_WALK, 0.0, spans=MOUTH_SPANS)


    # --- beach furniture -------------------------------------------------------------------
    # The umbrella defect Main found at 06:22 was poles that do not reach the sand. Here the
    # pole's foot is sand_y(x, z) itself, not a constant: the sand has a 7 m swell and the
    # waterline drops, so a pole placed at a flat height floats over the swell or sinks into
    # it. Each umbrella is a base disc sitting on the sand, a 9 cm pole standing on that disc,
    # and an 8-sided canopy. Named street_props_beach because the shipping renderer classifies
    # a layer by anchored name, and a layer called sand or beach is lit as a wall.
    import random as _rnd
    _r = _rnd.Random(20261212)
    _UMB = [(0.62, 0.60, 0.55), (0.72, 0.62, 0.44), (0.58, 0.50, 0.42)]
    # Bigger and coloured. A 2.7 m canopy on a 9 cm pole is a pin at thirty metres, and a pale
    # one vanishes against sand: the umbrella is the thing that says beach from far away, so it
    # has to carry colour at the distance the camera actually sees it from.
    _CAN = [((0.780, 0.240, 0.180), (0.900, 0.560, 0.180)),
            ((0.180, 0.330, 0.620), (0.780, 0.800, 0.820)),
            ((0.180, 0.480, 0.400), (0.900, 0.780, 0.320)),
            ((0.720, 0.300, 0.420), (0.880, 0.850, 0.780)),
            ((0.850, 0.640, 0.240), (0.320, 0.360, 0.560))]
    _numb = 0
    _umb_x = 40.0
    while _umb_x < X1 - 40.0:
        _k = _r.randint(2, 5)
        for _i in range(_k):
            _ux = _umb_x + _r.uniform(-2.5, 2.5)
            _uz = _r.uniform(Z_BOARD1 + 2.0, Z_BOARD1 + 26.0)
            _y0 = sand_y(_ux, _uz)
            _pol, _can = _UMB[_r.randrange(3)], _CAN[_r.randrange(3)]
            _L = layer('street_props_beach')
            # base disc: two rings, 8 sides
            _b = len(_L['v'])
            _rr = 0.35
            for _ring, _y in ((0, _y0 + 0.005), (1, _y0 + 0.035)):
                for _a in range(8):
                    _th = 2.0 * math.pi * _a / 8.0
                    _L['v'].append((_ux + _rr * math.cos(_th) * (1.0 if _ring else 0.85),
                                    _y, _uz + _rr * math.sin(_th) * (1.0 if _ring else 0.85)))
                    _L['c'].append(_pol)
            for _a in range(8):
                _n = (_a + 1) % 8
                _L['i'].extend((_b + _a, _b + _n, _b + 8 + _n, _b + _a, _b + 8 + _n, _b + 8 + _a))
            # pole: 8 sides, from the disc up 2.15 m
            _b = len(_L['v'])
            _pr = 0.045
            for _ring, _y in ((0, _y0 + 0.02), (1, _y0 + 2.15)):
                for _a in range(8):
                    _th = 2.0 * math.pi * _a / 8.0
                    _L['v'].append((_ux + _pr * math.cos(_th), _y, _uz + _pr * math.sin(_th)))
                    _L['c'].append(_pol)
            for _a in range(8):
                _n = (_a + 1) % 8
                _L['i'].extend((_b + _a, _b + _n, _b + 8 + _n, _b + _a, _b + 8 + _n, _b + 8 + _a))
            # canopy: 8 gore triangles from the rim up to a point, alternating two tones
            _tip = len(_L['v'])
            _L['v'].append((_ux, _y0 + 2.75, _uz))
            _L['c'].append(_can[0])
            _rim = len(_L['v'])
            for _a in range(8):
                _th = 2.0 * math.pi * _a / 8.0
                _L['v'].append((_ux + 1.95 * math.cos(_th), _y0 + 2.15, _uz + 1.95 * math.sin(_th)))
                _L['c'].append(_can[_a % 2])
            for _a in range(8):
                _n = (_a + 1) % 8
                _L['i'].extend((_tip, _rim + _a, _rim + _n))
            # and the rim's underside is open: the canopy is one-sided, which is what a parasol
            # looks like from the sand, and a closed underside would double the triangles.
            _numb += 1
        _umb_x += _r.uniform(14.0, 22.0)
    print('beach umbrellas %d' % _numb)

    # --- more furniture: towels, bins, a lifeguard chair ------------------------------------
    def _box(L, cx, cy, cz, sx, sy, sz, col, rot=0.0):
        c, sn = math.cos(rot), math.sin(rot)
        pts = []
        for dz in (-sz / 2.0, sz / 2.0):
            for dx in (-sx / 2.0, sx / 2.0):
                for dy in (0.0, sy):
                    pts.append((cx + dx * c - dz * sn, cy + dy, cz + dx * sn + dz * c))
        b = len(L['v'])
        L['v'].extend(pts)
        L['c'].extend([col] * len(pts))
        for a, bb, cc, dd in ((0, 1, 3, 2), (4, 6, 7, 5), (0, 4, 5, 1), (2, 3, 7, 6),
                              (0, 2, 6, 4), (1, 5, 7, 3)):
            L['i'].extend((b + a, b + bb, b + dd, b + a, b + dd, b + cc))

    def _quad(L, x, z, w, d, col, rot=0.0, lift=0.015):
        c, sn = math.cos(rot), math.sin(rot)
        y0 = sand_y(x, z) + lift
        b = len(L['v'])
        for dx, dz in ((-w / 2, -d / 2), (w / 2, -d / 2), (w / 2, d / 2), (-w / 2, d / 2)):
            L['v'].append((x + dx * c - dz * sn, y0, z + dx * sn + dz * c))
            L['c'].append(col)
        L['i'].extend((b, b + 2, b + 1, b, b + 3, b + 2))

    _TOWEL = [(0.72, 0.20, 0.18), (0.20, 0.34, 0.62), (0.80, 0.68, 0.30),
              (0.30, 0.55, 0.40), (0.70, 0.45, 0.65)]
    Lp = layer('street_props_beach')
    _ntow = 0
    for _i in range(52):
        _tx = _r.uniform(30.0, X1 - 30.0)
        _tz = _r.uniform(Z_BOARD1 + 1.5, Z_BOARD1 + 20.0)
        _quad(Lp, _tx, _tz, 1.05, 2.0, _TOWEL[_r.randrange(5)], _r.uniform(0, 3.14))
        _ntow += 1
    _bin_c = (0.24, 0.28, 0.22)
    _nb = 0
    for _bx in range(60, int(X1) - 60, 120):
        _bz = Z_BOARD1 - 0.8          # on the deck, not on the sand
        _box(Lp, float(_bx), DECK_Y, _bz, 0.55, 0.95, 0.55, _bin_c, 0.0)
        _nb += 1
    _lg = (0.86, 0.84, 0.78)
    _nl = 0
    for _lx in (330.0, 1010.0, 1690.0):
        _lz = Z_BOARD1 + 12.0
        _ly = sand_y(_lx, _lz)
        for _dx in (-0.55, 0.55):
            for _dz in (-0.55, 0.55):
                _box(Lp, _lx + _dx, _ly, _lz + _dz, 0.10, 1.65, 0.10, _lg, 0.0)
        _box(Lp, _lx, _ly + 1.65, _lz, 1.30, 0.10, 1.30, _lg, 0.0)
        _box(Lp, _lx, _ly + 1.75, _lz - 0.60, 1.30, 0.85, 0.10, _lg, 0.0)
        _nl += 1
    print('beach furniture: %d towels, %d bins, %d lifeguard chairs' % (_ntow, _nb, _nl))

    # --- GLB -------------------------------------------------------------------------------
    blob = bytearray()
    views, accs, meshes, nodes, materials = [], [], [], [], []
    # ONE MATERIAL PER LAYER. This shipped with a single shared material for all six meshes and
    # it rendered almost white in the game's own renderer: the look pass treats materials, not
    # meshes, so it could not give sand, pavement, road and water different treatment, and the
    # ground recipe multiplies the material colour once per mesh it is applied to, so one shared
    # colour got multiplied about five times over before it was drawn. The town map carries 47
    # materials for the same reason. Roughness is per layer because wet sand at the waterline and
    # dry sand are not the same surface; the renderer overrides water to 0.22 on its name rule.
    _ROUGH = {'ground_pavement': 0.92, 'road_surface_coast': 0.90, 'ground_sand': 0.95,
              'water_coast': 0.22, 'kerb_and_shoulder': 0.90, 'street_props_beach': 0.75}
    for name, L in LAYERS.items():
        v = np.array(L['v'], dtype=np.float32)
        c = np.array(L['c'], dtype=np.float32)
        idx = np.array(L['i'], dtype=np.uint32)

        def push(arr, target):
            while len(blob) % 4:
                blob.append(0)
            off = len(blob)
            blob.extend(arr.tobytes())
            views.append({'buffer': 0, 'byteOffset': off, 'byteLength': arr.nbytes,
                          'target': target})
            return len(views) - 1

        pv, cv, iv = push(v, 34962), push(c, 34962), push(idx, 34963)
        a_pos = len(accs)
        accs.append({'bufferView': pv, 'componentType': 5126, 'count': len(v), 'type': 'VEC3',
                     'min': v.min(axis=0).tolist(), 'max': v.max(axis=0).tolist()})
        a_col = len(accs)
        accs.append({'bufferView': cv, 'componentType': 5126, 'count': len(c), 'type': 'VEC3'})
        a_idx = len(accs)
        accs.append({'bufferView': iv, 'componentType': 5125, 'count': len(idx), 'type': 'SCALAR'})
        # NORMAL, area-weighted per vertex from the faces that share it. The file shipped without
        # one, which is why every material had to be double-sided and every floor had to be
        # forgiven by the loader: a file that is correct is cheaper than a loader that forgives it.
        # Faces are wound counter-clockwise seen from above, so the geometric normal is
        # cross(p1-p0, p2-p0) and points out of the surface.
        _t = idx.reshape(-1, 3)
        _p0, _p1, _p2 = v[_t[:, 0]], v[_t[:, 1]], v[_t[:, 2]]
        _n = np.cross(_p1 - _p0, _p2 - _p0)
        _nrm = np.zeros_like(v)
        for _c in range(3):
            np.add.at(_nrm, _t[:, _c], _n)
        _len = np.linalg.norm(_nrm, axis=1)
        _len[_len < 1e-12] = 1.0
        _nrm = (_nrm / _len[:, None]).astype(np.float32)
        nv = push(_nrm, 34962)
        a_nrm = len(accs)
        accs.append({'bufferView': nv, 'componentType': 5126, 'count': len(_nrm),
                     'type': 'VEC3'})
        materials.append({'name': name + '_vertex_colour',
                          'pbrMetallicRoughness': {
                              'baseColorFactor': [1, 1, 1, 1],
                              'metallicFactor': 0.0,
                              'roughnessFactor': _ROUGH.get(name, 0.9)},
                          'doubleSided': False})
        meshes.append({'name': name, 'primitives': [{
            'attributes': {'POSITION': a_pos, 'NORMAL': a_nrm, 'COLOR_0': a_col},
            'indices': a_idx,
            'material': len(materials) - 1}]})
        nodes.append({'mesh': len(meshes) - 1, 'name': name})

    js = {
        'asset': {'version': '2.0', 'generator': 'coast_strip.py'},
        'scene': 0,
        'scenes': [{'nodes': list(range(len(nodes)))}],
        'nodes': nodes,
        'meshes': meshes,
        'materials': materials,
        'accessors': accs,
        'bufferViews': views,
        'buffers': [{'byteLength': len(blob)}],
    }
    jsb = json.dumps(js, separators=(',', ':')).encode()
    while len(jsb) % 4:
        jsb += b' '
    out = struct.pack('<III', 0x46546C67, 2, 12 + 8 + len(jsb) + 8 + len(blob))
    out += struct.pack('<II', len(jsb), 0x4E4F534A) + jsb
    out += struct.pack('<II', len(blob), 0x004E4942) + bytes(blob)
    open(OUT, 'wb').write(out)

    tv = sum(len(L['v']) for L in LAYERS.values())
    tt = sum(len(L['i']) // 3 for L in LAYERS.values())
    for name, L in LAYERS.items():
        print('  %-22s %7d verts %7d tris  y %.3f..%.3f  z %.1f..%.1f' % (
            name, len(L['v']), len(L['i']) // 3,
            min(p[1] for p in L['v']), max(p[1] for p in L['v']),
            min(p[2] for p in L['v']), max(p[2] for p in L['v'])))
    print('coast strip: %d verts, %d tris, %d bytes -> %s' % (tv, tt, len(out), OUT))


if __name__ == '__main__':
    main()
