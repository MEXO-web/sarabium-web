"""Split building wall triangles into one-tile cells.

A facade tile stands for 4 m of wall and 3 m of height. A wall triangle that spans ten
metres carries its three corner UVs across the whole face, so the tile is stretched over
the face instead of repeating: windows come out wide and the shopfront band floats. This
cuts every wall triangle along the tile grid in (u, v), so each piece carries exactly one
copy of the tile at the right scale. Roofs are left alone.

The cut happens in the (u, v) plane of the wall, which is affine in the triangle's own
plane, so the pieces map back to exact 3D points on that plane.
"""
import math
import os as _os
import numpy as np

U_PERIOD = 4.0   # metres of wall per tile
V_PERIOD = 3.0   # metres of height per tile
GROUND_Z_WS = 3.35  # a band whose foot is below this is ground floor (matches build_web_tris)


def _clip(poly, ulo, uhi, vlo, vhi):
    """Sutherland-Hodgman against one (u, v) cell."""
    for axis, lo, hi in ((0, ulo, uhi), (1, vlo, vhi)):
        if not poly:
            return []
        out = []
        prev = poly[-1]
        for cur in poly:
            pa, ca = prev[axis], cur[axis]
            if ca != pa:
                cross = []
                for tgt in (lo, hi):
                    s = (tgt - pa) / (ca - pa)
                    if 0.0 < s <= 1.0:
                        cross.append((s, prev, cur))
                cross.sort(key=lambda c: c[0])
                for s, p, c in cross:
                    out.append((p[0] + (c[0] - p[0]) * s, p[1] + (c[1] - p[1]) * s))
            if lo <= ca <= hi:
                out.append(cur)
            prev = cur
        poly = out
    return poly


def _area2(p, q, r):
    return (q[0] - p[0]) * (r[1] - p[1]) - (q[1] - p[1]) * (r[0] - p[0])


def split_wall_tri(p0, p1, p2, tile, roof_uv=None):
    """Return [(p0, p1, p2, uv0, uv1, uv2), ...] for one building triangle.

    tile is (u0, v0, u1, v1) with v0 the top of the tile in atlas space. Roofs (|nz| > 0.6)
    come back as a single triangle carrying roof_uv at all three corners.
    """
    a = np.array(p0, float); b = np.array(p1, float); d = np.array(p2, float)
    n = np.cross(b - a, d - a); L = float(np.linalg.norm(n))
    n = n / L if L > 1e-9 else np.array([0.0, 0.0, 1.0])
    if abs(n[2]) > 0.6:
        rv = roof_uv or (tile[0], tile[1])
        return [(p0, p1, p2, rv, rv, rv)]

    t = np.array([-n[1], n[0], 0.0]); tn = float(np.linalg.norm(t))
    t = t / tn if tn > 1e-9 else np.array([1.0, 0.0, 0.0])
    q = np.array([-t[1], t[0], 0.0])
    dperp = float(a[0] * q[0] + a[1] * q[1])

    def to_uv(p):
        return ((p[0] * t[0] + p[1] * t[1]) / U_PERIOD, p[2] / V_PERIOD)

    def to_xyz(u, v):
        A = u * U_PERIOD
        return (A * t[0] + dperp * q[0], A * t[1] + dperp * q[1], v * V_PERIOD)

    poly = [to_uv(a), to_uv(b), to_uv(d)]
    us = [p[0] for p in poly]; vs = [p[1] for p in poly]
    iu0 = int(math.floor(min(us))); iu1 = int(math.floor(max(us)))
    iv0 = int(math.floor(min(vs))); iv1 = int(math.floor(max(vs)))

    out = []
    for iu in range(iu0, iu1 + 1):
        for iv in range(iv0, iv1 + 1):
            cl = _clip(poly, iu, iu + 1, iv, iv + 1)
            if len(cl) < 3:
                continue
            for k in range(1, len(cl) - 1):
                tri = (cl[0], cl[k], cl[k + 1])
                if abs(_area2(*tri)) < 2e-6:
                    continue
                uvs = []
                for (u, v) in tri:
                    uf = min(1.0, max(0.0, u - iu))
                    vf = min(1.0, max(0.0, v - iv))
                    uvs.append((tile[0] + uf * (tile[2] - tile[0]),
                                tile[3] - vf * (tile[3] - tile[1])))
                out.append((to_xyz(*tri[0]), to_xyz(*tri[1]), to_xyz(*tri[2]),
                            uvs[0], uvs[1], uvs[2]))
    return out


def split_wall_quad(p0, p1, p2, p3, tile, roof_uv=None):
    """Same cut as split_wall_tri, but for a whole wall panel, so each cell gets one piece
    instead of one piece per triangle."""
    a = np.array(p0, float); b = np.array(p1, float); d = np.array(p2, float)
    n = np.cross(b - a, d - a); L = float(np.linalg.norm(n))
    n = n / L if L > 1e-9 else np.array([0.0, 0.0, 1.0])
    if abs(n[2]) > 0.6:
        rv = roof_uv or (tile[0], tile[1])
        return [(p0, p1, p2, rv, rv, rv), (p0, p2, p3, rv, rv, rv)]
    t = np.array([-n[1], n[0], 0.0]); tn = float(np.linalg.norm(t))
    t = t / tn if tn > 1e-9 else np.array([1.0, 0.0, 0.0])
    q = np.array([-t[1], t[0], 0.0])
    dperp = float(a[0] * q[0] + a[1] * q[1])

    def to_uv(p):
        return ((p[0] * t[0] + p[1] * t[1]) / U_PERIOD, p[2] / V_PERIOD)

    def to_xyz(u, v):
        A = u * U_PERIOD
        return (A * t[0] + dperp * q[0], A * t[1] + dperp * q[1], v * V_PERIOD)

    poly = [to_uv(np.array(p, float)) for p in (p0, p1, p2, p3)]
    us = [p[0] for p in poly]; vs = [p[1] for p in poly]
    out = []
    for iu in range(int(math.floor(min(us))), int(math.floor(max(us))) + 1):
        for iv in range(int(math.floor(min(vs))), int(math.floor(max(vs))) + 1):
            cl = _clip(poly, iu, iu + 1, iv, iv + 1)
            if len(cl) < 3:
                continue
            for k in range(1, len(cl) - 1):
                tri = (cl[0], cl[k], cl[k + 1])
                if abs(_area2(*tri)) < 2e-6:
                    continue
                uvs = []
                for (u, v) in tri:
                    uf = min(1.0, max(0.0, u - iu))
                    vf = min(1.0, max(0.0, v - iv))
                    uvs.append((tile[0] + uf * (tile[2] - tile[0]),
                                tile[3] - vf * (tile[3] - tile[1])))
                out.append((to_xyz(*tri[0]), to_xyz(*tri[1]), to_xyz(*tri[2]),
                            uvs[0], uvs[1], uvs[2]))
    return out


def split_layer(tris, tile_for, roof_uv=None):
    """Split a whole building layer. Consecutive quad() halves are cut as one panel, so each
    cell receives one piece instead of two. tile_for(colour) picks the atlas tile.

    Yields (p0, p1, p2, uv0, uv1, uv2).
    """
    out = []
    i = 0
    n = len(tris)
    while i < n:
        p0, p1, p2, c = tris[i]
        tile = tile_for(c)
        nxt = tris[i + 1] if i + 1 < n else None
        if nxt is not None and nxt[0] == p0 and nxt[1] == p2 and nxt[3] == c:
            out.extend(split_wall_panel(p0, p1, p2, nxt[2], tile, roof_uv))
            i += 2
        else:
            out.extend(split_wall_panel(p0, p1, p2, p2, tile, roof_uv))
            i += 1
    return out


def split_wall_panel(p0, p1, p2, p3, tile, roof_uv=None, tile_for=None, col=None):
    """Cut one wall panel into whole tiles: a floor-height strip per floor, and a column per
    4 m of frontage. The panel keeps its own outline (the pieces tile it exactly), so the
    silhouette does not move; only the tile lines inside it shift. Tiles land within about
    half a metre of their true 4 m x 3 m size instead of being stretched over the whole face.

    Anything that is not a vertical face (|nz| > 0.15, i.e. sloped roofs and gables) takes
    the flat roof patch of the page instead of a facade tile.
    """
    pts = [np.array(p, float) for p in (p0, p1, p2, p3)]
    n = np.cross(pts[1] - pts[0], pts[2] - pts[0]); L = float(np.linalg.norm(n))
    if L < 1e-12:
        return []
    rv = roof_uv or (tile[0], tile[1])
    if abs(n[2]) / L > 0.6:
        return [(tuple(pts[0]), tuple(pts[1]), tuple(pts[2]), rv, rv, rv),
                (tuple(pts[0]), tuple(pts[2]), tuple(pts[3]), rv, rv, rv)]

    # put the bottom edge first: the perimeter runs p0 p1 p2 p3, so p0-p1 and p2-p3 are the
    # two horizontal edges
    # The basis below assumes p0-p1 is the bottom edge and p2-p3 the top. Swapping the
    # two pairs only repairs the case where the horizontal edges are (0,1) and (2,3); on a
    # corner return the perimeter can start on a vertical edge, and then w is measured
    # along a vertical, the tile's horizontal bands shear into diagonals and the wall
    # paints as chevrons. Rotate so a genuinely horizontal edge comes first.
    _e = [abs(pts[i][2] - pts[(i + 1) % 4][2]) for i in range(4)]
    if _e[0] + _e[2] > _e[1] + _e[3]:
        pts = [pts[1], pts[2], pts[3], pts[0]]
    if pts[0][2] + pts[1][2] > pts[2][2] + pts[3][2]:
        pts = [pts[2], pts[3], pts[0], pts[1]]
    w = float(np.linalg.norm(pts[1] - pts[0]))
    h = float(abs((pts[2][2] + pts[3][2]) / 2.0 - (pts[0][2] + pts[1][2]) / 2.0))
    if w < 1e-6 and h < 1e-6:
        return []
    # vary the frontage module a little per wall so two buildings never share the same
    # window spacing, and mirror about half of them: the same 16 tiles otherwise read as
    # one grid copied down the street
    kx = n[0] / L; ky = n[1] / L
    seed = (kx * 37.1 + ky * 61.7 + (kx * pts[0][0] + ky * pts[0][1]) * 0.37)
    s1 = abs(math.sin(seed * 12.9898) * 43758.5453) % 1.0
    s2 = abs(math.sin(seed * 78.233 + 1.7) * 43758.5453) % 1.0
    # Mirroring was the source of the chevron walls: a panel whose top or bottom edge is
    # not horizontal shears the tile's horizontal bands into diagonals, and flipping U on
    # alternate cells turns that shear into ">><<" chevrons on the nearest building in the
    # frame. Off until the frontage is generated from the road edge instead.
    mirror = False
    ncol = max(1, int(round(w / (U_PERIOD * (0.93 + 0.15 * s1)))))
    # Rows are cut on the world storey grid, not into n equal slices. Equal slices stretch
    # the tile to each slice's height, which puts the tile's cornice band at a different
    # world height on every slice and paints the street as a sawtooth of misaligned
    # mouldings. Cutting at z = k * V_PERIOD makes every row one storey, so the band lands
    # at the same world height on every building.
    _zlo = float(min(pts[0][2], pts[1][2])); _zhi = float(max(pts[2][2], pts[3][2]))
    _cuts = [0.0, 1.0]
    if _zhi - _zlo > 1e-6:
        for _k in range(int(math.floor(_zlo / V_PERIOD)) + 1, int(math.ceil(_zhi / V_PERIOD))):
            _t = (_k * V_PERIOD - _zlo) / (_zhi - _zlo)
            if 0.02 < _t < 0.98: _cuts.append(_t)
    _cuts = sorted(set(round(c, 6) for c in _cuts))
    _rows = [(_cuts[_i], _cuts[_i + 1]) for _i in range(len(_cuts) - 1)]
    nrow = len(_rows)

    def P(s, t):
        return tuple((1 - s) * (1 - t) * pts[0] + s * (1 - t) * pts[1]
                     + s * t * pts[2] + (1 - s) * t * pts[3])

    # A narrow cell (a corner return, a 0.2 m pilaster face) used to be handed the whole
    # 4 m tile squeezed into it, which paints as a vertical smear of window frame down the
    # corner. Take a slice of the tile at true scale instead: a cell w metres wide shows
    # w/4 of the tile width, so the texture keeps its scale and the corner stays wall.
    cw = w / float(ncol)
    ch = h / float(nrow)
    uf = min(1.0, cw / U_PERIOD)
    vf = min(1.0, ch / V_PERIOD)
    out = []
    for j, (_t0, _t1) in enumerate(_rows):
        t0 = _t0; t1 = _t1
        # The tile is chosen once per storey row of this panel, not once per cell. Choosing
        # it per cell let two cells side by side on the same wall take different atlas
        # columns, and since the tiles carry diagonal siding that reads as a chevron fold
        # at every cell boundary. A row is a storey, so a shopfront row still gets the
        # shopfront tile and the floors above keep theirs.
        _row_ref = P(0.5, t0)
        tc = tile_for(col, float(_row_ref[2])) if tile_for is not None else tile
        for i in range(ncol):
            s0 = i / ncol; s1_ = (i + 1) / ncol
            A = P(s0, t0); B = P(s1_, t0); C = P(s1_, t1); D = P(s0, t1)
            ch = float(max(C[2], D[2]) - min(A[2], B[2]))
            span = uf * (tc[2] - tc[0])
            _tw = tc[2] - tc[0]
            # Cells continue the tile instead of restarting it. Restarting every cell at
            # tc[0] put a hard U jump (0.5000 back to 0.2500) at every cell boundary, which
            # reads as a seam running down the frontage at street distance.
            u0 = tc[0] + math.fmod(i * span, _tw) if _tw > 1e-9 else tc[0]
            if u0 + span > tc[2]:
                u0 = tc[2] - span
            v1 = tc[3] - vf * (tc[3] - tc[1])
            # A wall built as horizontal bands (a detailed building near the camera is cut
            # into 0-0.44, 0.44-0.87, 0.87-2.51 ...) used to give every band the BOTTOM
            # slice of the tile, so one shopfront painted as a stack of dark/pale stripes
            # instead of one shopfront. Map a band to its true place inside its storey.
            v_lo = tc[3]; v_hi = v1
            # Scoped to the ground floor only: the upper floors came back with flat black
            # window rectangles when this ran on every band, so plain tiles keep the old
            # mapping and only the shopfront bands are reassembled into one storey.
            _zb = float(min(A[2], B[2])); _zt = float(max(C[2], D[2]))
            # Storey-level V for every cell that fits inside one storey, not just the
            # ground floor. A cell whose V window is stretched to its own height puts the
            # tile's cornice band at a different world height on every cell, and a wall cut
            # into bands of 0.44, 0.43 and 1.64 m then shows the cornice as a sawtooth.
            # The storey index is floored from the same world origin for every cell, so
            # cells of one storey agree. A cell taller than a storey (a shopfront with a
            # mezzanine) keeps its own window: snapping it would put it in the wrong storey.
            # World-space projection. V is the cell's height above its storey line over the
            # 3 m module; U is distance along the face over the tile's world width. Nothing
            # is fitted to the panel's own extent, so a panel that is not a perfect
            # rectangle cannot shear the tile.
            _sidx = math.floor(_zb / V_PERIOD)
            _base = _sidx * V_PERIOD
            _f0 = max(0.0, (_zb - _base) / V_PERIOD)
            _f1 = max(_f0, (_zt - _base) / V_PERIOD)
            v_lo = tc[3] - _f0 * (tc[3] - tc[1])
            v_hi = tc[3] - _f1 * (tc[3] - tc[1])
            _uw0 = i * cw
            _uA = tc[0] + (math.fmod(_uw0 / U_PERIOD, 1.0)) * (tc[2] - tc[0])
            _uB = _uA + (cw / U_PERIOD) * (tc[2] - tc[0])
            if _uB > tc[2] + 1e-9:
                _uA = tc[2] - (cw / U_PERIOD) * (tc[2] - tc[0])
                _uB = tc[2]
            u0 = _uA
            span = _uB - _uA
            # A face whose top and bottom edges are not parallel (a corner return on a
            # footprint that turns) cannot carry a rectangular tile: the basis shears and
            # the bands come out as chevrons. Those faces, and any face narrower than a
            # metre, get one flat texel of the wall colour instead. Boring and certain.
            _d0 = pts[1] - pts[0]; _d1 = pts[2] - pts[3]
            _n0 = float(np.linalg.norm(_d0)); _n1 = float(np.linalg.norm(_d1))
            # A parallelogram whose horizontal edges are themselves sloped maps the tile's
            # horizontal bands onto diagonals, which is what paints the corner return as a
            # chevron. Test the slope directly as well as the parallelism.
            _flat = w < 1.0 or abs(float(pts[1][2] - pts[0][2])) > 0.06
            if _n0 > 1e-6 and _n1 > 1e-6 and float(np.dot(_d0, _d1) / (_n0 * _n1)) < 0.985:
                _flat = True
            if _flat:
                span = 0.0
                u0 = (tc[0] + tc[2]) * 0.5
                v_lo = v_hi = (tc[1] + tc[3]) * 0.5
            if _os.environ.get('SDBG2') == '1':
                _c = (pts[0] + pts[1] + pts[2] + pts[3]) / 4.0
                if math.hypot(_c[0] - 341.63, _c[1] - 1069.56) < 30.0 and _c[2] < 7.0:
                    print('C2 c(%7.2f,%7.2f) zb %5.2f zt %5.2f ch %4.2f w %5.2f ncol %d vf %.3f v %.3f-%.3f u %.4f-%.4f flat %s' % (
                        _c[0], _c[1], _zb, _zt, ch, w, ncol, vf, v_lo, v_hi, u0, u0 + span, _flat), flush=True)
            if _os.environ.get('SDBG') == '1':
                _c = (pts[0] + pts[1] + pts[2] + pts[3]) / 4.0
                if abs(_c[0] - 1127.5) < 16 and abs(_c[1] - 1009.5) < 16 and 2.5 < _c[2] < 6.3:
                    print('DBG cell z %.2f-%.2f  w %.2f h %.2f  tile(px) %d,%d  v_lo %.3f v_hi %.3f  flat %s  col %s' % (
                        min(A[2], B[2]), max(C[2], D[2]), w, h, round(tc[0] * 2048), round(tc[1] * 2048),
                        v_lo, v_hi, _flat, tuple(round(float(x), 2) for x in (col or (0, 0, 0)))), flush=True)
            uvA = (u0, v_lo); uvB = (u0 + span, v_lo)
            uvC = (u0 + span, v_hi); uvD = (u0, v_hi)
            if mirror:
                uvA, uvB = uvB, uvA
                uvD, uvC = uvC, uvD
            out.append((A, B, C, uvA, uvB, uvC))
            out.append((A, C, D, uvA, uvC, uvD))
    return out


def _first(tile_for, c):
    """Fallback tile for a panel, from a picker that also wants a height."""
    try:
        return tile_for(c, 0.0)
    except TypeError:
        return tile_for(c)


def _thin(p0, p1, p2, minw=0.035):
    """True for hairline slivers: caps and edges a few millimetres wide but tens of metres
    long. They paint as pale lines floating across the frame."""
    a = np.array(p0, float); b = np.array(p1, float); c = np.array(p2, float)
    e = (np.linalg.norm(b - a), np.linalg.norm(c - b), np.linalg.norm(a - c))
    m = max(e)
    if m < 1e-9: return True
    area = 0.5 * float(np.linalg.norm(np.cross(b - a, c - a)))
    return (2.0 * area / m) < minw


def split_layer2(tris, tile_for, roof_uv=None):
    """split_layer, but roofs and sloped faces come back separately so they can be drawn in
    plain concrete instead of a patch of the facade atlas.

    Returns (walls, roofs): walls are (p0, p1, p2, uv0, uv1, uv2), roofs are (p0, p1, p2, c).
    """
    walls = []; roofs = []
    i = 0
    n = len(tris)
    while i < n:
        p0, p1, p2, c = tris[i]
        nxt = tris[i + 1] if i + 1 < n else None
        a = np.array(p0, float); b = np.array(p1, float); d = np.array(p2, float)
        nv = np.cross(b - a, d - a); L = float(np.linalg.norm(nv))
        sloped = L > 1e-12 and abs(nv[2]) / L > 0.6
        if nxt is not None and nxt[0] == p0 and nxt[1] == p2 and nxt[3] == c:
            i += 2
            if sloped:
                if not _thin(p0, p1, p2): roofs.append((p0, p1, p2, c))
                if not _thin(p0, p2, nxt[2]): roofs.append((p0, p2, nxt[2], c))
            else:
                if not _thin(p0, p1, p2):
                    walls.extend(split_wall_panel(p0, p1, p2, nxt[2], _first(tile_for, c),
                                                  roof_uv, tile_for, c))
        else:
            i += 1
            if sloped:
                if not _thin(p0, p1, p2): roofs.append((p0, p1, p2, c))
            else:
                if not _thin(p0, p1, p2):
                    walls.extend(split_wall_panel(p0, p1, p2, p2, _first(tile_for, c),
                                                  roof_uv, tile_for, c))
    return walls, roofs


def recolour_roofs(roofs):
    """Give roofs the tones a village actually shows from the air.

    One tone per roof, not per triangle: triangles are joined into roofs by shared
    corners, so a big block does not break up into faceted patches. Four families:
    dark weathered concrete, plain concrete, warm mud brick, and a few light dusty
    roofs, plus a small per-triangle grain so the surface is not dead flat.
    """
    import math as _m
    n = len(roofs)
    par = list(range(n))

    def find(a):
        while par[a] != a:
            par[a] = par[par[a]]; a = par[a]
        return a

    def union(a, b):
        ra, rb = find(a), find(b)
        if ra != rb: par[rb] = ra

    seen = {}
    for i, (p0, p1, p2, c) in enumerate(roofs):
        for p in (p0, p1, p2):
            k = (round(p[0], 2), round(p[1], 2), round(p[2], 2))
            j = seen.get(k)
            if j is None: seen[k] = i
            else: union(j, i)

    cent = {}
    cnt = {}
    for i, (p0, p1, p2, c) in enumerate(roofs):
        r = find(i)
        cx = (p0[0] + p1[0] + p2[0]) / 3.0
        cy = (p0[1] + p1[1] + p2[1]) / 3.0
        a = cent.get(r)
        cent[r] = (cx, cy) if a is None else (a[0] + cx, a[1] + cy)
        cnt[r] = cnt.get(r, 0) + 1

    tone = {}
    for r, (sx, sy) in cent.items():
        cx = sx / cnt[r]; cy = sy / cnt[r]
        h = (abs(_m.sin(cx * 0.137 + cy * 0.211) * 43758.5453)) % 1.0
        if h < 0.10:                      # dark, weathered
            base = 0.21; rr, gg, bb = 1.02, 1.00, 0.96
        elif h < 0.36:                    # light dusty roof
            base = 0.47; rr, gg, bb = 1.06, 1.00, 0.90
        elif h < 0.63:                    # warm mud brick
            base = 0.35; rr, gg, bb = 1.14, 1.00, 0.82
        else:                             # plain concrete
            base = 0.30; rr, gg, bb = 1.00, 1.00, 1.03
        base *= 0.88 + 0.24 * h
        tone[r] = (base * rr, base * gg, base * bb)

    out = []
    for i, (p0, p1, p2, c) in enumerate(roofs):
        cx = (p0[0] + p1[0] + p2[0]) / 3.0
        cy = (p0[1] + p1[1] + p2[1]) / 3.0
        g = (abs(_m.sin(cx * 3.11 + cy * 7.71) * 24634.6345)) % 1.0
        # no per-triangle grain: a roof polygon is a Delaunay fan of slivers, and a
        # grain per triangle turns it into a visible starburst
        f = 1.0
        t = tone[find(i)]
        out.append((p0, p1, p2, (min(1.0, t[0] * f), min(1.0, t[1] * f), min(1.0, t[2] * f))))
    return out
