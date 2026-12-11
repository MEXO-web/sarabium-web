"""What surface is at a screen pixel: cast the same camera ray the renderer uses, find the
nearest triangle, and report its layer, colour, height and world position. Then test whether
an asphalt triangle of layer 2 lies under that same world point, which is the definition of
pavement-over-carriageway the survey uses."""
import pickle, math, os, numpy as np
T = pickle.load(open('tris_web.pkl','rb'))
W=1280; H=720; HF=math.radians(66.0); fl=(W/2)/math.tan(HF/2)

def cam(eye,tgt):
    eye=np.array(eye,float); tgt=np.array(tgt,float)
    fwd=tgt-eye; fwd[2]=0; fwd/=np.linalg.norm(fwd)
    up=np.array([0,0,1.0]); right=np.cross(fwd,up); right/=np.linalg.norm(right)
    up=np.cross(right,fwd)
    return eye,fwd,right,up

def build():
    out=[]
    for k,v in T.items():
        if k=='TXT': continue
        for e in v:
            P=np.array([e[0],e[1],e[2]],float)
            c=np.array(e[3],float) if not isinstance(e[3],str) else np.zeros(3)
            if c.size<3: c=np.zeros(3)
            out.append((k,P,np.clip(c,0,1)))
    return out

TR=build()
LAY={}
for k,P,c in TR: LAY.setdefault(k,[]).append((P,c))
Pall=np.array([P for _,P,_ in TR])            # (N,3,3)
V0=Pall[:,0]; E1=Pall[:,1]-Pall[:,0]; E2=Pall[:,2]-Pall[:,0]
LAYID=np.array([k if isinstance(k,int) else -1 for k,_,_ in TR])

def ray_hit(eye,tgt,px,py):
    eye,fwd,right,up=cam(eye,tgt)
    d=fwd+right*((px+0.5-W*0.5)/fl)+up*((H*0.5-(py+0.5))/fl)
    d/=np.linalg.norm(d)
    h=E1*np.cross(np.broadcast_to(d,E2.shape),E2)
    a=(E1*h).sum(1)
    ok=np.abs(a)>1e-12
    f=np.where(ok,1.0/np.where(ok,a,1.0),0.0)
    s=eye-V0
    u=f*(s*h).sum(1)
    q=np.cross(s,E1)
    v=f*(np.broadcast_to(d,q.shape)*q).sum(1)
    t=f*(E2*q).sum(1)
    m=ok&(u>=-1e-6)&(v>=-1e-6)&(u+v<=1+1e-6)&(t>0.05)
    if not m.any(): return None
    idx=np.where(m)[0]
    j=idx[np.argmin(t[idx])]
    P=Pall[j]; c=TR[j][2]
    w=np.array([1-u[j]-v[j],u[j],v[j]])
    pt=(P*w[:,None]).sum(0)
    return dict(layer=int(LAYID[j]), col=tuple(np.round(c,3)), hit=tuple(np.round(pt,2)),
                t=round(float(t[j]),2),
                tri_z=(round(float(P[:,2].min()),3),round(float(P[:,2].max()),3)),
                tri_xy=[tuple(np.round(q,1)) for q in P[:,:2]])

def asphalt_under(x,y,z):
    """Lowest and highest layer-2 (asphalt) triangle covering (x,y) below z."""
    best=None
    for P,c in LAY.get(2,[]):
        a,b,cc=P
        def s(p,q): return (p[0]-cc[0])*(q[1]-cc[1])-(q[0]-cc[0])*(p[1]-cc[1])
        d1=s((x,y),a[:2]); d2=s((x,y),b[:2]); d3=s((x,y),cc[:2])
        neg=(d1<0)or(d2<0)or(d3<0); pos=(d1>0)or(d2>0)or(d3>0)
        if neg and pos: continue
        zz=float(np.mean([a[2],b[2],cc[2]]))
        if zz<z-1e-4:
            if best is None or zz>best: best=zz
    return best

JOBS=[('spawn',(959.2,967.6,1.70),(992.0,990.4,1.70),[(250,480),(350,560),(200,620),(430,600)]),
      ('junction',(1055.5,1035.7,1.50),(1078.0,1052.0,1.30),[(950,400),(1100,450),(1000,500),(870,420)])]
for name,eye,tgt,pix in JOBS:
    print('==',name,flush=True)
    for px,py in pix:
        r=ray_hit(eye,tgt,px,py)
        if r is None: print(px,py,'nothing'); continue
        au=asphalt_under(r['hit'][0],r['hit'][1],r['hit'][2])
        print('px(%d,%d) layer %d col %s hit %s dist %.1f tri z %s  asphalt under: %s'
              %(px,py,r['layer'],r['col'],r['hit'],r['t'],r['tri_z'],
                ('%.3f m'%au) if au is not None else 'none'),flush=True)
