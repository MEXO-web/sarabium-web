import json, math, pickle, sys
import numpy as np
from PIL import Image, ImageDraw
import xml.etree.ElementTree as ET
from shapely.geometry import LineString
import os as _os
D = _os.environ.get('SARABIUM_DIR') or (_os.path.dirname(_os.path.abspath(__file__)) + '/')
f=json.load(open(D+'frame_fx.json')); S,N,Wl,El=f['S'],f['N'],f['W'],f['E']
MX=111320*math.cos(math.radians((N+S)/2)); MY=110574
Wm=(El-Wl)*MX; Hm=(N-S)*MY
def m(lat,lon): return ((lon-Wl)*MX,(lat-S)*MY)
LAYERS=pickle.load(open(D+(_os.environ.get('WEB_TRIS') and 'tris_web.pkl' or 'tris_fx.pkl'),'rb'))
print('layers',{k:(len(v) if k!="TEX" else len(v)) for k,v in LAYERS.items()},flush=True)
# roads for camera placement
t=ET.parse(D+'osm_2km.osm'); r=t.getroot()
nodes={n.get('id'):(float(n.get('lat')),float(n.get('lon'))) for n in r.findall('node')}
RW={'secondary','tertiary','primary','trunk','residential','unclassified','service','track'}
roads=[]
for w in r.findall('way'):
    tags={tg.get('k'):tg.get('v') for tg in w.findall('tag')}
    if tags.get('highway') in RW:
        pts=[m(*nodes[x.get('ref')]) for x in w.findall('nd') if x.get('ref') in nodes]
        if len(pts)>1: roads.append((tags.get('highway'),pts))
def nearest_road(x,y):
    best=None
    for hw,pts in roads:
        for i in range(len(pts)-1):
            p=np.array(pts[i]);q=np.array(pts[i+1]);d=q-p
            L=np.linalg.norm(d)
            if L<1e-6: continue
            tt=np.clip(np.dot(np.array([x,y])-p,d)/L**2,0,1)
            pr=p+tt*d; dd=np.hypot(pr[0]-x,pr[1]-y)
            if best is None or dd<best[0]: best=(dd,pr,d/L)
    return best
def cam_on_road(lat,lon,look_lat,look_lon,back=0.0):
    x,y=m(lat,lon); best=nearest_road(x,y)
    pr=best[1]
    lx,ly=m(look_lat,look_lon)
    return (pr[0],pr[1]), (lx,ly)

# ---- sun and sky ------------------------------------------------------------------
# Low warm sun down the street axis (the v7 camera looks along bearing ~48 deg), so the
# light rakes the facades, long shadows run back toward the camera and the far end of the
# street sits in warm haze, the way the concept frame is lit.
SUN_AZ=math.radians(float(_os.environ.get('SUN_AZ','54.0')))
SUN_EL=math.radians(float(_os.environ.get('SUN_EL','17.0')))
L_SUN=np.array([math.sin(SUN_AZ)*math.cos(SUN_EL),math.cos(SUN_AZ)*math.cos(SUN_EL),math.sin(SUN_EL)])
SUN_COL=np.array([1.00,0.88,0.68],np.float32)
SUN_I=float(_os.environ.get('SUN_I','1.75'))
AMB_SKY=np.array([0.36,0.46,0.62],np.float32)
AMB_GND=np.array([0.54,0.45,0.34],np.float32)
SKY_TOP=np.array([0.36,0.55,0.83],np.float32)
SKY_HOR=np.array([0.98,0.93,0.82],np.float32)
SUN_HAZE=np.array([1.00,0.93,0.80],np.float32)
EXPOSURE=float(_os.environ.get('EXPOSURE','1.35'))

# ---- cast shadows -----------------------------------------------------------------
# Buildings are vertical prisms on the ground plane, so a building's shadow on the ground
# is the convex hull of its footprint and the same footprint pushed away from the sun by
# height/tan(elevation). Rasterise all of them once into a metre grid and sample it per
# ground triangle. Cheap, exact for convex footprints, and it is the long low-sun shadow
# the frame needs.
_SHADOW=None
MASK_CACHE=D+'shadow_mask_cache_%s.npy'%_os.environ.get('SHADOW_SOFT','2')
SHADOW_SOFT=int(_os.environ.get('SHADOW_SOFT','2'))
_TINT={}
if _os.environ.get('TINT_LAYERS'):
    _TINT={0:(1.0,0.25,0.25),1:(0.25,1.0,0.25),2:(0.25,0.25,1.0),3:(1.0,1.0,0.2),
           4:(1.0,0.25,1.0),7:(1.0,0.55,0.15),8:(0.2,1.0,1.0),-1:(0.6,0.6,0.6)}
def shadow_mask(step=1.0,soft=None):
    if soft is None: soft=SHADOW_SOFT
    global _SHADOW
    if _SHADOW is not None: return _SHADOW
    if _os.environ.get('MASK_CACHE') and _os.path.exists(MASK_CACHE):
        _SHADOW=(np.load(MASK_CACHE),step); return _SHADOW
    from shapely.geometry import Polygon as _P
    polys=json.load(open(D+'polys_x_m.json')); hs=np.load(D+'h_fx.npy')
    w=int(Wm/step)+2; h=int(Hm/step)+2
    mi=Image.new('L',(w,h),0); dr=ImageDraw.Draw(mi)
    kx=L_SUN[0]/L_SUN[2]; ky=L_SUN[1]/L_SUN[2]
    casters=0
    for i,ap in enumerate(polys):
        if len(ap)<3: continue
        ar=0.0
        for k in range(len(ap)):
            j=(k+1)%len(ap); ar+=ap[k][0]*ap[j][1]-ap[j][0]*ap[k][1]
        ar=abs(ar)/2.0
        if ar<12 or ar>1500: continue
        hh=float(hs[i])
        if hh<0.5: continue
        pts=[(float(p[0]),float(p[1])) for p in ap]+[(float(p[0])-kx*hh,float(p[1])-ky*hh) for p in ap]
        hull=_P(pts).convex_hull
        if hull.is_empty: continue
        dr.polygon([(x/step,y/step) for x,y in hull.exterior.coords],fill=255)
        casters+=1
    a=np.asarray(mi,dtype=np.float32)/255.0
    # close 1 px pinholes and slivers before blurring: the mask is drawn at 1 m and a
    # single missing pixel reads as a lit starburst once it is stretched over a roof
    a=np.maximum(a,np.maximum(np.roll(a,1,0),np.roll(a,-1,0)))
    a=np.maximum(a,np.maximum(np.roll(a,1,1),np.roll(a,-1,1)))
    if soft>0:
        kk=np.ones(2*soft+1,np.float32); kk/=kk.size
        a=np.apply_along_axis(lambda r: np.convolve(r,kk,mode='same'),1,a)
        a=np.apply_along_axis(lambda r: np.convolve(r,kk,mode='same'),0,a)
    _SHADOW=(a,step)
    if _os.environ.get('MASK_CACHE'):
        try: np.save(MASK_CACHE,a)
        except Exception: pass
    print('shadow mask',a.shape,'casters',casters,flush=True)
    return _SHADOW

def shadow_at(x,y):
    a,step=shadow_mask()
    xi=int(x/step); yi=int(y/step)
    if 0<=yi<a.shape[0] and 0<=xi<a.shape[1]: return float(a[yi,xi])
    return 0.0

# layers that receive the ground shadow (water, ground, kerb, road, rail, furniture)
SHADOW_LAYERS=(-1,0,1,2,3,4)

# ---- building on building shadow --------------------------------------------------
# A sun-facing wall is in shade when something stands between it and the sun. March a
# short ray from each sun-facing wall triangle through a coarse voxel occupancy grid of
# the 1,843 building prisms. Only sun-facing walls need the test: a wall turned away
# from the sun is already lit by ambient alone.
_OCC=None
def occ_grid(cell=4.0,hmax=28.0):
    global _OCC
    if _OCC is not None: return _OCC
    polys=json.load(open(D+'polys_x_m.json')); hs=np.load(D+'h_fx.npy')
    nx=int(Wm/cell)+3; ny=int(Hm/cell)+3; nz=int(hmax/cell)+2
    g=np.zeros((nz,ny,nx),bool)
    for i,ap in enumerate(polys):
        if len(ap)<3: continue
        ar=0.0
        for k in range(len(ap)):
            j=(k+1)%len(ap); ar+=ap[k][0]*ap[j][1]-ap[j][0]*ap[k][1]
        ar=abs(ar)/2.0
        if ar<12 or ar>1500: continue
        hh=float(hs[i])
        if hh<0.5: continue
        mi=Image.new('L',(nx,ny),0); dr=ImageDraw.Draw(mi)
        dr.polygon([(float(px)/cell,float(py)/cell) for px,py in ap],fill=1)
        m2=np.asarray(mi,bool)
        g[:max(1,int(hh/cell)+1)] |= m2[None,:,:]
    _OCC=(g,cell)
    print('occupancy grid',g.shape,'cells set',int(g.sum()),flush=True)
    return _OCC

_WSH=None
def wall_shadow_flags():
    global _WSH
    if _WSH is not None: return _WSH
    g,cell=occ_grid()
    nz,ny,nx=g.shape
    tris=LAYERS[7]
    n=len(tris)
    cen=np.empty((n,3)); nrm=np.empty((n,3))
    for i,(p0,p1,p2,c) in enumerate(tris):
        a=np.array(p0,float); b=np.array(p1,float); d=np.array(p2,float)
        cen[i]=(a+b+d)/3.0
        v=np.cross(b-a,d-a); L=np.linalg.norm(v)
        nrm[i]=v/L if L>1e-9 else (0,0,1)
    ndl=nrm@L_SUN
    cand=np.flatnonzero((ndl>0.02)&(cen[:,2]>0.3))
    flag=np.zeros(n,bool)
    if len(cand):
        p=cen[cand]+L_SUN[2.0 if False else 0]*0.0   # keep dtype
        p=cen[cand]+L_SUN*2.0
        hit=np.zeros(len(cand),bool)
        for t in range(3,260,3):
            q=cen[cand]+L_SUN*float(t)
            ix=(q[:,0]/cell).astype(np.int32); iy=(q[:,1]/cell).astype(np.int32); iz=(q[:,2]/cell).astype(np.int32)
            ok=(ix>=0)&(ix<nx)&(iy>=0)&(iy<ny)&(iz>=0)&(iz<nz)
            if not ok.any(): break
            h=np.zeros(len(cand),bool)
            h[ok]=g[iz[ok],iy[ok],ix[ok]]
            hit|=h
            if hit.all(): break
        flag[cand]=hit
    _WSH=flag
    print('wall shadow: %d of %d building tris sun-facing, %d in shade'%(len(cand),n,int(flag.sum())),flush=True)
    return _WSH


def shade(n,c,shadow=0.0):
    # ground, road, kerb and rail triangles are wound face-down; light them as two-sided
    # horizontal surfaces so they catch the low sun like the tops of things do
    nz=float(n[2])
    if nz<-0.35: n=np.array([-n[0],-n[1],-nz])
    ndl=float(n[0]*L_SUN[0]+n[1]*L_SUN[1]+n[2]*L_SUN[2])
    up=max(0.0,float(n[2])); dn=max(0.0,-float(n[2]))
    sh=min(1.0,max(0.0,shadow))
    amb=AMB_SKY*(0.40+0.60*up)+AMB_GND*(0.26+0.34*dn)
    amb=amb*(1.0-0.30*sh)
    sun=max(0.0,ndl)*(1.0-sh)
    s=amb+SUN_COL*(SUN_I*sun)
    return np.array([c[0]*s[0],c[1]*s[1],c[2]*s[2]],np.float32)

def fog_colour(eye,pt):
    dx=pt[0]-eye[0]; dy=pt[1]-eye[1]; dz=pt[2]-eye[2]
    L=math.sqrt(dx*dx+dy*dy+dz*dz)
    if L<1e-6: return SKY_HOR
    g=(dx*L_SUN[0]+dy*L_SUN[1]+dz*L_SUN[2])/L
    g=max(0.0,g)
    return SKY_HOR+(SUN_HAZE-SKY_HOR)*(g**2.5)

def setup(eye,target,fov):
    eye=np.array(eye,float); tg=np.array(target,float)
    fwd=tg-eye; fwd/=np.linalg.norm(fwd)
    right=np.cross(fwd,np.array([0,0,1.0])); right/=np.linalg.norm(right)
    up=np.cross(right,fwd)
    return eye,fwd,right,up,1.0/math.tan(math.radians(fov)/2)
def to_cam(eye,fwd,right,up,p):
    d=np.array(p,float)-eye
    return np.array([d@right,d@up,d@fwd])
def clip_near(poly,zn=0.4):
    out=[];n=len(poly)
    for i in range(n):
        a=poly[i];b=poly[(i+1)%n]
        ina=a[2]>=zn;inb=b[2]>=zn
        if ina: out.append(a)
        if ina!=inb:
            tt=(zn-a[2])/(b[2]-a[2]); out.append(a+(b-a)*tt)
    return out

_TXCACHE={}
def _tex_tri(img,src,tri,sc_,W,H,fogf,fcol):
    (X0,Y0,z0,u0,v0),(X1,Y1,z1,u1,v1),(X2,Y2,z2,u2,v2)=tri
    x0=max(0,int(math.floor(min(X0,X1,X2)))); x1=min(W-1,int(math.ceil(max(X0,X1,X2))))
    y0=max(0,int(math.floor(min(Y0,Y1,Y2)))); y1=min(H-1,int(math.ceil(max(Y0,Y1,Y2))))
    if x1<x0 or y1<y0: return
    den=(Y1-Y2)*(X0-X2)+(X2-X1)*(Y0-Y2)
    if abs(den)<1e-9: return
    X,Y=np.meshgrid(np.arange(x0,x1+1)+0.5,np.arange(y0,y1+1)+0.5)
    w0=((Y1-Y2)*(X-X2)+(X2-X1)*(Y-Y2))/den
    w1=((Y2-Y0)*(X-X2)+(X0-X2)*(Y-Y2))/den
    w2=1-w0-w1
    msk=(w0>=-0.02)&(w1>=-0.02)&(w2>=-0.02)
    if not msk.any(): return
    iz=w0/z0+w1/z1+w2/z2
    uu=(w0*u0/z0+w1*u1/z1+w2*u2/z2)/iz
    vv=(w0*v0/z0+w1*v1/z1+w2*v2/z2)/iz
    Hi,Wi=src.shape[:2]
    ui=np.clip((uu*Wi).astype(int),0,Wi-1); vi=np.clip((vv*Hi).astype(int),0,Hi-1)
    samp=src[vi,ui]*np.array(sc_,np.float32)
    c2=samp*(1-fogf)+fcol[None,None,:]*fogf
    tgt=img[y0:y1+1,x0:x1+1]
    tgt[msk]=c2[msk]

def render(eye,target,W,H,fov,out,fog=900.0):
    eye,fwd,right,up,fl=setup(eye,target,fov)
    # sky: warm hazy horizon fading to a pale blue zenith, with the low sun's glow in it
    xs=np.arange(W); ys=np.arange(H)
    tanh=math.tan(math.radians(fov)/2); tanv=tanh*H/W
    uu=((xs+0.5)/W*2-1)*tanh; vv=(1-(ys+0.5)/H*2)*tanv
    dd=fwd[None,None,:]+right[None,None,:]*uu[None,:,None]+up[None,None,:]*vv[:,None,None]
    dd/=np.linalg.norm(dd,axis=2,keepdims=True)
    el=np.clip(dd[:,:,2],0.0,1.0)
    img=(SKY_HOR[None,None,:]+(SKY_TOP-SKY_HOR)[None,None,:]*(el**0.42)[:,:,None]).astype(np.float32)
    sd=np.clip((dd*L_SUN[None,None,:]).sum(2),0.0,1.0)
    glow=(sd**60)*2.2+(sd**16)*0.10
    img=img+SUN_HAZE[None,None,:]*glow[:,:,None]
    img=np.clip(img,0.0,4.0).astype(np.float32)
    _CARS=[]
    if _os.environ.get('SKIP_CARS'):
        try:
            _CARS=json.load(open(D+'car_centres.json'))
        except Exception:
            _CARS=[]
    def _is_car(p0,p1,p2):
        # only the car's own small triangles, never a ground cell or a road quad that
        # happens to have its centroid near a parked car: that punched 20 m triangular
        # holes in the ground and the road surface
        if not _CARS: return False
        for _c in _CARS:
            if max((p[0]-_c[0])**2+(p[1]-_c[1])**2 for p in (p0,p1,p2)) < 3.6**2: return True
        return False
    TEX=LAYERS.get('TEX',[])
    per_layer={}
    _only=_os.environ.get('ONLY_LAYERS')
    _only=set(int(x) for x in _only.split(',')) if _only else None
    for lay in sorted([k for k in LAYERS if isinstance(k,int)]):
      if lay=='TEX': continue
      if _only is not None and lay not in _only: continue
      for _ti,(p0,p1,p2,c) in enumerate(LAYERS[lay]):
          if _is_car(p0,p1,p2): continue
          cam=[to_cam(eye,fwd,right,up,p0),to_cam(eye,fwd,right,up,p1),to_cam(eye,fwd,right,up,p2)]
          if max(v[2] for v in cam)<0.4: continue
          if min(v[2] for v in cam)<0.4:
              cam=clip_near(cam)
              if len(cam)<3: continue
          n=np.cross(np.array(p1,float)-np.array(p0,float),np.array(p2,float)-np.array(p0,float))
          nn=np.linalg.norm(n)
          if nn<1e-9: continue
          n/=nn
          sh=0.0
          if lay in SHADOW_LAYERS:
              sh=shadow_at((p0[0]+p1[0]+p2[0])/3.0,(p0[1]+p1[1]+p2[1])/3.0)
          elif lay==7:
              wf=wall_shadow_flags()
              if wf[_ti]: sh=0.85
          col=shade(n,c,sh)
          fcl=fog_colour(eye,((p0[0]+p1[0]+p2[0])/3.0,(p0[1]+p1[1]+p2[1])/3.0,(p0[2]+p1[2]+p2[2])/3.0))
          if lay in SHADOW_LAYERS:
              _c0=shade(n,c,0.0); _c1=shade(n,c,1.0)
          else:
              _c0=col; _c1=None
          for i in range(1,len(cam)-1):
              tri=[cam[0],cam[i],cam[i+1]]
              vs=[]
              for v in tri:
                  zc=v[2]
                  vs.append(((v[0]/zc*fl+1)*0.5*W,(1-v[1]/zc*fl)*0.5*H,zc))
              area=(vs[1][0]-vs[0][0])*(vs[2][1]-vs[0][1])-(vs[2][0]-vs[0][0])*(vs[1][1]-vs[0][1])
              if abs(area)<0.02: continue
              _mz=(p0[2]+p1[2]+p2[2])/3.0
              if _TINT: _c0=np.clip(np.asarray(_c0,float)*np.asarray(_TINT.get(lay,(1,1,1)),float),0,1)
              per_layer.setdefault(lay,[]).append((round(_mz,3),vs[0][2]+vs[1][2]+vs[2][2],'t',(vs,_c0,_c1,fcl,(p0,p1,p2))))
    # textured quads (sign boards): corners p0..p3 map to image (0,1),(1,1),(1,0),(0,0)
    UVS=((0.0,1.0),(1.0,1.0),(1.0,0.0),(0.0,0.0))
    for q_ in ([] if _os.environ.get('NO_TEX') else TEX):
        p0,p1,p2,p3,path=q_[:5]
        cam=[to_cam(eye,fwd,right,up,p) for p in (p0,p1,p2,p3)]
        if min(v[2] for v in cam)<0.6: continue
        n=np.cross(np.array(p1,float)-np.array(p0,float),np.array(p3,float)-np.array(p0,float))
        nn=np.linalg.norm(n)
        if nn<1e-9: continue
        n/=nn
        sc_=shade(n,(1.0,1.0,1.0))
        if path not in _TXCACHE:
            try:
                _TXCACHE[path]=np.asarray(Image.open(path).convert('RGB'),dtype=np.float32)/255.0
            except Exception:
                _TXCACHE[path]=None
        im2=_TXCACHE[path]
        if im2 is None: continue
        _sx=[((v[0]/v[2]*fl+1)*0.5*W) for v in cam]
        _uvs=UVS if _sx[1]>=_sx[0] else ((1.0,1.0),(0.0,1.0),(0.0,0.0),(1.0,0.0))
        vs=[]
        for v,(uu,vv) in zip(cam,_uvs):
            zc=v[2]
            vs.append(((v[0]/zc*fl+1)*0.5*W,(1-v[1]/zc*fl)*0.5*H,zc,uu,vv))
        dsum=sum(v[2] for v in cam)/4.0
        qc=((p0[0]+p1[0]+p2[0]+p3[0])/4.0,(p0[1]+p1[1]+p2[1]+p3[1])/4.0,(p0[2]+p1[2]+p2[2]+p3[2])/4.0)
        qf=fog_colour(eye,qc)
        for tri in ((vs[0],vs[1],vs[2]),(vs[0],vs[2],vs[3])):
            per_layer.setdefault(7,[]).append((dsum,'q',(tri,im2,sc_,qf)))
    for item in LAYERS.get('TXT',[]):
        p0,p1,p2,uv0,uv1,uv2,path=item
        if _is_car(p0,p1,p2): continue
        cam=[to_cam(eye,fwd,right,up,p) for p in (p0,p1,p2)]
        if min(v[2] for v in cam)<0.6: continue
        n=np.cross(np.array(p1,float)-np.array(p0,float),np.array(p2,float)-np.array(p0,float))
        nn=np.linalg.norm(n)
        if nn<1e-9: continue
        n/=nn
        sc_=shade(n,(1.0,1.0,1.0))
        if path not in _TXCACHE:
            try: _TXCACHE[path]=np.asarray(Image.open(path).convert('RGB'),dtype=np.float32)/255.0
            except Exception: _TXCACHE[path]=None
        im2=_TXCACHE[path]
        if im2 is None: continue
        sx=[((v[0]/v[2]*fl+1)*0.5*W) for v in cam]
        sy=[((1-v[1]/v[2]*fl)*0.5*H) for v in cam]
        area_s=(sx[1]-sx[0])*(sy[2]-sy[0])-(sx[2]-sx[0])*(sy[1]-sy[0])
        area_u=(uv1[0]-uv0[0])*(uv2[1]-uv0[1])-(uv2[0]-uv0[0])*(uv1[1]-uv0[1])
        uvs=[uv0,uv1,uv2]
        if False and area_s*area_u<0:
            us=[u[0] for u in uvs]; umin=min(us); umax=max(us)
            uvs=[(umin+umax-u[0],u[1]) for u in uvs]
        vs=[]
        for v,(uu,vv) in zip(cam,uvs):
            zc=v[2]
            vs.append(((v[0]/zc*fl+1)*0.5*W,(1-v[1]/zc*fl)*0.5*H,zc,uu,vv))
        dsum=min(v[2] for v in cam)
        qc=((p0[0]+p1[0]+p2[0])/3.0,(p0[1]+p1[1]+p2[1])/3.0,(p0[2]+p1[2]+p2[2])/3.0)
        per_layer.setdefault(7,[]).append((0.0,dsum,'q',((vs[0],vs[1],vs[2]),im2,sc_,fog_colour(eye,qc))))
    order=[]
    _SOLID={2,7,8}
    _merged=[]
    _SKIP=set(int(v) for v in (_os.environ.get('SKIP_LAYERS') or '').replace(' ','').split(',') if v)
    for lay in sorted(per_layer):
        if lay in _SKIP: continue
        if lay in _SOLID: _merged.extend(per_layer[lay]); continue
        per_layer[lay].sort(key=lambda x:(x[0],-x[1])); order.extend((lay,it) for it in per_layer[lay])
    _merged.sort(key=lambda x:(x[0],-x[1]))
    order.extend((2,it) for it in _merged)
    _DP=_os.environ.get('DEBUG_PIXEL')
    _DP=tuple(int(v) for v in _DP.split(',')) if _DP else None
    for _lay,( _mz,dsum,kind,payload) in order:
        if kind=='q':
            tri,im2,sc_,qf=payload
            fogf=float(1-math.exp(-(dsum)/fog))
            _tex_tri(img,im2,tri,sc_,W,H,fogf,qf)
            continue
        vs,col,_col1,fcl,_w3=payload
        if _os.environ.get('NO_SHADOW'): _col1=None
        xs=[v[0] for v in vs]; ys=[v[1] for v in vs]
        x0=max(0,int(math.floor(min(xs)))); x1=min(W-1,int(math.ceil(max(xs))))
        y0=max(0,int(math.floor(min(ys)))); y1=min(H-1,int(math.ceil(max(ys))))
        if x1<x0 or y1<y0: continue
        (ax,ay),(bx2,by2),(cx2,cy2)=(vs[0][0],vs[0][1]),(vs[1][0],vs[1][1]),(vs[2][0],vs[2][1])
        den=(by2-cy2)*(ax-cx2)+(cx2-bx2)*(ay-cy2)
        if abs(den)<1e-9: continue
        X,Y=np.meshgrid(np.arange(x0,x1+1)+0.5,np.arange(y0,y1+1)+0.5)
        w0=((by2-cy2)*(X-cx2)+(cx2-bx2)*(Y-cy2))/den
        w1=((cy2-ay)*(X-cx2)+(ax-cx2)*(Y-cy2))/den
        w2=1-w0-w1
        msk=(w0>=-0.02)&(w1>=-0.02)&(w2>=-0.02)
        if not msk.any(): continue
        fogf=float(1-math.exp(-(dsum/3.0)/fog))
        if _col1 is not None:
            _a,_st=shadow_mask()
            _wx=w0*_w3[0][0]+w1*_w3[1][0]+w2*_w3[2][0]
            _wy=w0*_w3[0][1]+w1*_w3[1][1]+w2*_w3[2][1]
            _fx=_wx/_st; _fy=_wy/_st
            _x0=np.floor(_fx).astype(np.int32); _y0=np.floor(_fy).astype(np.int32)
            _tx=(_fx-_x0)[...,None]; _ty=(_fy-_y0)[...,None]
            _x0=np.clip(_x0,0,_a.shape[1]-2); _y0=np.clip(_y0,0,_a.shape[0]-2)
            _s00=_a[_y0,_x0][...,None]; _s10=_a[_y0,_x0+1][...,None]
            _s01=_a[_y0+1,_x0][...,None]; _s11=_a[_y0+1,_x0+1][...,None]
            _shp=_s00*(1-_tx)*(1-_ty)+_s10*_tx*(1-_ty)+_s01*(1-_tx)*_ty+_s11*_tx*_ty
            c2=(col+(_col1-col)*_shp)*(1-fogf)+fcl*fogf
            img[y0:y1+1,x0:x1+1][msk]=c2[msk]
            if _DP and x0<=_DP[0]<=x1 and y0<=_DP[1]<=y1 and msk[_DP[1]-y0,_DP[0]-x0]:
                print('DEBUG pixel drawn by layer',_lay,'z',_mz,'colour',np.round(np.asarray(c2[_DP[1]-y0,_DP[0]-x0],float),3),flush=True)
        else:
            c2=col*(1-fogf)+fcl*fogf
            img[y0:y1+1,x0:x1+1][msk]=c2
    img=np.clip(img*EXPOSURE,0.0,None)
    img=1.0-np.exp(-img*1.30)
    img=np.clip(img,0,1)**(1/1.10)
    Image.fromarray((img*255).astype(np.uint8)).save(out,quality=90)
    print("wrote",out,flush=True)

bx,by=m(30.47610,32.32144); cx_,cy_=m(30.47593,32.32099)
brg=math.radians(47.6); ux,uy=math.sin(brg),math.cos(brg)
from shapely.geometry import LineString as LS
main=max((pts for hw,pts in roads if hw in ('secondary','tertiary','primary','trunk')), key=lambda P: LS(P).length)
ML=LS(main)
s_cross=ML.project(__import__('shapely.geometry',fromlist=['Point']).Point(cx_,cy_))
def at(sv):
    q=ML.interpolate(sv); return (q.x,q.y)
def fwd_from(sv,ds=6.0):
    a=ML.interpolate(sv-ds); b=ML.interpolate(sv+ds)
    d=np.array([b.x-a.x,b.y-a.y]); return d/np.linalg.norm(d)
# canal direction at the bridge
_old={"S":30.4740555,"N":30.4793455,"W":32.3188289,"E":32.3231860}
_oMX=111320*math.cos(math.radians((_old["N"]+_old["S"])/2)); _oMY=110574
_oHm=(_old["N"]-_old["S"])*_oMY; _MPP0=0.2575
_cl=json.load(open(D+'canal_centerline.json'))
cp=[]
for _x,_y in _cl:
    _lat=_old["S"]+(_oHm-_y*_MPP0)/_oMY; _lon=_old["W"]+(_x*_MPP0)/_oMX
    cp.append(m(_lat,_lon))
cpl=LS([tuple(q) for q in cp]); sb=cpl.project(__import__('shapely.geometry',fromlist=['Point']).Point(bx,by))
ca=cpl.interpolate(sb-40); cb=cpl.interpolate(sb+40)
cdir=np.array([cb.x-ca.x,cb.y-ca.y]); cdir/=np.linalg.norm(cdir)
W,H=(1000,1000) if 't0_full' in sys.argv else (1280,720)
W=int(_os.environ.get('RW',W)); H=int(_os.environ.get('RH',H))
# V1: 55 m south-west of the crossing on the road, looking NE at the crossing/canal/bridge
e1=at(s_cross-55); f1=fwd_from(s_cross-55)
# V2: standing on the bridge deck, looking back SW at the crossing
e2=at(s_cross+34); f2=fwd_from(s_cross+34)
# V3: on the bridge, looking along the canal to the NW
# V4 narrow village lane 260 m west of the crossing: nearest residential way
cand=None
for hw,pts in roads:
    if hw not in ('residential','unclassified'): continue
    L=LS(pts); q=L.interpolate(0.5,normalized=True)
    dd=math.hypot(q.x-(cx_-230),q.y-(cy_-10))
    if cand is None or dd<cand[0]: cand=(dd,L)
VL=cand[1]; vmid=VL.interpolate(0.5,normalized=True)
va=VL.interpolate(0.42,normalized=True); vb=VL.interpolate(0.58,normalized=True)
vdir=np.array([vb.x-va.x,vb.y-va.y]); vdir/=np.linalg.norm(vdir)
# --- eye-level cameras on the road that crosses the track (direction measured at build time) ---
from shapely.geometry import Polygon as _PG, Point as _PT
_RD=np.array([0.749,0.663]); _RD/=np.linalg.norm(_RD)
_RN=np.array([-_RD[1],_RD[0]])
_POLY=[_PG([(float(x),float(y)) for x,y in P]) for P in json.load(open(D+'polys_x_m.json')) if len(P)>2]
_bb=np.array([[p.bounds[0],p.bounds[1],p.bounds[2],p.bounds[3]] for p in _POLY])
def _clear(x,y,r=3.2):
    sel=(_bb[:,0]-r<x)&(_bb[:,2]+r>x)&(_bb[:,1]-r<y)&(_bb[:,3]+r>y)
    p=_PT(x,y)
    for k in np.flatnonzero(sel):
        if _POLY[k].distance(p)<r: return False
    return True
_CC=np.array([cx_,cy_])
def _eye(dist, off=0.0, r=2.6):
    for d_ in (0.0,1.5,-1.5,3.0,-3.0,4.5,-4.5):
        for o_ in (off, off+2.0, off-2.0, off+4.0, off-4.0):
            e=_CC-_RD*(dist+d_)+_RN*o_
            if _clear(e[0],e[1],r): return e
    return _CC-_RD*dist+_RN*off
_e6=_eye(62.0,0.0); _e7=_eye(52.0,6.8); _e8=_eye(27.0,-5.2,r=3.4)
print("crossing eyes",np.round(_e6,1),np.round(_e7,1),np.round(_e8,1),flush=True)
# canal view: stand on the bank near the crossing and look along the channel
_can=json.load(open(D+'canal_osm.json')) if 'D' in globals() else None
try:
    from shapely.geometry import LineString as _LS2
    _cl=max((_LS2(c['pts']) for c in json.load(open('/downloads/sarabium/canal_osm.json'))), key=lambda g: g.length)
    _p0=_cl.interpolate(_cl.project(_PT(cx_,cy_)))
    _a=np.array(_cl.interpolate(min(_cl.length-5,_cl.project(_PT(cx_,cy_))+140)).coords[0])
    _b=np.array(_cl.interpolate(max(5,_cl.project(_PT(cx_,cy_))-120)).coords[0])
    _u=(_b-_a)/np.linalg.norm(_b-_a); _n=np.array([-_u[1],_u[0]])
    _e=_a+_n*34.0
    _v11=((float(_e[0]),float(_e[1]),6.0),(float(_b[0]),float(_b[1]),-0.3))
except Exception as _ex:
    print("canal view failed",_ex,flush=True); _v11=((cx_-40,cy_-40,6.0),(cx_,cy_,0.0))
views=[
 ("v1_crossing",(at(s_cross-26)[0]-f1[1]*5.0,at(s_cross-26)[1]+f1[0]*5.0,1.70),(cx_,cy_,1.9),52,900),
 ("v2_oncross",(bx-ux*12.0,by-uy*12.0,2.65),(cx_,cy_,1.5),55,950),
 ("v3_canal",tuple(cpl.interpolate(sb+120).coords[0])+(3.0,),(cpl.interpolate(sb-60).coords[0][0],cpl.interpolate(sb-60).coords[0][1],1.0),52,1400),
 ("v4_lane",(va.x,va.y,2.3),(va.x+vdir[0]*70,va.y+vdir[1]*70,4.5),60,420),
 ("v5_top250",(cx_-ux*150+uy*95, cy_-uy*150-ux*95, 130),(cx_,cy_,0),42,3000),
 ("t0_full",(Wm/2, Hm/2, 3000),(Wm/2, Hm/2+1.0, 0),38,9000),
 ("v6_cross",(_e6[0],_e6[1],1.65),(cx_,cy_,1.55),58,900),
 ("v7_cross",(_e7[0],_e7[1],1.70),(cx_,cy_,3.90),66,560),
 ("v7_right",(_e7[0],_e7[1],1.70),(_e7[0]+_RN[0]*34.0+_RD[0]*18.0,_e7[1]+_RN[1]*34.0+_RD[1]*18.0,3.2),34,560),
 ("v8_cross",(_e8[0],_e8[1],1.70),(cx_,cy_,2.60),72,900),
 ("v10_road",(cx_+_RD[0]*140,cx_*0+cy_+_RD[1]*140,1.70),(cx_-_RD[0]*120,cy_-_RD[1]*120,0.9),58,900),
 ("v9_crossair",(cx_-35, cy_-38, 62),(cx_,cy_,0.5),52,1200),
 ("v11_canal",_v11[0],_v11[1],58,900),
 ("t1_block",(cx_, cy_, 620),(cx_, cy_+0.8, 0),50,1100),
]
_vt=_os.environ.get('VX_TGT')
if _vt:
    _t=[float(v) for v in _vt.split(',')]
    _e=[float(v) for v in _os.environ.get('VX_EYE','').split(',')]
    views.append(("vx",(_e[0],_e[1],_e[2]),(_t[0],_t[1],_t[2]),
                  float(_os.environ.get('VX_FOV','38')),560))
only=sys.argv[1:] if len(sys.argv)>1 else None
_FS=float(_os.environ.get('FOG_SCALE','1.0'))
for name,eye,tg,fov,fog in views:
    if only and name not in only: continue
    render(eye,tg,W,H,fov,D+'h_'+name+'.jpg',fog=fog*_FS)
