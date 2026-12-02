import numpy as np, math
from collections import defaultdict
from engine import inst, NF, mesh_grid
from PIL import Image, ImageDraw, ImageFont

def smooth(a,b,x):
    t=np.clip((x-a)/(b-a+1e-9),0,1); return t*t*(3-2*t)

# ---------------- environments ----------------
def env(kind):
    E=dict(shadows=True, shadow_radius=260, foghf=0.004, aoh=30, aomin=0.35, lit=0.5, cloud=0.6, stars=0, sundisc=1)
    if kind=='dusk':
        E.update(sundir=(-0.7,0.12,0.35), suncol=(2.6,1.35,0.7), skycol=(0.3,0.33,0.44), gndcol=(0.08,0.07,0.07),
                 fogcol=(0.55,0.45,0.42), zenith=(0.12,0.16,0.28), fogdens=0.0009, lit=0.55, cloud=0.55)
    elif kind=='night':
        E.update(sundir=(0.3,0.5,-0.4), suncol=(0.05,0.07,0.12), skycol=(0.03,0.04,0.07), gndcol=(0.02,0.02,0.025),
                 fogcol=(0.06,0.065,0.09), zenith=(0.01,0.015,0.03), fogdens=0.0011, lit=0.65, cloud=0.3, stars=0.4, sundisc=0, aomin=0.2)
    elif kind=='day':
        E.update(sundir=(-0.35,0.75,0.45), suncol=(2.0,1.85,1.6), skycol=(0.38,0.44,0.55), gndcol=(0.16,0.15,0.13),
                 fogcol=(0.62,0.66,0.7), zenith=(0.3,0.45,0.7), fogdens=0.0006, lit=0.12, cloud=0.45)
    elif kind=='overcast':
        E.update(sundir=(-0.2,0.8,0.3), suncol=(0.35,0.36,0.38), skycol=(0.55,0.58,0.62), gndcol=(0.18,0.18,0.18),
                 fogcol=(0.5,0.52,0.55), zenith=(0.36,0.39,0.43), fogdens=0.0012, lit=0.25, cloud=0.95, sundisc=0)
    elif kind=='dawn':
        E.update(sundir=(0.8,0.16,0.2), suncol=(2.4,1.5,0.85), skycol=(0.3,0.32,0.4), gndcol=(0.1,0.09,0.08),
                 fogcol=(0.62,0.52,0.46), zenith=(0.2,0.27,0.42), fogdens=0.0011, lit=0.25, cloud=0.5)
    elif kind=='storm':
        E.update(sundir=(-0.3,0.6,0.3), suncol=(0.15,0.16,0.19), skycol=(0.18,0.2,0.24), gndcol=(0.06,0.06,0.07),
                 fogcol=(0.2,0.22,0.25), zenith=(0.1,0.11,0.14), fogdens=0.0018, lit=0.2, cloud=1.0, sundisc=0, wet=1)
    elif kind=='golden':
        E.update(sundir=(-0.75,0.22,0.3), suncol=(3.0,1.8,0.95), skycol=(0.3,0.33,0.42), gndcol=(0.1,0.09,0.08),
                 fogcol=(0.68,0.56,0.46), zenith=(0.22,0.3,0.48), fogdens=0.0008, lit=0.3, cloud=0.4)
    elif kind=='interior':
        E.update(sundir=(0.2,0.9,0.1), suncol=(0.0,0.0,0.0), skycol=(0.03,0.035,0.04), gndcol=(0.02,0.02,0.02),
                 fogcol=(0.02,0.022,0.025), zenith=(0.02,0.02,0.03), fogdens=0.02, foghf=0.0, lit=0.5, shadows=False, aomin=1.0)
    return E

class G:
    def __init__(s): s.g=defaultdict(list)
    def add(s,mesh,*a,**k): s.g[mesh].append(inst(*a,**k))
    def merge(s,o):
        for k,v in o.g.items(): s.g[k]+=v
        return s
    def out(s): return {k:np.array(v,'f4').reshape(-1,NF) for k,v in s.g.items() if v}

def person(g,x,z,y=0,yaw=0,col=(0.25,0.25,0.27),skin=(0.55,0.42,0.33),scale=1.0,pose=0.0):
    sc=scale
    ca,sa=math.cos(yaw),math.sin(yaw)
    # legs (two) swing with pose
    for side in (-1,1):
        ox=side*0.1*sc
        g.add('cube',(x+ox*ca,y,z-ox*sa),(0.14*sc,0.82*sc,0.16*sc),(0.12,0.12,0.13),0,rot=(yaw,side*pose*0.4))
    g.add('cube',(x,y+0.8*sc,z),(0.42*sc,0.62*sc,0.24*sc),col,0,rot=(yaw,0))
    g.add('sphere',(x,y+1.42*sc,z),(0.23*sc,0.27*sc,0.23*sc),skin,0)

# --------------- terrain ----------------
def terrain_mesh(seed=3):
    rng=np.random.default_rng(seed)
    n=150; size=9000.; s=size/n
    xs=np.linspace(-size/2,size/2,n); X,Z=np.meshgrid(xs,xs)
    from numpy.fft import fft2, ifft2
    noise=rng.standard_normal((n,n)); k=np.fft.fftfreq(n); KX,KZ=np.meshgrid(k,k); K=np.sqrt(KX**2+KZ**2)+1e-3
    f=np.real(ifft2(fft2(noise)/K**1.9)); f=(f-f.min())/(f.max()-f.min())
    north=smooth(-700,-2600,Z)   # hills north (negative z)
    east=smooth(1500,3500,X)*smooth(-500,-2000,Z)*0.6
    west=smooth(-1800,-3800,X)*0.5
    south=smooth(2600,4200,Z)*0.9  # HK island hills beyond harbour
    lion=np.exp(-(((X-300)/700)**2+((Z+2600)/500)**2))*300
    hf=(north+east+west+south)*(80+520*f)+lion*north
    hf-=3
    P,N=mesh_grid(hf,-size/2,-size/2,s,s)
    return P,N,hf

# --------------- walled city layout ----------------
KW,KD=210.,120.   # footprint x,z
def kwc_lots(seed=7):
    rng=np.random.default_rng(seed)
    lots=[]
    def split(x0,z0,x1,z1,depth):
        w,d=x1-x0,z1-z0
        if w*d<rng.uniform(55,120) or depth>12:
            lots.append((x0,z0,x1,z1)); return
        if w>d*rng.uniform(0.8,1.25):
            c=x0+w*rng.uniform(0.35,0.65); split(x0,z0,c,z1,depth+1); split(c,z0,x1,z1,depth+1)
        else:
            c=z0+d*rng.uniform(0.35,0.65); split(x0,z0,x1,c,depth+1); split(x0,c,x1,z1,depth+1)
    split(-KW/2,-KD/2,KW/2,KD/2,0)
    out=[]
    for (x0,z0,x1,z1) in lots:
        cx,cz=(x0+x1)/2,(z0+z1)/2
        # irregular outline: drop some corner lots
        ex=abs(cx)/(KW/2); ez=abs(cz)/(KD/2)
        if max(ex,ez)>0.93 and rng.random()<0.3: continue
        if cx>KW/2-25 and cz<-KD/2+22: continue  # notch NE
        gap=rng.uniform(0.12,0.35)
        edge=max(ex,ez)
        F=int(np.clip(rng.normal(13.3,0.9) if edge<0.85 else rng.normal(11.5,2.5),3,14))
        if rng.random()<0.05: F=rng.integers(4,8)
        if 40<cx<85 and 8<cz<45: F=14
        out.append(dict(x0=x0+gap,z0=z0+gap,x1=x1-gap,z1=z1-gap,F=F,birth=rng.uniform(0.25,0.92)*(0.7+0.3*(1-edge)),
                        seed=rng.random(),col=tuple(np.array(rng.choice([(0.5,0.48,0.44),(0.42,0.44,0.42),(0.45,0.5,0.47),(0.52,0.48,0.42),(0.4,0.43,0.47),(0.5,0.46,0.4),(0.46,0.47,0.5),(0.52,0.44,0.42),(0.42,0.47,0.44)]))*rng.uniform(0.8,1.1)),
                        edge=edge, demo=rng.random()))
    return out

SIGN_TEXT=["牙科","牙醫","診所","醫生","茶餐廳","魚蛋","麵家","士多","理髮","鐘錶","中西藥","牙科診所","洗衣","電器","五金","藥房"]
def make_atlas():
    img=Image.new('RGB',(2048,2048),(0,0,0)); d=ImageDraw.Draw(img)
    font=ImageFont.truetype('/usr/share/fonts/opentype/noto/NotoSansCJK-Black.ttc',96,index=0)
    pal=[(255,60,60),(255,210,80),(80,220,255),(255,120,40),(120,255,140),(255,255,240),(255,80,170),(200,140,255)]
    rng=np.random.default_rng(2)
    for i in range(64):
        cx,cy=(i%16)*128,(i//16)*512
        bg=pal[rng.integers(len(pal))]; inv=rng.random()<0.5
        fg=(20,10,10) if inv else bg; b=bg if inv else (15,12,14)
        d.rectangle([cx+4,cy+4,cx+123,cy+507],fill=b)
        d.rectangle([cx+10,cy+10,cx+117,cy+501],outline=fg,width=4)
        txt=SIGN_TEXT[i%len(SIGN_TEXT)]
        n=len(txt); hh=min(110,470//max(n,1))
        f=ImageFont.truetype('/usr/share/fonts/opentype/noto/NotoSansCJK-Black.ttc',int(hh*0.92),index=0)
        y=cy+256-n*hh/2
        for ch in txt:
            d.text((cx+64,y+hh/2),ch,font=f,fill=fg,anchor='mm'); y+=hh
    return img

def sign_ext(i): return ((i%16)/16.,(i//16)/4.,1/16.)

def add_plane(g,pos,heading,pitch=0.0,scale=1.0,lights=True,t=0):
    """jumbo jet; heading=yaw (direction of travel along local +z after rotation)"""
    x,y,z=pos; L=68*scale
    ch,sh=math.cos(heading),math.sin(heading)
    def P(dx,dy,dz):  # local (right, up, forward) -> world
        return (x+dx*ch+dz*sh, y+dy, z-dx*sh+dz*ch)
    white=(0.8,0.8,0.82)
    g.add('cyl',P(0,3,-L/2+4),(7*scale,L-8,7*scale),white,0,rot=(heading,math.pi/2)); g.add('sphere',P(0,-0.5,-L/2+1),(5*scale,5*scale,10*scale),white,0,rot=(heading,0))
    g.add('sphere',P(0,-0.5,L/2-6),(7*scale,7*scale,12*scale),white,0,rot=(heading,0)); g.add('sphere',P(0,1.5,L/2-14),(6*scale,6.5*scale,22*scale),white,0,rot=(heading,0))
    for sd in (-1,1):
        g.add('cube',P(sd*15*scale,1.2,0),(32*scale,0.9*scale,9*scale),(0.72,0.72,0.75),0,rot=(heading-sd*0.55,0))
    g.add('cube',P(0,2.5,-L/2+3),(22*scale,0.6*scale,6*scale),(0.72,0.72,0.75),0,rot=(heading,0))
    g.add('cube',P(0,3,-L/2+3),(0.7*scale,13*scale,7*scale),(0.7,0.15,0.12),0,rot=(heading,0))
    for ex in (-11,-20,11,20):
        g.add('cyl',P(ex*scale,-1.0,8-abs(ex)*0.55),(2.8*scale,6*scale,2.8*scale),(0.6,0.6,0.62),0,rot=(heading,math.pi/2))
    if lights:
        bl=1 if (t*1.1)%1<0.12 else 0
        g.add('sphere',P(-31*scale,1.5,1),(0.8,0.8,0.8),(1,0.1,0.1),3,emit=40)
        g.add('sphere',P(31*scale,1.5,1),(0.8,0.8,0.8),(0.1,1,0.2),3,emit=40)
        g.add('sphere',P(0,-0.5,L/2-10),(1.4,1.4,1.4),(1,0.95,0.85),3,emit=160)
        g.add('sphere',P(-7,0,8),(1.2,1.2,1.2),(1,0.95,0.85),3,emit=120)
        g.add('sphere',P(7,0,8),(1.2,1.2,1.2),(1,0.95,0.85),3,emit=120)
        g.add('sphere',P(0,6.5,0),(0.7,0.7,0.7),(1,0.2,0.1),3,emit=60*bl)
        g.add('sphere',P(0,-3.5,0),(0.7,0.7,0.7),(1,0.2,0.1),3,emit=60*(1-bl))

def kwc_city(g_stage=1.0, demol=None, lot_lit=None, seed=7, details=True, signs=True, lots=None, detail=1):
    """g_stage: 0 shacks ... 1 full towers. demol: fraction removed (0..1) sweeping east->west"""
    lots=lots or kwc_lots(seed)
    g=G()
    sgn=0
    for L in lots:
        rng=np.random.default_rng(int(L['seed']*1e9)+seed)
        x0,z0,x1,z1=L['x0'],L['z0'],L['x1'],L['z1']; w,d=x1-x0,z1-z0; cx,cz=(x0+x1)/2,(z0+z1)/2
        b=L['birth']
        grow=float(smooth(b,b+0.22,g_stage))
        F=max(1,int(round(L['F']*grow))) if grow>0.02 else 0
        h=F*2.9 + (0.6 if F>0 else 0)
        dem=0.
        if demol is not None:
            front=(cx/(KW/2)+1)/2  # 0 west..1 east
            key=1-front*0.85-L['demo']*0.15
            dem=float(smooth(key-0.06,key,demol*1.0))
            h*=1-dem
            if dem>0.98: continue
        if F==0:  # shack
            sh=rng.uniform(2.3,3.6); col=rng.choice([(0.38,0.33,0.28),(0.45,0.42,0.38),(0.3,0.28,0.25),(0.5,0.45,0.38)])
            nsub=max(1,int(w*d/18))
            for k in range(nsub):
                sx=x0+rng.random()*w; sz=z0+rng.random()*d; sw=rng.uniform(2.5,4.5); sd=rng.uniform(2.5,4.5)
                hh=sh*rng.uniform(0.8,1.2)
                g.add('cube',(sx,0,sz),(sw,hh,sd),col,0,rot=(rng.uniform(-0.1,0.1),0))
                g.add('cube',(sx,hh,sz),(sw+0.4,0.15,sd+0.4),(0.42,0.4,0.37),0,rot=(rng.uniform(-0.1,0.1),rng.uniform(-0.06,0.06)))
            continue
        lit=L.get('lit',1.0) if lot_lit is None else lot_lit(L)
        g.add('cube',(cx,0,cz),(w,h,d),L['col'],1,seed=L['seed'],lit=lit)
        if not details or dem>0.05: continue
        # rooftop
        nt=rng.integers(1,4)
        for k in range(nt):
            tx=x0+w*(0.15+0.7*rng.random()); tz=z0+d*(0.15+0.7*rng.random()); r=rng.uniform(1.0,2.0)
            g.add('cyl',(tx,h,tz),(r,rng.uniform(1.2,2.2),r),(0.38,0.38,0.4) if rng.random()<0.5 else ((0.3,0.34,0.4) if rng.random()<0.5 else (0.4,0.3,0.24)),0)
        if rng.random()<0.55:
            g.add('cube',(x0+rng.random()*w,h,z0+rng.random()*d),(rng.uniform(2,4),2.3,rng.uniform(2,4)),(0.33,0.31,0.29),0)
        for k in range(rng.integers(4,13) if detail>=2 else rng.integers(1,5)):
            ax=x0+rng.random()*w; az=z0+rng.random()*d; ah=rng.uniform(2.5,5.5)
            g.add('cube',(ax,h,az),(0.06,ah,0.06),(0.25,0.25,0.26),0)
            for j in range(rng.integers(2,5)):
                yy=h+ah*(0.45+0.5*j/4)
                g.add('cube',(ax,yy,az),(rng.uniform(0.8,1.8),0.04,0.04),(0.25,0.25,0.26),0,rot=(rng.uniform(0,3.14),0))
        # protruding window cages / AC on facade
        for face in range(4):
            nx,nz=[(1,0),(-1,0),(0,1),(0,-1)][face]
            span=d if nx else w
            for fl_ in range(1,F):   # floor ledges
                if nx: g.add('cube',(cx+nx*(w/2+0.07),fl_*2.9-0.06,cz),(0.14,0.12,d+0.12),tuple(np.array(L['col'])*0.82),0,seed=0.31)
                else: g.add('cube',(cx,fl_*2.9-0.06,cz+nz*(d/2+0.07)),(w+0.12,0.12,0.14),tuple(np.array(L['col'])*0.82),0,seed=0.32)
            if detail >= 2 and F >= 3:   # photoreal pass: per-window cages (wire mesh), AC units, laundry, on a window grid
                cols = max(1, int(span / 2.4))
                for fl in range(1, F):
                    for c in range(cols):
                        along = (c + 0.5) / cols * span - span / 2
                        r = rng.random()
                        bx = cx + nx * (w / 2) + (0 if nx else along); bz = cz + nz * (d / 2) + (along if nx else 0)
                        if r < 0.55:
                            cw = rng.uniform(1.5, 2.1); ch = rng.uniform(1.6, 2.1); dep = rng.uniform(0.35, 0.6)
                            ox, oz = nx * (dep / 2 + 0.01), nz * (dep / 2 + 0.01)
                            g.add('cube', (bx + ox, fl * 2.9 + 0.45, bz + oz), (dep if nx else cw, ch, cw if nx else dep), (0.3, 0.32, 0.3), 12, seed=rng.random())
                            g.add('cube', (bx + ox, fl * 2.9 + 0.4, bz + oz), (dep if nx else cw, 0.06, cw if nx else dep), tuple(np.array(L['col']) * 0.7), 0, seed=0.35)
                            for q in range(rng.integers(0, 3)):   # clutter inside the cage
                                qs = rng.uniform(0.2, 0.45); qa = rng.uniform(-cw / 2.5, cw / 2.5)
                                g.add('cube', (bx + ox + (0 if nx else qa), fl * 2.9 + 0.43, bz + oz + (qa if nx else 0)), (qs, qs * rng.uniform(0.6, 1.6), qs), tuple(rng.uniform(0.15, 0.7, 3)), 0, seed=rng.random())
                        if rng.random() < 0.33:
                            ax_ = bx + nx * 0.3 + (0 if nx else rng.uniform(-0.6, 0.6)); az_ = bz + nz * 0.3 + (rng.uniform(-0.6, 0.6) if nx else 0)
                            g.add('cube', (ax_, fl * 2.9 + 0.05, az_), (0.5 if nx else 0.75, 0.48, 0.75 if nx else 0.5), (0.72, 0.71, 0.68), 0, seed=rng.random())
                        if rng.random() < 0.12:
                            lp = 1.6; ex = nx * (w / 2 + lp / 2 + 0.3); ez = nz * (d / 2 + lp / 2 + 0.3)
                            g.add('cube', (cx + ex + (0 if nx else along), fl * 2.9 + 1.9, cz + ez + (along if nx else 0)), (lp if nx else 0.04, 0.04, 0.04 if nx else lp), (0.3, 0.3, 0.3), 0, seed=0.33)
                            for q in range(3):
                                off = (q - 1) * 0.45
                                g.add('cube', (cx + ex + (off * nx if nx else along + off), fl * 2.9 + 1.45, cz + ez + (along + off if nx else off * nz)), (0.03 if nx else 0.38, 0.85, 0.38 if nx else 0.03), tuple(rng.uniform(0.25, 0.9, 3)), 0, seed=0.34)
                continue
            for k in range(int(span*F/15) if F>=2 else 0):
                fl=rng.integers(1,F); along=rng.uniform(-span/2,span/2)*0.8
                px=cx+nx*(w/2+0.35)+(0 if nx else along); pz=cz+nz*(d/2+0.35)+(along if nx else 0)
                if rng.random()<0.6:
                    g.add('cube',(px,fl*2.9+0.5,pz),(0.7 if nx else 2.0,1.9,2.0 if nx else 0.7),(0.32,0.33,0.32),0)
                else:
                    g.add('cube',(px,fl*2.9+0.4,pz),(0.6 if nx else 0.9,0.6,0.9 if nx else 0.6),(0.7,0.7,0.68),0)
                if rng.random()<0.25:   # laundry pole with cloth
                    lp=1.6; ex=nx*(w/2+lp/2+0.3); ez=nz*(d/2+lp/2+0.3)
                    g.add('cube',(cx+ex+(0 if nx else along),fl*2.9+1.9,cz+ez+(along if nx else 0)),(lp if nx else 0.04,0.04,0.04 if nx else lp),(0.3,0.3,0.3),0,seed=0.33)
                    for q in range(3):
                        off=(q-1)*0.45
                        g.add('cube',(cx+ex+(off*nx if nx else along+off),fl*2.9+1.45,cz+ez+(along+off if nx else off*nz)),(0.03 if nx else 0.38,0.85,0.38 if nx else 0.03),tuple(rng.uniform(0.25,0.9,3)),0,seed=0.34)
        # signs on outward faces
        if signs and L['edge']>0.8 and F>=3:
            for k in range(rng.integers(1,4)):
                if abs(cz)>abs(cx)*KD/KW:
                    nz=np.sign(cz); px=cx+rng.uniform(-w/2,w/2)*0.8; pz=cz+nz*(d/2+0.9); yaw=0 if nz>0 else math.pi
                    g.add('cube',(px,3+rng.random()*5,pz),(0.9,3.4,0.18),(1,1,1),5,emit=2.2,ext=sign_ext(rng.integers(64)),rot=(math.pi/2*0+yaw+math.pi/2,0) if False else (0,0))
                else:
                    nx=np.sign(cx); px=cx+nx*(w/2+0.9); pz=cz+rng.uniform(-d/2,d/2)*0.8
                    g.add('cube',(px,3+rng.random()*5,pz),(0.18,3.4,0.9),(1,1,1),5,emit=2.2,ext=sign_ext(rng.integers(64)))
    # ground of the city
    g.add('cube',(0,-0.3,0),(KW+6,0.36,KD+6),(0.18,0.17,0.16),2,seed=0.5)
    return g

def surroundings(seed=11, era=1985, radius=1250, skip_rect=(-165,-110,165,110), tall=0.0):
    rng=np.random.default_rng(seed)
    g=G()
    blk=70
    for bx in range(-radius,radius,blk):
        for bz in range(-radius,radius,blk):
            cx,cz=bx+blk/2,bz+blk/2
            r=math.hypot(cx,cz)
            if r>radius: continue
            if skip_rect[0]-blk/2<cx<skip_rect[2]+blk/2 and skip_rect[1]-blk/2<cz<skip_rect[3]+blk/2: continue
            if cx>350 and cz>250: continue   # airport/bay region
            if cz>1300: continue
            # park strip / some empty
            if rng.random()<0.06:
                g.add('cube',(cx,-0.2,cz),(blk-14,0.25,blk-14),(0.16,0.22,0.12),7); continue
            st=17
            inner=blk-st
            n=rng.integers(2,5)
            xs=np.sort(rng.uniform(0,inner,n-1)); cuts=np.concatenate([[0],xs,[inner]])
            for i in range(n):
                a,b=cuts[i],cuts[i+1]
                if b-a<5: continue
                for half in (0,1):
                    dd=inner/2-0.5
                    F=int(np.clip(rng.normal(4 if era<1970 else 5.5,2),2,10))
                    if tall>0 and rng.random()<tall: F=int(rng.integers(18,40))
                    if era<1960: F=int(np.clip(rng.normal(3,1.2),1,6))
                    if r>1100: F=max(2,F-2)
                    h=F*2.9+0.5
                    x=bx+st/2+(a+b)/2; z=bz+st/2+dd/2+half*(dd+1)
                    col=tuple(np.array(rng.choice([(0.5,0.5,0.47),(0.45,0.45,0.43),(0.55,0.52,0.46),(0.42,0.44,0.46),(0.52,0.5,0.52)]))*rng.uniform(0.85,1.1))
                    g.add('cube',(x,0,z),(b-a-0.6,h,dd),col,1,seed=rng.random())
                    if rng.random()<0.4 and r<500:
                        g.add('cyl',(x+rng.uniform(-2,2),h,z+rng.uniform(-2,2)),(1.8,1.8,1.8),(0.5,0.5,0.52),0)
    # ground
    g.add('cube',(0,-0.5,-2125),(9000,0.5,4750),(0.17,0.17,0.16),2)
    g.add('cube',(-2075,-0.5,775),(4850,0.5,1050),(0.17,0.17,0.16),2)
    return g

def bay_and_airport(g, runway=True):
    # water: kowloon bay / harbour to SE and S
    g.add('cube',(2600,-1.6,2600),(7000,1.0,7000),(0.045,0.06,0.075),4,rot=(0.0,0))
    
    # land strip south between city and harbour
    if runway:
        yaw=math.atan2(1,-0.84)  # pointing SE
        # runway along direction 135deg from north: dx=+, dz=+
        hd=math.radians(45)  # heading toward +x+z
        x0,z0=1200,1150; Ln=3000
        cx=x0+math.sin(hd)*Ln/2; cz=z0+math.cos(hd)*Ln/2
        g.add('cube',(cx,-0.8,cz),(240,1.6,Ln+200),(0.2,0.2,0.19),2,rot=(hd,0))
        g.add('cube',(cx,0.85,cz),(60,0.05,Ln),(0.12,0.12,0.12),0,rot=(hd,0))
        for k in range(60):
            d=k*Ln/60
            for side in (-1,1):
                px=x0+math.sin(hd)*d+math.cos(hd)*31*side; pz=z0+math.cos(hd)*d-math.sin(hd)*31*side
                g.add('sphere',(px,0.9,pz),(0.7,0.5,0.7),(1,0.85,0.6),3,emit=25)
        # approach lights extending back NW
        for k in range(1,14):
            d=-k*35
            px=x0+math.sin(hd)*d; pz=z0+math.cos(hd)*d
            for j in range(-2,3):
                g.add('sphere',(px+math.cos(hd)*j*3,1.5,pz-math.sin(hd)*j*3),(0.5,0.5,0.5),(1,0.9,0.7),3,emit=30)
    return g

def terrain_group():
    g=G(); g.add('terrain',(0,0,0),(1,1,1),(0.2,0.22,0.17),6); return g
