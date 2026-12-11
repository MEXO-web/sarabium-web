p = '/downloads/sarabium/build_fx3d.py'
s = open(p).read()
old = "quad((-50.0,-50.0,-0.05),(2050.0,-50.0,-0.05),(2050.0,2050.0,-0.05),(-50.0,2050.0,-0.05),_GD)"
new = "quad((-3000.0,-3000.0,-0.05),(5000.0,-3000.0,-0.05),(5000.0,5000.0,-0.05),(-3000.0,5000.0,-0.05),_GD)"
assert s.count(old) == 1
s = s.replace(old, new)
s = s.replace("print('backstop ground plane -50..2050 m at z -0.05',flush=True)",
              "print('backstop ground plane -3000..5000 m at z -0.05',flush=True)")
open(p, 'w').write(s)
print('backstop extended to -3000..5000')

# --- walls for any footprint that would otherwise be a roof with nothing under it
p = '/downloads/sarabium/export_web.py'
s = open(p).read()
old = """    if lay == 7:
        # one tile per 4 m x 3 m cell, so the facade pattern keeps its scale on long walls
        sub, roofs = wall_split.split_layer2(tris, facade_tile, ROOF_UV)
        roofs = wall_split.recolour_roofs(roofs)"""
new = """    if lay == 7:
        # one tile per 4 m x 3 m cell, so the facade pattern keeps its scale on long walls
        sub, roofs = wall_split.split_layer2(tris, facade_tile, ROOF_UV)
        roofs = wall_split.recolour_roofs(roofs)
        # ---- no building may be left as a roof with nothing under it --------------------
        # Every footprint ring that has geometry in this layer but nothing reaching the
        # ground gets a plain prism, so a slab can never hang over the street.
        try:
            from shapely.geometry import Polygon as _PG, Point as _PT
            from shapely.strtree import STRtree as _ST
            _rings = []
            for _b in json.load(open(D + 'buildings_fx.json')):
                _r = _b['ring']
                if len(_r) >= 3:
                    _rings.append((_PG(_r), float(_b['h']), _r))
            _tree = _ST([r[0] for r in _rings])
            _low = [9e9] * len(_rings)
            _inside_any = [False] * len(_rings)
            for _t in sub:
                _z = min(_t[0][2], _t[1][2], _t[2][2])
                _c = ((_t[0][0] + _t[1][0] + _t[2][0]) / 3.0, (_t[0][1] + _t[1][1] + _t[2][1]) / 3.0)
                for _i in _tree.query(_PT(_c)):
                    if _rings[_i][0].contains(_PT(_c)):
                        _inside_any[_i] = True
                        if _z < _low[_i]: _low[_i] = _z
                        break
            _fixed = 0
            _WCOL = (0.62, 0.60, 0.55)
            for _i, (_pg, _h, _r) in enumerate(_rings):
                if _low[_i] <= 0.05:
                    continue
                # nothing of this building reaches the ground: stand a plain prism on its ring
                _ring = [(float(x), float(y)) for x, y in _r]
                for _k in range(len(_ring)):
                    _a = _ring[_k]; _b2 = _ring[(_k + 1) % len(_ring)]
                    if _a == _b2: continue
                    roofs.append(((_a[0], _a[1], 0.0), (_b2[0], _b2[1], 0.0), (_b2[0], _b2[1], _h), _WCOL))
                    roofs.append(((_a[0], _a[1], 0.0), (_b2[0], _b2[1], _h), (_a[0], _a[1], _h), _WCOL))
                _fixed += 1
            print('rings with no ground-level geometry, wall prism added:', _fixed, flush=True)
        except Exception as _e:
            print('wall-prism check skipped:', _e, flush=True)"""
assert s.count(old) == 1
s = s.replace(old, new)
open(p, 'w').write(s)
print('export_web: wall prism for roof-only rings')
