import json, math, numpy as np, cv2, functools
from PIL import Image, ImageDraw, ImageFont, ImageFilter
W,H=1920,1080
import os
ROOT=os.environ.get('VROOT','/home/claude')
FS=ROOT+'/fonts/Inter%5Bopsz,wght%5D.ttf'
FR=ROOT+'/fonts/CormorantGaramond%5Bwght%5D.ttf'
FP=ROOT+'/fonts/PlayfairDisplay%5Bwght%5D.ttf'
def font(path,size,wght=400):
    f=ImageFont.truetype(path,size)
    try: f.set_variation_by_axes([wght] if ('Cormorant' in path or 'Playfair' in path) else [14 if size<20 else 32, wght])
    except Exception: pass
    return f
def ease(u): u=min(max(u,0.),1.); return u*u*(3-2*u)
def easeio(u): u=min(max(u,0.),1.); return 0.5-0.5*math.cos(math.pi*u)
rng0=np.random.default_rng(3)
GRAIN=[(rng0.standard_normal((H//2,W//2))*1.0).astype(np.float32) for _ in range(6)]

# ---------------- geo ----------------
def merc(lon,lat):
    lat=np.clip(lat,-85,85)
    return lon, np.degrees(np.log(np.tan(np.pi/4+np.radians(lat)/2)))
@functools.lru_cache(None)
def load_geo():
    out=[]
    for fn,minarea in [('ne_50m_admin_0_countries',0),('ne_10m_admin_0_countries',0)]:
        d=json.load(open(f'{ROOT}/geo/{fn}.geojson'))
        polys=[]
        for f in d['features']:
            name=f['properties'].get('ADMIN')
            g=f['geometry']; P=g['coordinates'] if g['type']=='MultiPolygon' else [g['coordinates']]
            for p in P:
                ring=np.array(p[0],float)
                x,y=merc(ring[:,0],ring[:,1])
                arr=np.stack([x,y],1)
                polys.append(dict(name=name,xy=arr,bb=(arr[:,0].min(),arr[:,1].min(),arr[:,0].max(),arr[:,1].max())))
        out.append(polys)
    # full-resolution shoreline (GSHHG 'f', ~100 m) for regional close-ups, if fetched
    fine = []
    fp = f'{ROOT}/geo/hk_coast_f.geojson'
    if os.path.exists(fp):
        for f in json.load(open(fp))['features']:
            if f['properties'].get('level') != 'land': continue
            ring = np.array(f['geometry']['coordinates'][0], float)
            x, y = merc(ring[:, 0], ring[:, 1]); arr = np.stack([x, y], 1)
            fine.append(dict(name='fine', xy=arr, bb=(arr[:, 0].min(), arr[:, 1].min(), arr[:, 0].max(), arr[:, 1].max())))
    out.append(fine)
    return out

def chaikin(xy, it=2):
    """Corner-cutting smoothing for closed rings: removes the angular look of coarse coastline data."""
    for _ in range(it):
        q = np.roll(xy, -1, 0); xy = np.concatenate([0.75 * xy + 0.25 * q, 0.25 * xy + 0.75 * q], 1).reshape(-1, 2)
    return xy

KWC=(114.1903,22.3322); CANTON=(113.264,23.129); TOKYO=(139.69,35.69)
BOUNDARY_LAT=22.334
def hk_parts():
    lo,hi,_f=load_geo()
    parts=[p for p in hi if p['name']=='Hong Kong S.A.R.']
    # identify HK island (centroid near 114.18,22.26 in lon/lat)
    res={}
    for p in parts:
        cx=p['xy'][:,0].mean(); n=len(p['xy'])
        lat=np.degrees(2*np.arctan(np.exp(np.radians(p['xy'][:,1].mean())))-np.pi/2)
        if n>200: res['main']=p
        elif cx>114.1 and lat<22.3: res['island']=p
        elif cx<114.05: res['lantau']=p
        else: res.setdefault('other',[]).append(p)
    return res

class Cam:
    def __init__(s,lon,lat,ppd): s.cx,s.cy=merc(lon,lat); s.ppd=ppd
    def proj(s,xy):
        return np.stack([(xy[:,0]-s.cx)*s.ppd+W/2, -(xy[:,1]-s.cy)*s.ppd+H/2],1)
    def pt(s,lon,lat):
        x,y=merc(lon,lat); return ((x-s.cx)*s.ppd+W/2, -(y-s.cy)*s.ppd+H/2)

def cam_lerp(a,b,u):
    # zoom in log space, pan follows
    la=math.log(a[2]); lb=math.log(b[2]); z=math.exp(la+(lb-la)*u)
    # pan weighted so target stays stable while zooming
    w=(z-a[2])/(b[2]-a[2]) if abs(b[2]-a[2])>1e-6 else u
    return (a[0]+(b[0]-a[0])*w, a[1]+(b[1]-a[1])*w, z)

SEA=np.array([14,22,30],np.float32); LAND=np.array([40,45,44],np.float32); RIM=np.array([92,100,96],np.float32)
def background():
    yy,xx=np.mgrid[0:H,0:W].astype(np.float32)
    r=np.sqrt(((xx-W/2)/W)**2+((yy-H/2)/H)**2)
    img=np.zeros((H,W,3),np.float32)+SEA*(1.15-0.6*r)[...,None]
    return img
BG=None

def draw_map(cam,highlights=(),t=0.0,grat=True,lowres=None):
    global BG
    if BG is None: BG=background()
    img=BG.copy()
    lo,hi,fine=load_geo()
    polys=lo if cam.ppd<60 else (fine if (fine and cam.ppd>350) else hi)
    smooth = polys is not fine
    vx0=cam.cx-(W/2)/cam.ppd; vx1=cam.cx+(W/2)/cam.ppd; vy0=cam.cy-(H/2)/cam.ppd; vy1=cam.cy+(H/2)/cam.ppd
    mask=np.zeros((H,W),np.uint8)
    pts=[]
    for p in polys:
        b=p['bb']
        if b[2]<vx0 or b[0]>vx1 or b[3]<vy0 or b[1]>vy1: continue
        q=cam.proj(p['xy'])
        if (np.ptp(q[:,0])<1.2 and np.ptp(q[:,1])<1.2): continue
        if len(q) > 3:
            if not smooth:   # gridded high-res data: drop the stair-steps (simplify to 2.5 px), then round the corners
                q = cv2.approxPolyDP(q.astype(np.float32).reshape(-1, 1, 2), 2.5, True).reshape(-1, 2).astype(np.float64)
                if len(q) > 3: q = chaikin(q, 3)
            else: q = chaikin(q, 2 if cam.ppd > 200 else 1)
        pts.append(np.round(q*16).astype(np.int32))
    if pts: cv2.fillPoly(mask,pts,255,lineType=cv2.LINE_AA,shift=4)
    m=mask.astype(np.float32)/255
    # graticule
    if grat:
        g=np.zeros((H,W),np.uint8)
        step=10 if cam.ppd<40 else (2 if cam.ppd<300 else 0.5)
        for lon in np.arange(math.floor(vx0/step)*step,vx1+step,step):
            x=int((lon-cam.cx)*cam.ppd+W/2); cv2.line(g,(x,0),(x,H),40,1,cv2.LINE_AA)
        for lat in np.arange(-80,85,step):
            _,y=merc(0,lat); yy=int(-(y-cam.cy)*cam.ppd+H/2)
            if 0<=yy<H: cv2.line(g,(0,yy),(W,yy),40,1,cv2.LINE_AA)
        img+= (g.astype(np.float32)/255*28*(1-m))[...,None]
    # land with inner rim light
    blur=cv2.GaussianBlur(m,(0,0),6)
    rim=np.clip(m-blur,0,1)*2.2
    shade=cv2.GaussianBlur(m,(0,0),40)
    landcol=LAND[None,None,:]*(0.8+0.35*shade[...,None])
    img=img*(1-m[...,None])+landcol*m[...,None]+RIM*rim[...,None]*0.6
    # coastal glow into sea
    glow=cv2.GaussianBlur(m,(0,0),14)*(1-m)
    img+=np.array([30,44,52],np.float32)*glow[...,None]*0.5
    for (P,col,alpha,glowa) in highlights:
        hm=np.zeros((H,W),np.uint8)
        qs=[np.round((chaikin(cam.proj(pp['xy']), 2) if pp.get('name') != 'fine' else cam.proj(pp['xy']))*16).astype(np.int32) for pp in P]
        cv2.fillPoly(hm,qs,255,lineType=cv2.LINE_AA,shift=4)
        h=hm.astype(np.float32)/255*alpha
        c=np.array(col,np.float32)
        img=img*(1-h[...,None]*0.75)+c*h[...,None]*0.75
        e=np.zeros((H,W),np.uint8); cv2.polylines(e,qs,True,255,2,cv2.LINE_AA,shift=4)
        eg=cv2.GaussianBlur(e.astype(np.float32)/255,(0,0),6)
        img+=c*(e.astype(np.float32)/255*alpha*0.9+eg*alpha*glowa)[...,None]
    return img

def finish(img,t,vig=0.55,grain=5.0):
    yy,xx=np.ogrid[0:H,0:W]
    r2=((xx-W/2)/(W/2))**2*0.6+((yy-H/2)/(H/2))**2*0.6
    img=img*(1-vig*np.clip(r2,0,1)**1.5)[...,None]
    g=cv2.resize(GRAIN[int(round(t*30))%6],(W,H),interpolation=cv2.INTER_LINEAR)
    img=img+g[...,None]*grain
    return np.clip(img,0,255).astype(np.uint8)

# ---------- text sprites ----------
@functools.lru_cache(None)
def sprite(text,size=26,wght=500,sp=None,serif=False,color=(235,232,224)):
    f=font(FR if serif else FS,size,wght)
    sp=sp if sp is not None else (0 if serif else max(2,size//4))
    tw=int(sum(f.getlength(c) for c in text)+sp*(len(text)-1))+40
    th=int(size*1.6)+20
    im=Image.new('RGBA',(tw,th),(0,0,0,0)); d=ImageDraw.Draw(im)
    x=20
    for ch in text: d.text((x,th/2),ch,font=f,fill=color+(255,),anchor='lm'); x+=f.getlength(ch)+sp
    a=np.array(im).astype(np.float32)
    sh=np.array(im.filter(ImageFilter.GaussianBlur(5))).astype(np.float32)
    return a,sh
def blit(img,text,cx,cy,alpha=1.0,**kw):
    a,sh=sprite(text,**kw)
    h,w=a.shape[:2]; x0=int(cx-w/2); y0=int(cy-h/2)
    xs0,ys0=max(0,x0),max(0,y0); xs1,ys1=min(W,x0+w),min(H,y0+h)
    if xs1<=xs0 or ys1<=ys0 or alpha<=0: return
    sub=a[ys0-y0:ys1-y0, xs0-x0:xs1-x0]; ssh=sh[ys0-y0:ys1-y0, xs0-x0:xs1-x0]
    reg=img[ys0:ys1,xs0:xs1]
    sa=ssh[...,3:4]/255*alpha*0.8; reg[:]=reg*(1-sa)
    aa=sub[...,3:4]/255*alpha; reg[:]=reg*(1-aa)+sub[...,:3]*aa

def marker(img,x,y,t,col=(255,255,255),r=7,pulse=True,alpha=1.0):
    ov=np.zeros((H,W),np.float32)
    cv2.circle(ov,(int(x*16),int(y*16)),int(r*16),1.0,-1,cv2.LINE_AA,4)
    if pulse:
        ph=(t*0.7)%1.0
        cv2.circle(ov,(int(x*16),int(y*16)),int((r+ph*48)*16),float(1-ph),2,cv2.LINE_AA,4)
    g=cv2.GaussianBlur(ov,(0,0),8)
    c=np.array(col,np.float32)
    a=np.clip(ov+g*0.8,0,1)*alpha
    img[:]=img*(1-a[...,None])+c*a[...,None]

def stamp(img,text,sub,t,t0=0.6,dur=99):
    a=min(1,max(0,(t-t0)/0.6))*min(1,max(0,(t0+dur-t)/0.6))
    if a<=0: return
    blit(img,text,0,0,0)  # warm cache
    # left aligned: compute width
    s,_=sprite(text,26,500)
    blit(img,text,110+s.shape[1]/2-20,955,a,size=26,wght=500)
    cv2.rectangle(img,(110,920),(150,922),(235,232,224),-1) if a>0.5 else None
    if sub:
        s2,_=sprite(sub,20,400,color=(200,198,190)); blit(img,sub,110+s2.shape[1]/2-20,995,a*0.8,size=20,wght=400,color=(200,198,190))

# ---------------- shots ----------------
def poly_lonlat(P):
    return P
def shot_world(t,dur):
    u=easeio(t/dur)
    a=(60,25,5.2); b=(112,25,38)
    lon,lat,z=cam_lerp((a[0],a[1],a[2]),(b[0],b[1],b[2]),u)
    cam=Cam(lon,lat,z); img=draw_map(cam,t=t)
    x,y=cam.pt(*KWC); marker(img,x,y,t,(255,214,150),6,alpha=min(1,max(0,(t-dur*0.45)/0.8)))
    blit(img,'CHINA',*cam.pt(104,33),alpha=min(1,max(0,(t-dur*0.3)/1.0)),size=40,wght=500)
    blit(img,'HONG KONG',x,y+46,alpha=min(1,max(0,(t-dur*0.55)/0.8)),size=22,wght=500)
    return finish(img,t)

def hk_view(t,dur,a,b,hl=(),labels=(),markers=(),st=None):
    u=easeio(t/dur); lon,lat,z=cam_lerp(a,b,u); cam=Cam(lon,lat,z)
    img=draw_map(cam,highlights=hl(t,u) if callable(hl) else hl,t=t)
    for (txt,lo,la,al,sz) in (labels(t,u) if callable(labels) else labels):
        blit(img,txt,*cam.pt(lo,la),alpha=al,size=sz,wght=500)
    for (lo,la,col,al) in (markers(t,u) if callable(markers) else markers):
        marker(img,*cam.pt(lo,la),t,col,6,alpha=al)
    if st: stamp(img,st[0],st[1],t)
    return finish(img,t)

def fade_in(t,t0,d=0.8): return min(1,max(0,(t-t0)/d))
RED=(70,85,215)  # BGR? we use RGB arrays -> define as RGB
RED=(215,85,70); GOLD=(225,180,80); WHITE=(240,238,230)
def parts():
    p=hk_parts(); return p
def shot_1842(t,dur):
    p=parts()
    hl=lambda t,u: [([p['island']],RED,fade_in(t,1.0,1.5),0.6)]
    lab=lambda t,u: [('HONG KONG ISLAND',114.19,22.235,fade_in(t,1.6),22),('KOWLOON',114.17,22.36,fade_in(t,2.4)*0.85,18),('CHINA',114.05,22.62,0.8,30)]
    return hk_view(t,dur,(114.15,22.40,900),(114.17,22.32,1500),hl,lab,st=('1842','HONG KONG ISLAND CEDED TO BRITAIN'))
def shot_1842b(t,dur):
    p=parts()
    hl=[([p['island']],RED,1.0,0.6)]
    mk=lambda t,u:[(KWC[0],KWC[1],(255,214,150),fade_in(t,0.8))]
    lab=lambda t,u:[('HONG KONG ISLAND',114.19,22.24,1,20),('ACROSS THE HARBOUR',114.18,22.30,fade_in(t,1.2)*0.8,16)]
    return hk_view(t,dur,(114.17,22.32,1500),(114.18,22.30,3200),hl,lab,mk)
def nt_sweep(p,u):
    # lease reveal: clip NT polygon progressively from north
    return u
def shot_1898(t,dur):
    p=parts()
    def hl(t,u):
        a=fade_in(t,1.2,2.5)
        return [([p['island']],RED,0.55,0.0),([p['main']],RED,a,0.7),([p['lantau']]+p.get('other',[]),RED,a*0.9,0.4)]
    lab=lambda t,u:[('NEW TERRITORIES',114.12,22.44,fade_in(t,2.5),26),('LEASED FOR 99 YEARS',114.12,22.41,fade_in(t,3.2)*0.85,18)]
    return hk_view(t,dur,(114.1,22.36,1100),(114.12,22.38,1300),hl,lab,st=('1898','CONVENTION OF PEKING'))
def kowloon_view(t,dur,a,b,extra=None,st=None):
    p=parts()
    def hl(t,u): return [([p['main']],RED,0.9,0.3)]
    img_t=hk_view(t,dur,a,b,hl,(),(),st)
    return img_t
def shot_split(t,dur,which=0):
    p=parts()
    u=easeio(t/dur); a=(114.19,22.333,1900); b=(114.19,22.333,2500)
    lon,lat,z=cam_lerp(a,b,u); cam=Cam(lon,lat,z)
    img=draw_map(cam,highlights=[([p['main']],RED,0.85,0.2)],t=t,grat=False)
    x,y=cam.pt(*KWC); s=11
    sq=np.array([[x-s,y-s],[x+s,y-s],[x+s,y+s],[x-s,y+s]])
    cv2.fillPoly(img,[np.round(sq*16).astype(np.int32)],(40,45,44),cv2.LINE_AA,4)
    cv2.polylines(img,[np.round(sq*16).astype(np.int32)],True,(240,238,230),3,cv2.LINE_AA,4)
    if which==0:
        blit(img,'THE WALLED CITY',x,y-s-40,fade_in(t,0.5),size=24,wght=500)
        blit(img,'NOT PART OF THE LEASE',x,y+s+40,fade_in(t,1.3)*0.85,size=18,wght=500)
    else:
        blit(img,'BRITAIN',x-420,y-30,fade_in(t,0.4),size=40,wght=500); blit(img,'CONTROLLED THE LAND AROUND IT',x-420,y+20,fade_in(t,0.9)*0.8,size=18)
        blit(img,'CHINA',x+420,y-30,fade_in(t,1.6),size=40,wght=500); blit(img,'CLAIMED THE LAND ITSELF',x+420,y+20,fade_in(t,2.1)*0.8,size=18)
    return finish(img,t)
def shot_1941(t,dur):
    u=easeio(t/dur); lon,lat,z=cam_lerp((126,29,34),(123,28,40),u); cam=Cam(lon,lat,z)
    lo,hi,_f=load_geo(); jp=[p for p in lo if p['name']=='Japan']
    img=draw_map(cam,highlights=[(jp,RED,fade_in(t,0.5,1.2),0.6)],t=t)
    x0,y0=cam.pt(*TOKYO); x1,y1=cam.pt(*KWC)
    k=ease(min(1,max(0,(t-1.2)/max(dur*0.5,1))))
    pts=[]
    for i in range(int(64*k)+1):
        s=i/64; mx=(x0+x1)/2; my=min(y0,y1)-60
        px=(1-s)**2*x0+2*(1-s)*s*mx+s*s*x1; py=(1-s)**2*y0+2*(1-s)*s*my+s*s*y1; pts.append((px,py))
    if len(pts)>1:
        ov=np.zeros((H,W),np.float32); cv2.polylines(ov,[np.round(np.array(pts)*16).astype(np.int32)],False,1.0,3,cv2.LINE_AA,4)
        g=cv2.GaussianBlur(ov,(0,0),6); a=np.clip(ov+g,0,1)
        img[:]=img*(1-a[...,None])+np.array(RED,np.float32)*a[...,None]
    marker(img,x1,y1,t,(255,214,150),6,alpha=fade_in(t,dur*0.6))
    blit(img,'JAPAN',*cam.pt(138,38.5),fade_in(t,0.6),size=30,wght=500)
    blit(img,'HONG KONG',x1,y1+40,fade_in(t,dur*0.6),size=20,wght=500)
    stamp(img,'DECEMBER 1941',None,t)
    return finish(img,t)
def shot_canton(t,dur):
    u=easeio(t/dur); lon,lat,z=cam_lerp((113.9,22.8,320),(113.7,22.9,420),u); cam=Cam(lon,lat,z)
    img=draw_map(cam,t=t)
    x,y=cam.pt(*CANTON); marker(img,x,y,t*1.6,(255,140,60),9,alpha=fade_in(t,0.3))
    xk,yk=cam.pt(*KWC); marker(img,xk,yk,t,(255,214,150),5,pulse=False,alpha=0.9)
    blit(img,'CANTON',x,y-46,fade_in(t,0.5),size=26,wght=500); blit(img,'(GUANGZHOU)',x,y-14-60+90,fade_in(t,0.9)*0.7,size=16)
    blit(img,'WALLED CITY',xk,yk+36,0.8,size=16)
    stamp(img,'BRITISH CONSULATE BURNED','JANUARY 1948',t)
    return finish(img,t)
def shot_1984(t,dur,phase=0):
    p=parts()
    def hl(t,u):
        a=fade_in(t,0.8,2.0) if phase>=1 else 0.0
        col=GOLD
        allp=[p['main'],p['island'],p['lantau']]+p.get('other',[])
        if phase==0: return [([p['main'],p['lantau']]+p.get('other',[]),RED,0.75,0.2),([p['island']],RED,0.75,0.2)]
        return [(allp,RED,0.75*(1-a),0.2),(allp,col,a,0.6)]
    lab=lambda t,u:[('1997',114.14,22.55,fade_in(t,1.5) if phase>=1 else 0,64)]
    a=(114.14,22.38,1000) if phase<2 else (114.16,22.36,1200); b=(114.14,22.38,1150) if phase<2 else (114.19,22.34,2300)
    st=('1984','SINO-BRITISH JOINT DECLARATION') if phase==1 else None
    return hk_view(t,dur,a,b,hl,lab,(lambda t,u:[(KWC[0],KWC[1],(255,214,150),fade_in(t,1.0))]) if phase==2 else (),st)

# ---------------- treaty document ----------------
CLAUSE=("It is at the same time agreed that within the city of Kowloon the Chinese officials now stationed there shall "
        "continue to exercise jurisdiction except so far as may be inconsistent with the military requirements for the defence of Hong Kong.")
@functools.lru_cache(None)
def paper():
    PW,PH=2400,3200
    rng=np.random.default_rng(5)
    base=np.zeros((PH,PW,3),np.float32)+np.array([222,208,178],np.float32)
    n=cv2.resize(rng.standard_normal((PH//16,PW//16)).astype(np.float32),(PW,PH),interpolation=cv2.INTER_CUBIC)
    f=rng.standard_normal((PH,PW)).astype(np.float32)
    base+=n[...,None]*9+f[...,None]*4
    yy,xx=np.mgrid[0:PH,0:PW].astype(np.float32)
    edge=np.minimum(np.minimum(xx,PW-xx),np.minimum(yy,PH-yy))
    base*= (0.78+0.22*np.clip(edge/220,0,1))[...,None]
    for k in range(5):
        cx,cy,r=rng.uniform(0,PW),rng.uniform(0,PH),rng.uniform(150,500)
        st=np.exp(-((xx-cx)**2+(yy-cy)**2)/(2*r*r))
        base-=st[...,None]*np.array([18,22,30],np.float32)*rng.uniform(0.3,0.9)
    im=Image.fromarray(np.clip(base,0,255).astype(np.uint8)); d=ImageDraw.Draw(im)
    ink=(48,38,30)
    ft=font(FP,74,600); fb=font(FR,58,500); fs=font(FR,46,500)
    def center(y,txt,f): d.text((PW/2,y),txt,font=f,fill=ink,anchor='ms')
    center(330,'CONVENTION',ft); center(420,'BETWEEN GREAT BRITAIN AND CHINA',font(FP,46,500))
    center(490,'RESPECTING AN EXTENSION OF HONG KONG TERRITORY',font(FP,40,500))
    center(580,'Signed at Peking, 9th June, 1898',fs)
    d.line([(PW/2-260,640),(PW/2+260,640)],fill=ink,width=3)
    body=("Whereas it has for many years past been recognised that an extension of Hong Kong territory is necessary "
          "for the proper defence and protection of the Colony, it has now been agreed between the Governments of "
          "Great Britain and China that the limits of British territory shall be enlarged under lease to the extent "
          "indicated generally on the annexed map. The term of this lease shall be ninety-nine years.")
    def wrap(txt,f,maxw):
        words=txt.split(); lines=[]; cur=''
        for w_ in words:
            tst=(cur+' '+w_).strip()
            if f.getlength(tst)>maxw: lines.append(cur); cur=w_
            else: cur=tst
        lines.append(cur); return lines
    y=780; lh=82
    for ln in wrap(body,fb,PW-520): d.text((260,y),ln,font=fb,fill=ink); y+=lh
    y+=60; cl_top=y
    clines=wrap(CLAUSE,fb,PW-520)
    rects=[]
    for ln in clines:
        d.text((260,y),ln,font=fb,fill=ink); rects.append((250,y-6,260+fb.getlength(ln)+10,y+70)); y+=lh
    y+=60
    more=("It is further understood that there will be no expropriation or expulsion of the inhabitants of the district "
          "included within the extension, and that if land is required for public offices, fortifications, or the like "
          "official purposes, it shall be bought at a fair price.")
    for ln in wrap(more,fb,PW-520): d.text((260,y),ln,font=fb,fill=ink); y+=lh
    arr=np.array(im).astype(np.float32)
    arr=cv2.GaussianBlur(arr,(0,0),0.7)
    return arr,rects
def shot_doc(t,dur,phase=0):
    P,rects=paper(); PH,PW=P.shape[:2]
    u=easeio(t/dur)
    if phase==0: s0,s1,c0,c1,r0,r1=0.30,0.42,(PW/2,PH*0.42),(PW/2,PH*0.45),-0.03,-0.015
    else: s0,s1,c0,c1,r0,r1=0.50,0.66,(PW*0.42,rects[0][1]+120),(PW*0.55,rects[-1][1]),-0.012,0.004
    s=s0+(s1-s0)*u; cx=c0[0]+(c1[0]-c0[0])*u; cy=c0[1]+(c1[1]-c0[1])*u; rot=r0+(r1-r0)*u
    src=P.copy()
    if phase==1:
        k=min(1,max(0,(t-0.8)/(dur*0.75))); total=sum(r[2]-r[0] for r in rects); acc=0
        for (x0,y0,x1,y1) in rects:
            w=x1-x0; frac=min(1,max(0,(k*total-acc)/w)); acc+=w
            if frac>0:
                xe=int(x0+w*frac); reg=src[y0:y1,x0:xe]
                src[y0:y1,x0:xe]=reg*0.55+np.array([238,196,70],np.float32)*0.45*(reg/230)**0.3
    M=cv2.getRotationMatrix2D((cx,cy),math.degrees(rot),s); M[0,2]+=W/2-cx; M[1,2]+=H/2-cy
    bg=np.zeros((H,W,3),np.float32)+np.array([24,20,18],np.float32)
    yy,xx=np.ogrid[0:H,0:W]; r=np.sqrt(((xx-W*0.45)/W)**2+((yy-H*0.4)/H)**2)
    bg*= (1.5-1.2*r)[...,None]
    pm=cv2.warpAffine(np.ones((PH,PW),np.float32),M,(W,H),flags=cv2.INTER_LINEAR)
    sh=cv2.GaussianBlur(cv2.warpAffine(np.ones((PH,PW),np.float32),M,(W,H)),(0,0),25)
    sh=np.roll(np.roll(sh,18,0),12,1)
    img=bg*(1-0.7*sh[...,None])
    pw=cv2.warpAffine(src,M,(W,H),flags=cv2.INTER_AREA if s<0.5 else cv2.INTER_LINEAR)
    light=(1.08-0.7*r)[...,None]
    img=img*(1-pm[...,None])+pw*light*pm[...,None]
    # shallow depth of field toward edges
    bl=cv2.GaussianBlur(img,(0,0),4); dd=np.clip((r-0.35)*2.5,0,1)[...,None]
    img=img*(1-dd)+bl*dd
    if phase==0: stamp(img,'THE 1898 LEASE','CONVENTION OF PEKING',t)
    return finish(img,t,grain=6)

# ---------------- counters & charts ----------------
@functools.lru_cache(None)
def dots_layout(n=33000):
    rng=np.random.default_rng(9)
    cols=300; rows=110; idx=rng.permutation(cols*rows)[:n]
    x=(idx%cols)/cols; y=(idx//cols)/rows
    order=np.argsort(rng.random(n)+ (x*0.3))
    return x[order],y[order]
def shot_counter(t,dur):
    img=np.zeros((H,W,3),np.float32)+np.array([12,14,18],np.float32)
    n=33000; k=ease(min(1,t/(dur*0.7))); m=int(n*k)
    x,y=dots_layout()
    X=(560+x[:m]*1240).astype(np.int32); Y=(330+y[:m]*455).astype(np.int32)
    lay=np.zeros((H,W),np.float32); np.add.at(lay,(Y,X),1.0)
    lay=cv2.GaussianBlur(lay,(0,0),0.9)*4.0
    img+=np.array([235,200,140],np.float32)*np.clip(lay,0,1)[...,None]
    img+=np.array([235,200,140],np.float32)*cv2.GaussianBlur(lay,(0,0),12)[...,None]*0.35
    cv2.rectangle(img,(548,318),(1812,798),(70,72,76),1,cv2.LINE_AA)
    num=int(round(n*k/10)*10) if k<1 else n
    blit(img,f'{num:,}',300,520,1,size=110,wght=500,serif=True,sp=0)
    blit(img,'PEOPLE',300,610,1,size=22,wght=500)
    a=fade_in(t,dur*0.55)
    blit(img,'2.6 HECTARES  ·  LESS THAN FOUR FOOTBALL PITCHES',1180,850,a*0.85,size=18,wght=500)
    return finish(img,t)
def shot_popchart(t,dur):
    img=np.zeros((H,W,3),np.float32)+np.array([12,14,18],np.float32)
    x0,x1,y0,y1=330,1650,820,250
    def X(yr): return x0+(yr-1895)/(1990-1895)*(x1-x0)
    def Y(v): return y0-(v/35000)*(y0-y1)
    for v in [10000,20000,30000]:
        cv2.line(img,(x0,int(Y(v))),(x1,int(Y(v))),(40,42,46),1,cv2.LINE_AA); blit(img,f'{v:,}',x0-70,Y(v),0.6,size=16)
    for yr in [1900,1925,1950,1975]:
        blit(img,str(yr),X(yr),y0+36,0.6,size=16)
    cv2.line(img,(x0,y0),(x1,y0),(90,92,96),1,cv2.LINE_AA)
    pts=[(1898,700),(1971,10004),(1987,33000)]
    k=ease(min(1,max(0,(t-0.6)/(dur*0.65))))
    seg=[]
    for i in range(len(pts)-1):
        for s in np.linspace(0,1,40): seg.append(((1-s)*pts[i][0]+s*pts[i+1][0],(1-s)*pts[i][1]+s*pts[i+1][1]))
    m=max(2,int(len(seg)*k)); P=np.array([(X(a),Y(b)) for a,b in seg[:m]])
    ov=np.zeros((H,W),np.float32); cv2.polylines(ov,[np.round(P*16).astype(np.int32)],False,1.0,3,cv2.LINE_AA,4)
    g=cv2.GaussianBlur(ov,(0,0),7); a=np.clip(ov+g*0.9,0,1)
    col=np.array([235,170,90],np.float32); img[:]=img*(1-a[...,None])+col*a[...,None]
    for (yr,v),lab in zip(pts,['~700','~10,000*','~33,000']):
        if X(yr)<=P[-1,0]+1 and lab:
            marker(img,X(yr),Y(v),t,(240,220,180),5,pulse=False)
            blit(img,lab,X(yr),Y(v)-38,1,size=22,wght=500)
    blit(img,'*1971 CENSUS, WIDELY THOUGHT TO BE AN UNDERCOUNT',W/2,1000,fade_in(t,dur*0.6)*0.6,size=14)
    blit(img,'POPULATION OF THE WALLED CITY',W/2,150,fade_in(t,0.3),size=24,wght=500)
    return finish(img,t)
def shot_bignum(t,dur):
    img=np.zeros((H,W,3),np.float32)+np.array([12,14,18],np.float32)
    k=ease(min(1,max(0,(t-0.3)/(dur*0.6)))); v=int(1200000*k/1000)*1000
    blit(img,f'{v:,}',W/2,500,1,size=170,wght=500,serif=True,sp=0)
    blit(img,'PEOPLE PER SQUARE KILOMETRE',W/2,640,fade_in(t,0.6),size=24,wght=500)
    return finish(img,t)
def shot_ratio(t,dur,phase=1):
    img=np.zeros((H,W,3),np.float32)+np.array([12,14,18],np.float32)
    s=34; gap=6
    cx0=420; cy=560
    a=fade_in(t,0.3)
    cv2.rectangle(img,(cx0-s//2,cy-s//2),(cx0+s//2,cy+s//2),(170,180,195),-1,cv2.LINE_AA)
    blit(img,'MANHATTAN',cx0,cy+80,a,size=20,wght=500); blit(img,'~28,000',cx0,cy+115,a*0.8,size=18)
    k=0 if phase==0 else ease(min(1,max(0,(t-0.4)/(dur*0.6)))); n=int(43*k)
    gx0=900
    for i in range(43):
        if i>=n: break
        r,c=divmod(i,9); x=gx0+c*(s+gap); y=cy-2*(s+gap)+r*(s+gap)
        cv2.rectangle(img,(x-s//2,y-s//2),(x+s//2,y+s//2),(215,110,80),-1,cv2.LINE_AA)
    blit(img,'THE WALLED CITY',gx0+4*(s+gap),cy+2*(s+gap)+90,0 if phase==0 else fade_in(t,0.3),size=20,wght=500)
    blit(img,f'{max(1,n)}×' if n>1 else '',gx0+4*(s+gap),cy-2*(s+gap)-80,fade_in(t,1.0),size=60,wght=500,serif=True,sp=0)
    blit(img,'PEOPLE PER SQUARE KILOMETRE',W/2,170,fade_in(t,0.2),size=22,wght=500)
    return finish(img,t)

def shot_pitches(t,dur):
    img=np.zeros((H,W,3),np.float32)+np.array([12,14,18],np.float32)
    # walled city footprint ~210x120 m vs 4 pitches 105x68 m (2x2 grid = 210x136)
    sc=3.2; cx,cy=W/2,H/2+10
    a=ease(min(1,max(0,(t-0.3)/1.2)))
    x0,y0=cx-105*sc,cy-60*sc
    ov=np.zeros((H,W),np.float32)
    cv2.rectangle(ov,(int(x0),int(y0)),(int(x0+210*sc),int(y0+120*sc)),1.0,-1)
    img+= np.array([215,110,80],np.float32)*ov[...,None]*0.55*a
    k=ease(min(1,max(0,(t-1.5)/1.6)))
    for i in range(2):
        for j in range(2):
            px=cx-105*sc+i*105*sc; py=cy-68*sc+j*68*sc
            if k>0:
                pts=np.array([[px,py],[px+105*sc,py],[px+105*sc,py+68*sc],[px,py+68*sc]])
                cv2.polylines(img,[np.round(pts*16).astype(np.int32)],True,(235,232,224),2,cv2.LINE_AA,4)
                cv2.line(img,(int(px+52.5*sc),int(py)),(int(px+52.5*sc),int(py+68*sc)),(160,160,155),1,cv2.LINE_AA)
                cv2.circle(img,(int(px+52.5*sc),int(py+34*sc)),int(9.15*sc),(160,160,155),1,cv2.LINE_AA)
    blit(img,'THE WALLED CITY',cx,y0-40,a,size=24,wght=500)
    blit(img,'FOUR FOOTBALL PITCHES',cx,cy+68*sc+50,k,size=20,wght=500)
    return finish(img,t)

def shot_doc_macro(t,dur):
    P,rects=paper(); PH,PW=P.shape[:2]
    u=easeio(t/dur); s=0.95+0.35*u
    cx=rects[0][0]+260+u*500; cy=rects[0][1]+50+u*40
    M=cv2.getRotationMatrix2D((cx,cy),-1.5+1.0*u,s); M[0,2]+=W/2-cx; M[1,2]+=H/2-cy
    img=cv2.warpAffine(P,M,(W,H),flags=cv2.INTER_LINEAR)
    yy,xx=np.ogrid[0:H,0:W]; r=np.sqrt(((xx-W/2)/W)**2+((yy-H/2)/H)**2)
    img=img*(1.12-0.9*r)[...,None]
    bl=cv2.GaussianBlur(img,(0,0),7); dd=np.clip((np.abs(yy-H/2)/H-0.12)*4,0,1)[...,None]
    img=img*(1-dd)+bl*dd
    return finish(img,t,grain=6)

MG={'k_counter':shot_counter,'k_scale':shot_pitches,'k_answer':shot_doc_macro,'m_world':shot_world,'m_1842':shot_1842,'m_1842b':shot_1842b,'m_1898':shot_1898,'doc_a':lambda t,d:shot_doc(t,d,0),'doc_b':lambda t,d:shot_doc(t,d,1),
    'm_split':lambda t,d:shot_split(t,d,0),'m_split2':lambda t,d:shot_split(t,d,1),'m_1941':shot_1941,'m_canton':shot_canton,
    'm_1984':lambda t,d:shot_1984(t,d,1),'m_1984b':lambda t,d:shot_1984(t,d,1),'m_1984c':lambda t,d:shot_1984(t,d,2),
    'c_counter':shot_counter,'density':shot_popchart,'density2':shot_bignum,'density3':lambda t,d:shot_ratio(t,d,0),'density4':lambda t,d:shot_ratio(t,d,1)}

# ================= v7 story graphics =================
GOLDC=(255,214,150); BLUE=(120,190,255)
def arc_pts(p0, p1, bend=0.18, n=96):
    (x0, y0), (x1, y1) = p0, p1; mx, my = (x0 + x1) / 2, (y0 + y1) / 2
    dx, dy = x1 - x0, y1 - y0; cx, cy = mx - dy * bend, my + dx * bend * 0 - abs(dx) * bend
    s = np.linspace(0, 1, n)[:, None]
    return (1 - s) ** 2 * np.array([x0, y0]) + 2 * (1 - s) * s * np.array([cx, cy]) + s * s * np.array([x1, y1])
def glow_line(img, P, col, k=1.0, w=3):
    if k <= 0 or len(P) < 2: return None
    m = max(2, int(len(P) * min(1, k))); Q = P[:m]
    ov = np.zeros((H, W), np.float32); cv2.polylines(ov, [np.round(Q * 16).astype(np.int32)], False, 1.0, w, cv2.LINE_AA, 4)
    g = cv2.GaussianBlur(ov, (0, 0), 7); a = np.clip(ov + g * 0.9, 0, 1)
    img[:] = img * (1 - a[..., None]) + np.array(col, np.float32) * a[..., None]
    return Q[-1]
def world_cam(t, dur, a=(15, 22, 4.6), b=(25, 22, 5.2)):
    u = easeio(t / dur); lon, lat, z = cam_lerp(a, b, u); return Cam(lon, lat, z)
CITIES = {'HONG KONG': (114.17, 22.30), 'SINGAPORE': (103.82, 1.35), 'AUSTRALIA': (151.2, -33.87), 'CANADA': (-123.1, 49.28),
          'UNITED STATES': (-74.0, 40.7), 'BRITAIN': (-0.12, 51.5), 'TAIWAN': (121.56, 25.03)}
def shot_godber_accounts(t, dur):
    cam = world_cam(t, dur); img = draw_map(cam, t=t)
    order = ['HONG KONG', 'SINGAPORE', 'AUSTRALIA', 'CANADA', 'UNITED STATES', 'BRITAIN']
    for i, c in enumerate(order):
        a = fade_in(t, 0.5 + i * dur * 0.11, 0.5)
        if a <= 0: continue
        x, y = cam.pt(*CITIES[c]); marker(img, x, y, t + i * 0.3, GOLDC, 6, alpha=a)
        blit(img, c, x, y + 34, a, size=18, wght=500)
    k = ease(min(1, max(0, (t - 0.4) / (dur * 0.7)))); v = int(4400000 * k / 10000) * 10000
    blit(img, f'HK$ {v:,}', W / 2, 150, 1, size=64, wght=500, serif=True, sp=0)
    stamp(img, 'CHIEF SUPERINTENDENT PETER GODBER', 'BANK ACCOUNTS IN SIX COUNTRIES · 1973', t)
    return finish(img, t)
def shot_flight(t, dur, frm, to, label, sub, via=()):
    cam = world_cam(t, dur, (60, 30, 4.8), (55, 32, 5.4)); img = draw_map(cam, t=t)
    pts = [cam.pt(*CITIES[frm])] + [cam.pt(*v) for v in via] + [cam.pt(*CITIES[to])]
    P = np.concatenate([arc_pts(pts[i], pts[i + 1], 0.12) for i in range(len(pts) - 1)])
    k = ease(min(1, max(0, (t - 0.6) / (dur * 0.65)))); tip = glow_line(img, P, GOLDC, k)
    if tip is not None: marker(img, tip[0], tip[1], t, (255, 255, 255), 5, pulse=False)
    for c in (frm, to):
        x, y = cam.pt(*CITIES[c]); marker(img, x, y, t, GOLDC, 5, pulse=(c == to and k > 0.98)); blit(img, c, x, y + 30, 0.9, size=16, wght=500)
    stamp(img, label, sub, t)
    return finish(img, t)
def shot_lok(t, dur):
    cam = world_cam(t, dur, (175, 35, 4.6), (180, 38, 5.0)); img = draw_map(cam, t=t)
    hk, tw, ca = cam.pt(*CITIES['HONG KONG']), cam.pt(*CITIES['TAIWAN']), cam.pt(CITIES['CANADA'][0] + 360, CITIES['CANADA'][1])
    k1 = ease(min(1, max(0, (t - 0.8) / (dur * 0.25)))); k2 = ease(min(1, max(0, (t - 0.8 - dur * 0.3) / (dur * 0.4))))
    glow_line(img, arc_pts(hk, tw, 0.3), GOLDC, k1); glow_line(img, arc_pts(tw, ca, 0.1), GOLDC, k2)
    for (x, y), lab, a in ((hk, 'HONG KONG', 1), (tw, 'TAIWAN', fade_in(t, 0.8 + dur * 0.22)), (ca, 'CANADA', fade_in(t, 0.8 + dur * 0.68))):
        marker(img, x, y, t, GOLDC, 5, alpha=a); blit(img, lab, x, y + 30, a, size=16, wght=500)
    blit(img, 'HK$500,000,000', W / 2, 160, fade_in(t, 0.3), size=70, wght=500, serif=True, sp=0)
    blit(img, 'THE NICKNAME HONG KONG GAVE HIM', W / 2, 225, fade_in(t, 0.8) * 0.8, size=18, wght=500)
    stamp(img, 'DETECTIVE SERGEANT LUI LOK', 'NEVER TRIED · NEVER JAILED · DIED IN CANADA, 2010', t)
    return finish(img, t)
def shot_kaitak(t, dur):
    u = easeio(t / dur); lon, lat, z = cam_lerp((114.175, 22.322, 7800), (114.185, 22.325, 9800), u); cam = Cam(lon, lat, z)
    img = draw_map(cam, t=t, grat=False)
    thr = (114.1952, 22.3243); rend = (114.2146, 22.3057); chk = (114.1843, 22.3357)
    rw = np.array([cam.pt(*thr), cam.pt(*rend)]); cv2.line(img, tuple(np.int32(rw[0])), tuple(np.int32(rw[1])), (200, 200, 195), 9, cv2.LINE_AA)
    blit(img, 'KAI TAK · RUNWAY 13', *(rw.mean(0) + np.array([90, 40])), fade_in(t, 0.4), size=18, wght=500)
    xk, yk = cam.pt(*KWC); marker(img, xk, yk, t, (230, 90, 70), 8, alpha=fade_in(t, 0.6)); blit(img, 'THE WALLED CITY', xk + 20, yk + 52, fade_in(t, 0.8), size=18, wght=500)
    xc, yc = cam.pt(*chk); marker(img, xc, yc, t, (255, 160, 60), 6, pulse=False, alpha=fade_in(t, 1.0)); blit(img, 'CHECKERBOARD HILL', xc - 120, yc - 46, fade_in(t, 1.2), size=16, wght=500)
    start = cam.pt(114.12, 22.338); turn = cam.pt(114.183, 22.3355); final = cam.pt(*thr)
    leg1 = np.linspace(start, turn, 60); turnarc = arc_pts(turn, final, -0.25, 50); P = np.concatenate([leg1, turnarc])
    k = ease(min(1, max(0, (t - 1.4) / (dur * 0.6)))); tip = glow_line(img, P, BLUE, k)
    if tip is not None: marker(img, tip[0], tip[1], t, (255, 255, 255), 6, pulse=False)
    a = fade_in(t, 1.4 + dur * 0.4); blit(img, '47° TURN', turn[0] + 150, turn[1] - 120, a, size=40, wght=500, serif=True, sp=0); blit(img, 'BELOW 600 FT', turn[0] + 150, turn[1] - 78, a * 0.85, size=16, wght=500)
    stamp(img, 'THE CHECKERBOARD APPROACH', '36 LANDINGS AND TAKE-OFFS AN HOUR', t)
    return finish(img, t)
def shot_taps(t, dur):
    img = np.zeros((H, W, 3), np.float32) + np.array([12, 14, 18], np.float32)
    x, y = dots_layout(); X = (360 + x * 1200).astype(np.int32); Y = (300 + y * 455).astype(np.int32)
    lay = np.zeros((H, W), np.float32); np.add.at(lay, (Y, X), 1.0); lay = cv2.GaussianBlur(lay, (0, 0), 0.9) * 4.0
    dim = 1 - 0.6 * fade_in(t, dur * 0.35)
    img += np.array([235, 200, 140], np.float32) * np.clip(lay, 0, 1)[..., None] * dim
    blit(img, '33,000 PEOPLE', 960, 220, fade_in(t, 0.3), size=28, wght=500)
    rng = np.random.default_rng(4)
    for i in range(8):
        a = fade_in(t, dur * 0.35 + i * 0.25, 0.3)
        if a > 0: marker(img, 360 + rng.random() * 1200, 300 + rng.random() * 455, t + i * 0.2, BLUE, 9, alpha=a)
    blit(img, '8 PUBLIC TAPS', 960, 850, fade_in(t, dur * 0.35 + 2.2), size=40, wght=500, serif=True, sp=0, color=(170, 210, 255))
    stamp(img, 'WATER IN THE WALLED CITY', '1987', t)
    return finish(img, t)
def shot_boom(t, dur):
    img = np.zeros((H, W, 3), np.float32) + np.array([12, 14, 18], np.float32)
    steps = [('1933', 'FEWER THAN 500'), ('1950', '17,000'), ('1987', '33,000')]
    seg = dur / 3.0
    for i, (yr, v) in enumerate(steps):
        a = fade_in(t, 0.2 + i * seg, 0.5); x = 480 + i * 480
        blit(img, yr, x, 420, a * 0.8, size=26, wght=500)
        blit(img, v, x, 520, a, size=64 if i else 44, wght=500, serif=True, sp=0, color=GOLDC if i == 2 else (235, 232, 224))
        if i: glow_line(img, np.linspace((x - 380, 470), (x - 100, 470), 40), (90, 92, 96), ease(min(1, max(0, (t - i * seg) / 0.6))), 1)
    blit(img, 'PEOPLE LIVING IN THE WALLED CITY', W / 2, 230, fade_in(t, 0.2), size=22, wght=500)
    return finish(img, t)
def shot_bigcount(t, dur, n, label, sub=None, col=(235, 232, 224)):
    img = np.zeros((H, W, 3), np.float32) + np.array([12, 14, 18], np.float32)
    k = ease(min(1, max(0, (t - 0.2) / (dur * 0.5)))); v = int(round(n * k))
    blit(img, f'{v:,}', W / 2, 480, 1, size=190, wght=500, serif=True, sp=0, color=col)
    blit(img, label, W / 2, 640, fade_in(t, 0.5), size=26, wght=500)
    if sub: blit(img, sub, W / 2, 690, fade_in(t, 1.0) * 0.7, size=18, wght=500)
    return finish(img, t)
def shot_raids(t, dur):
    img = np.zeros((H, W, 3), np.float32) + np.array([12, 14, 18], np.float32)
    items = [(3500, 'RAIDS', '+'), (2500, 'ARRESTS', '+'), (1800, 'KILOS OF DRUGS', '')]
    for i, (n, lab, plus) in enumerate(items):
        t0 = 0.3 + i * dur * 0.22; k = ease(min(1, max(0, (t - t0) / 1.4))); a = fade_in(t, t0, 0.3)
        x = 420 + i * 540
        blit(img, f'{int(n * k):,}{plus if k >= 1 else ""}', x, 500, a, size=96, wght=500, serif=True, sp=0, color=GOLDC if i == 2 else (235, 232, 224))
        blit(img, lab, x, 600, a, size=22, wght=500)
    stamp(img, 'THE WALLED CITY RAIDS', '1973–1974', t)
    return finish(img, t)
MG.update({
    'mg_godber': shot_godber_accounts,
    'mg_godber_flight': lambda t, d: shot_flight(t, d, 'HONG KONG', 'BRITAIN', '8 JUNE 1973 · 2:30 P.M.', 'GODBER BOARDS A FLIGHT OUT'),
    'mg_pullinger': lambda t, d: shot_flight(t, d, 'BRITAIN', 'HONG KONG', 'JACKIE PULLINGER · 1966', 'ONE-WAY TICKET · HK$100 IN HER POCKET', via=((32.5, 30.0), (79.8, 6.9), (103.8, 1.3))),
    'mg_lok': shot_lok, 'mg_kaitak': shot_kaitak, 'mg_taps': shot_taps, 'mg_boom': shot_boom, 'mg_raids': shot_raids,
    'mg_154': lambda t, d: shot_bigcount(t, d, 154, 'DRUG DENS', 'COUNTED BY POLICE IN 1952', (230, 120, 90)),
    'mg_33000': lambda t, d: shot_bigcount(t, d, 33000, 'PEOPLE', 'ON LESS LAND THAN FOUR FOOTBALL PITCHES'),
    'mg_27b': lambda t, d: shot_bigcount(t, d, 2700000000, 'HONG KONG DOLLARS', 'TO EMPTY THE WALLED CITY'),
})

@functools.lru_cache(None)
def blank_paper(PW=1500, PH=1000):
    rng = np.random.default_rng(11)
    base = np.zeros((PH, PW, 3), np.float32) + np.array([224, 212, 186], np.float32)
    n = cv2.resize(rng.standard_normal((PH // 16, PW // 16)).astype(np.float32), (PW, PH), interpolation=cv2.INTER_CUBIC)
    f = rng.standard_normal((PH, PW)).astype(np.float32)
    base += n[..., None] * 8 + f[..., None] * 3
    yy, xx = np.mgrid[0:PH, 0:PW].astype(np.float32); edge = np.minimum(np.minimum(xx, PW - xx), np.minimum(yy, PH - yy))
    base *= (0.82 + 0.18 * np.clip(edge / 60, 0, 1))[..., None]                 # darker, aged edges
    for _ in range(3):                                                           # faint coffee ring / stains
        cx, cy, r = rng.uniform(0, PW), rng.uniform(0, PH), rng.uniform(60, 160)
        d = np.abs(np.sqrt((xx - cx) ** 2 + (yy - cy) ** 2) - r); base -= (np.exp(-d / 6) * 14)[..., None] * np.array([0.6, 0.8, 1.0], np.float32)
    return np.clip(base, 0, 255)
def shot_card(t, dur, kicker, title, lines, stamp_txt=None):
    """Case-file card: aged paper, typed lines appearing one by one, optional red stamp; slow push-in."""
    P = blank_paper(); PH, PW = P.shape[:2]
    u = easeio(t / dur); s = 1.0 + 0.07 * u; cx, cy = PW / 2, PH / 2
    M = cv2.getRotationMatrix2D((cx, cy), -1.2 + 0.6 * u, s); M[0, 2] += W / 2 - cx; M[1, 2] += H / 2 - cy
    img = np.zeros((H, W, 3), np.float32) + np.array([12, 14, 18], np.float32)
    card = cv2.warpAffine(P, M, (W, H), flags=cv2.INTER_LINEAR, borderValue=(0, 0, 0))
    mask = cv2.warpAffine(np.ones((PH, PW), np.float32), M, (W, H), flags=cv2.INTER_LINEAR)
    mask = cv2.GaussianBlur(mask, (0, 0), 1.2)
    shadow = cv2.GaussianBlur(mask, (0, 0), 30)
    img = img * (1 - 0.6 * shadow[..., None]); img = img * (1 - mask[..., None]) + card * mask[..., None]
    ink = (40, 36, 32)
    blit(img, kicker, W / 2, 250, fade_in(t, 0.2) * 0.8, size=18, wght=600, color=(120, 40, 34))
    blit(img, title, W / 2, 330, fade_in(t, 0.4), size=54, wght=500, serif=True, sp=0, color=ink)
    for i, ln in enumerate(lines):
        blit(img, ln, W / 2, 450 + i * 62, fade_in(t, 1.0 + i * 0.55), size=24, wght=500, color=(60, 56, 50))
    if stamp_txt:
        a = fade_in(t, 1.0 + len(lines) * 0.55 + 0.3, 0.15)
        if a > 0:
            sc = 1.0 + 0.6 * max(0, 1 - (t - (1.0 + len(lines) * 0.55 + 0.3)) / 0.2)
            blit(img, stamp_txt, W / 2 + 330, 760, a * 0.85, size=int(44 * sc), wght=700, color=(170, 40, 34))
    return finish(img, t, grain=6)
def shot_park(t, dur):
    p = parts()
    def hl(t, u): return [([p['main']], (70, 110, 80), 0.5, 0.2)]
    lab = lambda t, u: [('KOWLOON WALLED CITY PARK', KWC[0], KWC[1] + 0.0042, fade_in(t, 0.8), 22), ('OPENED 1995', KWC[0], KWC[1] + 0.0028, fade_in(t, 1.3) * 0.8, 16)]
    return hk_view(t, dur, (114.19, 22.33, 5200), (114.1903, 22.3322, 9000), hl, lab, (lambda t, u: [(KWC[0], KWC[1], (140, 220, 150), fade_in(t, 0.5))]))
MG.update({
    'mg_court': lambda t, d: shot_card(t, d, 'HONG KONG SUPREME COURT · 1959', 'Re Wong Hon', ['Accused of murder inside the Walled City', 'Claimed Hong Kong had no right to try him'], 'RULING: IT DID'),
    'mg_card_pullinger': lambda t, d: shot_card(t, d, 'ARRIVED BY BOAT · 1966', 'Jackie Pullinger', ['Age 22 · music graduate', 'One-way ticket · HK$100'], None),
    'mg_card_icac': lambda t, d: shot_card(t, d, 'FEBRUARY 1974', 'Independent Commission Against Corruption', ['Answers only to the Governor'], 'EST. 1974'),
    'mg_card_lok': lambda t, d: shot_card(t, d, 'ROYAL HONG KONG POLICE', 'Lui Lok', ['Shoeshiner · rickshaw puller · detective sergeant', 'One of the "Four Great Sergeants"'], 'WANTED'),
    'mg_500': lambda t, d: shot_bigcount(t, d, 500000000, 'HONG KONG DOLLARS', 'HIS NICKNAME: THE HK$500 MILLION SERGEANT', (255, 214, 150)),
    'mg_park': shot_park,
    'mg_yamen': lambda t, d: shot_card(t, d, 'KOWLOON WALLED CITY PARK', 'The Yamen', ['The office the 1898 treaty let China keep', 'The only building they kept'], None),
})
