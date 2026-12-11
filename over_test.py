"""How much of the pale surface at the two screen areas sits over a carriageway."""
import pickle, numpy as np
T=pickle.load(open('tris_web.pkl','rb'))
def lay(k):
    out=[]
    for e in T.get(k,[]):
        P=np.array([e[0],e[1],e[2]],float)
        if np.ptp(P[:,2])>0.02: continue
        out.append((P, float(P[:,2].mean())))
    return out
L1=lay(1); L2=lay(2)
def surface(cands,cx,cy,half,step):
    n=int(2*half/step)+1
    xs=cx-half+np.arange(n)*step; ys=cy-half+np.arange(n)*step
    X,Y=np.meshgrid(xs,ys)
    Z=np.full(X.shape,np.nan)
    for P,z in cands:
        a,b,c=P
        def s(p,q): return (p[0]-c[0])*(q[1]-c[1])-(q[0]-c[0])*(p[1]-c[1])
        d1=s((0,0),a[:2])+0*(X)  # placeholder
        m1=(X-a[0])*(b[1]-a[1])-(Y-a[1])*(b[0]-a[0])
        m2=(X-b[0])*(c[1]-b[1])-(Y-b[1])*(c[0]-b[0])
        m3=(X-c[0])*(a[1]-c[1])-(Y-c[1])*(a[0]-c[0])
        neg=(m1<0)|(m2<0)|(m3<0); pos=(m1>0)|(m2>0)|(m3>0)
        inside=neg&pos
        upd=inside&(np.isnan(Z)|(z>Z))
        Z[upd]=z
    return Z,0.25*step*step*np.ones(X.shape)
def box(cx,cy,half,name):
    cand1=[(P,z) for P,z in L1 if abs(P[:,0].mean()-cx)<half+8 and abs(P[:,1].mean()-cy)<half+8]
    cand2=[(P,z) for P,z in L2 if abs(P[:,0].mean()-cx)<half+8 and abs(P[:,1].mean()-cy)<half+8]
    Z1,A=surface(cand1,cx,cy,half,0.5)
    Z2,_=surface(cand2,cx,cy,half,0.5)
    cell=A
    has1=~np.isnan(Z1); has2=~np.isnan(Z2)
    pav=has1&(Z1>0.10); sh=has1&(Z1>0.015)&(Z1<=0.10)
    over=has2&has1&(Z2<Z1-0.001)
    print('%s  (%d layer-1 / %d layer-2 triangles near)'%(name,len(cand1),len(cand2)),flush=True)
    print('  grid %.0f m2'%cell[has1|has2].sum(),flush=True)
    print('  pavement z>0.10      : %7.0f m2   over asphalt %7.0f m2'%((pav*cell).sum(),(pav&over).sum()*0.25),flush=True)
    print('  shoulder 0.015-0.10 : %7.0f m2   over asphalt %7.0f m2'%((sh*cell).sum(),(sh&over).sum()*0.25),flush=True)
    print('  asphalt visible      : %7.0f m2'%((has2&~(pav|sh)).sum()*0.25),flush=True)
box(967.0,977.0,30.0,'SPAWN pale wedge, left of frame')
box(1066.0,1039.0,30.0,'JUNCTION pale slab, right of frame')
