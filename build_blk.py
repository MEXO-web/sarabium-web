import json,math,pickle,random,numpy as np
from shapely.geometry import Point,LineString,Polygon,box
from shapely.ops import triangulate
import os as _os
try:
    _HERE = _os.path.dirname(_os.path.abspath(__file__)) + '/'
except NameError:
    _HERE = _os.getcwd() + '/'
D = _os.environ.get('SARABIUM_DIR') or _HERE
B=json.load(open(D+'block_sel2.json')); P=B['polys']; hs=B['heights']
ALLP=json.load(open(D+'polys_x_m.json')); ALLH=np.load(D+'h_fx.npy')
def same(a,b):
    return abs(a[0][0]-b[0][0])<0.01 and abs(a[0][1]-b[0][1])<0.01
ST=LineString(B['street']); C=B['centre']; random.seed(7)
L={}
def add(l,t): L.setdefault(l,[]).append(t)
def q(l,p0,p1,p2,p3,c,b=0.0): add(l,(p0,p1,p2,c,b)); add(l,(p0,p2,p3,c,b))
def tri(l,p0,p1,p2,c,b=0.0): add(l,(p0,p1,p2,c,b))
def qd(l,p0,p1,p2,p3,c): q(l,p0,p1,p2,p3,c,0.6)
def trid(l,p0,p1,p2,c): tri(l,p0,p1,p2,c,0.6)
def fill(l,pts,z,c):
    pg=Polygon([(float(a),float(b)) for a,b in pts])
    if not pg.is_valid: pg=pg.buffer(0)
    for part in ([pg] if pg.geom_type=='Polygon' else list(pg.geoms)):
        for t in triangulate(part):
            if not part.contains(t.centroid): continue
            cc=list(t.exterior.coords)[:3]
            tri(l,(cc[0][0],cc[0][1],z),(cc[1][0],cc[1][1],z),(cc[2][0],cc[2][1],z),c)
def bx(l,cx,cy,w,d,h,z0,c,rot=0.0):
    ca,sa=math.cos(rot),math.sin(rot)
    Pp=lambda a,b:(cx+a*ca-b*sa,cy+a*sa+b*ca)
    p=[Pp(-w/2,-d/2),Pp(w/2,-d/2),Pp(w/2,d/2),Pp(-w/2,d/2)]
    for i in range(4):
        a=p[i]; b=p[(i+1)%4]
        q(l,(a[0],a[1],z0),(b[0],b[1],z0),(b[0],b[1],z0+h),(a[0],a[1],z0+h),c)
    fill(l,p,z0+h,c)
BRICK=(0.56,0.32,0.25); CONC=(0.60,0.58,0.53); PL1=(0.82,0.76,0.64); PL2=(0.72,0.70,0.64)
GL=(0.16,0.18,0.21); SHUT=(0.66,0.66,0.63); AWN=[(0.24,0.40,0.28),(0.60,0.26,0.22),(0.80,0.72,0.35)]
SGN=[(0.88,0.82,0.40),(0.85,0.30,0.28),(0.30,0.52,0.75)]; TANK=(0.13,0.13,0.14); DISH=(0.82,0.82,0.80)
REB=(0.46,0.33,0.26); MET=(0.34,0.34,0.35); WOD=(0.46,0.34,0.23); COR=(0.62,0.60,0.56)
RUB=[(0.62,0.58,0.52),(0.55,0.51,0.45),(0.68,0.64,0.57),(0.48,0.44,0.40)]
MORT=(0.66,0.56,0.47)
BRK=[(0.55,0.31,0.24),(0.60,0.35,0.26),(0.49,0.27,0.22),(0.58,0.33,0.25),(0.52,0.29,0.24)]
PLA_OCH=[(0.74,0.58,0.38),(0.67,0.52,0.35),(0.71,0.55,0.36),(0.63,0.50,0.35)]
PLA_CRM=[(0.79,0.74,0.62),(0.72,0.67,0.56),(0.75,0.70,0.59)]
PLA_GRY=[(0.62,0.61,0.57),(0.55,0.54,0.51),(0.65,0.63,0.59),(0.58,0.57,0.54)]
PLA_SAL=[(0.71,0.53,0.45),(0.65,0.48,0.41)]
PLINTH=[(0.30,0.30,0.30),(0.16,0.26,0.40),(0.19,0.32,0.25),(0.40,0.22,0.18),(0.36,0.34,0.30),(0.22,0.24,0.26),(0.44,0.38,0.30)]
CLOTH=[(0.86,0.85,0.82),(0.34,0.45,0.64),(0.72,0.32,0.35),(0.90,0.89,0.86),(0.55,0.62,0.45),(0.80,0.62,0.30)]
GLASS=[(0.13,0.15,0.18),(0.10,0.12,0.14),(0.30,0.36,0.42),(0.22,0.20,0.18),(0.16,0.19,0.24),(0.34,0.28,0.22)]
FRAMEC=[(0.86,0.84,0.78),(0.80,0.78,0.72),(0.72,0.70,0.64),(0.90,0.88,0.82)]
TEXQ=[]
def shade(c,k): return (c[0]*k,c[1]*k,c[2]*k)
def mixc(c,d,t): return (c[0]*(1-t)+d[0]*t,c[1]*(1-t)+d[1]*t,c[2]*(1-t)+d[2]*t)
def cl_(*c): return (max(0.0,min(1.0,c[0])),max(0.0,min(1.0,c[1])),max(0.0,min(1.0,c[2])))
def jit(c,r,a=0.03): return cl_(c[0]+r.uniform(-a,a),c[1]+r.uniform(-a,a),c[2]+r.uniform(-a,a))
def wallfam(seed):
    r=random.Random(seed*7919+11); u=r.random()
    if u<0.32:   w=r.choice(BRK);     fam='brick'
    elif u<0.56: w=r.choice(PLA_OCH); fam='ochre'
    elif u<0.72: w=r.choice(PLA_CRM); fam='cream'
    elif u<0.90: w=r.choice(PLA_GRY); fam='grey'
    else:        w=r.choice(PLA_SAL); fam='salmon'
    t=r.uniform(0.92,1.08); w=cl_(w[0]*t,w[1]*t,w[2]*t)
    # Cairo streets are full of projecting balconies; almost no building has a bare face
    _bm='none' if _os.environ.get('NO_BALC')=='1' else r.choice(['win']*6)
    _bt=r.choice(['bar','bar','brick','glazed'])
    if _bm=='cont' and _bt=='glazed': _bt='bar'
    return {'w':w,'fam':fam,'brick':(fam=='brick'),
            'plinth':r.choice(PLINTH),
            'para':r.choice([shade(w,0.82),shade(w,1.08),w,(0.70,0.60,0.44),(0.62,0.60,0.56)]),
            'grime':r.uniform(0.58,1.0),'pitch':r.uniform(2.6,3.5),
            'balc':_bt,'balc_mode':_bm,
            'shopy':r.choice(['shutter','open','door','shutter']),
            'frame':r.choice(FRAMEC),'glass':r.choice(GLASS),'shut':r.uniform(0.06,0.20),
            'gcol':(r.choice(PLA_CRM+PLA_GRY+PLA_OCH) if r.random()<0.5 else None)}
def wallc(seed): return wallfam(seed)['w']
def facade_detail(poly,h,side_edge): pass
def _band(a,b,nx,ny,z0,z1,c,eps=0.03):
    A=(a[0]+nx*eps,a[1]+ny*eps); B=(b[0]+nx*eps,b[1]+ny*eps)
    q(7,(A[0],A[1],z0),(B[0],B[1],z0),(B[0],B[1],z1),(A[0],A[1],z1),c)
def _vbar(cx,cy,ux,uy,nx,ny,w,z0,z1,c,eps=0.06):
    A=(cx-ux*w/2+nx*eps,cy-uy*w/2+ny*eps); B=(cx+ux*w/2+nx*eps,cy+uy*w/2+ny*eps)
    q(7,(A[0],A[1],z0),(B[0],B[1],z0),(B[0],B[1],z1),(A[0],A[1],z1),c)
def _span(A,ex,ey,Ld,nx,ny,m0,m1,z0,z1,c,eps=0.02):
    P0=(A[0]+ex*m0/Ld+nx*eps,A[1]+ey*m0/Ld+ny*eps); P1=(A[0]+ex*m1/Ld+nx*eps,A[1]+ey*m1/Ld+ny*eps)
    q(7,(P0[0],P0[1],z0),(P1[0],P1[1],z0),(P1[0],P1[1],z1),(P0[0],P0[1],z1),c)
def _strip(A,ex,ey,Ld,nx,ny,zlo,zhi,cuts,colf,eps=0.02,nb=1,sub=2.0):
    segs=[]; pos=0.0
    for (m0,m1) in sorted(cuts):
        if m0>pos+0.001: segs.append((pos,min(m0,Ld)))
        pos=max(pos,m1)
    if pos<Ld-0.001: segs.append((pos,Ld))
    for (m0,m1) in segs:
        if m1-m0<0.03: continue
        nsub=max(1,int(round((m1-m0)/sub)))
        for si in range(nsub):
            a0=m0+(m1-m0)*si/nsub; a1=m0+(m1-m0)*(si+1)/nsub
            for mi in range(nb):
                za=zlo+(zhi-zlo)*mi/nb; zb=zlo+(zhi-zlo)*(mi+1)/nb
                _span(A,ex,ey,Ld,nx,ny,a0,a1,za,zb,colf(za,zb),eps)
def _awning(A,Bp,nx,ny,za,zb,dep,r):
    Ld=math.hypot(Bp[0]-A[0],Bp[1]-A[1])
    if Ld<0.6: return
    nst=max(3,int(Ld/0.33))
    c1,c2=r.choice([((0.72,0.28,0.24),(0.88,0.83,0.73)),((0.28,0.42,0.29),(0.86,0.82,0.72)),
                    ((0.23,0.35,0.54),(0.84,0.80,0.70)),((0.62,0.30,0.24),(0.83,0.77,0.65)),
                    ((0.52,0.24,0.20),(0.81,0.76,0.67))])
    for i in range(nst):
        t0=i/nst; t1=(i+1)/nst
        p0=(A[0]+(Bp[0]-A[0])*t0,A[1]+(Bp[1]-A[1])*t0)
        p1=(A[0]+(Bp[0]-A[0])*t1,A[1]+(Bp[1]-A[1])*t1)
        c=c1 if i%2==0 else c2
        q(7,(p0[0],p0[1],za),(p1[0],p1[1],za),(p1[0]+nx*dep,p1[1]+ny*dep,zb),(p0[0]+nx*dep,p0[1]+ny*dep,zb),c)
        q(7,(p0[0]+nx*dep,p0[1]+ny*dep,zb),(p1[0]+nx*dep,p1[1]+ny*dep,zb),
             (p1[0]+nx*dep,p1[1]+ny*dep,zb-0.24),(p0[0]+nx*dep,p0[1]+ny*dep,zb-0.24),c)
def _acunit(cx,cy,nx,ny,rot,z0):
    bx(7,cx+nx*0.22,cy+ny*0.22,0.80,0.36,0.52,z0,(0.84,0.84,0.81),rot)
    q(7,(cx+nx*0.40-0.34*math.cos(rot),cy+ny*0.40-0.34*math.sin(rot),z0+0.05),
         (cx+nx*0.40+0.34*math.cos(rot),cy+ny*0.40+0.34*math.sin(rot),z0+0.05),
         (cx+nx*0.40+0.34*math.cos(rot),cy+ny*0.40+0.34*math.sin(rot),z0+0.46),
         (cx+nx*0.40-0.34*math.cos(rot),cy+ny*0.40-0.34*math.sin(rot),z0+0.46),(0.55,0.56,0.55))
def bldg(pts,h,seed,lod=2):
    r=random.Random(seed)
    p=[(float(a),float(b)) for a,b in pts]
    if len(p)>3 and p[0]==p[-1]: p=p[:-1]
    if len(p)<3: return 0
    pg=Polygon(p)
    if not pg.is_valid:
        pg=pg.buffer(0); p=[(c[0],c[1]) for c in pg.exterior.coords[:-1]]
    if len(p)<3: return 0
    cen=pg.centroid; F=wallfam(seed); wc=F['w']; brick=F['brick']
    zp=r.uniform(0.70,1.15)
    n=max(1,int(round((h-zp)/3.1))); sh=(h-zp)/n
    best=None
    for i in range(len(p)):
        a=p[i]; b=p[(i+1)%len(p)]
        mid=((a[0]+b[0])/2,(a[1]+b[1])/2); dd=ST.distance(Point(mid))
        if best is None or dd<best[0]: best=(dd,i,a,b,mid)
    _,fi,fa,fb,fm=best
    def outn(a,b):
        ex,ey=b[0]-a[0],b[1]-a[1]; ln=math.hypot(ex,ey)
        if ln<1e-6: return (0,0)
        nx,ny=ey/ln,-ex/ln
        if math.hypot(a[0]+nx-cen.x,a[1]+ny-cen.y)<math.hypot(a[0]-nx-cen.x,a[1]-ny-cen.y): nx,ny=-nx,-ny
        return (nx,ny)
    roofc=shade(mixc(wc,CONC,0.6),0.80)
    def wallcol(z,zk):
        t=max(0.0,min(1.0,(z-zp-zk*sh)/max(0.1,sh)))
        lo=1.0-0.13*(1.0-max(0.0,min(1.0,(z-zp)/max(0.1,h-zp))))
        _base=(F['gcol'] if (zk==0 and F['gcol'] is not None) else wc)
        return jit(shade(_base,(0.80+0.20*t)*(F['grime'] if zk==0 else 1.0)*lo),r,0.016)
    # ---- walls with openings cut out ----
    for i in range(len(p)):
        a=p[i]; b=p[(i+1)%len(p)]; nx,ny=outn(a,b)
        ex,ey=b[0]-a[0],b[1]-a[1]; Ld=math.hypot(ex,ey)
        if Ld<0.5: continue
        ux,uy=ex/Ld,ey/Ld
        isf=(i==fi)
        nwin=max(1,int(Ld/F['pitch']))
        w2=min(0.56,Ld/nwin*0.29)
        cw=Ld/nwin
        _strip(a,ex,ey,Ld,nx,ny,0.0,zp,[],lambda za,zb: F['plinth'],0.045,nb=2)
        _strip(a,ex,ey,Ld,nx,ny,0.0,0.20,[],lambda za,zb: shade(F['plinth'],0.74),0.05)
        for k in range(n):
            z0=zp+k*sh; z1=zp+(k+1)*sh
            if k==0:
                gz=zp+2.42 if isf else zp
                if isf:
                    cuts=[]
                    for j in range(nwin):
                        cc=(j+0.5)*cw
                        if j==0 and F['shopy']=='door': cuts.append((max(0.05,cc-0.62),min(Ld-0.05,cc+0.62)))
                        elif j%2==0: cuts.append((max(0.05,cc-min(1.28,cw*0.44)),min(Ld-0.05,cc+min(1.28,cw*0.44))))
                        elif j%2==1: cuts.append((max(0.05,cc-min(0.56,cw*0.26)),min(Ld-0.05,cc+min(0.56,cw*0.26))))
                    _strip(a,ex,ey,Ld,nx,ny,zp,zp+2.42,cuts,lambda za,zb: wallcol(za,k),0.02,nb=2)
                    _strip(a,ex,ey,Ld,nx,ny,zp+2.42,z1-0.32,[],lambda za,zb: wallcol(za,k),0.02,nb=2)
                else:
                    cuts=[]
                    for j in range(nwin):
                        cc=(j+0.5)*cw
                        if r.random()<0.5: cuts.append((max(0.05,cc-0.5),min(Ld-0.05,cc+0.5)))
                    _strip(a,ex,ey,Ld,nx,ny,zp,z1-0.32,cuts,lambda za,zb: wallcol(za,k),0.02,nb=2)
            else:
                zs=z0+0.95; zh=z0+2.22
                cuts=[((j+0.5)*cw-w2-0.015,(j+0.5)*cw+w2+0.015) for j in range(nwin)]
                _strip(a,ex,ey,Ld,nx,ny,z0,zs,[],lambda za,zb: wallcol(za,k),0.02,nb=2)
                _strip(a,ex,ey,Ld,nx,ny,zs,zh,cuts,lambda za,zb: wallcol(za,k),0.02,nb=1)
                _strip(a,ex,ey,Ld,nx,ny,zh,z1-0.32,[],lambda za,zb: wallcol(za,k),0.02,nb=1)
                _strip(a,ex,ey,Ld,nx,ny,z1-0.32,z1-0.25,[],lambda za,zb: shade(wc,0.62),0.024)
            _strip(a,ex,ey,Ld,nx,ny,z1-0.25,z1+0.02,[],lambda za,zb: shade(CONC,r.uniform(0.92,1.05)),0.05)
        if (not brick) and lod>=2:
            for _pc in range(r.randint(1,3)):
                m0=r.uniform(0.2,Ld*0.6); mw=r.uniform(0.3,0.9)
                zz=r.uniform(zp+0.3,h-0.9); hh_=r.uniform(0.3,0.9)
                _span(a,ex,ey,Ld,nx,ny,m0,min(Ld-0.15,m0+mw),zz,zz+hh_,
                      jit(shade(r.choice(BRK),r.uniform(0.86,1.0)),r,0.025),0.028)
        if lod>=1:
            for _st2 in range(r.randint(2,4)):
                m0=r.uniform(0.1,max(0.2,Ld-0.8)); mw=r.uniform(0.22,0.6)
                zt=r.uniform(zp+1.5,h-0.4); zb_=max(zp+0.3,zt-r.uniform(0.8,3.0))
                _span(a,ex,ey,Ld,nx,ny,m0,min(Ld-0.1,m0+mw),zb_,zt,shade(wc,r.uniform(0.72,0.84)),0.026)
        if lod>=1 and Ld>5.5:
            _nu=max(1,int(round(Ld/4.2)))
            for _e2 in range(_nu+1):
                _t=_e2/_nu
                _cx=a[0]+ex*_t; _cy=a[1]+ey*_t
                _vbar(_cx,_cy,ux,uy,nx,ny,0.36,0.0,h+0.2,shade(CONC,r.uniform(0.88,1.00)),0.055)
    # ---- parapet ----
    _hp=r.uniform(0.40,1.10)
    for _e in range(len(p)):
        _fa=p[_e]; _fb=p[(_e+1)%len(p)]; _nx,_ny=outn(_fa,_fb)
        _ex,_ey=_fb[0]-_fa[0],_fb[1]-_fa[1]; _Ld=math.hypot(_ex,_ey)
        _ns=max(1,int(round(_Ld/2.1)))
        for _sg in range(_ns):
            _t0=_sg/_ns; _t1=(_sg+1)/_ns
            _A=(_fa[0]+_ex*_t0,_fa[1]+_ey*_t0); _B=(_fa[0]+_ex*_t1,_fa[1]+_ey*_t1)
            qd(7,(_A[0]+_nx*0.06,_A[1]+_ny*0.06,h),(_B[0]+_nx*0.06,_B[1]+_ny*0.06,h),
                 (_B[0]+_nx*0.06,_B[1]+_ny*0.06,h+_hp),(_A[0]+_nx*0.06,_A[1]+_ny*0.06,h+_hp),F['para'])
            qd(7,(_A[0]+_nx*0.06,_A[1]+_ny*0.06,h+_hp),(_B[0]+_nx*0.06,_B[1]+_ny*0.06,h+_hp),
                 (_B[0]-_nx*0.18,_B[1]-_ny*0.18,h+_hp),(_A[0]-_nx*0.18,_A[1]-_ny*0.18,h+_hp),shade(F['para'],1.16))
            if lod>=1 and r.random()<0.5:
                _band(_A,_B,_nx,_ny,h+0.01,h+min(0.55,_hp*0.6),jit(shade(BRK[0],0.92),r,0.035),0.07)
    # ---- shop fittings, windows, balconies ----
    for _e in range(len(p)):
        fa=p[_e]; fb=p[(_e+1)%len(p)]
        ex,ey=fb[0]-fa[0],fb[1]-fa[1]; Ld=math.hypot(ex,ey)
        if Ld<3.2: continue
        ux,uy=ex/Ld,ey/Ld; nx,ny=outn(fa,fb); isf=(_e==fi)
        rot=math.atan2(uy,ux)
        nwin=max(1,int(Ld/F['pitch'])); cw=Ld/nwin; w2=min(0.56,Ld/nwin*0.29)
        if isf:
            for j in range(nwin):
                cc=(j+0.5)*cw; wx=fa[0]+ux*cc; wy=fa[1]+uy*cc
                if j==0 and F['shopy']=='door':
                    _vbar(wx,wy,ux,uy,nx,ny,1.16,zp+0.02,zp+2.30,(0.42,0.30,0.19),0.05)
                    _vbar(wx,wy,ux,uy,nx,ny,0.44,zp+0.5,zp+2.1,shade(wc,0.80),0.065)
                    _vbar(wx,wy,ux,uy,nx,ny,1.34,zp+2.30,zp+2.46,shade(CONC,1.06),0.09)
                    bx(7,wx+nx*0.5,wy+ny*0.5,1.4,0.42,0.16,0.0,shade(CONC,0.92),rot)
                elif j%2==0:
                    hw=min(1.28,cw*0.44)
                    A=(wx-ux*hw+nx*0.05,wy-uy*hw+ny*0.05); Bp=(wx+ux*hw+nx*0.05,wy+uy*hw+ny*0.05)
                    if F['shopy']=='shutter':
                        sc_=r.choice([(0.15,0.27,0.42),(0.17,0.34,0.25),(0.34,0.36,0.38),(0.13,0.23,0.38),(0.31,0.31,0.33),(0.42,0.36,0.26)])
                        qd(7,(A[0],A[1],zp+0.04),(Bp[0],Bp[1],zp+0.04),(Bp[0],Bp[1],2.40),(A[0],A[1],2.40),sc_)
                        for rib in range(11):
                            zz=zp+0.10+rib*0.21
                            qd(7,(A[0],A[1],zz),(Bp[0],Bp[1],zz),(Bp[0],Bp[1],zz+0.05),(A[0],A[1],zz+0.05),shade(sc_,0.76))
                        qd(7,(A[0],A[1],2.40),(Bp[0],Bp[1],2.40),(Bp[0],Bp[1],2.54),(A[0],A[1],2.54),shade(sc_,1.3))
                    else:
                        qd(7,(A[0],A[1],zp+0.04),(Bp[0],Bp[1],zp+0.04),(Bp[0],Bp[1],2.40),(A[0],A[1],2.40),(0.14,0.12,0.10))
                        qd(7,(A[0]+ux*0.10,A[1]+uy*0.10,zp+0.30),(Bp[0]-ux*0.10,Bp[1]-uy*0.10,zp+0.30),
                             (Bp[0]-ux*0.10,Bp[1]-uy*0.10,2.10),(A[0]+ux*0.10,A[1]+uy*0.10,2.10),(0.40,0.30,0.19))
                        for _sh2 in range(3):
                            zz=zp+0.34+_sh2*0.58
                            qd(7,(A[0]+ux*0.14,A[1]+uy*0.14,zz),(Bp[0]-ux*0.14,Bp[1]-uy*0.14,zz),(Bp[0]-ux*0.14,Bp[1]-uy*0.14,zz+0.26),(A[0]+ux*0.14,A[1]+uy*0.14,zz+0.26),(jit((0.50,0.36,0.20),r,0.06)))
                        qd(7,(A[0],A[1],zp+1.38),(Bp[0],Bp[1],zp+1.38),(Bp[0],Bp[1],zp+1.72),(A[0],A[1],zp+1.72),(0.62,0.45,0.24))
                        for _bl2 in (-0.45,0.45):
                            qd(7,(wx+ux*_bl2-0.07+nx*0.16,wy+uy*_bl2-0.07+ny*0.16,zp+2.05),(wx+ux*_bl2+0.07+nx*0.16,wy+uy*_bl2+0.07+ny*0.16,zp+2.05),
                                 (wx+ux*_bl2+0.07+nx*0.16,wy+uy*_bl2+0.07+ny*0.16,zp+2.19),(wx+ux*_bl2-0.07+nx*0.16,wy+uy*_bl2-0.07+ny*0.16,zp+2.19),(0.95,0.92,0.78))
                        bx(7,wx+nx*0.42,wy+ny*0.42,1.5,0.5,0.88,0.0,jit((0.55,0.50,0.42),r,0.05),rot)
                    _awning(A,Bp,nx,ny,2.66,2.18,1.32,r)
                    qd(7,(A[0]-ux*0.24,A[1]-uy*0.24,2.74),(Bp[0]+ux*0.30,Bp[1]+uy*0.30,2.66),(Bp[0]+ux*0.30,Bp[1]+uy*0.30,3.56),(A[0]-ux*0.30,A[1]-uy*0.30,3.56),(0.18,0.18,0.17))
                    try:
                        import signs as _SGN
                        _ti,_st=_SGN.POOL[r.randrange(len(_SGN.POOL))]
                        _sp,_bg=_SGN.make(_ti,_st)
                        _e=0.19
                        TEXQ.append(((A[0]-ux*0.26+nx*_e,A[1]-uy*0.26+ny*_e,2.72),
                                     (Bp[0]+ux*0.26+nx*_e,Bp[1]+uy*0.26+ny*_e,2.72),
                                     (Bp[0]+ux*0.26+nx*_e,Bp[1]+uy*0.26+ny*_e,3.50),
                                     (A[0]-ux*0.26+nx*_e,A[1]-uy*0.26+ny*_e,3.50),_sp))
                    except Exception:
                        pass
                    # crates, a fridge and a stool outside the shop
                    for _cl in range(r.randint(1,3)):
                        _t2=r.uniform(0.1,0.9)
                        _cx=wx+(A[0]-wx)*0+ (Bp[0]-A[0])*_t2; _cy=wy+(Bp[1]-A[1])*_t2
                        bx(7,_cx+nx*0.45,_cy+ny*0.45,r.uniform(0.45,0.62),r.uniform(0.4,0.55),r.uniform(0.28,0.42),0.0,
                           r.choice([(0.52,0.36,0.20),(0.44,0.30,0.18),(0.30,0.42,0.52),(0.55,0.30,0.24)]),rot+r.uniform(-0.2,0.2))
                    if r.random()<0.6:
                        bx(7,wx+nx*0.5,wy+ny*0.5,0.62,0.55,1.45,0.0,(0.80,0.80,0.78),rot)
                        qd(7,(wx-ux*0.28+nx*0.79,wy-uy*0.28+ny*0.79,0.25),(wx+ux*0.28+nx*0.79,wy+uy*0.28+ny*0.79,0.25),
                             (wx+ux*0.28+nx*0.79,wy+uy*0.28+ny*0.79,1.30),(wx-ux*0.28+nx*0.79,wy-uy*0.28+ny*0.79,1.30),(0.28,0.30,0.34))
                else:
                    hw=min(0.56,cw*0.26)
                    _vbar(wx,wy,ux,uy,nx,ny,hw*2,zp+0.04,2.30,(0.28,0.28,0.29),0.05)
                    for _v in range(5):
                        _t=(_v+0.5)/5
                        _vbar(wx-ux*hw+ux*2*hw*_t,wy-uy*hw+uy*2*hw*_t,ux,uy,nx,ny,0.045,zp+0.04,2.30,(0.15,0.15,0.16),0.07)
        # upper-floor windows
        for k in range(1,n):
            z0=zp+k*sh; zs=z0+0.95; zh=z0+2.22
            for j in range(nwin):
                cc=(j+0.5)*cw; wx=fa[0]+ux*cc; wy=fa[1]+uy*cc
                _band((wx-ux*w2,wy-uy*w2),(wx+ux*w2,wy+uy*w2),nx,ny,zs,zh,F['glass'],0.03)
                _fr=F['frame']
                if r.random()<0.12:
                    _band((wx-ux*w2,wy-uy*w2),(wx+ux*w2,wy+uy*w2),nx,ny,zs,zh,(0.34,0.24,0.16),0.045)
                    for _sl in range(6):
                        _band((wx-ux*w2,wy-uy*w2),(wx+ux*w2,wy+uy*w2),nx,ny,zs+0.06+_sl*0.19,zs+0.10+_sl*0.19,shade((0.26,0.18,0.12),1.0),0.055)
                _band((wx-ux*w2-0.03,wy-uy*w2-0.03),(wx+ux*w2+0.03,wy+uy*w2+0.03),nx,ny,zs-0.03,zs+0.04,_fr,0.075)
                _band((wx-ux*w2-0.03,wy-uy*w2-0.03),(wx+ux*w2+0.03,wy+uy*w2+0.03),nx,ny,zh-0.04,zh+0.03,_fr,0.075)
                _vbar(wx-ux*w2,wy-uy*w2,ux,uy,nx,ny,0.08,zs,zh,_fr,0.075)
                _vbar(wx+ux*w2,wy+uy*w2,ux,uy,nx,ny,0.08,zs,zh,_fr,0.075)
                if r.random()<0.5: _vbar(wx,wy,ux,uy,nx,ny,0.05,zs,zh,_fr,0.08)
                if r.random()<0.55: _band((wx-ux*w2,wy-uy*w2),(wx+ux*w2,wy+uy*w2),nx,ny,zs+0.62,zs+0.68,_fr,0.072)
                _band((wx-ux*(w2+0.10),wy-uy*(w2+0.10)),(wx+ux*(w2+0.10),wy+uy*(w2+0.10)),nx,ny,zs-0.13,zs-0.02,shade(CONC,1.10),0.13)
                _band((wx-ux*(w2+0.12),wy-uy*(w2+0.12)),(wx+ux*(w2+0.12),wy+uy*(w2+0.12)),nx,ny,zh+0.02,zh+0.16,shade(CONC,0.94),0.07)
                _band((wx-ux*(w2+0.10),wy-uy*(w2+0.10)),(wx+ux*(w2+0.10),wy+uy*(w2+0.10)),nx,ny,zs-1.05,zs-0.14,shade(wc,0.66*r.uniform(0.92,1.08)),0.032)
                if lod>=1 and r.random()<0.24:
                    _acunit(wx,wy,nx,ny,rot,zs-0.70)
                if lod>=1 and r.random()<0.10:
                    _vbar(wx,wy,ux,uy,nx,ny,w2*1.9,zs,zh,(0.32,0.26,0.20),0.085)
            if lod>=1 and F['balc_mode']!='none':
                if F['balc_mode']=='cont' and lod>=2 and False:
                    _spans=[(fa[0]+ux*0.4,fa[1]+uy*0.4,fb[0]-ux*0.4,fb[1]-uy*0.4)]
                else:
                    _spans=[]
                    for j in range(nwin):
                        if (k+j)%2: continue
                        cc=(j+0.5)*cw; wx=fa[0]+ux*cc; wy=fa[1]+uy*cc
                        _bw=min(1.7,cw*0.58)
                        _spans.append((wx-ux*_bw,wy-uy*_bw,wx+ux*_bw,wy+uy*_bw))
                for (x1,y1,x2,y2) in _spans:
                    zz=z0
                    if zz+1.60>h: continue
                    _proj=1.12
                    A2=(x1+nx*_proj,y1+ny*_proj); B2=(x2+nx*_proj,y2+ny*_proj)
                    qd(7,(x1,y1,zz),(x2,y2,zz),(B2[0],B2[1],zz),(A2[0],A2[1],zz),jit(shade(CONC,0.88),r,0.03))
                    qd(7,(x1,y1,zz-0.16),(x2,y2,zz-0.16),(B2[0],B2[1],zz-0.16),(A2[0],A2[1],zz-0.16),shade(CONC,0.44))
                    qd(7,(A2[0],A2[1],zz-0.16),(B2[0],B2[1],zz-0.16),(B2[0],B2[1],zz),(A2[0],A2[1],zz),shade(CONC,0.95))
                    _bl=math.hypot(B2[0]-A2[0],B2[1]-A2[1])
                    if F['balc']=='bar':
                        _band(A2,B2,nx,ny,zz+0.94,zz+1.01,(0.10,0.10,0.11),0.0)
                        _band(A2,B2,nx,ny,zz+0.07,zz+0.12,(0.12,0.12,0.13),0.0)
                        _nb=max(4,int(_bl/0.17))
                        for m2 in range(_nb+1):
                            t2=m2/_nb
                            _vbar(A2[0]+(B2[0]-A2[0])*t2,A2[1]+(B2[1]-A2[1])*t2,ux,uy,nx,ny,0.035,zz+0.11,zz+0.96,(0.11,0.11,0.12),0.0)
                    elif F['balc']=='brick':
                        _band(A2,B2,nx,ny,zz+0.02,zz+0.84,jit(BRK[1],r,0.03),0.0)
                        _band(A2,B2,nx,ny,zz+0.84,zz+0.92,shade(CONC,1.10),0.02)
                    else:
                        _band(A2,B2,nx,ny,zz+0.02,zz+1.46,(0.19,0.25,0.29),0.0)
                        _band(A2,B2,nx,ny,zz+1.46,zz+1.54,(0.72,0.70,0.64),0.02)
                        for _o2 in (0.0,0.5,1.0):
                            _vbar(A2[0]+(B2[0]-A2[0])*_o2,A2[1]+(B2[1]-A2[1])*_o2,ux,uy,nx,ny,0.05,zz+0.02,zz+1.46,(0.72,0.70,0.64),0.03)
                    if lod>=2 and r.random()<0.40:
                        for _l in range(r.randint(1,3)):
                            t3=r.uniform(0.12,0.88); cl2=r.choice(CLOTH)
                            px3=A2[0]+(B2[0]-A2[0])*t3; py3=A2[1]+(B2[1]-A2[1])*t3
                            w3=r.uniform(0.26,0.46); h3=r.uniform(0.35,0.62)
                            qd(7,(px3-w3*ux,py3-w3*uy,zz+0.94),(px3+w3*ux,py3+w3*uy,zz+0.94),(px3+w3*ux,py3+w3*uy,zz+0.94-h3),(px3-w3*ux,py3-w3*uy,zz+0.94-h3),cl2)
                    if lod>=2 and r.random()<0.30:
                        px4=(A2[0]+B2[0])*0.5; py4=(A2[1]+B2[1])*0.5
                        bx(7,px4,py4,0.30,0.30,0.24,zz+0.02,(0.55,0.42,0.30),rot)
                        bx(7,px4,py4,0.40,0.40,0.28,zz+0.24,(0.22,0.34,0.18),rot)
    # ---- roof ----
    for i in range(len(p)):
        a=p[i]; b=p[(i+1)%len(p)]
        q(7,(a[0],a[1],h),(b[0],b[1],h),(b[0],b[1],h+0.65),(a[0],a[1],h+0.65),shade(wc,1.02))
    fill(7,p,h,roofc)
    if h<4.6:
        for i in range(9):
            y0=pg.bounds[1]+(pg.bounds[3]-pg.bounds[1])*i/9
            q(7,(pg.bounds[0],y0,h+0.02),(pg.bounds[2],y0,h+0.02),(pg.bounds[2],y0+0.35,h+0.02),(pg.bounds[0],y0+0.35,h+0.02),COR)
    for m2 in range(r.randint(1,3)):
        for _ in range(24):
            xx=cen.x+r.uniform(-1,1)*3; yy=cen.y+r.uniform(-1,1)*3
            if pg.buffer(-0.9).contains(Point(xx,yy)): break
        bx(7,xx,yy,1.15,1.15,1.0,h,TANK); bx(7,xx,yy,1.25,1.25,0.09,h+1.0,shade(TANK,1.7))
    for m2 in range(r.randint(0,2)):
        xx=cen.x+r.uniform(-2,2); yy=cen.y+r.uniform(-2,2)
        if not pg.contains(Point(xx,yy)): continue
        q(7,(xx-0.32,yy,h+1.35),(xx+0.32,yy,h+1.35),(xx+0.32,yy+0.10,h+1.92),(xx-0.32,yy+0.10,h+1.92),DISH)
        bx(7,xx,yy,0.07,0.07,1.35,h,REB)
    if lod>=1 and r.random()<0.45:
        for m2 in range(r.randint(4,8)):
            a=p[r.randrange(len(p))]
            bx(7,a[0],a[1],0.055,0.055,0.55,h+_hp-0.1,REB)
    if r.random()<0.5:
        a1=p[r.randrange(len(p))]; a2=p[r.randrange(len(p))]
        for t2 in (0.25,0.5,0.75):
            xx=a1[0]+(a2[0]-a1[0])*t2; yy=a1[1]+(a2[1]-a1[1])*t2
            bx(7,xx,yy,0.05,0.05,1.5,h+0.6,WOD)
        for dz in (0.0,0.4):
            q(7,(a1[0],a1[1],h+2.05+dz),(a2[0],a2[1],h+2.05+dz),(a2[0],a2[1],h+2.09+dz),(a1[0],a1[1],h+2.09+dz),shade(PL1,1.1))
    return n

DIRT=[(0.52,0.47,0.38),(0.58,0.52,0.42),(0.47,0.42,0.34),(0.55,0.49,0.40)]
GT=(0.62,0.565,0.475); ASP=(0.40,0.385,0.375); SOIL=[(0.44,0.37,0.26),(0.52,0.45,0.32),(0.34,0.43,0.24),(0.40,0.48,0.27),(0.47,0.41,0.30)]
fill(0,box(C[0]-300,C[1]-300,C[0]+300,C[1]+300).exterior.coords,0.0,GT)
from PIL import Image as IMG, ImageDraw
from scipy.ndimage import distance_transform_edt
GX0,GY0=C[0]-260,C[1]-260; RES=0.5; GW=int(520/RES)
im=IMG.new('L',(GW,GW),0); dr=ImageDraw.Draw(im)
for pp in P: dr.polygon([((a[0]-GX0)/RES,(a[1]-GY0)/RES) for a in pp],fill=255)
edt=distance_transform_edt(np.array(im)==0)*RES
N=max(2,int(ST.length/2.0)); raw=[]
for i2 in range(N+1):
    q_=ST.interpolate(i2/N,normalized=True)
    qa=ST.interpolate(max(0.0,(i2-1)/N),normalized=True); qb=ST.interpolate(min(1.0,(i2+1)/N),normalized=True)
    tg=np.array([qb.x-qa.x,qb.y-qa.y]); tg/=max(1e-9,np.linalg.norm(tg)); nv=np.array([-tg[1],tg[0]])
    best=None
    for off in np.arange(-14.0,14.01,0.5):
        px_,py_=q_.x+nv[0]*off,q_.y+nv[1]*off
        ix,iy=int((px_-GX0)/RES),int((py_-GY0)/RES)
        val=edt[iy,ix] if 0<=ix<GW and 0<=iy<GW else 0.0
        if best is None or val>best[0]: best=(val,px_,py_)
    raw.append(best)
offs=[r_[0] for r_ in raw]
med=[]
for i2 in range(len(offs)):
    lo=max(0,i2-8); hi=min(len(offs),i2+9); w_=sorted(offs[lo:hi]); med.append(w_[len(w_)//2])
sm=[]
for i2 in range(len(med)):
    lo=max(0,i2-10); hi=min(len(med),i2+11); sm.append(sum(med[lo:hi])/(hi-lo))
# recover signed offsets: re-pick offset nearest smoothed value, with rate limit
sp=[]; prev=None
for i2 in range(len(raw)):
    q_=ST.interpolate(i2/N,normalized=True)
    qa=ST.interpolate(max(0.0,(i2-1)/N),normalized=True); qb=ST.interpolate(min(1.0,(i2+1)/N),normalized=True)
    tg=np.array([qb.x-qa.x,qb.y-qa.y]); tg/=max(1e-9,np.linalg.norm(tg)); nv=np.array([-tg[1],tg[0]])
    tgt=sm[i2]
    if prev is not None: tgt=max(prev-0.7,min(prev+0.7,tgt))
    prev=tgt
    sp.append((q_.x+nv[0]*tgt,q_.y+nv[1]*tgt))
fill(1,list(LineString(sp).buffer(5.1,cap_style=2).exterior.coords)[:-1],0.03,(0.66,0.60,0.50))
fill(2,list(LineString(sp).buffer(4.5,cap_style=2).exterior.coords)[:-1],0.06,ASP)
# kerb ring + building base shadow (grounding cues)
_k=0
for _i in range(len(sp)-1):
    (x1,y1),(x2,y2)=sp[_i],sp[_i+1]
    ex,ey=x2-x1,y2-y1; _L=math.hypot(ex,ey)
    if _L<0.3: continue
    ux,uy=ex/_L,ey/_L; nx,ny=uy,-ux
    q(1,(x1+nx*4.5,y1+ny*4.5,0.14),(x2+nx*4.5,y2+ny*4.5,0.14),(x2+nx*5.05,y2+ny*5.05,0.14),(x1+nx*5.05,y1+ny*5.05,0.14),(0.70,0.68,0.62))
    q(1,(x1-nx*4.5,y1-ny*4.5,0.14),(x2-nx*4.5,y2-ny*4.5,0.14),(x2-nx*5.05,y2-ny*5.05,0.14),(x1-nx*5.05,y1-ny*5.05,0.14),(0.70,0.68,0.62))
for pp in P:
    _pg=Polygon([(float(a),float(b)) for a,b in pp]).buffer(0.85)
    if not _pg.is_valid: _pg=_pg.buffer(0)
    for part in ([_pg] if _pg.geom_type=='Polygon' else list(_pg.geoms)):
        fill(1,list(part.exterior.coords)[:-1],0.045,(0.50,0.47,0.42))

# overhead cables spanning the street
for _i in range(6,len(sp)-6,7):
    (x1,y1),(x2,y2)=sp[_i-1],sp[_i+1]
    ex,ey=x2-x1,y2-y1; _Lc=math.hypot(ex,ey)
    if _Lc<1: continue
    nx,ny=ey/_Lc,-ex/_Lc
    for _c,(h1,h2,col) in enumerate(((6.6,6.3,(0.20,0.20,0.21)),(6.9,6.5,(0.24,0.23,0.22)),(6.2,6.0,(0.18,0.18,0.19)))):
        A=(sp[_i][0]+nx*9.5,sp[_i][1]+ny*9.5,h1); Bp=(sp[_i][0]-nx*9.5,sp[_i][1]-ny*9.5,h2)
        mid=((A[0]+Bp[0])/2,(A[1]+Bp[1])/2,(h1+h2)/2-0.45)
        q(7,A,mid,(mid[0],mid[1],mid[2]+0.05),A,col) if False else None
        for P0,P1 in ((A,mid),(mid,Bp)):
            dx,dy=P1[0]-P0[0],P1[1]-P0[1]; ln=math.hypot(dx,dy)
            if ln<0.01: continue
            px,py=-dy/ln*0.035,dx/ln*0.035
            q(7,(P0[0]+px,P0[1]+py,P0[2]),(P1[0]+px,P1[1]+py,P1[2]),(P1[0]-px,P1[1]-py,P1[2]),(P0[0]-px,P0[1]-py,P0[2]),col)

json.dump([list(x) for x in sp],open(D+'street_path.json','w'))
print('path clearance median %.1f'%float(np.median([r_[0] for r_ in raw])))
bufs=[Polygon([(float(x),float(y)) for x,y in pp]).buffer(9) for pp in P]
PGALL=[Polygon([(float(a),float(b)) for a,b in pp]) for pp in ALLP]
sbuf=LineString(sp).buffer(13)
nfield=0;nrub=0;npalm=0
rr=random.Random(21)
for gx in np.arange(C[0]-240,C[0]+240,30):
    for gy in np.arange(C[1]-240,C[1]+240,30):
        cell=box(gx,gy,gx+30,gy+30)
        if cell.intersects(sbuf) or any(cell.intersects(b) for b in bufs): continue
        if any(cell.intersects(_pg2) for _pg2 in PGALL):
            q(1,(gx,gy,0.035),(gx+30,gy,0.035),(gx+30,gy+30,0.035),(gx,gy+30,0.035),rr.choice(DIRT))
            for m2 in range(rr.randint(3,7)):
                xx=gx+rr.uniform(1,29); yy=gy+rr.uniform(1,29)
                if any(_pg3.contains(Point(xx,yy)) for _pg3 in PGALL): continue
                s_=rr.uniform(0.3,1.2)
                bx(7,xx,yy,s_,s_,rr.uniform(0.15,0.6),0.0,rr.choice(RUB),rr.uniform(0,3.1))
            continue
        dc=math.hypot(gx+15-C[0],gy+15-C[1])
        if cell.intersects(LineString(sp).buffer(34)):
            nrub+=1
            for m2 in range(rr.randint(6,12)):
                xx=gx+rr.uniform(1,29); yy=gy+rr.uniform(1,29); s=rr.uniform(0.4,1.5)
                bx(7,xx,yy,s,s,rr.uniform(0.25,0.8),0.0,rr.choice(RUB),rr.uniform(0,3.1))
            if rr.random()<0.45:
                xx=gx+rr.uniform(4,22); yy=gy+rr.uniform(4,22)
                for px2,py2 in ((-2,-2),(2,-2),(2,2),(-2,2)): bx(7,xx+px2,yy+py2,0.16,0.16,2.4,0.0,WOD)
                q(7,(xx-2.4,yy-2.4,2.4),(xx+2.4,yy-2.4,2.4),(xx+2.4,yy+2.4,2.4),(xx-2.4,yy+2.4,2.4),COR)
            if rr.random()<0.3:
                xx=gx+rr.uniform(6,20); yy=gy+rr.uniform(6,20)
                for i2 in range(4):
                    a=(xx-2.2+i2*1.4,yy-2.2); q(7,(a[0],a[1],0),(a[0]+1.4,a[1],0),(a[0]+1.4,a[1],0.9),(a[0],a[1],0.9),rr.choice(RUB))
                q(7,(xx-2.4,yy-2.4,0),(xx+2.4,yy-2.4,0),(xx+2.4,yy+2.4,0),(xx-2.4,yy+2.4,0),(0.50,0.44,0.36))
        else:
            nfield+=1
            ca=rr.choice(SOIL); cb=shade(ca,rr.choice([1.05,1.07,0.95]))
            rotf=rr.choice([0,0,90,45])
            for i2 in range(6):
                if rotf==0:
                    pts=[(gx,gy+i2*30/6),(gx+30,gy+i2*30/6),(gx+30,gy+i2*30/6+30/6*0.62),(gx,gy+i2*30/6+30/6*0.62)]
                elif rotf==90:
                    pts=[(gx+i2*30/6,gy),(gx+i2*30/6,gy+30),(gx+i2*30/6+30/6*0.62,gy+30),(gx+i2*30/6+30/6*0.62,gy)]
                else:
                    o=i2*30/6*0.7071
                    pts=[(gx+o,gy),(gx+o+30*0.7071,gy+30*0.7071),(gx+o+30*0.7071-30/6*0.62*0.7071,gy+30*0.7071+30/6*0.62*0.7071),(gx+o-30/6*0.62*0.7071,gy+30/6*0.62*0.7071)]
                q(1,tuple((pts[0][0],pts[0][1],0.03)),tuple((pts[1][0],pts[1][1],0.03)),tuple((pts[2][0],pts[2][1],0.03)),tuple((pts[3][0],pts[3][1],0.03)),ca if i2%2 else cb)
            if rr.random()<0.5:
                q(1,(gx+27.4,gy,0.04),(gx+29.0,gy,0.04),(gx+29.0,gy+30,0.04),(gx+27.4,gy+30,0.04),(0.66,0.60,0.49))
            if rr.random()<0.35:
                q(1,(gx,gy,0.05),(gx+30,gy,0.05),(gx+30,gy+1.5,0.05),(gx,gy+1.5,0.05),(0.30,0.38,0.34))
            for px2,py2 in ((gx,gy),(gx+30,gy),(gx,gy+30),(gx+30,gy+30)):
                if rr.random()<0.30:
                    npalm+=1; hh=rr.uniform(5.5,8.0)
                    bx(7,px2,py2,0.30,0.30,hh,0.0,(0.40,0.33,0.24))
                    bx(7,px2,py2,2.3,2.3,0.55,hh-0.35,(0.24,0.33,0.19))
                    bx(7,px2,py2,1.1,1.1,0.45,hh+0.18,(0.27,0.36,0.21))
                    for m2 in range(7):
                        an=m2*2*math.pi/7+rr.uniform(0,0.4); dx,dy=math.cos(an),math.sin(an)
                        tri(7,(px2,py2,hh),(px2+dx*2.2,py2+dy*2.2,hh-1.3),(px2+dx*0.4,py2+dy*0.4,hh-0.15),(0.26,0.36,0.20) if m2%2 else (0.30,0.41,0.23))
        if dc>75 and rr.random()<0.18:
            xx=gx+rr.uniform(2,28); yy=gy+rr.uniform(2,28); hh=rr.uniform(8,11)
            bx(7,xx,yy,0.34,0.34,hh,0.0,(0.44,0.40,0.33))
            bx(7,xx,yy,2.6,2.6,2.0,hh-0.6,(0.34,0.42,0.28)); bx(7,xx,yy,2.0,2.0,1.6,hh+1.2,(0.31,0.39,0.26))
nst=0
for i,(pp,hh) in enumerate(zip(P,hs)):
    nst+=bldg(pp,hh,1000+i)

# context massing: every other traced footprint within 150 m of the street
_sel=set()
for _pp in P:
    for _i,_ap in enumerate(ALLP):
        if same(_pp,_ap): _sel.add(_i); break
nctx=0
def simple_bldg(pts,h,seed):
    r=random.Random(seed); cen=Polygon(pts).centroid; wc=wallc(seed+7)
    for i in range(len(pts)):
        a=pts[i]; b=pts[(i+1)%len(pts)]
        ex,ey=b[0]-a[0],b[1]-a[1]; ln=math.hypot(ex,ey)
        if ln<0.4: continue
        nx,ny=ey/ln,-ex/ln
        if math.hypot(a[0]+nx-cen.x,a[1]+ny-cen.y)<math.hypot(a[0]-nx-cen.x,a[1]-ny-cen.y): nx,ny=-nx,-ny
        sg=max(1,int(ln/6.0))
        for k in range(sg):
            t0=k/sg; t1=(k+1)/sg
            ax_,ay_=a[0]+ex*t0,a[1]+ey*t0; bx_,by_=a[0]+ex*t1,a[1]+ey*t1
            q(7,(ax_,ay_,0.0),(bx_,by_,0.0),(bx_,by_,h),(ax_,ay_,h),shade(wc,0.9+0.06*r.random()))
    fill(7,pts,h,shade(wc,0.62))
    if r.random()<0.55:
        bx(7,cen.x+r.uniform(-1.5,1.5),cen.y+r.uniform(-1.5,1.5),1.6,1.6,0.9,h,TANK)
for _i,_ap in enumerate(ALLP):
    if _i in _sel: continue
    _pg=Polygon([(float(a),float(b)) for a,b in _ap])
    if _pg.centroid.distance(ST)>150: continue
    if _pg.area<12 or _pg.area>1200: continue
    simple_bldg([(float(a),float(b)) for a,b in _ap],float(ALLH[_i]),5000+_i); nctx+=1
print('context buildings',nctx)
mx,my=ST.interpolate(0.35,normalized=True).x,ST.interpolate(0.35,normalized=True).y
bx(7,mx+14,my+9,7.0,7.0,5.2,0.0,PL1); fill(7,[(mx+10.5,my+5.5),(mx+17.5,my+5.5),(mx+17.5,my+12.5),(mx+10.5,my+12.5)],5.2,shade(PL1,0.9))
bx(7,mx+13.0,my+9.0,2.6,2.6,14.5,5.2,PL1); bx(7,mx+13.0,my+9.0,3.4,3.4,0.5,13.2,shade(PL1,1.05))
for i2 in range(8):
    a1=i2*math.pi/4; a2=(i2+1)*math.pi/4
    tri(7,(mx+13.0,my+9.0,20.9),(mx+13.0+1.7*math.cos(a1),my+9.0+1.7*math.sin(a1),19.2),(mx+13.0+1.7*math.cos(a2),my+9.0+1.7*math.sin(a2),19.2),(0.60,0.66,0.58))
bx(7,mx+13.0,my+9.0,0.35,0.35,1.1,20.5,(0.80,0.78,0.55))
tx,ty=ST.interpolate(0.62,normalized=True).x+3.2,ST.interpolate(0.62,normalized=True).y-3.6
bx(7,tx,ty,1.25,2.5,1.05,0.28,(0.20,0.30,0.42)); bx(7,tx,ty,1.35,2.6,0.10,1.33,(0.72,0.70,0.66))
for dz in (0.28,0.62,0.96):
    q(7,(tx-0.63,ty-1.25,dz),(tx+0.63,ty-1.25,dz),(tx+0.63,ty-1.25,dz+0.12),(tx-0.63,ty-1.25,dz+0.12),GL)
pickle.dump(L,open(D+'tris_blk.pkl','wb'))
print('tris',sum(len(v) for v in L.values()),{k:len(v) for k,v in sorted(L.items())},'bldg',len(P),'fields',nfield,'rubble',nrub,'palms',npalm)
