import json, math, pickle
import numpy as np
from PIL import Image, ImageDraw
import xml.etree.ElementTree as ET
from shapely.geometry import LineString, box as sbox, Polygon, Point

import os as _os
D = _os.environ.get('SARABIUM_DIR') or (_os.path.dirname(_os.path.abspath(__file__)) + '/')
f=json.load(open(D+'frame_fx.json'))
S,N,Wl,El=f['S'],f['N'],f['W'],f['E']
MX=111320*math.cos(math.radians((N+S)/2)); MY=110574
Wm=(El-Wl)*MX; Hm=(N-S)*MY
def m(lat,lon): return ((lon-Wl)*MX,(lat-S)*MY)
polys=json.load(open(D+'polys_x_m.json'))
print("polys",len(polys),"frame",round(Wm),"x",round(Hm),flush=True)

import os
_SHEET = D+'frame_fx_z19.jpg' if os.path.exists(D+'frame_fx_z19.jpg') else (D+'frame_sheet_z18.jpg' if os.path.exists(D+'frame_sheet_z18.jpg') else None)
if _SHEET and os.environ.get('REHEIGHT')=='1':
    im=Image.open(_SHEET).convert('RGB'); a=np.asarray(im).astype(np.float32)/255.0
    H,W,_=a.shape; MPP=Wm/W
    V=a.max(axis=2); shadow=(V<0.30)
    mi=Image.new('L',(W,H),0); dr=ImageDraw.Draw(mi)
    for p in polys:
        dr.polygon([(x/MPP,(Hm-y)/MPP) for x,y in p], fill=255)
    bmask=np.array(mi)>0
    print("bldg px",int(bmask.sum()),flush=True)
    best=None
    for azd in range(0,360,10):
        th=math.radians(azd); dxx=math.sin(th); dyy=-math.cos(th); acc=0.0
        for d in (3,6,9,12):
            ox=int(round(dxx*d/MPP)); oy=int(round(dyy*d/MPP))
            ring=np.roll(np.roll(bmask,oy,0),ox,1)&(~bmask)
            acc+=float((shadow&ring).sum())/max(1.0,float(ring.sum()))
        if best is None or acc>best[0]: best=(acc,azd)
    AZ=best[1]; print("shadow azimuth",AZ,"score",round(best[0],3),flush=True)
    th=math.radians(AZ); DX=math.sin(th); DY=-math.cos(th)
    def shadow_run(cx,cy):
        run=0.0; found=False
        for t in np.arange(0.6,26,0.6):
            x=cx+t*DX; y=cy+t*DY
            px=int(x/MPP); py=int((Hm-y)/MPP)
            if not(0<=px<W and 0<=py<H): break
            if bmask[py,px]: continue
            if shadow[py,px]: run=t; found=True
            elif found: break
        return (run if found else None)
    C=[]
    for p in polys:
        xs=[q[0] for q in p]; ys=[q[1] for q in p]
        C.append((sum(xs)/len(xs),sum(ys)/len(ys),abs(Polygon(p).area)))
    L=[]
    for (cx,cy,ar) in C:
        if ar<12: continue
        r=shadow_run(cx,cy)
        if r: L.append(r)
    L=np.array(L); med=float(np.median(L)) if len(L) else 5.0
    k=7.0/max(med,1.0)
    print("shadow samples",len(L),"median",round(med,2),"k",round(k,3),flush=True)
    hs=[];src=[]
    for (cx,cy,ar) in C:
        r=shadow_run(cx,cy) if ar>=12 else None
        if r is not None and r>1.2:
            hs.append(float(np.clip(r*k,3.2,17.0))); src.append('shadow')
        else:
            hs.append(None); src.append('typical')
    Mx=np.array([c[0] for c in C]); My=np.array([c[1] for c in C])
    for i in range(len(hs)):
        if hs[i] is None:
            d=np.hypot(Mx-Mx[i],My-My[i]); near=d<90
            cand=[hs[j] for j in range(len(hs)) if src[j]=='shadow' and near[j]]
            hs[i]=float(np.median(cand)) if cand else (float(np.median(L))*k if len(L) else 7.0)
    hs=np.array(hs)
    st=np.clip(np.round(hs/3.4),1,5).astype(int)
    dist={int(i):int((st==i).sum()) for i in range(1,6)}
    print("storeys",dist,"mean h",round(float(hs.mean()),2),"measured",round(src.count('shadow')/len(src),3),flush=True)
    json.dump({"az":AZ,"k":k,"median_shadow_m":med,"dist":dist,"n":len(polys),"mean_h":float(hs.mean()),
               "measured_share":src.count('shadow')/len(src),"min_h":float(hs.min()),"max_h":float(hs.max())},
              open(D+'stats_fx3d.json','w'))
    np.save(D+'h_fx.npy',hs); json.dump(src,open(D+'h_src.json','w'))
else:
    # the satellite sheet is not shipped in the archive: reuse the heights already measured from it
    print("using the committed heights (h_fx.npy); set REHEIGHT=1 to re-measure from the sheet", flush=True)
    hs=np.load(D+'h_fx.npy'); src=json.load(open(D+'h_src.json'))
    MPP=0.2573
    _st=np.clip(np.round(hs/3.4),1,5).astype(int)
    print("storeys",{int(i):int((_st==i).sum()) for i in range(1,6)},"mean h",round(float(hs.mean()),2),flush=True)


LAYERS={}
CUR=[0]
def setL(k): CUR[0]=k
def quad(p0,p1,p2,p3,c):
    L=LAYERS.setdefault(CUR[0],[])
    L.append((p0,p1,p2,c)); L.append((p0,p2,p3,c))
def _tri_poly(pts,z,c,L):
    from shapely.geometry import Polygon as _PG
    from shapely.ops import triangulate as _TR
    p=[(float(a),float(b)) for a,b in pts]
    if len(p)>3 and p[0]==p[-1]: p=p[:-1]
    if len(p)<3: return 0
    try: pg=_PG(p)
    except Exception: return 0
    if not pg.is_valid: pg=pg.buffer(0)
    parts=[pg] if pg.geom_type=='Polygon' else list(getattr(pg,'geoms',[]))
    n=0
    for part in parts:
        for tri in _TR(part):
            if not part.contains(tri.centroid): continue
            cc=list(tri.exterior.coords)[:3]
            L.append(((cc[0][0],cc[0][1],z),(cc[1][0],cc[1][1],z),(cc[2][0],cc[2][1],z),c)); n+=1
    return n
def poly_tris(pts,z,c):
    return _tri_poly(pts,z,c,LAYERS.setdefault(CUR[0],[]))
BIG=sbox(-40,-40,Wm+40,Hm+40)
old={"S":30.4740555,"N":30.4793455,"W":32.3188289,"E":32.3231860}
oMX=111320*math.cos(math.radians((old["N"]+old["S"])/2)); oMY=110574
oHm=(old["N"]-old["S"])*oMY; MPP0=0.2575
# canals re-traced from this satellite sheet (retrace_canal.py): centreline + measured width
# water taken straight from the satellite mask: 4 m cells where the sheet shows water
_WC=json.load(open(D+'water_cells.json'))
WCELLS=_WC["cells"]; WCS=_WC["cs"]
WSET=set((round(c[0],1),round(c[1],1)) for c in WCELLS)
def _near_water(x,y,pad=8.0):
    k=int(pad//WCS)+1
    for dx in range(-k,k+1):
        for dy in range(-k,k+1):
            if (round(x+dx*WCS,1),round(y+dy*WCS,1)) in WSET: return True
    return False
print("water cells",len(WCELLS),flush=True)
# canal centreline traced from OSM (Al-Suways al-Hulwah Canal), 28 m channel
_CAN=json.load(open(D+'canal_osm.json'))
CANL=[]
for _c in _CAN:
    if len(_c['pts'])<2: continue
    CANL.append(LineString(_c['pts']).intersection(BIG))
CANL=[g for g in CANL if not g.is_empty]
CANBUF=[g.buffer(15.0) for g in CANL]
CANBUF_W=[g.buffer(42.0) for g in CANL]
def _near_canal_w(x,y):
    p=_PG_PT(x,y)
    return any(g.contains(p) for g in CANBUF_W)
print("canal lines",len(CANL),[round(g.length) for g in CANL],flush=True)
def _near_canal(x,y):
    p=_PG_PT(x,y)
    return any(g.contains(p) for g in CANBUF)
GT=(0.735,0.685,0.575); GTO=(0.60,0.565,0.495)
# --- ground: colour sampled from the satellite sheet, one quad per 20 m ---
setL(0)
from shapely.geometry import Point as _PG_PT
_gc=json.load(open(D+'ground_cols.json'))
GS=_gc["gs"]; gt=[]
# The sampled ground colour is smoothed before use: from the air an unsmoothed 20 m grid
# reads as a field of diamonds, not terrain.
_cg=np.array(_gc["cols"],np.float64)
for _ in range(12):
    _cg=(_cg*2.0+np.roll(_cg,1,0)+np.roll(_cg,-1,0)+np.roll(_cg,1,1)+np.roll(_cg,-1,1))/6.0
_cm=_cg.reshape(-1,3).mean(0)
# Satellite tone for luminance only, base colour for hue. Blending toward the satellite
# colour inherited its hue as well, and satellite ground is greener than street level
# because of vegetation, which turned the margin olive.
_lum=_cg@np.array([0.299,0.587,0.114])
_rel=np.clip(_lum/max(1e-6,float(_lum.mean()))-1.0,-0.45,0.45)*0.30
_base=_cm*1.15
_cg=_base[None,None,:]*(1.0+_rel[:,:,None])
# Large-scale undulation. The bare ground beyond the built edge read as a void because
# there was no feature at a scale the eye can judge distance by; metre-scale grain does
# nothing for that. Three octaves at roughly 100, 60 and 35 m, deterministic seed.
_rng=np.random.RandomState(7)
_ny,_nx=_cg.shape[0],_cg.shape[1]
def _oct(n,_r=_rng):
    g=_r.rand(n,n)
    ys=np.linspace(0,n-1,_ny); xs=np.linspace(0,n-1,_nx)
    y0=np.clip(np.floor(ys).astype(int),0,n-2); x0=np.clip(np.floor(xs).astype(int),0,n-2)
    fy=(ys-y0)[:,None]; fx=(xs-x0)[None,:]
    a=g[y0][:,x0]; b=g[y0][:,x0+1]; c=g[y0+1][:,x0]; d=g[y0+1][:,x0+1]
    return a*(1-fy)*(1-fx)+b*(1-fy)*fx+c*fy*(1-fx)+d*fy*fx
_f=(_oct(20)-0.5)*1.10+(_oct(33)-0.5)*0.60+(_oct(57)-0.5)*0.30+(_oct(50)-0.5)*0.45
_f=_f/max(1e-6,_f.std())*0.055
_cg=np.clip(_cg*(1.0+_f[:,:,None]),0.0,1.0)
print('ground undulation: 100/60/35 m octaves, sigma %.3f'%float(_f.std()),flush=True)
_gc["cols"]=_cg.tolist()
for iy in range(_gc["ny"]):
    for ix in range(_gc["nx"]):
        gx=ix*GS; gy=iy*GS
        # no skipping: the canal paints over the ground in a later layer, so the
        # ground is effectively clipped by the water polygon with no holes
        # 42% of the satellite variation is kept plus a faint per-cell grain: at 10%
        # the whole frame read as one flat brown sheet at eye level, which is what made
        # buildings look like they were floating on nothing
        _gv=1.0
        col=tuple(min(1.0,max(0.0,c*_gv)) for c in _gc["cols"][iy][ix])
        # one quad per 20 m cell, no per-cell grain: the smoothed grid already carries the
        # tone change, and a flat quad does not read as a facet from above
        quad((gx,gy,0),(gx+GS,gy,0),(gx+GS,gy+GS,0),(gx,gy+GS,0),col)
        # Tone at 5 to 20 m. The 20 m grid is smoothed, so it carries no detail at the
        # scale a player judges ground by from a car, which is one to four car lengths;
        # the plain read as one flat sheet. Overlay patches, hashed so they are
        # deterministic between builds, sized 6 to 18 m and rotated off the grid so their
        # edges do not line up. Kept below the road at 0.05 so nothing covers tarmac.
        _hp=((ix*73856093 ^ iy*19349663) % 10007)/10007.0
        _npat=1 if _hp<0.45 else 0
        for _pk in range(_npat):
            _h1=((ix*83492791 ^ (iy+_pk*7)*2971215073) % 99991)/99991.0
            _h2=((ix*2654435761 ^ (iy+_pk*13)*40503) % 99991)/99991.0
            _h3=((ix*97 ^ (iy+_pk*3)*7919) % 99991)/99991.0
            _sz=6.0+12.0*_h1
            _ccx=gx+GS*(0.18+0.64*_h2); _ccy=gy+GS*(0.18+0.64*_h3)
            _ang=_h1*6.2832
            _f2=0.82+0.36*_h3
            _col2=tuple(min(1.0,max(0.0,c*_f2)) for c in col)
            _uu=np.array([math.cos(_ang),math.sin(_ang)]); _vv=np.array([-_uu[1],_uu[0]])
            _q0=(_ccx-_uu[0]*_sz/2-_vv[0]*_sz/2,_ccy-_uu[1]*_sz/2-_vv[1]*_sz/2)
            _q1=(_ccx+_uu[0]*_sz/2-_vv[0]*_sz/2,_ccy+_uu[1]*_sz/2-_vv[1]*_sz/2)
            _q2=(_ccx+_uu[0]*_sz/2+_vv[0]*_sz/2,_ccy+_uu[1]*_sz/2+_vv[1]*_sz/2)
            _q3=(_ccx-_uu[0]*_sz/2+_vv[0]*_sz/2,_ccy-_uu[1]*_sz/2+_vv[1]*_sz/2)
            quad((_q0[0],_q0[1],0.008),(_q1[0],_q1[1],0.008),(_q2[0],_q2[1],0.008),(_q3[0],_q3[1],0.008),_col2)
        # crop rows on watered plots
        if col[1] > col[0]*1.04 and col[1] > 0.22:
            _g=(max(0.0,col[0]*0.72), max(0.0,col[1]*0.80), max(0.0,col[2]*0.70))
            _n=4 if (ix+iy)%2 else 3
            for _k in range(_n):
                _yy=gy+GS*(_k+0.5)/_n
                quad((gx+0.4,_yy-0.45,0.012),(gx+GS-0.4,_yy-0.45,0.012),(gx+GS-0.4,_yy+0.45,0.012),(gx+0.4,_yy+0.45,0.012),_g)
        gt.append(1)
print("ground quads",len(gt),flush=True)
# --- canal: water surface at bank level, dark green-brown, with sloped banks ---
# drawn after the ground (layer 5) so the ground never has to be skipped over water,
# which used to leave 20 m holes that showed the sky
setL(5)
WCOL=(0.115,0.175,0.150); WCOL2=(0.145,0.205,0.180); BANKC=(0.44,0.40,0.33); BEDC=(0.28,0.26,0.22)
def _canal_strip(pts,off,w,z,c,jit=0.0):
    for i in range(len(pts)-1):
        p=np.array(pts[i]); q=np.array(pts[i+1]); d=q-p
        if np.linalg.norm(d)<1e-6: continue
        u=d/np.linalg.norm(d); n=np.array([-u[1],u[0]])
        p=p+n*off; q=q+n*off; hw=n*w/2
        f=1.0+jit*math.sin(i*0.09)
        cc=(c[0]*f,c[1]*f,c[2]*f)
        quad((p[0]+hw[0],p[1]+hw[1],z),(q[0]+hw[0],q[1]+hw[1],z),(q[0]-hw[0],q[1]-hw[1],z),(p[0]-hw[0],p[1]-hw[1],z),cc)
ncan=0
for g in CANL:
    for part in ([g] if g.geom_type=='LineString' else list(getattr(g,'geoms',[]))):
        pts=[(x,y) for x,y in part.coords]
        if len(pts)<2: continue
        _canal_strip(pts,0.0,24.0,-0.62,WCOL,0.07)      # water surface, 24 m of the 28 m channel
        _canal_strip(pts,0.0,10.0,-0.60,WCOL2,0.05)     # lighter sheen down the middle
        # sloped banks from the water edge up to ground level
        for sgn in (-1,1):
            for i in range(len(pts)-1):
                p=np.array(pts[i]); q=np.array(pts[i+1]); d=q-p
                if np.linalg.norm(d)<1e-6: continue
                u=d/np.linalg.norm(d); n=np.array([-u[1],u[0]])*sgn
                a=p+n*12.0; b=q+n*12.0; c1=q+n*14.0; d1=p+n*14.0
                quad((a[0],a[1],-0.62),(b[0],b[1],-0.62),(c1[0],c1[1],0.02),(d1[0],d1[1],0.02),BANKC)
                ncan+=1
print("canal strips",ncan,flush=True)
ASPH=(0.295,0.288,0.278); BAL=(0.56,0.52,0.46); RAILC=(0.30,0.28,0.26)
def _dens(pts,step=3.2):
    if len(pts)<2: return list(pts)
    out=[pts[0]]
    for i in range(len(pts)-1):
        p=np.array(pts[i]); q=np.array(pts[i+1]); d=q-p; L=np.linalg.norm(d)
        n=max(1,int(L/step))
        for k in range(1,n+1): out.append(tuple(p+d*k/n))
    return out
def ribbon_raw(pts,w,z,c,jit=0.0,raw=False):
    if not raw: pts=_dens(pts)
    _prev=None
    for i in range(len(pts)-1):
        p=np.array(pts[i]); q=np.array(pts[i+1]); d=q-p
        if np.linalg.norm(d)<1e-6: continue
        nrm=np.array([-d[1],d[0]])/np.linalg.norm(d)*w/2
        cc=c
        if jit>0:
            # A sine of the segment index drifts over ~78 segments, which paints the whole
            # carriageway one flat tone with a soft gradient. Real tarmac varies patch by
            # patch, so take a hashed value per 2 m segment: that is what reads as surface
            # instead of a plate at 60 km/h.
            _h=math.sin(i*12.9898+c[0]*78.233+c[1]*37.719)*43758.5453
            _r=_h-math.floor(_h)
            f=1.0+jit*(_r*2.0-1.0)
            cc=(c[0]*f,c[1]*f*0.99,c[2]*f*0.96)
        # close the wedge a bend leaves between this segment and the previous one
        if _prev is not None and (_prev[1][0]-p[0])**2+(_prev[1][1]-p[1])**2<1e-9:
            _pn=_prev[0]
            # only bridge a gentle bend: at a sharp one the bridge is a long sliver that
            # fans out across the ground and reads as a starburst
            _dot=(_pn[0]*nrm[0]+_pn[1]*nrm[1])/((math.hypot(*_pn) or 1.0)*(math.hypot(*nrm) or 1.0))
            if _dot>math.cos(math.radians(20.0)):
                quad((p[0]+_pn[0],p[1]+_pn[1],z),(p[0]-_pn[0],p[1]-_pn[1],z),(p[0]-nrm[0],p[1]-nrm[1],z),(p[0]+nrm[0],p[1]+nrm[1],z),cc)
        quad((p[0]+nrm[0],p[1]+nrm[1],z),(q[0]+nrm[0],q[1]+nrm[1],z),(q[0]-nrm[0],q[1]-nrm[1],z),(p[0]-nrm[0],p[1]-nrm[1],z),cc)
        _prev=(nrm.tolist(),q.tolist())
def ribbon_raw_off(pts,w,z,c,off,jit=0.0,raw=False):
    if not raw: pts=_dens(pts)
    for i in range(len(pts)-1):
        p=np.array(pts[i]); q=np.array(pts[i+1]); d=q-p
        if np.linalg.norm(d)<1e-6: continue
        u=d/np.linalg.norm(d); nrm=np.array([-u[1],u[0]])
        p=p+nrm*off; q=q+nrm*off
        hw=nrm*w/2
        cc=c
        if jit>0:
            f=1.0+jit*math.sin(i*0.07)
            cc=(c[0]*f,c[1]*f,c[2]*f)
        quad((p[0]+hw[0],p[1]+hw[1],z),(q[0]+hw[0],q[1]+hw[1],z),(q[0]-hw[0],q[1]-hw[1],z),(p[0]-hw[0],p[1]-hw[1],z),cc)
def ribbon_off(nds,w,z,c,off,jit=0.0,raw=False):
    pts=[m(a_,b_) for a_,b_ in nds]
    if len(pts)<2: return 0
    cc=LineString(pts).intersection(BIG); n=0
    for part in ([cc] if cc.geom_type=='LineString' else list(getattr(cc,'geoms',[]))):
        ribbon_raw_off(list(part.coords),w,z,c,off,jit,raw); n+=1
    return n
def ribbon(nds,w,z,c,jit=0.0,raw=False):
    pts=[m(a_,b_) for a_,b_ in nds]
    if len(pts)<2: return 0
    cc=LineString(pts).intersection(BIG); n=0
    for part in ([cc] if cc.geom_type=='LineString' else list(getattr(cc,'geoms',[]))):
        ribbon_raw(list(part.coords),w,z,c,jit,raw); n+=1
    return n
t=ET.parse(D+'osm_2km.osm'); r=t.getroot()
nodes={n_.get('id'):(float(n_.get('lat')),float(n_.get('lon'))) for n_ in r.findall('node')}
ways=[]
for w in r.findall('way'):
    tags={tg.get('k'):tg.get('v') for tg in w.findall('tag')}
    nds=[nodes[x.get('ref')] for x in w.findall('nd') if x.get('ref') in nodes]
    ways.append((tags,nds))
RW={'secondary':12.0,'tertiary':10.0,'primary':12.0,'trunk':12.0,'residential':9.0,'unclassified':6.5,'service':4.5,'track':4.0}
# Which way owns the paint. Two parallel ways through the same corridor both used to paint
# their own edge lines and centre dashes, so the street carried two sets of markings about
# 3.5 m apart and neither was centred on the tarmac the player sees. A way now paints only
# if no way at least as wide runs within 4 m of its centreline.
_RTREE_L=None; _RLINES=[]
for _t2,_n2 in ways:
    _hw2=_t2.get('highway')
    if _hw2 in RW and len(_n2)>1:
        try: _RLINES.append((LineString([m(a,b) for a,b in _n2]), RW[_hw2]))
        except Exception: pass
if _RLINES:
    from shapely.strtree import STRtree as _ST2
    _RTREE_L=_ST2([g for g,_ in _RLINES])
print('road ways for paint ownership',len(_RLINES),flush=True)
nroad=0;nrail=0;rail_parts=[];_RQUAD=[];_RSPEC=[]
_XSEC=None
def _xsec_poly():
    """Carriageways within reach of the level crossing, as one polygon."""
    global _XSEC
    if _XSEC is None:
        from shapely.ops import unary_union as _uu0
        _ps=[]
        for _tg,_nd in ways:
            if _tg.get('highway') in RW and len(_nd)>1:
                _pp=[m(a_,b_) for a_,b_ in _nd]
                if min(math.hypot(x-1000.0,y-1000.0) for x,y in _pp)<45.0:
                    try: _ps.append(LineString(_pp).buffer(RW[_tg['highway']]*0.5,join_style=1,cap_style=1))
                    except Exception: pass
        _XSEC=_uu0(_ps) if _ps else Polygon()
    return _XSEC
_XS_CACHE=None
def _cross_poly():
    global _XS_CACHE
    if _XS_CACHE is None: _XS_CACHE=_xsec_poly()
    return _XS_CACHE

def _crown_z(x,y,deck=0.052,top=0.30,ramp=2.0):
    """Ballast crown height, ramped down into the level crossing deck.

    The crown quads are 5.4 m wide and are drawn per segment without clipping, so wherever a
    segment's midpoint sits just outside the crossing polygon the quad still reaches a metre
    into the carriageway, at 0.30, against asphalt at 0.05. That spill is the 250 mm lip a car
    meets: measured on 229deda8 as 33.5 m2 of crown standing over the asphalt. Ramping the
    crown into the deck over 2 m removes the step with no extra triangles, and it is what a
    real crossing looks like: the ballast shoulder dies at the road edge.
    """
    P=_cross_poly()
    if P.is_empty: return top
    from shapely.geometry import Point as _P2
    q=_P2(float(x),float(y))
    if P.contains(q): return deck
    d=P.boundary.distance(q)
    if d>=ramp: return top
    return deck+(top-deck)*(d/ramp)

# --- the coast edge -----------------------------------------------------------------------
# The map's south edge is glb z 1.4 (map y -1.4) and twelve streets run past it, to map y -60,
# over where the coast strip's footway, coast road, esplanade, boardwalk and sand go. Main
# approved trimming road and kerb at the coast road's north kerb line, glb z 4.4 = map y -4.4,
# keeping the 3 m footway. Done here, on the way geometry is made, rather than as a pass over
# the exported GLB: the exporter packs several accessors into one bufferView, so a GLB-level
# trim cannot drop the old bytes and the trimmed file came out 623 KB BIGGER.
_CLIP_Y = float(_os.environ.get('COAST_CLIP_Y', '-4.4'))
_COAST_EDGE = sbox(-1e6, _CLIP_Y, 1e6, 1e6)


def _clip_way(nds):
    """Keep the part of a way inside the map, i.e. map y >= _CLIP_Y."""
    pts = [m(a_, b_) for a_, b_ in nds]
    if min(q[1] for q in pts) >= _CLIP_Y:
        return nds
    try:
        cut = LineString(pts).intersection(_COAST_EDGE)
    except Exception:
        return nds
    parts = [cut] if cut.geom_type == 'LineString' else list(getattr(cut, 'geoms', []))
    parts = [q for q in parts if q.geom_type == 'LineString' and len(q.coords) > 1]
    if not parts:
        return []
    longest = max(parts, key=lambda q: q.length)
    return [(y / MY + S, x / MX + Wl) for x, y in longest.coords]


# Every pass below reads `ways`: the carriageway ribbons, the kerbs, the paint, the street
# furniture spacing. Trimming the list once keeps all of them on the same edge, instead of
# trimming one pass and leaving the next to lay a kerb or a lamp out in the sand.
_NCUT = 0
for _i, (_t3, _n3) in enumerate(ways):
    if _t3.get('highway') in RW and len(_n3) > 1:
        _c3 = _clip_way(_n3)
        if len(_c3) != len(_n3):
            _NCUT += 1
            ways[_i] = (_t3, _c3)
print('coast edge: trimmed %d road ways at map y %.2f' % (_NCUT, _CLIP_Y), flush=True)


for tags,nds in ways:
    if not nds: continue
    hw=tags.get('highway'); rw=tags.get('railway')
    if hw in RW:
        # One road plane height for every way: the block's own carriageway is flat at
        # 0.05, and a map road at 0.06 or 0.08 put a 3 cm step at the junction seam, which
        # is exactly what a car feels and a camera photographs.
        w=RW[hw]; z=0.05
        # CORRIDOR=9 narrows every way inside the block street corridor to that width and
        # keeps the shoulders out at the old edge, so the pavement widens to the building
        # line instead of leaving a bare strip. Off unless the env asks for it: the shipped
        # build must not change because a comparison was rendered.
        _cor=float(_os.environ.get('CORRIDOR','0') or 0)
        _w0=w
        if _cor>0.0:
            _cu=(math.sin(math.radians(55.2)),math.cos(math.radians(55.2)))
            _cp=(962.0,973.6)
            for _q in nds:
                _x,_y=m(*_q); _dx,_dy=_x-_cp[0],_y-_cp[1]
                _al=_dx*_cu[0]+_dy*_cu[1]; _pe=abs(-_dx*_cu[1]+_dy*_cu[0])
                if _pe<22.0 and abs(_al)<150.0:
                    w=_cor; break
        _nm=tags.get('name','')
        _near=min(math.hypot(m(*q)[0]-m(30.47593,32.32099)[0], m(*q)[1]-m(30.47593,32.32099)[1]) for q in nds)
        if _near<70.0 and hw in ('secondary','tertiary','primary','trunk') and _cor<=0.0:
            # طريق سرابيوم read off the imagery: ~14 m of carriageway and shoulders.
            # WMAIN narrows it for the carriageway comparison without touching anything else.
            w=float(_os.environ.get('WMAIN','14.0'))
        setL(1); ribbon(nds,_w0+2.0,0.025,(0.439,0.399,0.332),raw=True)   # dirt shoulder where tarmac ends
        setL(1); ribbon(nds,_w0+0.34,0.022,(0.383,0.356,0.304),raw=True)    # worn fringe, kept near ground tone
        setL(2)
        # Asphalt tonal variation is per segment, not per way. A per-way tone put a hard
        # straight edge between two ways at the same height and read as a lighter plate
        # laid over the road; the grain belongs at the 2 m segment, not the way.
        _n0=len(LAYERS.setdefault(2,[])); nroad+=ribbon(nds,w,z,ASPH,0.045)
        _RSPEC.append(([m(a_,b_) for a_,b_ in nds], w, z, _n0, len(LAYERS.setdefault(2,[]))))
        if w>=7.0:
            setL(2)
            # darker polished wheel tracks
            ribbon_off(nds,1.10,z+0.004,(0.262,0.256,0.250),-w*0.205,0.03)
            ribbon_off(nds,1.10,z+0.004,(0.262,0.256,0.250), w*0.205,0.03)
            # painted lines: solid edge lines, dashed centre line laid out by distance
            _own=True
            if _RTREE_L is not None:
                _ml=LineString([m(a_,b_) for a_,b_ in nds])
                for _j in _RTREE_L.query(_ml.buffer(4.0)):
                    _g,_w2=_RLINES[int(_j)]
                    if _w2>=w and not _g.equals(_ml):
                        _own=False; break
            setL(2)
            _PAINT=(0.930,0.920,0.865)
            _zp=z+0.035
            def _strip(p0,p1,wdt,col=_PAINT):
                _n=np.array([-(p1[1]-p0[1]),p1[0]-p0[0]]); _l=float(np.linalg.norm(_n))
                if _l<1e-9: return
                _n=_n/_l*wdt*0.5
                quad((p0[0]-_n[0],p0[1]-_n[1],_zp),(p0[0]+_n[0],p0[1]+_n[1],_zp),
                     (p1[0]+_n[0],p1[1]+_n[1],_zp),(p1[0]-_n[0],p1[1]-_n[1],_zp),col)
            _pp=[np.array(m(a_,b_),float) for a_,b_ in nds]
            if _own:
                for _i in range(len(_pp)-1):
                    _a=_pp[_i]; _b=_pp[_i+1]; _sg=_b-_a; _L=float(np.linalg.norm(_sg))
                    if _L<1e-6: continue
                    _u=_sg/_L; _nn=np.array([-_u[1],_u[0]])
                    for _sd in (-1.0,1.0):
                        _off=_nn*(w*0.5-0.45)*_sd
                        _strip(_a+_off,_b+_off,0.22)
                _acc=0.0
                for _i in range(len(_pp)-1):
                    _a=_pp[_i]; _b=_pp[_i+1]; _sg=_b-_a; _L=float(np.linalg.norm(_sg))
                    if _L<1e-6: continue
                    _u=_sg/_L; _s=0.0
                    while _s<_L-0.3:
                        _ph=(_acc+_s)%8.0
                        if _ph<4.0:
                            _e=min(_s+(4.0-_ph),_L)
                            if _e-_s>0.5: _strip(_a+_u*_s,_a+_u*_e,0.22)
                            _s=_e+0.05
                        else:
                            _s+=min(8.0-_ph,_L-_s)
                    _acc+=_L
            # patches of repaired / broken tarmac, one every few segments
            pts=[m(a_,b_) for a_,b_ in nds]
            for i in range(0,len(pts)-1,2):
                if (i*29)%7>1: continue
                p=np.array(pts[i]); q=np.array(pts[i+1]); d=q-p
                if np.linalg.norm(d)<1e-6: continue
                u=d/np.linalg.norm(d); nrm=np.array([-u[1],u[0]])
                off=((i*17)%9-4)/4.0*(w*0.26)
                pw=1.2+((i*13)%5)*0.45
                # A repair patch is 10-15% darker than the asphalt around it, not 40%. At
                # 0.178 against asphalt 0.295 these read as near-black holes in the road,
                # which was the first thing the eye landed on in a driver's-seat frame.
                cc=(0.252+((i*7)%5)*0.006,0.247,0.240)
                a=p+u*np.linalg.norm(d)*0.2+nrm*off; b=p+u*min(np.linalg.norm(d)*0.75,np.linalg.norm(d)*0.2+2.4)+nrm*off
                hw=nrm*pw/2
                quad((a[0]+hw[0],a[1]+hw[1],z+0.006),(b[0]+hw[0],b[1]+hw[1],z+0.006),(b[0]-hw[0],b[1]-hw[1],z+0.006),(a[0]-hw[0],a[1]-hw[1],z+0.006),cc)
            # kerb line
            setL(1)
            setL(2)
            ribbon_off(nds,0.75,z+0.008,(0.395,0.365,0.315),-w*0.5+0.75,0.05,raw=True)
            ribbon_off(nds,0.75,z+0.008,(0.395,0.365,0.315), w*0.5-0.75,0.05,raw=True)
            setL(1)
            ribbon_off(nds,0.40,z+0.008,(0.47,0.44,0.38),-w*0.5+0.20,raw=True)
            # Footway joint grid. A pavement drawn as one flat ribbon is a colour, not a
            # surface: what says pavement at eye level is the joint rhythm. Transverse
            # joints every 1.6 m across the 2 m footway and one longitudinal joint down its
            # middle, all flat quads, about 3 triangles a metre of kerb.
            _JC=(0.422,0.399,0.348)
            # Clip to the frame first. The OSM ways run for kilometres outside the map and
            # the unclipped version of this loop cost 286,000 triangles for a footway that
            # is only a few kilometres long inside it. Same lesson as the railway prism.
            _ccj=LineString(_pp).intersection(BIG)
            _jparts=([_ccj] if _ccj.geom_type=='LineString' else list(getattr(_ccj,'geoms',[])))
            for _sd in (-1.0,1.0):
              for _jp in _jparts:
                _ppj=[np.array(q,float) for q in _jp.coords]
                _acc2=0.0
                for _i in range(len(_ppj)-1):
                    _a=_ppj[_i]; _b=_ppj[_i+1]; _sg=_b-_a; _LL=float(np.linalg.norm(_sg))
                    if _LL<1e-6: continue
                    _u2=_sg/_LL; _n2v=np.array([-_u2[1],_u2[0]])
                    _s=0.0
                    while _s<_LL-0.1:
                        _ph=(_acc2+_s)%4.8
                        _e=min(_s+(4.8-_ph),_LL)
                        _c=_a+_u2*_e+_n2v*_sd*(w*0.5+1.0)
                        # Transverse joints only where a player can see them: within 260 m
                        # of the reference camera and of the level crossing. They cost about
                        # 50 bytes a triangle and the whole network is far more footway than
                        # anyone drives. The longitudinal joint runs everywhere because it
                        # is one ribbon and does the work of breaking up the flat strip.
                        if min(math.hypot(_c[0]-959.2,_c[1]-967.6),
                               math.hypot(_c[0]-1000.0,_c[1]-1000.0))>260.0:
                            _s=_e+0.01; continue
                        _hw=_n2v*0.98
                        # A joint is a flat band 60 mm wide across the footway. The first
                        # version paired the two edge points at two heights, which is a
                        # vertical sliver with no width on plan: it rendered as a speck.
                        _d2=_u2*0.03
                        quad((_c[0]-_hw[0]-_d2[0],_c[1]-_hw[1]-_d2[1],0.029),
                             (_c[0]+_hw[0]-_d2[0],_c[1]+_hw[1]-_d2[1],0.029),
                             (_c[0]+_hw[0]+_d2[0],_c[1]+_hw[1]+_d2[1],0.029),
                             (_c[0]-_hw[0]+_d2[0],_c[1]-_hw[1]+_d2[1],0.029),_JC)
                        _s=_e+0.01
                    _acc2+=_LL
            for _sd in (-1.0,1.0):
                ribbon_off(nds,0.06,0.031,_JC,_sd*(w*0.5+1.0),raw=True)
            if False:
                for _i in range(len(_pp)-1):
                    _a=_pp[_i]; _b=_pp[_i+1]; _sg=_b-_a; _LL=float(np.linalg.norm(_sg))
                    if _LL<1e-6: continue
                    _u2=_sg/_LL; _n2v=np.array([-_u2[1],_u2[0]])
                    _s=0.0
                    while _s<_LL-0.1:
                        _ph=(_acc2+_s)%4.8
                        _e=min(_s+(4.8-_ph),_LL)
                        _c=_a+_u2*_e+_n2v*_sd*(w*0.5+1.0)
                        _hw=_n2v*0.98
                        quad((_c[0]-_hw[0],_c[1]-_hw[1],0.029),(_c[0]+_hw[0],_c[1]+_hw[1],0.029),
                             (_c[0]+_hw[0],_c[1]+_hw[1],0.030),(_c[0]-_hw[0],_c[1]-_hw[1],0.030),_JC)
                        _s=_e+0.01
                    _acc2+=_LL
                ribbon_off(nds,0.06,0.031,_JC,_sd*(w*0.5+1.0),raw=True)
            ribbon_off(nds,0.40,z+0.008,(0.47,0.44,0.38), w*0.5-0.20,raw=True)
    if rw=='rail' and len(nds)>3:
        setL(1); ribbon(nds,13.0,0.020,(0.575,0.535,0.455))
        # Ballast prism, not a painted band. A flat strip of ballast colour on the ground
        # reads as a stripe from the street; what makes a railway read as a railway is the
        # crowned top and the shoulders falling away from it, with the rails standing on it.
        # Clipped to the frame first, like every other ribbon here.
        setL(3)
        pts=[m(a_,b_) for a_,b_ in nds]
        cc=LineString(pts).intersection(BIG)
        _XC=(983.5,998.6)   # the level crossing at the end of the block street
        # A level crossing is not a ballast prism with a road underneath it. The deck is
        # flush with the road it interrupts, the rails sit IN the deck with their heads a
        # few centimetres proud, and the ballast shoulder ends at the road edge. Left as a
        # prism, the crown floats 25 cm over the tarmac and a car drops off the far lip.
        _xs=_xsec_poly()
        for part in ([cc] if cc.geom_type=='LineString' else list(getattr(cc,'geoms',[]))):
            p3=list(part.coords); rail_parts.append(p3)
            _rp=_dens([(float(a),float(b)) for a,b in p3],6.5)
            _rf=[_rp[0]]
            for _i in range(len(_rp)-1):
                _a=np.array(_rp[_i]); _b=np.array(_rp[_i+1]); _L=float(np.linalg.norm(_b-_a))
                _nr_=min(math.hypot(_a[0]-1000.0,_a[1]-1000.0),math.hypot(_b[0]-1000.0,_b[1]-1000.0))
                _n=int(max(1,round(_L/1.0))) if (_nr_<45.0 and _L>1.0) else 1
                for _k in range(1,_n+1): _rf.append(tuple(_a+(_b-_a)*(_k/_n)))
            _rp=_rf
            _lastz=None
            for _i in range(len(_rp)-1):
                _p=np.array(_rp[_i]); _q=np.array(_rp[_i+1]); _d=_q-_p
                if np.linalg.norm(_d)<1e-6:
                    continue
                _nr=np.array([-_d[1],_d[0]])/np.linalg.norm(_d)
                _tw=1.70; _bw=2.70
                _mid=(_p+_q)*0.5
                _onx=bool(_xs.contains(Point(float(_mid[0]),float(_mid[1]))))
                _a0=(_p[0]-_nr[0]*_tw,_p[1]-_nr[1]*_tw); _b0=(_q[0]-_nr[0]*_tw,_q[1]-_nr[1]*_tw)
                _a1=(_p[0]+_nr[0]*_tw,_p[1]+_nr[1]*_tw); _b1=(_q[0]+_nr[0]*_tw,_q[1]+_nr[1]*_tw)
                _zc=0.052 if _onx else 0.30
                setL(3)
                quad((_a0[0],_a0[1],_crown_z(*_a0)),(_b0[0],_b0[1],_crown_z(*_b0)),
                     (_b1[0],_b1[1],_crown_z(*_b1)),(_a1[0],_a1[1],_crown_z(*_a1)),
                     (0.415,0.392,0.352) if _onx else BAL)
                for _sg in (-1.0,1.0):
                    _i0=(_p[0]+_nr[0]*_tw*_sg,_p[1]+_nr[1]*_tw*_sg); _i1=(_q[0]+_nr[0]*_tw*_sg,_q[1]+_nr[1]*_tw*_sg)
                    if _crown_z(*_i0)<0.10 and _crown_z(*_i1)<0.10: continue
                    quad((_i0[0],_i0[1],_crown_z(*_i0)),(_i1[0],_i1[1],_crown_z(*_i1)),
                         (_q[0]+_nr[0]*_bw*_sg,_q[1]+_nr[1]*_bw*_sg,0.020),(_p[0]+_nr[0]*_bw*_sg,_p[1]+_nr[1]*_bw*_sg,0.020),
                         (BAL[0]*0.86,BAL[1]*0.84,BAL[2]*0.80))
                # The vertical ballast face that used to stand here is gone: the crown now
                # ramps into the deck, so there is no end to cap. Capping it was the lip.
                _lastz=_zc
                nrail+=1
                # sleepers where a player can see them, and never on the crossing deck
                if (not _onx) and _crown_z(float(_p[0]),float(_p[1]))>0.29 and math.hypot(_p[0]-_XC[0],_p[1]-_XC[1])<200.0:
                    _sl=float(np.linalg.norm(_d))
                    _n=int(max(1,_sl/0.65))
                    for _k in range(_n):
                        _f0=(_k+0.18)/_n; _f1=(_k+0.62)/_n
                        _a0=_p+_d*_f0; _a1=_p+_d*_f1
                        quad((_a0[0]-_nr[0]*_tw,_a0[1]-_nr[1]*_tw,0.305),(_a1[0]-_nr[0]*_tw,_a1[1]-_nr[1]*_tw,0.305),
                             (_a1[0]+_nr[0]*_tw,_a1[1]+_nr[1]*_tw,0.305),(_a0[0]+_nr[0]*_tw,_a0[1]+_nr[1]*_tw,0.305),
                             (0.335,0.300,0.262))
            setL(4)
            for off in (-0.72,0.72):
                for i in range(len(_rp)-1):
                    p=np.array(_rp[i]); q=np.array(_rp[i+1]); d=q-p
                    if np.linalg.norm(d)<1e-6: continue
                    nrm=np.array([-d[1],d[0]])/np.linalg.norm(d)*off
                    _mid=(p+q)*0.5
                    _onx=bool(_xs.contains(Point(float(_mid[0]),float(_mid[1]))))
                    _z0=_crown_z(float(p[0]+nrm[0]),float(p[1]+nrm[1]))
                    _z1=_crown_z(float(q[0]+nrm[0]),float(q[1]+nrm[1]))
                    _h0=0.033 if _onx else 0.033+0.117*min(1.0,(0.30-_z0)/0.248)
                    _h1=0.033 if _onx else 0.033+0.117*min(1.0,(0.30-_z1)/0.248)
                    quad((p[0]+nrm[0],p[1]+nrm[1],_z0),(q[0]+nrm[0],q[1]+nrm[1],_z1),
                         (q[0]+nrm[0],q[1]+nrm[1],_z1+_h1),(p[0]+nrm[0],p[1]+nrm[1],_z0+_h0),RAILC)
            setL(3)
from shapely.geometry import Polygon as _PG2
from shapely.ops import unary_union as _uu2
_holes=0
for _pts,_w,_z,_a,_b in _RSPEC:
    if len(_pts)<2: continue
    _exp=LineString(_pts).buffer(_w*0.5,join_style=1,cap_style=1)
    _cov=[]
    for _t in LAYERS.setdefault(2,[])[_a:_b]:
        try: _cov.append(_PG2([(_t[0][0],_t[0][1]),(_t[1][0],_t[1][1]),(_t[2][0],_t[2][1])]))
        except Exception: pass
    if not _cov: continue
    _cov=_uu2(_cov)
    _h=_exp.difference(_cov).buffer(-0.06)
    if _h.is_empty: continue
    _h=_h.intersection(BIG)
    if _h.is_empty: continue
    from shapely.ops import triangulate as _TR2
    setL(2)
    for _part in ([_h] if _h.geom_type=='Polygon' else list(getattr(_h,'geoms',[]))):
        for _tri in _TR2(_part):
            if not _part.contains(_tri.centroid): continue
            _cc=list(_tri.exterior.coords)[:3]
            LAYERS.setdefault(2,[]).append(((_cc[0][0],_cc[0][1],_z-0.002),(_cc[1][0],_cc[1][1],_z-0.002),(_cc[2][0],_cc[2][1],_z-0.002),ASPH)); _holes+=1
print("road gap patches",_holes,flush=True)
# ---- pavement and kerb face along every built way ------------------------------------
# The kerb strip is only emitted for ways of 7 m or more, so on the smaller streets the
# asphalt meets bare ground with no edge at all - which is what the tester drove into.
# Every way now gets a raised footway outside the kerb, with a vertical kerb face.
_PAVE=(0.550,0.538,0.507); _PKERB=(0.440,0.428,0.400)
_KRED=(0.52,0.18,0.16); _KWHITE=(0.660,0.645,0.600)
def _edge_face(pts,off,z0,z1,col,paint=False):
    for i in range(len(pts)-1):
        pp=np.array(pts[i]); qq=np.array(pts[i+1]); dd=qq-pp
        L=float(np.linalg.norm(dd))
        if L<1e-6: continue
        u=dd/L; nrm=np.array([-u[1],u[0]])*off
        if paint:
            # painted kerb: alternate red and white in roughly 6 m runs, the way a main
            # Cairo street is marked. Slight jitter per way so the runs do not line up.
            _n=max(1,int(round(L/8.0))); _ph=(int(abs(pts[i][0]*3.7+pts[i][1]*5.3)))%2
            for _k in range(_n):
                _t0=_k/_n; _t1=(_k+1)/_n
                a=pp+dd*_t0+nrm; b=pp+dd*_t1+nrm
                c=_KRED if (_k+_ph)%2==0 else _KWHITE
                quad((a[0],a[1],z0),(b[0],b[1],z0),(b[0],b[1],z1),(a[0],a[1],z1),c)
                # paint the kerb top too: a 15 cm band along the top of the kerb is what a
                # Cairo kerb looks like, and it ties the marking to the pavement edge so the
                # stripe stops reading as a line lying loose in the carriageway.
                _nu=np.array([-u[1],u[0]])*(1.0 if off>=0 else -1.0)*0.15
                # only where a player can see it: the top band is 15 cm of extra quad per
                # run and the map has 83 km of painted kerb, so gate it to the seen range.
                if min(math.hypot(a[0]-959.2,a[1]-967.6),math.hypot(a[0]-1000.0,a[1]-1000.0))<=260.0:
                    quad((a[0],a[1],z1),(b[0],b[1],z1),(b[0]+_nu[0],b[1]+_nu[1],z1),(a[0]+_nu[0],a[1]+_nu[1],z1),c)
            continue
        a=pp+nrm; b=qq+nrm
        quad((a[0],a[1],z0),(b[0],b[1],z0),(b[0],b[1],z1),(a[0],a[1],z1),col)
_npav=0;_kcut=0
for tags,nds in ways:
    if tags.get('highway') not in RW: continue
    pts=[m(a_,b_) for a_,b_ in nds]
    if len(pts)<2: continue
    w=RW[tags['highway']]
    cc=LineString(pts).intersection(BIG)
    for part in ([cc] if cc.geom_type=='LineString' else list(getattr(cc,'geoms',[]))):
        pl=list(part.coords)
        if len(pl)<2: continue
        # The carriageway a player sees is the UNION of every way's road ribbon, so a kerb
        # or footway that lands inside another way's tarmac reads as a red and white stripe
        # lying in the road - the duplicate-way problem the markings had, never applied to
        # the kerbs. Build the union of the other ways' tarmac once for this way, then trim
        # each side's kerb line against it, per segment.
        _cut=None
        if _RTREE_L is not None:
            _cur=LineString(pl)
            for _j in _RTREE_L.query(_cur.buffer(14.0)):
                _g,_w2=_RLINES[int(_j)]
                if _w2<6.0: continue
                if _g.buffer(0.05).contains(_cur): continue
                _b=_g.buffer(max(0.5,_w2*0.5-0.5))
                _cut=_b if _cut is None else _cut.union(_b)
        for sgn in (-1.0,1.0):
            _off=sgn*(w*0.5+0.02)
            _pj=1.0+(((int(abs(pl[0][0]*7.3+pl[0][1]*3.1)))%7)-3)*0.012
            _pave=(_PAVE[0]*_pj,_PAVE[1]*_pj,_PAVE[2]*_pj)
            for i in range(len(pl)-1):
                a=np.array(pl[i],float); b=np.array(pl[i+1],float)
                dd=b-a; L=float(np.linalg.norm(dd))
                if L<1e-6: continue
                u=dd/L; nrm=np.array([-u[1],u[0]])
                _ol=LineString([a+nrm*_off,b+nrm*_off])
                _pcs=[_ol]
                if _cut is not None:
                    _r=_ol.difference(_cut)
                    _pcs=([_r] if _r.geom_type=='LineString' else
                          [g for g in getattr(_r,'geoms',[]) if g.geom_type=='LineString'])
                _kcut+=len(_pcs)-1
                for _pc in _pcs:
                    _cl=[(x-nrm[0]*_off,y-nrm[1]*_off) for x,y in _pc.coords]
                    if len(_cl)<2: continue
                    setL(1)
                    ribbon_raw_off(_cl,2.2,0.145,_pave,sgn*(w*0.5+1.1),0.04,raw=True)
                    ribbon_raw_off(_cl,0.30,0.058,(0.150,0.146,0.140),sgn*(w*0.5-0.15),0.03,raw=True)
                    _edge_face(_cl,_off,0.055,0.145,_PKERB,paint=True)
        _npav+=1
print("pavement stretches after the corridor cut",_kcut,"over",_npav,"ways",flush=True)
# ---- crosswalks and stop lines at every junction ------------------------------------
# The reference video's streets read as real largely because of the paint: ladder crossings
# on every approach and a stop bar before them. Two ways that share a node are a junction,
# so the node itself tells us where to paint and which way each road runs.
from collections import defaultdict as _dd
_cn=_dd(int)
for _tags,_nds in ways:
    if _tags.get('highway') not in RW: continue
    for _q in _nds: _cn[_q]+=1
_WHITE=(0.90,0.89,0.85)
_nx=0
for _tags,_nds in ways:
    if _tags.get('highway') not in RW: continue
    _pts=[m(a_,b_) for a_,b_ in _nds]
    for _i in range(1,len(_nds)-1):
        if _cn[_nds[_i]]<2: continue
        _a=np.array(_pts[_i-1]); _b=np.array(_pts[_i+1]); _d=_b-_a
        _L=float(np.linalg.norm(_d))
        if _L<2.0: continue
        _u=_d/_L; _n=np.array([-_u[1],_u[0]]); _c=np.array(_pts[_i])
        _w=RW[_tags['highway']]*0.5
        setL(2)
        # ladder bars run ACROSS the carriageway and are spaced along the direction of
        # travel. (The first attempt put both edges on the same line, so every bar was a
        # degenerate quad and painted nothing.)
        for _k in range(6):
            _o=_c+_u*(3.2+_k*1.15)
            _a=_o-_n*(_w*0.92); _b=_o+_n*(_w*0.92)
            quad((_a[0]-_u[0]*0.28,_a[1]-_u[1]*0.28,0.097),(_b[0]-_u[0]*0.28,_b[1]-_u[1]*0.28,0.097),
                 (_b[0]+_u[0]*0.28,_b[1]+_u[1]*0.28,0.097),(_a[0]+_u[0]*0.28,_a[1]+_u[1]*0.28,0.097),_WHITE)
        _o=_c+_u*2.6
        _q0=_o+_n*_w; _q1=_o-_n*_w
        quad((_q0[0],_q0[1],0.098),(_q1[0],_q1[1],0.098),
             (_q1[0]-_u[0]*0.45,_q1[1]-_u[1]*0.45,0.098),(_q0[0]-_u[0]*0.45,_q0[1]-_u[1]*0.45,0.098),_WHITE)
        _nx+=1
print("crosswalk approaches",_nx,flush=True)
print("pavement pieces",_npav,flush=True)
print("road pieces",nroad,"rail pieces",nrail,flush=True)
road_parts=[]
for tags,nds in ways:
    if tags.get('highway') in RW:
        pts=[m(a_,b_) for a_,b_ in nds]
        if len(pts)<2: continue
        cc=LineString(pts).intersection(BIG)
        for part in ([cc] if cc.geom_type=='LineString' else list(getattr(cc,'geoms',[]))):
            road_parts.append(list(part.coords))
road_parts=[P for P in road_parts if len(P)>1]

try:
    _auto=json.load(open(D+'roofs_auto.json'))
except Exception:
    _auto=[]
# ---- storey module ----------------------------------------------------------------
# A facade tile stands for 3 m of height. A wall whose height is not a multiple of that
# stretches the tile to fit itself, so the tile's cornice band lands at a different world
# height on every building and the street reads as a sawtooth of misaligned mouldings.
# Rounding every building onto the 3 m module puts every cornice and every window row on
# one world grid. Nearest multiple, not floor, so the city does not lose height; floor of
# two storeys; and the change per building is recorded so the cost is a measured number.
_HIST_BEFORE=list(hs)
def _q3(h):
    q=round(float(h)/3.0)*3.0
    if q<3.0: q=3.0
    return q
if _os.environ.get('NOQ3','0')!='1':
    hs=[_q3(h) for h in hs]
_dh=[abs(float(a)-float(b)) for a,b in zip(_HIST_BEFORE,hs)]
if _dh:
    print('height module: %d buildings, max change %.2f m, mean %.2f m, unchanged %d' % (
        len(_dh), max(_dh), sum(_dh)/len(_dh), sum(1 for d in _dh if d<0.005)), flush=True)
_medh=float(np.median(hs)) if len(hs) else 7.0
polys=list(polys); hs=list(hs)
n_add=0
for _P in _auto:
    if len(_P)<3: continue
    polys.append([(q[0],q[1]) for q in _P]); hs.append(_medh); n_add+=1
print("imagery-extracted roofs added",n_add,"at filled height",round(_medh,2),flush=True)
WALL=(0.80,0.755,0.66); ROOF=(0.90,0.885,0.85); PARA=(0.96,0.95,0.92)
setL(7)
_CX,_CY=m(30.47593,32.32099)
_EXCL=float(__import__('os').environ.get('CROSS_EXCL','130'))
_nskip=0
from PIL import Image as _IM2
_t2=np.asarray(_IM2.open(D+'tile_small.jpg').convert('RGB'),dtype=np.float32)/255.0
def _samp(x,y):
    c=int(min(999,max(0,x/Wm*1000))); r=int(min(999,max(0,1000-y/Hm*1000)))
    return np.clip(_t2[r,c]*1.15+0.05,0,1)
def _roofcol(p):
    xs=[q[0] for q in p]; ys=[q[1] for q in p]
    return tuple(np.round(_samp(sum(xs)/len(xs),sum(ys)/len(ys)),3))
_drawn=[]
for pts,h in zip(polys,hs):
    p=[(q[0],q[1]) for q in pts]
    if len(p)>3 and p[0]==p[-1]: p=p[:-1]
    if len(p)<3: continue
    _px=sum(q[0] for q in p)/len(p); _py=sum(q[1] for q in p)/len(p)
    if _EXCL>0 and math.hypot(_px-_CX,_py-_CY)<_EXCL:
        _nskip+=1; continue
    _drawn.append((list(p),float(h)))
    _rc=_roofcol(p)
    _wc=tuple(np.round(np.array(_rc)*0.88,3))
    # One flat quad per wall makes a distant massing block read as a pale slab with no
    # floors, which is the blank rectangle at the end of every street view. Cut the wall
    # into storeys with a slightly darker plinth: at 150 m that reads as a building.
    # Storeys on the 3 m facade module, not on 3.35: a wall whose storeys are not the
    # module stretches the shopfront tile to a height it was not drawn for, and the tile's
    # cornice then lands at a different world height on every building.
    _nb=max(1,int(round(float(h)/3.0)))
    for i in range(len(p)):
        a1=p[i]; b1=p[(i+1)%len(p)]
        for _k in range(_nb):
            _z0=float(h)*_k/_nb; _z1=float(h)*(_k+1)/_nb
            _sh=0.80 if _k==0 else (1.0 if _k%2==0 else 0.93)
            _c2=tuple(min(1.0,max(0.0,float(c)*_sh)) for c in _wc)
            quad((a1[0],a1[1],_z0),(b1[0],b1[1],_z0),(b1[0],b1[1],_z1),(a1[0],a1[1],_z1),_c2)
    poly_tris(p,h,_rc)
    for i in range(len(p)):
        a1=p[i]; b1=p[(i+1)%len(p)]
        quad((a1[0],a1[1],h),(b1[0],b1[1],h),(b1[0],b1[1],h+0.6),(a1[0],a1[1],h+0.6),PARA)
print('detailed-zone buildings skipped',_nskip,flush=True)
json.dump([{"ring":[[round(float(q[0]),3),round(float(q[1]),3)] for q in pp],"h":round(hh,3)} for pp,hh in _drawn],
          open(D+'buildings_fx.json','w'))
print('footprints written',len(_drawn),flush=True)
BANK=(0.70,0.65,0.55); WATER=(0.20,0.44,0.55); zb=-2.4
setL(5)   # water paints over the ground, which is now drawn everywhere
_ROADBUF=[]
for _P in road_parts:
    try: _ROADBUF.append(LineString(_P).buffer(9.0))
    except Exception: pass
def _onroad(x,y):
    _pt=_PG_PT(x,y)
    return any(g.contains(_pt) for g in _ROADBUF)
_nwat_drop=0
for _x,_y in WCELLS:
    if _onroad(_x,_y): _nwat_drop+=1; continue
    if _near_canal_w(_x,_y): _nwat_drop+=1; continue
    _h=WCS/2.0
    quad((_x-_h,_y-_h,zb),(_x+_h,_y-_h,zb),(_x+_h,_y+_h,zb),(_x-_h,_y+_h,zb),WATER)
    quad((_x-_h,_y-_h,zb),(_x+_h,_y-_h,zb),(_x+_h,_y-_h,-0.1),(_x-_h,_y-_h,-0.1),BANK)
    quad((_x-_h,_y+_h,zb),(_x+_h,_y+_h,zb),(_x+_h,_y+_h,-0.1),(_x-_h,_y+_h,-0.1),BANK)
setL(5)
from shapely.ops import triangulate as _tri
def fill_poly(poly,z,c):
    parts=[poly] if poly.geom_type=='Polygon' else list(poly.geoms)
    n=0
    for part in parts:
        for tri in _tri(part):
            if not part.contains(tri.centroid): continue
            cc=[(q_[0],q_[1]) for q_ in list(tri.exterior.coords)[:3]]
            quad((cc[0][0],cc[0][1],z),(cc[1][0],cc[1][1],z),(cc[2][0],cc[2][1],z),(cc[2][0],cc[2][1],z),c)
            n+=1
    return n
nwat=0
print("water tris",nwat,"cells dropped on road",_nwat_drop,flush=True)
setL(7)
bx,by=m(30.47610,32.32144)
brg=math.radians(47.6); ux,uy=math.sin(brg),math.cos(brg); qx,qy=-uy,ux
Lb=34.0; Wd=12.0
def corner(s,tt): return (bx+ux*s+qx*tt, by+uy*s+qy*tt)
c1=corner(-Lb/2,-Wd/2); c2=corner(Lb/2,-Wd/2); c3=corner(Lb/2,Wd/2); c4=corner(-Lb/2,Wd/2)
quad((c1[0],c1[1],0.95),(c2[0],c2[1],0.95),(c3[0],c3[1],0.95),(c4[0],c4[1],0.95),ASPH)
for sgn in (-1,1):
    a1=corner(-Lb/2,sgn*Wd/2); b1=corner(Lb/2,sgn*Wd/2)
    a2=corner(-Lb/2,sgn*(Wd/2-0.35)); b2=corner(Lb/2,sgn*(Wd/2-0.35))
    quad((a1[0],a1[1],0.95),(b1[0],b1[1],0.95),(b1[0],b1[1],1.75),(a1[0],a1[1],1.75),PARA)
    quad((a2[0],a2[1],0.95),(b2[0],b2[1],0.95),(b2[0],b2[1],1.75),(a2[0],a2[1],1.75),PARA)
    quad((a1[0],a1[1],1.75),(b1[0],b1[1],1.75),(b2[0],b2[1],1.75),(a2[0],a2[1],1.75),PARA)
quad((c1[0],c1[1],0.95),(c2[0],c2[1],0.95),(c2[0],c2[1],0.75),(c1[0],c1[1],0.75),(0.55,0.53,0.50))
def box(cx,cy,w,d,h,z0,c,rot=0.0):
    ca,sa=math.cos(rot),math.sin(rot)
    def P(a_,b_): return (cx+a_*ca-b_*sa, cy+a_*sa+b_*ca)
    q=[P(-w/2,-d/2),P(w/2,-d/2),P(w/2,d/2),P(-w/2,d/2)]
    for i in range(4):
        a1=q[i]; b1=q[(i+1)%4]
        quad((a1[0],a1[1],z0),(b1[0],b1[1],z0),(b1[0],b1[1],z0+h),(a1[0],a1[1],z0+h),c)
    poly_tris(q,z0+h,c)
cx_,cy_=m(30.47593,32.32099)
# keeper's hut placed beside the road inside the crossing block below
# ---------- level crossing: deck, sleepers, booms, crossbuck ----------
_rr=min(rail_parts,key=lambda P: min(math.hypot(x-cx_,y-cy_) for x,y in P))
_j=min(range(len(_rr)),key=lambda i: math.hypot(_rr[i][0]-cx_,_rr[i][1]-cy_))
_a2=np.array(_rr[max(0,_j-4)]); _b2=np.array(_rr[min(len(_rr)-1,_j+4)])
_td=_b2-_a2; _td/=np.linalg.norm(_td); _tn=np.array([-_td[1],_td[0]])
# the road at the crossing is the one that passes the crossing point and is NOT parallel to the track
_bestroad=None
for _P in road_parts:
    _dmin=min(math.hypot(x-cx_,y-cy_) for x,y in _P)
    if _dmin>9.0: continue
    _k=min(range(len(_P)),key=lambda i: math.hypot(_P[i][0]-cx_,_P[i][1]-cy_))
    _a=np.array(_P[max(0,_k-3)]); _b=np.array(_P[min(len(_P)-1,_k+3)])
    _v=_b-_a
    if np.linalg.norm(_v)<1e-6: continue
    _v/=np.linalg.norm(_v)
    _cross=abs(_v[0]*_td[1]-_v[1]*_td[0])
    _sc=_cross-0.05*_dmin
    if _bestroad is None or _sc>_bestroad[0]: _bestroad=(_sc,_v,_dmin,_cross)
_rd=_bestroad[1]; _rn=np.array([-_rd[1],_rd[0]])
print("road at crossing: dir",np.round(_rd,3),"offset %.1f m"%_bestroad[2],"crossing angle %.0f deg"%(math.degrees(math.asin(min(1,_bestroad[3])))),flush=True)
_C=np.array([cx_,cy_])
print("crossing: road dir",np.round(_rd,3),"rail dir",np.round(_td,3),flush=True)
def _PD(s_,t_): return _C+_rd*s_+_rn*t_      # road frame: s along road, t across it
def _PR(s_,t_): return _C+_td*s_+_tn*t_      # rail frame: s along track, t across it
DARKC=(0.30,0.29,0.28); WHITE=(0.80,0.785,0.745); REDB=(0.78,0.13,0.13); STEEL=(0.60,0.60,0.61)
# THE CARRIAGEWAY AT THE CROSSING, MEASURED, NOT ASSUMED. Everything at this crossing that
# has to span the road - the deck and the barrier arms - is derived from this number. A fixed
# arm length is right by luck on a 12 m road and wrong on the next one; the yard wall and the
# prop coordinates both went stale that way.
try:
    _probe=LineString([tuple(_C-_rn*60.0),tuple(_C+_rn*60.0)]).intersection(_xsec_poly())
    _CW=max((float(g.length) for g in (getattr(_probe,'geoms',[_probe]))), default=12.0)
except Exception:
    _CW=12.0
_CW=max(6.0,min(30.0,_CW))
print("carriageway at the crossing %.2f m"%_CW,flush=True)
_HW=_CW*0.5
# deck over the rails: spans the track, as wide as the carriageway
_dq=[_PD(-6.0,-_HW),_PD(-6.0,_HW),_PD(6.0,_HW),_PD(6.0,-_HW)]
for _k in range(4):
    _p0=_dq[_k]; _p1=_dq[(_k+1)%4]
    quad((_p0[0],_p0[1],0.295),(_p1[0],_p1[1],0.295),(_p1[0],_p1[1],0.345),(_p0[0],_p0[1],0.345),DARKC)
# sleepers along the track either side of the road
for _s in np.arange(-22.0,22.01,0.72):
    if abs(_s)<6.2: continue
    _p0=_PR(_s,-1.40); _p1=_PR(_s,1.40)
    quad((_p0[0],_p0[1],0.235),(_p1[0],_p1[1],0.235),(_p1[0],_p1[1],0.285),(_p0[0],_p0[1],0.285),(0.33,0.29,0.25))
setL(4)   # crossing furniture
_mast0=len(LAYERS.setdefault(4,[]))
# Barrier posts on the roadside before the track, with booms that reach across the road.
# The first version was a 6.8 m arm 0.17 m thick that stopped in mid-air: at 1.70 m eye
# height and 30 m it collapsed into a red line with a white tip, which is the "orphan
# paint" a reader sees on the tarmac. A boom has to be thick enough to read from the side,
# long enough to reach the far side, and it needs a counterweight at the pivot and a rest
# post at the far end, because those are what say "barrier" and not "stripe".
for _sgn in (1,-1):
    _post=_PD(_sgn*8.5,_sgn*6.6)
    box(_post[0],_post[1],0.26,0.26,1.72,0.0,STEEL)
    box(_post[0],_post[1],0.40,0.40,0.10,1.62,(0.44,0.43,0.42))
    # counterweight arm on the far side of the pivot
    _POSTB=_HW+0.6; _TIPB=-(_HW+0.05); _BL=_POSTB-_TIPB
    _BN=max(2,int(round(_BL/1.15))); _BSEG=_BL/_BN
    _cw=_PD(_sgn*8.5,_sgn*(_POSTB+0.75))
    _wa=_rd*0.10
    for _zz in (0.98,1.20):
        _p0=_post+_wa; _p1=_cw+_wa; _p2=_cw-_wa; _p3=_post-_wa
        quad((_p0[0],_p0[1],_zz),(_p1[0],_p1[1],_zz),(_p2[0],_p2[1],_zz),(_p3[0],_p3[1],_zz),(0.30,0.29,0.28))
    box(_cw[0],_cw[1],0.34,0.30,0.34,0.92,(0.24,0.23,0.22))
    # the boom itself: segments sized so the arm lands exactly on the far kerb
    for _k in range(_BN):
        _c0=_PD(_sgn*8.5,_sgn*(_POSTB-_BSEG*_k))
        _c1=_PD(_sgn*8.5,_sgn*(_POSTB-_BSEG*(_k+1)))
        _w=_rd*0.13
        _col=REDB if _k%2==0 else WHITE
        _a3=_c0+_w; _b3=_c1+_w; _c3=_c1-_w; _d3=_c0-_w
        quad((_a3[0],_a3[1],0.98),(_b3[0],_b3[1],0.98),(_b3[0],_b3[1],1.23),(_a3[0],_a3[1],1.23),_col)
        quad((_c3[0],_c3[1],0.98),(_d3[0],_d3[1],0.98),(_d3[0],_d3[1],1.23),(_c3[0],_c3[1],1.23),_col)
        quad((_a3[0],_a3[1],1.23),(_b3[0],_b3[1],1.23),(_c3[0],_c3[1],1.23),(_d3[0],_d3[1],1.23),_col)
        quad((_a3[0],_a3[1],0.98),(_b3[0],_b3[1],0.98),(_c3[0],_c3[1],0.98),(_d3[0],_d3[1],0.98),(0.34,0.33,0.32))
    # rest post at the far end, so the boom lands on something
    _rp=_PD(_sgn*8.5,_sgn*_TIPB)
    box(_rp[0],_rp[1],0.20,0.20,1.24,0.0,(0.46,0.45,0.44))
    box(_rp[0],_rp[1],0.30,0.30,0.08,1.24,(0.30,0.29,0.28))
# signal masts. A boom lying at a metre does not read as a railway from 40 m; a mast
# standing above the road profile with a dark housing and two lit lenses does, and it
# reads in silhouette against the sky, which is what works at distance and at speed.
_MASTS=[]
for _sgn in (1,-1):
    _sp=_PD(_sgn*11.5,_sgn*7.4)
    _MASTS.append((float(_sp[0]),float(_sp[1])))
    box(_sp[0],_sp[1],0.20,0.20,3.40,0.0,STEEL)
    _fx=_sp[0]-_sgn*_rn[0]*0.12; _fy=_sp[1]-_sgn*_rn[1]*0.12
    _ux=_rn[0]*0.32; _uy=_rn[1]*0.32
    # dark housing, then a lens proud of it so neither z-fights the pole
    quad((_fx-_ux,_fy-_uy,2.54),(_fx+_ux,_fy+_uy,2.54),(_fx+_ux,_fy+_uy,3.24),(_fx-_ux,_fy-_uy,3.24),DARKC)
    _gx=_fx-_sgn*_rn[0]*0.03; _gy=_fy-_sgn*_rn[1]*0.03
    for _k,_zc in ((0,3.02),(1,2.74)):
        _col=(0.92,0.14,0.11) if _k==0 else (0.94,0.66,0.10)
        _p0x=_gx-_ux*0.66; _p0y=_gy-_uy*0.66; _p1x=_gx+_ux*0.66; _p1y=_gy+_uy*0.66
        quad((_p0x,_p0y,_zc-0.10),(_p1x,_p1y,_zc-0.10),(_p1x,_p1y,_zc+0.10),(_p0x,_p0y,_zc+0.10),_col)
    # a cross-arm above the head, so the mast has a silhouette and not just a stick
    _ax=_rn[0]*0.85; _ay=_rn[1]*0.85
    quad((_fx-_ax,_fy-_ay,3.34),(_fx+_ax,_fy+_ay,3.34),(_fx+_ax,_fy+_ay,3.42),(_fx-_ax,_fy-_ay,3.42),STEEL)
_mastn=len(LAYERS.setdefault(4,[]))-_mast0
print('signal masts: %d triangles in layer 4'%_mastn,flush=True)
if _mastn<=0:
    raise SystemExit('signal masts drew nothing into layer 4: the layer was wrong')
setL(6)   # street props keep their own vertex colour: layer 7 is atlas-textured facades
# centre line on the big road, dashed
_dash=_rd*3.0; _gap=_rd*3.0
for _s0 in np.arange(-60.0,60.0,6.0):
    _p0=_PD(_s0,0.0); _p1=_PD(_s0+3.0,0.0)
    _n2=_rn*0.09
    quad((_p0[0]+_n2[0],_p0[1]+_n2[1],0.075),(_p1[0]+_n2[0],_p1[1]+_n2[1],0.075),
         (_p1[0]-_n2[0],_p1[1]-_n2[1],0.075),(_p0[0]-_n2[0],_p0[1]-_n2[1],0.075),(0.88,0.86,0.80))
# vehicles waiting at the barrier and two people - placed, not traced
_rot=math.atan2(_rd[1],_rd[0])
GLASS=(0.075,0.085,0.10); TYRE=(0.09,0.09,0.10)
HEADL=(0.92,0.90,0.82); TAILL=(0.62,0.09,0.08)
# parked cars are mostly dark on this street: a pale body at 35 m reads as a low shed
CARCOLS={'red':(0.42,0.11,0.10),'grey':(0.34,0.35,0.36),'blue':(0.13,0.17,0.28),
         'black':(0.10,0.10,0.11),'green':(0.14,0.20,0.15),'white':(0.78,0.77,0.74),
         'silver':(0.46,0.48,0.51),'maroon':(0.30,0.10,0.10)}
PROPS_OUT=[]
# NOTHING BUT CROSSING FURNITURE MAY STAND ON THE TRACK. Two props were placed within
# 2.7 m of the railway centreline, one of them 0.77 m from it, because their spots were
# written for a street and the crossing moved under them. A prop is skipped if it falls
# inside the ballast ribbon, so the number cannot go stale again.
_RAIL_LS=[LineString(p) for p in rail_parts if len(p)>1]
def _on_rail(x,y,pad=6.5):
    from shapely.geometry import Point as _Pt
    _p=_Pt(float(x),float(y))
    for _l in _RAIL_LS:
        if _l.distance(_p)<pad: return True
    return False
def _plog(cx,cy,w,l,rot,h,kind):
    _ca,_sa=math.cos(rot),math.sin(rot); _rr=[]
    for _ux,_uy in ((-1,-1),(1,-1),(1,1),(-1,1)):
        _rr.append([round(float(cx+(_ux*l*0.5)*_ca-(_uy*w*0.5)*_sa),3),
                    round(float(cy+(_ux*l*0.5)*_sa+(_uy*w*0.5)*_ca),3)])
    PROPS_OUT.append({'ring':_rr,'h':round(float(h),2),'kind':kind})
def _wheel(px,py,rot,r=0.31,w=0.22,col=TYRE,rim=(0.44,0.45,0.47)):
    """16-sided tyre with a lighter rim disc inset in both faces. One black polygon reads
    as a block at every distance; a face with a centre reads as a wheel."""
    u=np.array([math.cos(rot),math.sin(rot)]); v=np.array([-u[1],u[0]])
    n=16
    def pt(k,voff,rad):
        a=2*math.pi*k/n
        return (px+u[0]*rad*math.cos(a)+v[0]*voff,
                py+u[1]*rad*math.cos(a)+v[1]*voff,
                r+rad*math.sin(a))
    for sgn in (1,-1):
        c=(px+v[0]*w*0.5*sgn, py+v[1]*w*0.5*sgn, r)
        for k in range(n):
            a0=pt(k,w*0.5*sgn,r); a1=pt(k+1,w*0.5*sgn,r)
            quad(c,a0,a1,c,col)
    for k in range(n):
        a0=pt(k,w*0.5,r); a1=pt(k+1,w*0.5,r); b0=pt(k,-w*0.5,r); b1=pt(k+1,-w*0.5,r)
        quad(a0,a1,b1,b0,col)
    for sgn in (1,-1):
        c=(px+v[0]*(w*0.5-0.035)*sgn, py+v[1]*(w*0.5-0.035)*sgn, r)
        for k in range(n):
            a0=pt(k,(w*0.5-0.035)*sgn,r*0.58); a1=pt(k+1,(w*0.5-0.035)*sgn,r*0.58)
            quad(c,a0,a1,c,rim)

def _car(cx,cy,rot,col,L=4.4,W=1.85,van=False):
    _ca,_sa=math.cos(rot),math.sin(rot)
    _rr=[]
    for _ux,_uy in ((-1,-1),(1,-1),(1,1),(-1,1)):
        _x=cx+(_ux*L*0.5)*_ca-(_uy*W*0.5)*_sa
        _y=cy+(_ux*L*0.5)*_sa+(_uy*W*0.5)*_ca
        _rr.append([round(float(_x),3),round(float(_y),3)])
    PROPS_OUT.append({'ring':_rr,'h':1.52 if not van else 2.06,'kind':'vehicle'})
    dark=(col[0]*0.55,col[1]*0.55,col[2]*0.55)
    roof=(col[0]*0.78,col[1]*0.78,col[2]*0.78)
    if van:
        z0=0.34
        # box() takes (along, across). Passing (W, L) built the body 4.9 m wide and 1.9 m
        # long, rotated across the car: the grey slab the lamps were hanging off.
        box(cx,cy,L*0.98,W*0.98,0.16,z0,dark,rot=rot)                    # sill band
        box(cx,cy,L,W,1.10,z0+0.16,col,rot=rot)                          # body
        box(cx,cy,L*0.99,W*1.005,0.34,z0+0.16+1.10-0.30,GLASS,rot=rot)   # cab glass, wraps
        box(cx,cy,L*0.97,W*0.99,0.08,z0+0.16+1.10,roof,rot=rot)          # flat roof
        ztop=z0+0.16+1.10
    else:
        _u=np.array([math.cos(rot),math.sin(rot)]); _v=np.array([-_u[1],_u[0]])
        def _P(a,b,z):
            _p=np.array([cx,cy])+_u*a+_v*b
            return (float(_p[0]),float(_p[1]),float(z))
        # A sedan read the way a player reads one: waistline at 0.86 m, bonnet and boot as
        # separate planes below the roof, a greenhouse set inboard and narrower at the roof
        # than at its base, arches cut into the side with the wheel inside them, and
        # overhangs of 0.85 m front and 0.95 m rear on a 4.6 m car.
        _sc=L/4.6
        _axf=-(L*0.5-0.85*_sc); _axr=L*0.5-0.95*_sc
        _SILL=0.30; _AR=0.45*_sc; _ATOP=0.72
        _BP=[(-2.30*_sc,0.52,0.66),(-2.18*_sc,0.72,0.74),(-1.96*_sc,0.86,0.80),
             (-1.20*_sc,0.905,0.84),(0.0,0.925,0.86),(1.20*_sc,0.905,0.84),
             (1.96*_sc,0.86,0.80),(2.18*_sc,0.72,0.74),(2.30*_sc,0.52,0.66)]
        def _bprof(a):
            if a<=_BP[0][0]: return _BP[0][1],_BP[0][2]
            if a>=_BP[-1][0]: return _BP[-1][1],_BP[-1][2]
            for _i in range(len(_BP)-1):
                a0,h0,t0=_BP[_i]; a1,h1,t1=_BP[_i+1]
                if a0<=a<=a1:
                    ss=(a-a0)/(a1-a0)
                    return h0+(h1-h0)*ss, t0+(t1-t0)*ss
            return _BP[-1][1],_BP[-1][2]
        def _zbot(a):
            b=_SILL
            for ax in (_axf,_axr):
                d=abs(a-ax)
                if d<_AR:
                    b=max(b,_SILL+(_ATOP-_SILL)*math.sqrt(max(0.0,1.0-(d/_AR)**2)))
            return b
        _A=set([round(_BP[i][0],3) for i in range(len(_BP))])
        for ax in (_axf,_axr):
            for k in range(-8,9):
                _A.add(round(ax+_AR*k/8.0,3))
        _A=sorted(_A)
        box(cx,cy,L*0.93,W*0.86,0.30,0.02,dark,rot=rot)      # underbody
        for _sgn in (1,-1):
            for _i in range(len(_A)-1):
                a0,a1=_A[_i],_A[_i+1]
                h0,t0=_bprof(a0); h1,t1=_bprof(a1)
                quad(_P(a0,_sgn*h0,_zbot(a0)),_P(a1,_sgn*h1,_zbot(a1)),
                     _P(a1,_sgn*h1,t1),_P(a0,_sgn*h0,t0),col)
            for ax in (_axf,_axr):
                for _i in range(8):
                    a0=ax-_AR+2*_AR*_i/8.0; a1=ax-_AR+2*_AR*(_i+1)/8.0
                    h0,_x=_bprof(a0); h1,_y=_bprof(a1)
                    quad(_P(a0,_sgn*h0*0.86,0.02),_P(a1,_sgn*h1*0.86,0.02),
                         _P(a1,_sgn*h1*0.86,_zbot(a1)),_P(a0,_sgn*h0*0.86,_zbot(a0)),dark)
        for _i in range(len(_A)-1):
            a0,a1=_A[_i],_A[_i+1]
            h0,t0=_bprof(a0); h1,t1=_bprof(a1)
            quad(_P(a0,-h0,t0),_P(a0,h0,t0),_P(a1,h1,t1),_P(a1,-h1,t1),col)
            quad(_P(a0,-h0,_SILL),_P(a1,-h1,_SILL),_P(a1,h1,_SILL),_P(a0,h0,_SILL),dark)
        for _a,_sgn in ((_A[0],1),(_A[-1],-1)):
            _h,_t=_bprof(_a)
            quad(_P(_a,-_h,_SILL),_P(_a,_h,_SILL),_P(_a,_h,_t),_P(_a,-_h,_t),col)
        # greenhouse: base 0.80 half width, roof 0.72, so the roof is visibly smaller
        _G=[(-0.60*_sc,0.80,0.86),(-0.28*_sc,0.72,1.40),(0.44*_sc,0.72,1.40),(0.76*_sc,0.80,0.86)]
        for _i in range(len(_G)-1):
            _a0,_h0,_z0=_G[_i]; _a1,_h1,_z1=_G[_i+1]
            for _sgn in (1,-1):
                quad(_P(_a0,_sgn*_h0,0.88),_P(_a1,_sgn*_h1,0.88),
                     _P(_a1,_sgn*_h1,_z1-0.04),_P(_a0,_sgn*_h0,_z0-0.04),GLASS)
            quad(_P(_a0,-_h0,_z0-0.04),_P(_a0,_h0,_z0-0.04),
                 _P(_a1,_h1,_z1-0.04),_P(_a1,-_h1,_z1-0.04),GLASS)
            quad(_P(_a0,-_h0,0.88),_P(_a1,-_h1,0.88),_P(_a1,_h1,0.88),_P(_a0,_h0,0.88),dark)
        for _a,_h,_z in (_G[0],_G[-1]):
            quad(_P(_a,-_h,0.86),_P(_a,_h,0.86),_P(_a,_h,_z),_P(_a,-_h,_z),col)
        box(cx,cy,0.72*_sc,1.42,0.07,1.33,roof,rot=rot)       # roof panel, capping the glass
        ztop=1.46
    u=np.array([math.cos(rot),math.sin(rot)]); v=np.array([-u[1],u[0]])
    _sc2=(L/4.6) if not van else 1.0
    _axles=((-L*0.32,L*0.32) if van
            else (-(L*0.5-0.85*_sc2), L*0.5-0.95*_sc2))
    for sa in _axles:
        for sb in (-1,1):
            wp=np.array([cx,cy])+u*sa+v*((W*0.5-0.145)*sb)   # wheel face inside the flank
            _wheel(wp[0],wp[1],rot,0.33 if van else 0.30,0.22)
    zl=(ztop-0.62) if van else 0.56   # on the body end face, below the bonnet line
    for _sf in (1,-1):
        wp=np.array([cx,cy])+u*((L*0.5-0.015)*_sf)
        box(wp[0],wp[1],0.03,W*(0.44 if van else 0.30),0.11 if van else 0.15,zl,(HEADL if _sf>0 else TAILL),rot=rot)

_CARROADS=None
def _in_road(x,y):
    """A parked car has no land portion to keep: if its centre is on a carriageway it is
    not parked, it is standing in the road, so it is skipped rather than clipped."""
    global _CARROADS
    if _CARROADS is None:
        from shapely.ops import unary_union as _uu5
        _ps=[]
        for _tg,_nd in ways:
            if _tg.get('highway') in RW and len(_nd)>1:
                try: _ps.append(LineString([m(a_,b_) for a_,b_ in _nd]).buffer(RW[_tg['highway']]*0.5,join_style=1,cap_style=1))
                except Exception: pass
        _CARROADS=_uu5(_ps) if _ps else Polygon()
    return _CARROADS.contains(Point(float(x),float(y)))

_NOPROPS=_os.environ.get('NO_PROPS')=='1'
if not _NOPROPS:
    # white van removed: one instance of the weakest model, parked at the first thing a
    # player walks up to near spawn. Revert this line to put it back.
    # _vp=_PD(-14.0,-5.5); _car(_vp[0],_vp[1],_rot,CARCOLS['white'],L=4.9,van=True)
    _vc=_PD(-23.0,-5.5)
    if not _on_rail(_vc[0],_vc[1]): _car(_vc[0],_vc[1],_rot,CARCOLS['blue'])
    _vt=_PD(14.0,5.2)
    if not _on_rail(_vt[0],_vt[1]) and not _in_road(_vt[0],_vt[1]): _car(_vt[0],_vt[1],_rot+math.pi,CARCOLS['red'])
for _o,_t2 in ((-7.5,-6.6),(7.9,6.6)):
    _fp=_PD(_o,_t2); box(_fp[0],_fp[1],0.44,0.40,1.72,0.02,(0.22,0.24,0.30),rot=_rot)
    _plog(_fp[0],_fp[1],0.44,0.40,_rot,1.74,'barrier_post')
# ---- street life: poles and wires, palms, walls, shopfronts, kiosk, parked cars, people ----
setL(6)
POLE=(0.33,0.31,0.28); WIRE=(0.13,0.13,0.14); LEAF=(0.20,0.34,0.16); LEAF2=(0.26,0.40,0.19)
TRUNK=(0.30,0.26,0.20); WALL=(0.72,0.68,0.60); CAP=(0.52,0.40,0.28)
def _pole(x,y,h=8.0):
    box(x,y,0.22,0.22,h,0.0,POLE,rot=_rot)
    box(x,y,0.13,1.5,0.13,h-0.5,POLE,rot=_rot)
    return np.array([x,y,h-0.15])
def _wire(a,b,sag=1.0,n=6):
    for k in range(n):
        t0=k/n; t1=(k+1)/n
        p0=a+(b-a)*t0; p1=a+(b-a)*t1
        p0=np.array([p0[0],p0[1],p0[2]-sag*4*t0*(1-t0)])
        p1=np.array([p1[0],p1[1],p1[2]-sag*4*t1*(1-t1)])
        for dz in (0.0,-0.10):
            quad((p0[0],p0[1],p0[2]+dz),(p1[0],p1[1],p1[2]+dz),(p1[0],p1[1],p1[2]+dz+0.055),(p0[0],p0[1],p0[2]+dz+0.055),WIRE)
def _frond(cx,cy,cz,a,L,drop,col,segs=3,wmid=0.26):
    """One leaf as a curved, tapering strip of quads instead of a single flat triangle.

    A three-metre triangle of flat green hanging in the air is a sail, not a frond: from the
    street it reads as a giant plane. Segments that arc downward and taper to a point read
    as foliage at the distance the player sees them.
    """
    ux,uy=math.cos(a),math.sin(a)
    sx,sy=-uy,ux
    cx0,cy0,cz0=cx,cy,cz
    hw0=0.06
    for i in range(1,segs+1):
        s=i/float(segs)
        dist=L*s
        z=cz-drop*(s**1.7)
        nx=cx+ux*dist; ny=cy+uy*dist
        hw=wmid*math.sin(math.pi*min(0.92,s*0.9)) if i<segs else 0.03
        quad((cx0+sx*hw0,cy0+sy*hw0,cz0),(nx+sx*hw,ny+sy*hw,z),
             (nx-sx*hw,ny-sy*hw,z),(cx0-sx*hw0,cy0-sy*hw0,cz0),col)
        cx0,cy0,cz0=nx,ny,z
        hw0=hw


def _palm(x,y,h=7.5):
    box(x,y,0.34,0.34,h-0.25,0.0,TRUNK,rot=0.0)
    box(x,y,0.52,0.52,0.34,h-0.30,TRUNK,rot=0.0)
    for k in range(9):
        a=k*2*math.pi/9+0.3
        L=2.2+0.35*((k*3)%3)
        _frond(x,y,h-0.10,a,L,L*0.62,LEAF if k%2 else LEAF2,wmid=0.24)
    for k in range(4):
        a=k*2*math.pi/4+1.1
        _frond(x,y,h-0.30,a,1.5,1.9,(0.34,0.30,0.18),wmid=0.13)


def _tree(x,y,h=5.0,r=2.2,col=LEAF):
    box(x,y,0.32,0.32,h*0.62,0.0,TRUNK,rot=0.0)
    box(x,y,r*0.62,r*0.62,h*0.26,h*0.48,(col[0]*1.10,col[1]*1.10,col[2]*1.08),rot=0.0)
    for k in range(9):
        a=k*2*math.pi/9
        _frond(x,y,h*0.66,a,r*0.95,r*0.42,col,wmid=r*0.13)

# poles along the road, both sides in places, with sagging wires
_tops=[]
for _s in range(-380,400,40):
    _p=_PD(float(_s),8.6)
    _tops.append(_pole(_p[0],_p[1]))
for k in range(len(_tops)-1):
    _wire(_tops[k],_tops[k+1],sag=1.1)
    _wire(_tops[k],_tops[k+1],sag=1.5)
# palms and trees where a village would have them: canal bank, corner, in front of shops
for _s,_t,_h in ((-70,10.5,8.0),(-46,11.0,7.2),(-24,10.2,8.6),(30,-11.0,7.6),(58,-10.4,8.2),(96,11.2,7.0)):
    _q=_PD(_s,_t); _palm(_q[0],_q[1],_h)
for _s,_t,_h in ((-38,-11.5,5.0),(16,12.0,4.6),(72,11.5,5.4)):
    _q=_PD(_s,_t); _tree(_q[0],_q[1],_h)
# low boundary walls with caps, closing gaps between plots along the road
_WBASE=(0.50,0.47,0.41); _WPIL=(0.64,0.60,0.53)
for _s0,_s1,_t in ((-96,-64,9.4),(-60,-34,9.6),(22,52,9.5),(58,88,9.3)):
    for _si,_s in enumerate(range(_s0,_s1,4)):
        if _si%5==4: continue
        _q=_PD(float(_s),float(_t))
        _h=1.42+0.10*((_si*7)%3)
        # (along, across) again: these panels were 4 m thick and 0.4 m long before
        box(_q[0],_q[1],4.0,0.36,0.26,0.0,_WBASE,rot=_rot)
        box(_q[0],_q[1],3.96,0.26,_h-0.26,0.26,WALL,rot=_rot)
        box(_q[0],_q[1],4.04,0.40,0.13,_h,CAP,rot=_rot)
        _pp=_PD(float(_s)-2.0,float(_t))
        box(_pp[0],_pp[1],0.30,0.44,_h+0.10,0.0,_WPIL,rot=_rot)
# metal gate in one gap
_g=_PD(-30.0,9.5)
for _k in range(7):
    _q=_g+_rn*0.0+_rd*(-1.8+_k*0.6)
    box(_q[0],_q[1],0.10,0.10,1.9,0.0,(0.22,0.24,0.26),rot=_rot)
# shopfront: awning, crates, kiosk with fridge
for _s,_t in ((-14.0,-9.8),(6.0,9.9),(-52.0,10.0)):
    _q=_PD(_s,_t)
    _a=_q+_rn*(1.6 if _t>0 else -1.6)
    quad((_q[0],_q[1],3.05),(_a[0],_a[1],2.55),(_a[0]+_rd[0]*3.2,_a[1]+_rd[1]*3.2,2.55),(_q[0]+_rd[0]*3.2,_q[1]+_rd[1]*3.2,3.05),(0.62,0.30,0.22))
    # the canopy used to be a bare sheet hanging over the pavement with nothing under it.
    # Two posts down to the paving and a fascia board along the outer edge make it a
    # shop verandah, which is what it is meant to be.
    for _k in (0.15,3.05):
        _p=_a+_rd*_k
        box(_p[0],_p[1],0.10,0.10,2.55,0.0,(0.34,0.32,0.30),rot=_rot)
    _f=_a+_rd*1.6
    box(_f[0],_f[1],3.3,0.07,0.22,2.40,(0.50,0.26,0.19),rot=_rot)
    for _k in range(3):
        _c=_q+_rd*(0.6+_k*0.55)+_rn*(0.6 if _t>0 else -0.6)
        box(_c[0],_c[1],0.45,0.45,0.42,0.0,(0.58,0.46,0.30),rot=_rot)
_kk=_PD(-66.0,-12.0)
# kiosk: a box with detail on all four faces, because it stands alone on the pavement and is
# seen from every angle. Plinth, glazed counter band on each side, a sign band wrapping the
# top, a canopy over the street face, crates and the fridge beside it.
box(_kk[0],_kk[1],2.34,1.94,0.20,0.0,(0.40,0.38,0.35),rot=_rot)                        # plinth
box(_kk[0],_kk[1],2.20,1.80,1.86,0.20,(0.72,0.70,0.64),rot=_rot)                       # body
for _d,_al,_o in ((_rn,0,0.95),(-_rn,0,-0.95),(_rd,1,1.14),(-_rd,1,-1.14)):             # glazed bands
    _px=_kk[0]+_d[0]*_o; _py=_kk[1]+_d[1]*_o
    if _al:
        box(_px,_py,0.08,1.62,0.78,1.06,(0.09,0.11,0.13),rot=_rot)
        box(_px,_py,0.10,1.66,0.06,1.02,(0.60,0.57,0.50),rot=_rot)                      # counter shelf
    else:
        box(_px,_py,1.62,0.08,0.78,1.06,(0.09,0.11,0.13),rot=_rot)
        box(_px,_py,1.66,0.10,0.06,1.02,(0.60,0.57,0.50),rot=_rot)
box(_kk[0],_kk[1],2.34,1.96,0.24,1.88,(0.34,0.17,0.14),rot=_rot)                        # sign band
box(_kk[0],_kk[1],2.50,2.10,0.10,2.12,(0.30,0.29,0.27),rot=_rot)                        # roof slab
box(_kk[0]-_rn[0]*1.10,_kk[1]-_rn[1]*1.10,1.90,0.80,0.07,2.06,(0.44,0.41,0.37),rot=_rot)  # canopy
_plog(_kk[0],_kk[1],2.2,1.8,_rot,2.4,'kiosk')
_fr=_kk+_rn*1.35+_rd*0.55
# drinks fridge: glazed door, grille, sign band. A bare white 1.8 m box on the pavement in
# front of the shop is what reads as an untextured prop from the street.
box(_fr[0],_fr[1],0.92,0.72,0.14,0.0,(0.34,0.32,0.30),rot=_rot)
box(_fr[0],_fr[1],0.88,0.68,1.62,0.14,(0.78,0.80,0.82),rot=_rot)
box(_fr[0]+_rn[0]*0.35,_fr[1]+_rn[1]*0.35,0.62,0.05,1.28,0.34,(0.10,0.15,0.18),rot=_rot)
box(_fr[0]+_rn[0]*0.37,_fr[1]+_rn[1]*0.37,0.66,0.04,0.10,1.44,(0.42,0.40,0.36),rot=_rot)
box(_fr[0]+_rn[0]*0.35,_fr[1]+_rn[1]*0.35,0.62,0.05,0.12,0.16,(0.30,0.30,0.30),rot=_rot)
box(_fr[0],_fr[1],0.94,0.74,0.22,1.76,(0.34,0.17,0.14),rot=_rot)
for _k in range(3):
    _c=_kk+_rd*(-1.5-0.5*_k)+_rn*(-0.4)
    box(_c[0],_c[1],0.42,0.42,0.40,0.0,(0.55,0.44,0.30),rot=_rot)
# parked cars and a tuk-tuk
# parked along the kerb, every spot tested against the carriageway in kerb_spots.py
for _s,_t,_col,_L,_side in (
        (-85.0,5.6,CARCOLS['red'],4.2,0),
        (-74.0,5.6,CARCOLS['grey'],4.4,0),
        (-52.0,5.6,CARCOLS['silver'],4.2,0),
        (-44.0,6.2,CARCOLS['blue'],4.2,1),
        (-38.0,-6.3,CARCOLS['black'],4.9,1),
        (-30.0,6.3,CARCOLS['green'],4.2,0),
        (-9.0,6.3,CARCOLS['blue'],4.4,0),
        (-3.0,-5.6,CARCOLS['black'],4.2,1),
        (2.0,5.6,CARCOLS['red'],4.4,0),
        (8.0,-6.3,CARCOLS['grey'],4.2,1),
        (41.0,-10.0,CARCOLS['blue'],4.2,1),
        (73.0,5.6,CARCOLS['black'],4.2,0),
        (88.0,8.0,CARCOLS['green'],4.2,1),
        (112.0,-6.3,CARCOLS['grey'],4.4,1),
        (113.0,5.6,CARCOLS['maroon'],4.2,0),
        (123.0,-5.6,CARCOLS['red'],4.9,1),
        ):
    _q=_PD(_s,_t)
    if math.hypot(_q[0]-959.2,_q[1]-967.6)<9.0:
        continue   # SPAWN must open onto asphalt, not onto a parked car 2.8 m away
    if math.hypot(_q[0]-977.2,_q[1]-983.5)<12.0:
        continue   # and the car really starts here: clear the bays around it too
    if _on_rail(_q[0],_q[1]):
        continue   # a parked car may not stand on the railway
    if _in_road(_q[0],_q[1]):
        continue   # nor in the carriageway
    _car(_q[0],_q[1],(_rot if _side==0 else _rot+math.pi),_col,L=_L,W=1.75)
_tk=_PD(-8.0,8.5)
if not _on_rail(_tk[0],_tk[1]):
    box(_tk[0],_tk[1],1.35,2.3,1.15,0.30,(0.20,0.36,0.30),rot=_rot)
    _plog(_tk[0],_tk[1],1.35,2.3,_rot,2.0,'tuktuk')
    box(_tk[0],_tk[1],1.25,1.4,0.55,1.45,(0.16,0.20,0.22),rot=_rot)
    for _sa in (-1,1):
        _w=_tk+_rd*(0.7*_sa)
        box(_w[0],_w[1],0.20,0.55,0.55,0.02,TYRE,rot=_rot)
# people waiting at the barrier
for _s,_t in ((-6.0,-8.3),(-4.4,-8.0),(9.0,8.2)):
    _q=_PD(_s,_t)
    if _on_rail(_q[0],_q[1]): continue
    _plog(_q[0],_q[1],0.44,0.30,_rot,2.0,'person')
    box(_q[0],_q[1],0.44,0.30,1.34,0.42,(0.24,0.26,0.32),rot=_rot)
    box(_q[0],_q[1],0.36,0.36,0.42,0.0,(0.18,0.19,0.22),rot=_rot)
    box(_q[0],_q[1],0.26,0.26,0.28,1.74,(0.42,0.33,0.26),rot=_rot)
# laundry lines between two buildings
for _s,_t,_z in ((-20.0,11.0,4.2),(34.0,-11.5,4.6)):
    _q=_PD(_s,_t)
    a=np.array([_q[0],_q[1],_z]); b=a+np.array([_rd[0]*6.0,_rd[1]*6.0,0.0])
    for _k in range(5):
        t0=0.1+_k*0.18
        p0=a+(b-a)*t0
        quad((p0[0],p0[1],p0[2]),(p0[0]+0.55,p0[1]+0.2,p0[2]),(p0[0]+0.55,p0[1]+0.2,p0[2]-0.62),(p0[0],p0[1],p0[2]-0.62),((0.78,0.80,0.84) if _k%2 else (0.70,0.42,0.38)))
    for _k in range(6):
        t0=_k/6.0; t1=(_k+1)/6.0
        p0=a+(b-a)*t0; p1=a+(b-a)*t1
        quad((p0[0],p0[1],p0[2]),(p1[0],p1[1],p1[2]),(p1[0],p1[1],p1[2]-0.03),(p0[0],p0[1],p0[2]-0.03),WIRE)
# keeper's hut beside the road, and the crossbuck
_hut=_PD(-11.0,10.0)
# The keeper's hut was one white box with its door and windows on a single face, so from
# any other side it was a featureless white cube. Plinth, cornice and openings on all four
# faces, so it reads as a hut from every approach.
# It stands 41 m down the middle of the street at the crossing, so it is the one box in
# the view that is looked at straight on. A pale flat cube there reads as missing geometry,
# so it now carries a plinth, a grime skirt, render joints, barred windows, a painted door
# and a hand-painted plate, all as flat quads at 1.605 m off its own centre.
box(_hut[0],_hut[1],3.50,3.50,0.28,0.0,(0.56,0.54,0.50))
box(_hut[0],_hut[1],3.20,3.20,2.72,0.28,(0.735,0.700,0.620))
box(_hut[0],_hut[1],3.46,3.46,0.20,3.00,(0.415,0.410,0.395))
box(_hut[0],_hut[1],3.30,3.30,0.06,3.20,(0.360,0.355,0.345))
for _fn in (_rd,-_rd,_rn,-_rn):
    _t=np.array([-_fn[1],_fn[0]])
    _c=_hut+_fn*1.605
    def _q(u0,u1,z0,z1,col,_c=_c,_t=_t):
        _a=_c+_t*u0; _b=_c+_t*u1
        quad((_a[0],_a[1],z0),(_b[0],_b[1],z0),(_b[0],_b[1],z1),(_a[0],_a[1],z1),col)
    _q(-1.58,1.58,0.28,0.62,(0.585,0.560,0.505))          # grime skirt
    for _k in (-1.05,-0.35,0.35,1.05):                     # render joints
        _q(_k-0.03,_k+0.03,0.28,3.00,(0.665,0.630,0.560))
    _q(-1.58,1.58,2.92,3.00,(0.560,0.530,0.480))          # shadow under the eaves
    for _k in (-0.72,0.72):                                # window opening, glass and bars
        _q(_k-0.44,_k+0.44,1.02,1.02+1.06,(0.075,0.085,0.105))
        for _b_ in (-0.22,0.0,0.22):
            _q(_k+_b_-0.022,_k+_b_+0.022,1.02,2.08,(0.500,0.505,0.500))
        _q(_k-0.48,_k+0.48,2.08,2.14,(0.640,0.610,0.545))  # sill
    if abs(float(_fn[0]*_rd[0]+_fn[1]*_rd[1]))>0.5:        # the two faces that look up the street
        _q(-0.80,0.80,2.34,2.88,(0.400,0.130,0.100))       # hand-painted plate
        _q(-0.66,0.44,2.66,2.76,(0.855,0.820,0.700))       # its two lines of lettering
        _q(-0.66,0.20,2.48,2.56,(0.855,0.820,0.700))
        _q(-0.86,0.86,2.88,2.94,(0.300,0.290,0.275))       # plate shadow
_dn=-_rn; _t=np.array([-_dn[1],_dn[0]]); _c=_hut+_dn*1.605
_a=_c-_t*0.48; _b=_c+_t*0.48
quad((_a[0],_a[1],0.28),(_b[0],_b[1],0.28),(_b[0],_b[1],2.10),(_a[0],_a[1],2.10),(0.330,0.155,0.120))
_a=_c-_t*0.40; _b=_c+_t*0.40
quad((_a[0],_a[1],1.55),(_b[0],_b[1],1.55),(_b[0],_b[1],1.62),(_a[0],_a[1],1.62),(0.190,0.090,0.070))
_sign=_PD(-9.0,7.4)
box(_sign[0],_sign[1],0.22,0.22,2.45,0.0,STEEL)
for _ang in (0.785,-0.785):
    _u=np.array([math.cos(_ang),math.sin(_ang)]); _v=np.array([-_u[1],_u[0]])
    _p=[_sign+_u*0.58+_v*0.10,_sign-_u*0.58+_v*0.10,_sign-_u*0.58-_v*0.10,_sign+_u*0.58-_v*0.10]
    for _k in range(4):
        _p0=_p[_k]; _p1=_p[(_k+1)%4]
        quad((_p0[0],_p0[1],2.12),(_p1[0],_p1[1],2.12),(_p1[0],_p1[1],2.32),(_p0[0],_p0[1],2.32),WHITE)
sx,sy=m(30.47824,32.31942)
rp=min(rail_parts, key=lambda P: min(math.hypot(x-sx,y-sy) for x,y in P))
i0=min(range(len(rp)), key=lambda i: math.hypot(rp[i][0]-sx,rp[i][1]-sy))
p=np.array(rp[i0]); q=np.array(rp[max(0,i0-6)]); d=q-p
if np.linalg.norm(d)<1e-6: d=np.array([1.0,0.0])
d=d/np.linalg.norm(d); nn=np.array([-d[1],d[0]])
plat_len=70.0; plat_w=5.0
pa=p+nn*3.2; pb=p+nn*(3.2+plat_w)
e1=pa-d*plat_len/2; e2=pa+d*plat_len/2; e3=pb+d*plat_len/2; e4=pb-d*plat_len/2
quad((e1[0],e1[1],0.45),(e2[0],e2[1],0.45),(e3[0],e3[1],0.45),(e4[0],e4[1],0.45),(0.72,0.70,0.66))
for a_,b_ in ((e1,e2),(e2,e3),(e3,e4),(e4,e1)):
    quad((a_[0],a_[1],0.0),(b_[0],b_[1],0.0),(b_[0],b_[1],0.45),(a_[0],a_[1],0.45),(0.62,0.60,0.57))
bc=p+nn*9.0
# The station building was a plain white massing box in the props layer: 16 x 8 x 5.2 m of
# flat colour forty metres from the spawn, which reads as a blank building standing in the
# street. Put it in the buildings layer so it gets real facade tiles and windows.
setL(7)
box(bc[0],bc[1],16.0,8.0,5.2,0.0,(0.88,0.86,0.80), rot=math.atan2(d[1],d[0]))
setL(6)
# the 4 m ring that used to sit 0.40 m above the frame edge is gone: the backstop
# ground plane reaches 50 m past the edge, so the ring only showed up as a floating
# 2 km slab at 0.4 m (it was reported as a stray object inside street_props)
# ---- empty-land fill + frame boundary -----------------------------------------------
# Measured: 34% of the 2 km frame has no road within 60 m, and the road network reaches
# ~1.0-1.1 km from spawn in each direction, so the outer ring is bare satellite ground
# with nothing on it. A player who leaves the street out there drives onto a blank plane
# that reads as the map ending. Two cheap passes: scrub, rubble and mud-brick wall stubs
# scattered over the empty cells, and a real earth bank on the frame edge with colliders
# so the modelled world has a boundary the player cannot cross.
import hashlib as _hl
_G2 = 20.0; _N = 101
def _hh(*a):
    return int(_hl.md5(('|'.join(str(x) for x in a)).encode()).hexdigest()[:8], 16) / 4294967296.0
# true point-in-polygon, not bounding boxes: rasterising 1834 bboxes marked 39% of the
# frame as "near a road" and the fill landed almost nowhere
from shapely.geometry import Point as _P2
from shapely.ops import unary_union as _UU2
from shapely.prepared import prep as _prep2
_RU = _prep2(_UU2([Polygon(_p) for _p in polys if len(_p) > 2]).buffer(4.0))
_road = set()
for _ix in range(_N):
    for _iy in range(_N):
        if _RU.contains(_P2(_ix * _G2 + _G2 * 0.5, _iy * _G2 + _G2 * 0.5)):
            _road.add((_ix, _iy))
_built = set()
for _t in LAYERS.get(7, []):
    for _v in _t[:3]:
        _built.add((int(_v[0] // _G2), int(_v[1] // _G2)))
_near = set()
for _s in (_road | _built):
    for _dx in (-2, -1, 0, 1, 2):
        for _dy in (-2, -1, 0, 1, 2):
            _near.add((_s[0] + _dx, _s[1] + _dy))
# The informal block from the buildings agent goes in the south-east gap: a 140 x 49 m
# footprint with its pivot at (1020, 210), plus a 12 m margin all round. Nothing of ours
# may stand inside that rectangle, so the scatter pass skips it. Generous on purpose: a
# mud-brick stub through a house is worse than a bare patch of ground.
_BLK = (938.0, 173.5, 1102.0, 246.5)
# The block's street ends in open ground with the nearest real road 60 m away, so rather
# than paving 113 m and 146 m of new carriageway through nothing, the view is closed the
# way the reference closes the edge of a district: a row of low shops across the end, with
# the street reading as turning behind them. Two rows, one at each end of the street line.
setL(7)
for _exx in (_BLK[0] - 7.0, _BLK[2] + 7.0):
    for _k in range(4):
        _cy = 196.0 + _k * 13.0
        _bh = 6.2 + (_k % 2) * 1.6
        box(_exx, _cy, 12.0, 11.5, _bh, 0.0, (0.62 + 0.05 * _k, 0.44 + 0.04 * _k, 0.34), rot=math.radians(90))
        _plog(_exx, _cy, 11.5, 12.0, math.radians(90), _bh, 'wall_stub')
setL(6)
print('block street ends closed with 8 low shops', flush=True)

# ---- awnings and hanging signs at shopfront height ----------------------------------
# The old test measured the face midpoint against the union of road polygons. The road
# polygons are cut into fragments, so a frontage with a gap in the carriageway in front of
# it measured far from any road and got nothing. Two changes: the road test now also looks
# along the outward normal (so a face is judged by what is in front of it, not only under
# its midpoint), and the threshold is 12 m so a face overhangs rather than being skipped.
# The outward-normal open-ground test keeps awnings off faces that look into a courtyard,
# an alley or another building.
from shapely.geometry import Point as _PGP2
from shapely.strtree import STRtree as _STREE
_RD=[_PG2([(float(q[0]),float(q[1])) for q in ap]) for ap in json.load(open(D+'polys_x_m.json')) if len(ap)>2]
_RDU=_UU2(_RD)
_AWC=[(0.72,0.26,0.22),(0.24,0.44,0.40),(0.86,0.80,0.62),(0.30,0.32,0.52),(0.62,0.58,0.44),(0.80,0.52,0.24)]
_AWN=0; _SGN=0
_BLD=json.load(open(D+'buildings_fx.json'))
_BPOLY=[]
for _b in _BLD:
    _rr=np.array(_b.get('ring',[]),float)
    if len(_rr)>=4:
        try:
            _pp=_PG2([(float(x),float(y)) for x,y in _rr])
            if _pp.is_valid and _pp.area>1.0: _BPOLY.append(_pp)
        except Exception: pass
_BTREE=_STREE(_BPOLY)
def _open(gx,gy):
    for _j in _BTREE.query(_PGP2(gx,gy)):
        if _BPOLY[int(_j)].contains(_PGP2(gx,gy)): return False
    return True
_AWMIN=(999.0 if _os.environ.get('NOAWN','0')=='1' else 6.0); _AWROAD=12.0
_HANGQ=[]
setL(6)
for _b in _BLD:
    _r=np.array(_b['ring'],float)
    if len(_r)<4: continue
    _cen=_r.mean(0)
    if math.hypot(_cen[0]-945.0,_cen[1]-955.0)>250.0: continue
    _h=float(_b.get('h',6.0))
    if _h<3.4: continue
    for _i in range(len(_r)):
        _a=_r[_i]; _c=_r[(_i+1)%len(_r)]
        _L=float(np.linalg.norm(_c-_a))
        if _L<_AWMIN: continue
        _mid=(_a+_c)*0.5
        _u=(_c-_a)/_L
        _n=np.array([-_u[1],_u[0]])
        if float(np.dot(_n,_mid-_cen))<0: _n=-_n
        _d0=_RDU.distance(_PGP2(float(_mid[0]),float(_mid[1])))
        _d1=_RDU.distance(_PGP2(float(_mid[0]+_n[0]*9.0),float(_mid[1]+_n[1]*9.0)))
        if min(_d0,_d1)>_AWROAD: continue
        if not _open(float(_mid[0]+_n[0]*2.0),float(_mid[1]+_n[1]*2.0)): continue
        _ok=0
        for _t in (0.25,0.5,0.75):
            _p=_a+(_c-_a)*_t
            if _open(float(_p[0]+_n[0]*2.0),float(_p[1]+_n[1]*2.0)): _ok+=1
        if _ok<2: continue
        # A long frontage is several shops, not one: tile the face every ~6 m so a 25 m
        # wall gets four awnings instead of a single five-metre one in the middle.
        _ns=max(1,int(round(_L/6.0)))
        _sp=_L/_ns
        for _q in range(_ns):
            _m2=_a+_u*(_sp*(_q+0.5))
            _k=int(abs(_m2[0]*3.1+_m2[1]*1.7))%len(_AWC)
            _w=min(_sp-1.0,5.0); _h2=_w*0.5
            # Anchor the back edge 0.14 m INTO the wall plane, not on it: the facade mesh is
            # inset from the footprint ring, and a canopy whose back edge sits on the ring
            # leaves a visible gap between the canopy and the wall it should hang from.
            _b0=_m2-_u*_h2-_n*0.14; _b1=_m2+_u*_h2-_n*0.14
            _f0=_b0+_n*1.74; _f1=_b1+_n*1.74
            # Head height 2.75 m: the shop sign painted into the facade tile sits above that,
            # so a canopy no longer passes through the sign board. A sign that would fall
            # below the canopy head is skipped rather than drawn through it.
            quad((_b0[0],_b0[1],2.75),(_b1[0],_b1[1],2.75),(_f1[0],_f1[1],2.48),(_f0[0],_f0[1],2.48),_AWC[_k])
            _sb=_b1-_u*0.6; _sf=_sb+_n*1.19
            _sz1=2.62; _sz0=2.02
            if _sz1>2.75-0.13: _sz1=2.75-0.13
            # Hanging boards carry painted Arabic artwork, not a flat colour. They are
            # written out as quads for build_web_tris.py to texture from the sign atlas:
            # a vertex-coloured board can only ever be a blank plate, and a blank plate in
            # the street is the thing that reads as a missing asset.
            _HANGQ.append(((float(_sb[0]),float(_sb[1]),float(_sz1)),
                           (float(_sf[0]),float(_sf[1]),float(_sz1)),
                           (float(_sf[0]),float(_sf[1]),float(_sz0)),
                           (float(_sb[0]),float(_sb[1]),float(_sz0))))
            _AWN+=1; _SGN+=1
print("awnings",_AWN,"hanging signs",_SGN,flush=True)
import json as _js
_js.dump(_HANGQ,open(D+"hang_signs.json","w"))
print("hanging sign quads written",len(_HANGQ),flush=True)
def _in_blk(gx, gy):
    return _BLK[0] <= gx <= _BLK[2] and _BLK[1] <= gy <= _BLK[3]
_land_cache=None
def _land():
    """Everything that is not a carriageway."""
    global _land_cache
    if _land_cache is None:
        from shapely.ops import unary_union as _uu4
        _ps=[]
        for _tg,_nd in ways:
            if _tg.get('highway') in RW and len(_nd)>1:
                try: _ps.append(LineString([m(a_,b_) for a_,b_ in _nd]).buffer(RW[_tg['highway']]*0.5,join_style=1,cap_style=1))
                except Exception: pass
        _land_cache=_uu4(_ps) if _ps else Polygon()
    return _land_cache

_WCLIP=[0,0,0.0]   # walls clipped, walls that vanished entirely, worst intrusion in metres
def _wall(cx,cy,along,thick,h,z0,col,rot,kind='wall_stub'):
    """A wall is clipped to land. The carriageway owns its footprint, so the part of a wall
    line that stands over a road is cut away and the wall ends at the road edge. A wall
    mostly on land keeps its wall, a wall half in the road becomes a shorter wall, and a
    wall entirely in the road disappears, which is correct: there should never have been
    one there. Counted, never silent."""
    _u=np.array([math.cos(rot),math.sin(rot)])
    _ln=LineString([tuple(np.array([cx,cy])-_u*(along*0.5)),tuple(np.array([cx,cy])+_u*(along*0.5))])
    _roads=_land()
    if not _roads.intersects(_ln):
        box(cx,cy,along,thick,h,z0,col,rot=rot); _plog(cx,cy,thick,along,rot,h,kind); return
    try: _lost=float(_ln.length-_ln.difference(_roads).length)
    except Exception: _lost=0.0
    _WCLIP[2]=max(_WCLIP[2],_lost)
    _keep=_ln.difference(_roads)
    _parts=[_keep] if _keep.geom_type=='LineString' else [g for g in getattr(_keep,'geoms',[]) if g.geom_type=='LineString']
    _drawn=0
    for _g in _parts:
        _c=list(_g.coords)
        if len(_c)<2: continue
        _a=np.array(_c[0]); _b=np.array(_c[-1]); _L=float(np.linalg.norm(_b-_a))
        if _L<0.30: continue
        _mid=(_a+_b)*0.5; _r2=math.atan2(_b[1]-_a[1],_b[0]-_a[0])
        box(_mid[0],_mid[1],_L,thick,h,z0,col,rot=_r2)
        _plog(_mid[0],_mid[1],thick,_L,_r2,h,kind); _drawn+=1
    if _drawn: _WCLIP[0]+=1
    else: _WCLIP[1]+=1

_empty = [(ix, iy) for ix in range(3, _N - 3) for iy in range(3, _N - 3)
          if (ix, iy) not in _near and not _in_blk(ix * _G2, iy * _G2)]
print('empty land cells', len(_empty), 'of', (_N - 6) ** 2, flush=True)
_SCRUB = ((0.34, 0.35, 0.24), (0.40, 0.39, 0.26), (0.30, 0.31, 0.22))
_RUB = ((0.55, 0.51, 0.40), (0.50, 0.46, 0.37))
_BRICK = (0.52, 0.44, 0.33)
_nfill = 0
for _c in _empty:
    _bx = _c[0] * _G2; _by = _c[1] * _G2
    _r = _hh('fill', _c[0], _c[1])
    if _r > 0.42: continue
    _n = 1 if _r < 0.26 else (2 if _r < 0.36 else 3)
    for _k in range(_n):
        _fx = _bx + 2.0 + (_G2 - 4.0) * _hh('fx', _c[0], _c[1], _k)
        _fy = _by + 2.0 + (_G2 - 4.0) * _hh('fy', _c[0], _c[1], _k)
        _q = _hh('ft', _c[0], _c[1], _k)
        _rot = _hh('fr', _c[0], _c[1], _k) * 3.14159
        if _q < 0.60:      # scrub bush: a low lumpy mass, wider than tall
            _w = 1.0 + 1.3 * _hh('fw', _c[0], _c[1], _k)
            box(_fx, _fy, _w, _w * 0.78, 0.42 + 0.42 * _hh('fh', _c[0], _c[1], _k), 0.0,
                _SCRUB[_k % 3], rot=_rot)
        elif _q < 0.80:    # rubble / rock heap
            box(_fx, _fy, 1.3 + 1.6 * _hh('rw', _c[0], _c[1], _k), 1.1, 0.34, 0.0,
                _RUB[_k % 2], rot=_rot)
        else:              # mud-brick field wall stub, the real thing on Cairo's fringe
            _wl = 5.0 + 5.0 * _hh('wl', _c[0], _c[1], _k)
            _wall(_fx, _fy, _wl, 0.34, 0.95 + 0.35 * _hh('wh', _c[0], _c[1], _k), 0.0, _BRICK, _rot)
        _nfill += 1
print('empty-land fill items', _nfill, flush=True)
print('field walls: %d clipped to land, %d vanished entirely, worst intrusion %.2f m'
      % (_WCLIP[0], _WCLIP[1], _WCLIP[2]), flush=True)
# frame boundary: an earth bank on each side, 2.6 m wide and 1.5 m tall, solid to the
# player. The roads run out past the raster (to 2047), so the bank crosses them and the
# street simply ends at a bank, which is what the edge of a built-up area looks like.
_BERMC = (0.46, 0.42, 0.33)
for _side in range(4):
    if _side == 0:   _cx, _cy, _wl, _ww = 1010.0, 1.3, 2020.0, 2.6
    elif _side == 1: _cx, _cy, _wl, _ww = 1010.0, 2018.7, 2020.0, 2.6
    elif _side == 2: _cx, _cy, _wl, _ww = 1.3, 1010.0, 2.6, 2020.0
    else:            _cx, _cy, _wl, _ww = 2018.7, 1010.0, 2.6, 2020.0
    box(_cx, _cy, _wl, _ww, 1.5, 0.0, _BERMC)
    _plog(_cx, _cy, _ww, _wl, 0.0, 1.5, 'berm')
print('frame boundary bank: 4 sides, 1.5 m tall', flush=True)

# ---- close the fork the spawn street runs into --------------------------------------
# Holding the spawn heading (about 35 deg) the asphalt runs out at 137 m and the kerb at
# 145 m, and beyond that the two arms of the Y open onto bare ground: from the driver's
# seat it reads as a junction with no closure. Two blocks fill the fork between the arms,
# hard against both carriageways, so the straight has a building where it used to
# dissolve and the player cannot drive between the arms onto the bare plane.
setL(7)
box(1058.0, 1016.0, 16.0, 13.0, 7.2, 0.0, (0.78, 0.70, 0.62), rot=0.0)
_plog(1058.0, 1016.0, 13.0, 16.0, 0.0, 7.2, 'wall_stub')
box(1058.0, 1028.0, 10.0, 7.0, 5.4, 0.0, (0.74, 0.66, 0.58), rot=0.0)
_plog(1058.0, 1028.0, 7.0, 10.0, 0.0, 5.4, 'wall_stub')
setL(6)
print('fork closed with 2 blocks at (1058,1016) and (1058,1028)', flush=True)

# The built surface along the spawn heading (35 deg) ends at r=144 m, frame (1077.2,
# 1050.2). Measured off the road and kerb meshes, the outward boundary there is a 46 m
# line from (1086.2,1028.6) to (1060.2,1066.6), yaw 124.4 deg, square across the street.
# A building row sits 3 m past that line, so the straight ends in a facade hard against
# the bend instead of dissolving onto bare ground, and its collider stops the car.
# A blank 6.5 m box read as an untextured slab, so the closure is a plastered plot
# wall instead: 2.9 m high, 0.5 m thick, running along the same 46 m line but 10 m
# further out so it sits clear of the built edge and the road behind it stays drivable.
# A blank wall is the worst thing a player can be forced to stop and look at, so the
# street now T-junctions into a building: one 40 m block with its front face on the
# measured line, ground floor at street level, tiled by the normal facade pipeline so it
# carries shopfront bays and windows. Checked against the road and kerb raster: its far
# face clears the eastern carriageway by about 2 m at the tightest point.
# REMOVED: the closure pair that stood on this line. It was placed when the built surface
# stopped at r=144 m along the spawn heading, and the road network was rebuilt and widened
# afterwards, so the street no longer ends here. Measured against the drawn road surface the
# near block stood 116 m2 inside the carriageway, and no shift along either axis cleared it:
# 58 m along the street still had road under it. A closure with nothing to close is an
# obstruction in a lane, so both blocks are gone. If this map ever needs a street end, draw
# the road to stop and build the end deliberately against that.
print('exit closure pair removed: the street does not end here any more', flush=True)
setL(6)

# ---- greenery -------------------------------------------------------------------------
# He asked for greenery by name: trees and grass on the verges and the wide pavements,
# palms where they fit, and green patches in the open ground between buildings. A wide
# road whose edges carry nothing reads as a runway, and this is the cheapest change that
# makes one read as a boulevard. Cheap geometry on purpose: a crossed-quad trunk and three
# crossed canopy quads per tree, 10 triangles, so a thousand of them cost less than one
# building. The detailed _tree and _palm above are for the handful of hero positions.
setL(6)
_GRASS=((0.280,0.375,0.185),(0.325,0.425,0.220),(0.240,0.325,0.160),(0.355,0.440,0.235))
_SCRUB=((0.185,0.265,0.115),(0.225,0.315,0.140),(0.160,0.235,0.100))
_RTREE=_STREE(_ROADBUF)


def _h01(a,b,c=0.0):
    _v=math.sin(a*12.9898+b*78.233+c*37.719)*43758.5453
    return _v-math.floor(_v)


def _clear(x,y,rb,bb):
    """No road within rb metres and no building within bb metres of (x, y)."""
    _p=_PGP2(x,y)
    for _j in _RTREE.query(_p.buffer(rb)):
        if _ROADBUF[int(_j)].intersects(_p.buffer(rb)):
            return False
    for _j in _BTREE.query(_p.buffer(bb)):
        if _BPOLY[int(_j)].intersects(_p.buffer(bb)):
            return False
    return True


def _tri(p0,p1,p2,c):
    LAYERS.setdefault(CUR[0],[]).append((p0,p1,p2,c))


def _cross(x,y,z0,z1,w0,w1,col):
    """Two quads crossed at right angles: a trunk, or a frond, for 4 triangles."""
    for _a in (0.0,math.pi/2):
        _u=(math.cos(_a)*w1,math.sin(_a)*w1)
        _v=(math.cos(_a)*w0,math.sin(_a)*w0)
        quad((x-_u[0],y-_u[1],z1),(x+_u[0],y+_u[1],z1),
             (x+_v[0],y+_v[1],z0),(x-_v[0],y-_v[1],z0),col)


def _tree_near(x,y,h,r,col):
    """The trunk fix is kept: a solid four-sided prism from the ground to the crown, because
    crossed planes vanish edge on and that is what made the old tree read as a diamond
    floating with nothing under it. The canopy is back to what it was. The three-octahedron
    attempt cost 3,340 triangles and did not change what the driver's seat sees: a flat
    facet has no interior detail, and no arrangement of flat facets acquires any. Foliage
    is a texture job, not a geometry job."""
    _th=h*0.62; _tr=max(0.09, h*0.022)
    _c=[(x-_tr,y-_tr),(x+_tr,y-_tr),(x+_tr,y+_tr),(x-_tr,y+_tr)]
    for _k in range(4):
        _u=_c[_k]; _v=_c[(_k+1)%4]
        quad((_u[0],_u[1],0.0),(_v[0],_v[1],0.0),(_v[0],_v[1],_th),(_u[0],_u[1],_th),TRUNK)
    for _sx,_sy in ((-1,0),(1,0)):
        _ax=x+_sx*_tr*0.6; _ay=y+_sy*_tr*0.6
        _bx=x+_sx*r*0.42; _by=y+_sy*r*0.42
        _w=_tr*0.55
        quad((_ax-_w,_ay,_th*0.78),(_ax+_w,_ay,_th*0.78),(_bx+_w*0.6,_by,_th+r*0.30),(_bx-_w*0.6,_by,_th+r*0.30),TRUNK)
    _cz=h*0.72; _rz=h*0.30; _rr=r
    _p=[(x+_rr,y,_cz),(x,y+_rr,_cz),(x-_rr,y,_cz),(x,y-_rr,_cz)]
    _tp=(x,y,_cz+_rz); _bt=(x,y,_cz-_rz*0.85)
    for _k in range(4):
        _u=_p[_k]; _v=_p[(_k+1)%4]
        _tri(_u,_v,_tp,col)
        _tri(_v,_u,_bt,(col[0]*0.86,col[1]*0.86,col[2]*0.86))
    _cz2=h*0.94; _r2=r*0.55
    _q=[(x+_r2,y,_cz2),(x,y+_r2,_cz2),(x-_r2,y,_cz2),(x,y-_r2,_cz2)]
    _t2=(x,y,_cz2+_r2*1.1)
    for _k in range(4):
        _tri(_q[_k],_q[(_k+1)%4],_t2,(col[0]*1.08,col[1]*1.08,col[2]*1.06))


def _tree_lo(x,y,h,r,col):
    # Sized for a player standing 3 m away, not for a camera 40 m away. A single trapezoid
    # reads as a traffic cone; a canopy as wide as the tree is tall reads as a green blob
    # when you walk past it. So the trunk runs most of the height and stays thin, and the
    # canopy is a narrow column of three crossed pairs rather than a ball.
    _cross(x,y,0.0,h*0.62,0.115,0.085,TRUNK)
    _cross(x,y,h*0.44,h*0.72,r*0.62,r*0.98,col)
    _cross(x,y,h*0.66,h*0.94,r*0.96,r*0.66,col)
    _cross(x,y,h*0.88,h*1.04,r*0.52,r*0.16,(col[0]*1.10,col[1]*1.10,col[2]*1.06))


def _palm_lo(x,y,h):
    _cross(x,y,0.0,h,0.17,0.12,TRUNK)
    for _k in range(5):
        _a=_k*2*math.pi/5+0.4
        _dx=math.cos(_a)*1.55; _dy=math.sin(_a)*1.55
        quad((x,y,h),(x+_dx,y+_dy,h-0.55),(x+_dx*0.55,y+_dy*0.55,h-0.85),
             (x,y,h-0.25),(LEAF if _k%2 else LEAF2))


# trees and palms along the pavements of the wide roads, at a rhythm rather than a grid
_ntr=0; _npl=0; _ntr_near=[0]
for _part in road_parts:
    try:
        _ln=LineString(_part)
    except Exception:
        continue
    if _ln.length<40.0:
        continue
    for _s in np.arange(7.0,_ln.length-7.0,17.0):
        _q=_ln.interpolate(_s)
        _t=_ln.interpolate(min(_s+1.0,_ln.length))
        _tx,_ty=_t.x-_q.x,_t.y-_q.y
        _n=math.hypot(_tx,_ty) or 1.0
        _nx,_ny=-_ty/_n,_tx/_n
        for _side in (-1.0,1.0):
            _placed=False
            for _off in (10.0,11.5,13.0,14.5):
                _x=_q.x+_nx*_off*_side; _y=_q.y+_ny*_off*_side
                if not (12.0<_x<Wm-12.0 and 12.0<_y<Hm-12.0):
                    continue
                if not _clear(_x,_y,1.2,2.2):
                    continue
                # Nothing taller than a person within 6 m of a crossing mast: a tree on the
                # sight line hides the one object that tells a player this is a railway.
                if any(math.hypot(_x-_mx,_y-_my)<6.0 for _mx,_my in _MASTS):
                    continue
                _hh_=_h01(_x,_y,3.0)
                if _hh_<0.22:
                    _palm_lo(_x,_y,6.4+2.6*_h01(_x,_y,7.0)); _npl+=1
                else:
                    _th=3.6+1.9*_h01(_x,_y,5.0); _tr=1.05+0.55*_h01(_x,_y,9.0)
                    _tc=_GRASS[int(_hh_*4.0)%4]
                    if (math.hypot(_x-959.2,_y-967.6)<300.0
                            or math.hypot(_x-1000.0,_y-1000.0)<300.0):
                        _tree_near(_x,_y,_th,_tr,_tc); _ntr_near[0]+=1
                    else:
                        _tree_lo(_x,_y,_th,_tr,_tc)
                    _ntr+=1
                _placed=True
                break
            if _placed:
                break
print('street trees %d (of which %d octahedral in the driving corridor), palms %d'%(_ntr,_ntr_near[0],_npl),flush=True)


# ---- street lamps -------------------------------------------------------------------
# The engine's frame carries a lamp every few car lengths down both sides, and their
# absence is most of why the street reads as two rows of facades with nothing in the air
# between them. A lamp is four triangles for the column, two for the arm and two for the
# head, about 375 bytes, and the pass is gated to the seen range so the whole set costs
# roughly 200 KB - inside the size ceiling with room to spare.
setL(6)
_LPOLE=(0.205,0.210,0.215); _LHEAD=(0.790,0.765,0.705)
_nlamp=0; _lamp_skip=0
_LAMPX=[]   # every placed lamp: (way, part, side, x, y) - the wire pass hangs off these
for _wi,(tags,nds) in enumerate(ways):
    if tags.get('highway') not in RW: continue
    _pts=[m(a_,b_) for a_,b_ in nds]
    if len(_pts)<2: continue
    _w=RW[tags['highway']]
    if _w<5.0: continue
    _cc=LineString(_pts).intersection(BIG)
    for _pi,_part in enumerate([_cc] if _cc.geom_type=='LineString' else list(getattr(_cc,'geoms',[]))):
        _pl=list(_part.coords)
        if len(_pl)<2: continue
        _acc=0.0
        for i in range(len(_pl)-1):
            a=np.array(_pl[i],float); b=np.array(_pl[i+1],float)
            dd=b-a; L=float(np.linalg.norm(dd))
            if L<1e-6: continue
            u=dd/L; nrm=np.array([-u[1],u[0]])
            _t=0.0
            while True:
                _need=28.0-_acc
                if _t+_need>L:
                    _acc+=L-_t; break
                _t+=_need; _acc=0.0
                p=a+u*_t
                if min(math.hypot(p[0]-959.2,p[1]-967.6),math.hypot(p[0]-1000.0,p[1]-1000.0))>260.0: continue
                _nlamp+=1
                _side=1.0 if (_nlamp%2) else -1.0
                _base=p+nrm*_side*(_w*0.5+1.45)
                _pp=_PGP2(_base[0],_base[1])
                # not standing in another street's tarmac, not inside a building.
                # _ROADBUF is every way buffered by 9 m, which is far too generous for this
                # test - it rejected all 120 lamps on the first run because a lamp 1.45 m
                # outside its own kerb is still inside a 9 m buffer. Use the way's real
                # width instead.
                _bad=False
                if _RTREE_L is not None:
                    for _j in _RTREE_L.query(_pp.buffer(0.6)):
                        _g,_w2=_RLINES[int(_j)]
                        if _g.buffer(max(0.5,_w2*0.5)+0.30).contains(_pp): _bad=True; break
                if not _bad:
                    for _j in _BTREE.query(_pp.buffer(0.35)):
                        if _BPOLY[int(_j)].intersects(_pp.buffer(0.35)): _bad=True; break
                if _bad:
                    _lamp_skip+=1; continue
                _cross(_base[0],_base[1],0.145,7.00,0.085,0.085,_LPOLE)
                _ax=_base-nrm*_side*2.35
                quad((_base[0],_base[1],7.00),(_ax[0],_ax[1],6.86),(_ax[0],_ax[1],6.79),(_base[0],_base[1],6.93),_LPOLE)
                _hc=_ax-nrm*_side*0.12
                quad((_hc[0]-nrm[0]*0.30,_hc[1]-nrm[1]*0.30,6.79),
                     (_hc[0]+nrm[0]*0.30,_hc[1]+nrm[1]*0.30,6.79),
                     (_hc[0]+nrm[0]*0.30+u[0]*0.32,_hc[1]+nrm[1]*0.30+u[1]*0.32,6.79),
                     (_hc[0]-nrm[0]*0.30+u[0]*0.32,_hc[1]-nrm[1]*0.30+u[1]*0.32,6.79),_LHEAD)
                _LAMPX.append((_wi,_pi,_side,float(_base[0]),float(_base[1])))
print('street lamps %d placed, %d skipped'%(_nlamp-_lamp_skip,_lamp_skip),flush=True)

# ---- overhead wires between the lamps that are already there ------------------------
# The owner asked for these by name (اعمدة كهربا واسلاك) and they are the cheapest thing
# in the file that makes the air over the street belong to a place rather than to a model:
# no new poles, no new placement rule, every span starts and ends on a pole that already
# survived the placement test. A wire is a vertical ribbon 0.06 m deep, so it faces the
# driver coming down the street, which is the one view that matters.
setL(6)
_LW=(0.105,0.100,0.098)
def _wire(x1,y1,x2,y2,z,sag,n=6,w=0.055,c=_LW):
    dx=x2-x1; dy=y2-y1; L=math.hypot(dx,dy)
    if L<1e-6: return 0
    for i in range(n):
        t0=i/float(n); t1=(i+1)/float(n)
        z0=z-sag*4.0*t0*(1.0-t0); z1=z-sag*4.0*t1*(1.0-t1)
        ax=x1+dx*t0; ay=y1+dy*t0; bx=x1+dx*t1; by=y1+dy*t1
        quad((ax,ay,z0),(bx,by,z1),(bx,by,z1+w),(ax,ay,z0+w),c)
    return 1
_LGRP={}
for _wi,_pi,_side,_lx,_ly in _LAMPX:
    _LGRP.setdefault((_wi,_pi,_side),[]).append((_lx,_ly))
_nspan=0; _nwire=0; _wlen=0.0
for _k,_lst in _LGRP.items():
    for _i in range(len(_lst)-1):
        (x1,y1),(x2,y2)=_lst[_i],_lst[_i+1]
        L=math.hypot(x2-x1,y2-y1)
        if L>90.0: continue
        _nspan+=1; _wlen+=L
        # three conductors on every span, each with its own sag: one taut cable over a
        # street reads as a wire, a loose bundle reads as a street that has been wired up
        # three times by three different people, which is what this one is.
        for _dz,_sf in ((0.00,1.00),(0.13,1.30),(0.26,0.80)):
            _nwire+=_wire(x1,y1,x2,y2,7.02-_dz,min(1.10,0.011*L*_sf))
print('overhead wires %d spans, %d wires, %.0f m of span'%(_nspan,_nwire,_wlen),flush=True)

# ---- knee to shoulder height where a player actually looks --------------------------
# The ground tone pass gave the open areas a colour; it did not give them a mass. The first
# attempt at this put the objects 8.5 m clear of every road, which is behind the buildings
# from any street the player drives, and none of them appeared in a frame. This version
# measures the distance to the tarmac EDGE rather than to a 9 m road buffer, so the clutter
# lines the verge and the footway margin - 2.5 to 7 m out from the kerb - which is the band
# a windscreen actually sees. Each object is two crossed quads plus a top, six triangles.
setL(6)
_DEB=[(0.560,0.535,0.480),(0.500,0.470,0.415),(0.415,0.400,0.370),
      (0.600,0.545,0.450),(0.345,0.320,0.290),(0.640,0.620,0.585)]
def _road_edge_dist(x,y):
    """Metres from (x, y) to the nearest carriageway edge, or 99 if there is no road near."""
    if _RTREE_L is None: return 99.0
    _pp=_PGP2(x,y); _best=99.0
    for _j in _RTREE_L.query(_pp.buffer(14.0)):
        _g,_w2=_RLINES[int(_j)]
        _d=_g.distance(_pp)-_w2*0.5
        if _d<_best: _best=_d
    return _best
_ndeb=0; _ncell=0
for _gx in np.arange(16.0,Wm-16.0,4.5):
    for _gy in np.arange(16.0,Hm-16.0,4.5):
        _h=_h01(_gx,_gy,71.0)
        if _h>0.62: continue
        _x=_gx+4.5*_h01(_gx,_gy,73.0); _y=_gy+4.5*_h01(_gx,_gy,79.0)
        if min(math.hypot(_x-959.2,_y-967.6),math.hypot(_x-1000.0,_y-1000.0))>260.0: continue
        _de=_road_edge_dist(_x,_y)
        if not (2.2<=_de<=9.0): continue
        _pp=_PGP2(_x,_y); _bad=False
        for _j in _BTREE.query(_pp.buffer(0.6)):
            if _BPOLY[int(_j)].intersects(_pp.buffer(0.6)): _bad=True; break
        if _bad: continue
        _ncell+=1
        _n=1+int(_h01(_gx,_gy,83.0)*3.0)
        for _k in range(_n):
            _ox=_x+(_h01(_gx+_k,_gy,89.0)-0.5)*4.0
            _oy=_y+(_h01(_gx,_gy+_k,97.0)-0.5)*4.0
            _de2=_road_edge_dist(_ox,_oy)
            if not (2.2<=_de2<=9.5): continue
            _r=0.30+0.60*_h01(_ox,_oy,101.0)
            _hgt=0.40+0.90*_h01(_ox,_oy,103.0)
            _col=_DEB[int(_h01(_ox,_oy,107.0)*len(_DEB))%len(_DEB)]
            _z0=0.070
            _cross(_ox,_oy,_z0,_z0+_hgt,_r,_r*0.85,_col)
            quad((_ox-_r,_oy-_r*0.85,_z0+_hgt),(_ox+_r,_oy-_r*0.85,_z0+_hgt),
                 (_ox+_r,_oy+_r*0.85,_z0+_hgt),(_ox-_r,_oy+_r*0.85,_z0+_hgt),
                 (_col[0]*0.88,_col[1]*0.88,_col[2]*0.88))
            _ndeb+=1
print('kerbside clutter %d objects in %d cells'%(_ndeb,_ncell),flush=True)

# green patches in the open ground between buildings: a soft quad plus a few scrub clumps
# standing 0.5 to 0.9 m proud, because a flat green quad on dust reads as paper
_npa=0
for _gx in np.arange(16.0,Wm-16.0,40.0):
    for _gy in np.arange(16.0,Hm-16.0,40.0):
        _x=_gx+6.0*(_h01(_gx,_gy,11.0)-0.5); _y=_gy+6.0*(_h01(_gx,_gy,13.0)-0.5)
        if _h01(_gx,_gy,17.0)>0.40:
            continue
        if not _clear(_x,_y,5.0,7.0):
            continue
        # Open ground means ground with buildings around it: a patch in the empty
        # countryside is a stamp on a map, not vegetation in a street.
        if not _BTREE.query(_PGP2(_x,_y).buffer(55.0)).size:
            continue
        _r=3.0+2.6*_h01(_gx,_gy,19.0)
        _c=_GRASS[int(_h01(_gx,_gy,23.0)*4.0)%4]
        # An irregular ring of 7 points, with a darker rim under it: a hard square of
        # green on dust reads as a debug overlay at 210 m.
        # Seven triangles per patch, one ring of points, and one scrub clump standing
        # proud. The rim band and the extra clumps cost three times this for a difference
        # nobody sees at 60 km/h, and the build has to stay inside the size we can hand over.
        _rim=[(_x+math.cos(_a)*_r*(0.80+0.34*_h01(_x+_a,_y,41.0)),
               _y+math.sin(_a)*_r*(0.80+0.34*_h01(_x,_y+_a,43.0)))
              for _a in [k*2*math.pi/7 for k in range(7)]]
        for _k in range(7):
            _a0=_rim[_k]; _a1=_rim[(_k+1)%7]
            _tri((_a0[0],_a0[1],0.070),(_a1[0],_a1[1],0.070),(_x,_y,0.070),_c)
        _sx=_x+(_h01(_gx,_gy,29.0)-0.5)*_r*1.1
        _sy=_y+(_h01(_gx,_gy,31.0)-0.5)*_r*1.1
        _cross(_sx,_sy,0.070,0.40+0.40*_h01(_sx,_sy,37.0),_r*0.28,_r*0.14,_SCRUB[int(_h01(_gx,_gy,23.0)*3)%3])
        _npa+=1
print('green patches %d'%_npa,flush=True)

tot=sum(len(v) for v in LAYERS.values())
print("total tris",tot,{k:len(v) for k,v in sorted(LAYERS.items())},flush=True)
# ---- backstop ground plane -----------------------------------------------------------
# The modelled ground is a real surface everywhere inside the frame, but a player who
# leaves the street must never see void, so one flat quad sits 5 cm under it and reaches
# 50 m past the frame edge on every side. Dusty earth, not pavement: this is the farmland
# and bare ground the village sits in.
setL(9)
_GD=(0.44,0.42,0.35)
# A border RING, not a cover: the four quads start at the raster's own edge (0..2020 on
# both axes) and run out to -3000/+5000. Nothing inside the raster is overlapped, so the
# plate cannot hide the canal, whose surface sits at -0.10, below this -0.05.
_RX0, _RX1, _RY0, _RY1 = 0.0, 2020.0, 0.0, 2020.0
_ZB = -0.05
# The canal runs out past the raster's west edge (to x -42.5) and its north edge (to
# y 2047.9) with its surface at -0.10, below this plate. A plain ring would cover those
# 16 triangles, so the water is cut out of the ring before it is triangulated.
from shapely.geometry import box as _BOX9
from shapely.ops import unary_union as _UU9
from shapely.ops import triangulate as _TR9
_RING = _BOX9(-3000.0, -3000.0, 5000.0, 5000.0).difference(_BOX9(_RX0, _RY0, _RX1, _RY1))
# THE COAST'S FOOTPRINT IS A THIRD HOLE IN THE RING. The ring is a plane at -0.05 and the whole
# coast strip lives outside the raster, so the ring lay over the beach and the sea and painted
# them out: lifting the water above it was not enough, because 5 to 15 cm does not beat a
# co-planar plane a few hundred metres away in a depth test. The strip's own ground is the
# surface there now, so the ring stops at its edge.
# The hole gets its own backstop, a plain plane at -2.0 under the footprint, so a coast that has
# not loaded yet or has failed is a two metre drop onto a flat plane rather than a hole in the
# world - the same safety the ring gives everywhere else.
_COAST_FOOT = _BOX9(-6.0, -5074.4, 2028.0, -1.4)
_RING = _RING.difference(_COAST_FOOT)
try:
    _WT = [Polygon([(t[0][0], t[0][1]), (t[1][0], t[1][1]), (t[2][0], t[2][1])])
           for t in LAYERS.get(5, [])]
    _WU = _UU9(_WT).buffer(0.25)
    _RING = _RING.difference(_WU)
except Exception as _e:
    print('ring water cut skipped:', _e, flush=True)
for _poly in ([_RING] if _RING.geom_type == 'Polygon' else list(getattr(_RING, 'geoms', []))):
    for _t9 in _TR9(_poly):
        if not _poly.contains(_t9.centroid): continue
        _c9 = list(_t9.exterior.coords)[:3]
        LAYERS.setdefault(9, []).append(((_c9[0][0], _c9[0][1], _ZB), (_c9[1][0], _c9[1][1], _ZB),
                                         (_c9[2][0], _c9[2][1], _ZB), _GD))
# the coast footprint's own backstop, 2 m down
_cb = _COAST_FOOT.bounds
for _tri in (((_cb[0], _cb[1]), (_cb[2], _cb[1]), (_cb[2], _cb[3])),
             ((_cb[0], _cb[1]), (_cb[2], _cb[3]), (_cb[0], _cb[3]))):
    # Sea colour, not earth: this plane is what shows if the coast fails to load, and beyond the
    # water's far edge it should read as water rather than as the field the sea was laid on.
    LAYERS.setdefault(9, []).append(((_tri[0][0], _tri[0][1], -2.0), (_tri[1][0], _tri[1][1], -2.0),
                                     (_tri[2][0], _tri[2][1], -2.0), (0.072, 0.144, 0.154)))
print('backstop ring triangles', len(LAYERS.get(9, [])), flush=True)
print('coast backstop plane at -2.0 over x %.1f..%.1f y %.1f..%.1f' % _cb, flush=True)

print('backstop ground plane -3000..5000 m at z -0.05',flush=True)
json.dump(PROPS_OUT,open(D+'props_fx.json','w'))
print('vehicle props written',len(PROPS_OUT),flush=True)

# The glb has no per-vehicle nodes, so the game cannot make the parked cars solid from the
# mesh alone. One row per vehicle, in the app's frame (x, height, -y), ground at y=0:
# centre, size as length x width x height, and yaw in degrees about the vertical.
_pv=[]
for _p in PROPS_OUT:
    if _p.get('kind') not in ('vehicle','tuktuk'): continue
    _r=_p['ring']
    _cx=sum(q[0] for q in _r)/len(_r); _cy=sum(q[1] for q in _r)/len(_r)
    _e=[]
    for _i in range(len(_r)):
        _q0=_r[_i]; _q1=_r[(_i+1)%len(_r)]
        _e.append((math.hypot(_q1[0]-_q0[0],_q1[1]-_q0[1]),_q0,_q1))
    _e.sort(key=lambda v:-v[0])
    _len=round(_e[0][0],2); _wid=round(_e[-1][0],2)
    _yaw=round(math.degrees(math.atan2(_e[0][2][1]-_e[0][1][1],_e[0][2][0]-_e[0][1][0]))%360.0,1)
    _ax=_yaw*math.pi/180.0
    _pv.append({'kind':_p['kind'],
                'centre':[round(_cx,2),0.0,round(-_cy,2)],
                'size':[_len,_wid,round(float(_p['h']),2)],
                'yaw_deg':_yaw,
                # unit vector along the vehicle's length in app coordinates, so the game
                # does not have to guess a yaw convention
                'axis':[round(math.cos(_ax),4),0.0,round(-math.sin(_ax),4)]})
json.dump(_pv,open(D+'parked_vehicles.json','w'),indent=1)
print('parked vehicles',len(_pv),flush=True)
pickle.dump(LAYERS,open(D+_os.environ.get('FX_OUT','tris_fx.pkl'),'wb'))
print("saved",flush=True)
