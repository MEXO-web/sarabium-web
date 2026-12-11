import io
p = '/downloads/sarabium/build_fx3d.py'
s = open(p).read()
old = """for _s,_t,_col in ((-44.0,6.2,(0.55,0.55,0.58)),(41.0,-10.0,(0.62,0.60,0.54)),(88.0,8.0,(0.30,0.34,0.40))):
    _q=_PD(_s,_t); _car(_q[0],_q[1],_rot+math.pi,_col,L=4.2,W=1.75)"""
spots = [
    (-85.0, 5.6, (0.72, 0.70, 0.66), 4.2, 0),
    (-74.0, 5.6, (0.28, 0.31, 0.36), 4.4, 0),
    (-52.0, 5.6, (0.58, 0.56, 0.50), 4.2, 0),
    (-44.0, 6.2, (0.55, 0.55, 0.58), 4.2, 1),
    (-38.0, -6.3, (0.66, 0.64, 0.60), 4.9, 1),
    (-30.0, 6.3, (0.34, 0.38, 0.44), 4.2, 0),
    (-9.0, 6.3, (0.70, 0.68, 0.62), 4.4, 0),
    (-3.0, -5.6, (0.40, 0.30, 0.24), 4.2, 1),
    (2.0, 5.6, (0.62, 0.62, 0.64), 4.4, 0),
    (8.0, -6.3, (0.52, 0.50, 0.46), 4.2, 1),
    (41.0, -10.0, (0.62, 0.60, 0.54), 4.2, 1),
    (73.0, 5.6, (0.36, 0.40, 0.34), 4.2, 0),
    (88.0, 8.0, (0.30, 0.34, 0.40), 4.2, 1),
    (112.0, -6.3, (0.74, 0.72, 0.66), 4.4, 1),
    (113.0, 5.6, (0.44, 0.42, 0.40), 4.2, 0),
    (123.0, -5.6, (0.60, 0.58, 0.52), 4.9, 1),
]
lines = ["# parked along the kerb, every spot tested against the carriageway in kerb_spots.py"]
lines.append("for _s,_t,_col,_L,_side in (")
for a, b, c, d, e in spots:
    lines.append("        (%.1f,%.1f,%s,%.1f,%d)," % (a, b, c, d, e))
lines.append("        ):")
lines.append("    _q=_PD(_s,_t); _car(_q[0],_q[1],(_rot if _side==0 else _rot+math.pi),_col,L=_L,W=1.75)")
new = "\n".join(lines)
assert s.count(old) == 1
s = s.replace(old, new)
open(p, 'w').write(s)
print('parked car list installed,', len(spots), 'cars')
