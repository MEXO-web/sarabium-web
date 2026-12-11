p = '/downloads/sarabium/build_fx3d.py'
s = open(p).read()
reps = [
 ("_vp=_PD(-17.0,-5.5)", "_vp=_PD(-14.0,-5.5)"),
 ("for _s,_t,_col in ((-44.0,7.8,(0.55,0.55,0.58)),(38.0,-7.8,(0.62,0.60,0.54)),(88.0,7.9,(0.30,0.34,0.40))):",
  "for _s,_t,_col in ((-44.0,6.2,(0.55,0.55,0.58)),(41.0,-10.0,(0.62,0.60,0.54)),(88.0,8.0,(0.30,0.34,0.40))):"),
 ("_kk=_PD(-66.0,-10.6)", "_kk=_PD(-66.0,-12.0)"),
 ("_tk=_PD(-8.0,8.4)", "_tk=_PD(-8.0,8.5)"),
]
for a, b in reps:
    assert s.count(a) == 1, a
    s = s.replace(a, b)
open(p, 'w').write(s)
print('placements updated')
