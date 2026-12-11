import pickle, math, os, numpy as np
T = pickle.load(open('tris_web.pkl','rb'))
eye = np.array([float(v) for v in os.environ.get('EYE','966.6,966.7,1.7').split(',')])
tgt = np.array([float(v) for v in os.environ.get('TGT','989.1,986.6,1.7').split(',')])
W,H = 1280,720; HF = math.radians(float(os.environ.get('FOV','62')))
PIX = [tuple(int(v) for v in p.split(',')) for p in os.environ.get('PIX','640,380').split(';')]
fwd = tgt-eye; fwd[2]=0; fwd/=np.linalg.norm(fwd)
up = np.array([0,0,1.0]); right = np.cross(fwd,up); right/=np.linalg.norm(right); up=np.cross(right,fwd)
fl = (W/2)/math.tan(HF/2)
best = {p:(1e9,None,None) for p in PIX}
def add(lay,P):
    cam = P-eye; zc = cam@fwd
    if (zc<0.55).all(): return
    zc = np.maximum(zc,0.55)
    sx = (cam@right)/zc*fl + W*0.5
    sy = H*0.5 - (cam@up)/zc*fl
    for (px,py) in PIX:
        if not (sx.min()<=px<=sx.max() and sy.min()<=py<=sy.max()): continue
        (ax,ay),(bx,by),(cx,cy)=(sx[0],sy[0]),(sx[1],sy[1]),(sx[2],sy[2])
        den=(by-cy)*(ax-cx)+(cx-bx)*(ay-cy)
        if abs(den)<1e-9: continue
        w1=((by-cy)*(px-cx)+(cx-bx)*(py-cy))/den
        w2=((cy-ay)*(px-cx)+(ax-cx)*(py-cy))/den
        w3=1-w1-w2
        if w1<-1e-6 or w2<-1e-6 or w3<-1e-6: continue
        z=w1*zc[0]+w2*zc[1]+w3*zc[2]
        if z<best[(px,py)][0]: best[(px,py)]=(float(z),lay,P)
for lay,v in T.items():
    if lay=='TXT': continue
    for e in v: add(lay, np.array([e[0],e[1],e[2]],float))
if T.get('TXT'):
    for e in T['TXT']: add('TXT', np.array([e[0],e[1],e[2]],float))
for p in PIX:
    z,lay,P = best[p]
    if P is None: print(p,'nothing'); continue
    c = P.mean(0)
    print('%s depth %.1f layer %s world (%.1f, %.1f, %.1f)'%(p,z,lay,c[0],c[1],c[2]))
