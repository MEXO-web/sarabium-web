p = '/downloads/sarabium/build_fx3d.py'
s = open(p).read()

# collider height must match the new silhouette
old = "    PROPS_OUT.append({'ring':_rr,'h':round(float(0.30+(1.35 if van else 0.78)+(0.55 if van else 0.62)),2),'kind':'vehicle'})"
new = "    PROPS_OUT.append({'ring':_rr,'h':round(float((0.30+1.32+0.42) if van else (0.32+0.62+0.52+0.06)),2),'kind':'vehicle'})"
assert s.count(old) == 1
s = s.replace(old, new)

old = """    hb=0.78 if not van else 1.35; cb=0.62 if not van else 0.55
    box(cx,cy,W,L,hb,0.30,col,rot=rot)                       # body
    box(cx,cy,W*0.90,L*(0.52 if not van else 0.72),cb,0.30+hb,GLASS,rot=rot)  # cabin / window band
    box(cx,cy,W*0.92,L*(0.50 if not van else 0.70),0.10,0.30+hb+cb,(col[0]*0.92,col[1]*0.92,col[2]*0.92),rot=rot)  # roof
    u=np.array([math.cos(rot),math.sin(rot)]); v=np.array([-u[1],u[0]])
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
new = """    if van:
        # a van really is a box: tall body, a short glass band at the cab, flat roof
        z0=0.30; bh=1.32
        box(cx,cy,W,L,bh,z0,col,rot=rot)
        box(cx,cy,W*0.99,L*0.22,0.42,z0+bh,GLASS,rot=rot)
        box(cx,cy,W*0.96,L*0.97,0.06,z0+bh,(col[0]*0.90,col[1]*0.90,col[2]*0.90),rot=rot)
    else:
        # a car reads as a car from 15 m by its shoulder: a narrow greenhouse on a
        # wider body, beltline at 0.94 m, 1.52 m to the roof
        z0=0.32; bh=0.62
        box(cx,cy,W,L,bh,z0,col,rot=rot)                                   # body up to the beltline
        box(cx,cy,W*0.76,L*0.46,0.52,z0+bh,GLASS,rot=rot)                  # glasshouse, inset
        box(cx,cy,W*0.74,L*0.44,0.06,z0+bh+0.52,(col[0]*0.90,col[1]*0.90,col[2]*0.90),rot=rot)
    u=np.array([math.cos(rot),math.sin(rot)]); v=np.array([-u[1],u[0]])
    # tyres 6 cm inside the body line and only 0.52 m tall, so the body hides their tops
    # and they read as wheels in an arch instead of four cubes propped against the side
    tw=0.26; tl=0.56; th=0.52
    for sa in (-1,1):
        for sb in (-1,1):
            wp=np.array([cx,cy])+u*(L*0.34*sa)+v*((W*0.5-tw*0.5-0.06)*sb)
            box(wp[0],wp[1],tw,tl,th,0.02,TYRE,rot=rot)
    # lamp strips low on each end face: pale at the front, dark red at the back
    zl=z0+bh-0.16
    for _sf in (1,-1):
        wp=np.array([cx,cy])+u*((L*0.5-0.02)*_sf)
        box(wp[0],wp[1],W*0.56,0.05,0.11,zl,(HEADL if _sf>0 else TAILL),rot=rot)"""
assert s.count(old) == 1
s = s.replace(old, new)
open(p, 'w').write(s)
print('car silhouette rebuilt')
