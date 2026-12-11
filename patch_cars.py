import re
p = '/downloads/sarabium/build_fx3d.py'
s = open(p).read()

# --- glass and lamp colours next to the car helper
old = "GLASS=(0.16,0.20,0.24); TYRE=(0.10,0.10,0.11)"
new = ("GLASS=(0.09,0.11,0.14); TYRE=(0.09,0.09,0.10)\n"
       "HEADL=(0.92,0.90,0.82); TAILL=(0.62,0.09,0.08)\n"
       "CARCOLS={'red':(0.42,0.11,0.10),'white':(0.82,0.81,0.78),'silver':(0.58,0.60,0.62),\n"
       "         'blue':(0.13,0.17,0.28),'black':(0.10,0.10,0.11)}")
assert s.count(old) == 1
s = s.replace(old, new)

# --- tyres inside the body line, smaller, plus lamp strips
old = """    u=np.array([math.cos(rot),math.sin(rot)]); v=np.array([-u[1],u[0]])
    for sa in (-1,1):
        for sb in (-1,1):
            wp=np.array([cx,cy])+u*(L*0.31*sa)+v*(W*0.50*sb)
            box(wp[0],wp[1],0.22,0.62,0.62,0.02,TYRE,rot=rot)"""
new = """    u=np.array([math.cos(rot),math.sin(rot)]); v=np.array([-u[1],u[0]])
    # tyres tucked inside the body line so they sit in an arch instead of propping
    # against the side as four cubes: outer face flush with the body, 0.30 wide
    for sa in (-1,1):
        for sb in (-1,1):
            wp=np.array([cx,cy])+u*(L*0.33*sa)+v*((W*0.5-0.15)*sb)
            box(wp[0],wp[1],0.30,0.60,0.58,0.02,TYRE,rot=rot)
    # a light strip at each end: pale at the front, dark red at the back
    for _sf in (1,-1):
        wp=np.array([cx,cy])+u*((L*0.5-0.03)*_sf)
        box(wp[0],wp[1],W*0.70,0.07,0.15,0.60,(HEADL if _sf>0 else TAILL),rot=rot)"""
assert s.count(old) == 1
s = s.replace(old, new)

# --- the three vehicles near the barrier: white van, blue car, red car
old = """    _vp=_PD(-14.0,-5.5); _car(_vp[0],_vp[1],_rot,(0.80,0.78,0.74),L=4.9,van=True)
    _vc=_PD(-23.0,-5.5); _car(_vc[0],_vc[1],_rot,(0.30,0.34,0.40))
    _vt=_PD(14.0,5.2); _car(_vt[0],_vt[1],_rot+math.pi,(0.62,0.16,0.15))"""
new = """    _vp=_PD(-14.0,-5.5); _car(_vp[0],_vp[1],_rot,CARCOLS['white'],L=4.9,van=True)
    _vc=_PD(-23.0,-5.5); _car(_vc[0],_vc[1],_rot,CARCOLS['blue'])
    _vt=_PD(14.0,5.2); _car(_vt[0],_vt[1],_rot+math.pi,CARCOLS['red'])"""
assert s.count(old) == 1
s = s.replace(old, new)

# --- the kerb row: real street colours, no two neighbours the same
old = """for _s,_t,_col,_L,_side in (
        (-85.0,5.6,(0.72, 0.7, 0.66),4.2,0),
        (-74.0,5.6,(0.28, 0.31, 0.36),4.4,0),
        (-52.0,5.6,(0.58, 0.56, 0.5),4.2,0),
        (-44.0,6.2,(0.55, 0.55, 0.58),4.2,1),
        (-38.0,-6.3,(0.66, 0.64, 0.6),4.9,1),
        (-30.0,6.3,(0.34, 0.38, 0.44),4.2,0),
        (-9.0,6.3,(0.7, 0.68, 0.62),4.4,0),
        (-3.0,-5.6,(0.4, 0.3, 0.24),4.2,1),
        (2.0,5.6,(0.62, 0.62, 0.64),4.4,0),
        (8.0,-6.3,(0.52, 0.5, 0.46),4.2,1),
        (41.0,-10.0,(0.62, 0.6, 0.54),4.2,1),
        (73.0,5.6,(0.36, 0.4, 0.34),4.2,0),
        (88.0,8.0,(0.3, 0.34, 0.4),4.2,1),
        (112.0,-6.3,(0.74, 0.72, 0.66),4.4,1),
        (113.0,5.6,(0.44, 0.42, 0.4),4.2,0),
        (123.0,-5.6,(0.6, 0.58, 0.52),4.9,1),
        ):"""
new = """for _s,_t,_col,_L,_side in (
        (-85.0,5.6,CARCOLS['red'],4.2,0),
        (-74.0,5.6,CARCOLS['white'],4.4,0),
        (-52.0,5.6,CARCOLS['silver'],4.2,0),
        (-44.0,6.2,CARCOLS['blue'],4.2,1),
        (-38.0,-6.3,CARCOLS['black'],4.9,1),
        (-30.0,6.3,CARCOLS['red'],4.2,0),
        (-9.0,6.3,CARCOLS['blue'],4.4,0),
        (-3.0,-5.6,CARCOLS['black'],4.2,1),
        (2.0,5.6,CARCOLS['red'],4.4,0),
        (8.0,-6.3,CARCOLS['white'],4.2,1),
        (41.0,-10.0,CARCOLS['blue'],4.2,1),
        (73.0,5.6,CARCOLS['black'],4.2,0),
        (88.0,8.0,CARCOLS['red'],4.2,1),
        (112.0,-6.3,CARCOLS['white'],4.4,1),
        (113.0,5.6,CARCOLS['silver'],4.2,0),
        (123.0,-5.6,CARCOLS['blue'],4.9,1),
        ):"""
assert s.count(old) == 1
s = s.replace(old, new)
open(p, 'w').write(s)
print('car helper and palette updated')
