import numpy as np, math
from worlds import G, person, smooth, KW, KD, sign_ext
from PIL import Image, ImageDraw, ImageFont, ImageFilter

import os
FONT_SANS=os.environ.get('VROOT','.')+'/fonts/Inter%5Bopsz,wght%5D.ttf'
FONT_SERIF=os.environ.get('VROOT','.')+'/fonts/CormorantGaramond%5Bwght%5D.ttf'

def font(path,size,wght=400):
    f=ImageFont.truetype(path,size)
    try: f.set_variation_by_axes([wght] if 'Cormorant' in path else [14 if size<20 else 32, wght])
    except Exception:
        try: f.set_variation_by_axes([wght])
        except Exception: pass
    return f

# ---------------- historic house / yamen ----------------
def house(g,x,z,w,d,h,yaw=0.0,wall=(0.62,0.6,0.55),roof=(0.22,0.22,0.24),rng=None):
    g.add('cube',(x,0,z),(w,h,d),wall,0,rot=(yaw,0))
    g.add('prism',(x,h,z),(w+0.8,h*0.55,d+0.9),roof,8,rot=(yaw,0))
    # door
    ca,sa=math.cos(yaw),math.sin(yaw)
    g.add('cube',(x+sa*(d/2+0.02),0,z+ca*(d/2+0.02)),(1.0,2.0,0.1),(0.18,0.12,0.09),0,rot=(yaw,0))

def yamen(g,x=0,z=0,s=1.0):
    # three halls on axis N-S with courtyards, enclosing wall
    wall=(0.55,0.53,0.5); roof=(0.2,0.21,0.23)
    for i,(dz,w,d,h) in enumerate([(-14,22,9,5.2),(0,20,8,4.8),(13,18,8,4.4)]):
        g.add('cube',(x,0,z+dz*s),(w*s,0.6,d*s+1.5),(0.5,0.49,0.47),9)
        g.add('cube',(x,0.6,z+dz*s),(w*s,h*s,d*s),wall,0)
        g.add('prism',(x,0.6+h*s,z+dz*s),(w*s+2,3.2*s,d*s+2.6),roof,8)
        for c in range(-3,4):  # columns
            g.add('cyl',(x+c*w*s/7,0.6,z+dz*s+d*s/2+0.6),(0.45,h*s,0.45),(0.4,0.14,0.1),0)
    for sx in (-1,1):
        g.add('cube',(x+sx*13*s,0,z),(0.6,3,40*s),wall,0)
    g.add('cube',(x,0,z-20*s),(26*s,3,0.6),wall,0); g.add('cube',(x-8*s,0,z+20*s),(10*s,3,0.6),wall,0); g.add('cube',(x+8*s,0,z+20*s),(10*s,3,0.6),wall,0)

def trees(g,rng,n,x0,z0,x1,z1,avoid=None,scale=1.0):
    for i in range(n):
        x=rng.uniform(x0,x1); z=rng.uniform(z0,z1); h=rng.uniform(3,7)*scale; r=rng.uniform(3,6)*scale; c=rng.uniform(0.7,1.2)
        if avoid and avoid(x,z): continue
        g.add('cyl',(x,0,z),(0.4*scale,h*0.5,0.4*scale),(0.25,0.18,0.12),0,seed=(i*0.31)%1)
        g.add('sphere',(x,h*0.35,z),(r,r*0.9,r),tuple(np.array((0.18,0.26,0.13))*c),7,seed=(i*0.53)%1)

def fort_world(walls=1.0, shacks=0.0, inside=1.0, outside=1.0, seed=5, wall_fall=None, troops=0, people=0, gate_only=False, lanterns=0.0, fires=False):
    R_=lambda k: np.random.default_rng(seed*1000+k)
    g=G()
    g.add('cube',(0,-0.5,-500),(9000,0.5,8000),(0.25,0.24,0.18),2)
    rng=R_(1)
    for i in range(70):
        x=rng.uniform(-900,900); z=rng.uniform(-700,450); fw=rng.uniform(30,90); fd=rng.uniform(20,60); c=rng.uniform(0.75,1.2); yw=rng.uniform(-0.2,0.2)
        if abs(x)<170 and abs(z)<110: continue
        g.add('cube',(x,-0.45,z),(fw,0.5+0.04*(i%7),fd),tuple(np.array((0.24,0.28,0.16))*c),7,rot=(yw,0),seed=(i*0.137)%1)
    g.add('cube',(0,-1.6,1700),(9000,1.0,2400),(0.05,0.075,0.09),4)
    t=4.0; hgt=5.5
    segs=[]
    for side in range(4):
        if side<2:
            zc=(-KD/2 if side==0 else KD/2); L=KW
            for k in range(14):
                xs=-KW/2+L*(k+0.5)/14
                if side==1 and abs(xs)<10: continue
                segs.append((xs,zc,L/14+0.05,t))
        else:
            xc=(-KW/2 if side==2 else KW/2); L=KD
            for k in range(8): segs.append((xc,-KD/2+L*(k+0.5)/8,t,L/8+0.05))
    for i,(x,z,w,d) in enumerate(segs):
        f=walls
        if wall_fall is not None:
            key=(i*0.6180339)%1.0
            f=1-smooth(key*0.85,key*0.85+0.15,wall_fall)
        if f<=0.02:
            g.add('cube',(x,0,z),(w,0.35,d),(0.35,0.33,0.3),9,seed=0.3); continue
        g.add('cube',(x,0,z),(w,hgt*f,d),(0.55,0.52,0.47),9,seed=0.3)
        if f>0.98:
            n=int(max(w,d)/2.2)
            for k in range(n):
                if w>d: g.add('cube',(x-w/2+(k+0.5)*w/n,hgt,z+(d/2-0.4)*np.sign(z)),(1.1,0.9,0.6),(0.52,0.5,0.45),9,seed=0.4)
                else: g.add('cube',(x+(w/2-0.4)*np.sign(x),hgt,z-d/2+(k+0.5)*d/n),(0.6,0.9,1.1),(0.52,0.5,0.45),9,seed=0.4)
    if walls>0.5 and wall_fall is None:
        for cx in (-KW/2,KW/2):
            for cz in (-KD/2,KD/2):
                g.add('cube',(cx,0,cz),(9,7.5,9),(0.53,0.5,0.45),9,seed=0.5)
                g.add('prism',(cx,7.5,cz),(10,3,10),(0.2,0.21,0.23),8,seed=0.5)
        g.add('cube',(0,0,KD/2),(22,8,6),(0.53,0.5,0.45),9,seed=0.6)
        g.add('cube',(0,0,KD/2+3.05),(5,4,0.2),(0.08,0.06,0.05),0,seed=0.6)
        g.add('cube',(0,8,KD/2),(14,4,6),(0.55,0.5,0.46),0,seed=0.6)
        g.add('prism',(0,12,KD/2),(17,3.5,8),(0.2,0.21,0.23),8,seed=0.6)
    if inside>0 or shacks>0: yamen(g,0,-10)
    rng=R_(2); nh=int(70*inside)
    for i in range(70):
        x=rng.uniform(-KW/2+10,KW/2-10); z=rng.uniform(-KD/2+10,KD/2-10); w,d=rng.uniform(6,11),rng.uniform(6,9); hh=rng.uniform(3,4.5); yw=rng.choice([0,math.pi]); c=rng.uniform(0.8,1.05)
        if i>=nh: continue
        if abs(x)<17 and -35<z<15: continue
        if abs(x)<6: continue
        house(g,x,z,w,d,hh,yaw=yw,wall=tuple(np.array((0.62,0.6,0.55))*c))
    if inside>0:
        trees(g,R_(3),18,-KW/2+8,-KD/2+8,KW/2-8,KD/2-8,avoid=lambda x,z: abs(x)<17 and -35<z<15)
    if shacks>0:
        rng=R_(4); n=int(1400*shacks)
        for i in range(1400):
            x=rng.uniform(-KW/2+3,KW/2-3); z=rng.uniform(-KD/2+3,KD/2-3)
            w,d=rng.uniform(2.5,5),rng.uniform(2.5,5); h=rng.uniform(2.2,3.6)*(1 if rng.random()<0.85 else 2)
            col=tuple(np.array([(0.38,0.33,0.28),(0.45,0.42,0.38),(0.3,0.28,0.25),(0.5,0.45,0.38),(0.42,0.36,0.3)][rng.integers(5)])*rng.uniform(0.8,1.1))
            yaw=rng.uniform(-0.15,0.15); rc=rng.random(); rp=rng.uniform(-0.08,0.08); lr=rng.random()
            if i>=n: continue
            if abs(x)<15 and -33<z<13: continue
            g.add('cube',(x,0,z),(w,h,d),col,0,rot=(yaw,0),seed=(i*0.618)%1)
            g.add('cube',(x,h,z),(w+0.5,0.12,d+0.5),(0.4,0.38,0.36) if rc<0.6 else (0.33,0.25,0.2),0,rot=(yaw,rp),seed=(i*0.414)%1)
            if lanterns>0 and lr<lanterns:
                g.add('cube',(x+w/2*0.3,h*0.45,z+d/2+0.03),(0.7,0.8,0.05),(1.0,0.7,0.35),3,emit=3.0)
    if outside>0:
        rng=R_(5)
        for i in range(140):
            x=rng.uniform(-700,700); z=rng.uniform(-300,600); w,d,hh=rng.uniform(6,10),rng.uniform(6,9),rng.uniform(3,4.2); yw=rng.choice([0,math.pi/2,math.pi])
            if abs(x)<KW/2+25 and abs(z)<KD/2+25: continue
            if z>480: continue
            house(g,x,z,w,d,hh,yaw=yw)
        trees(g,R_(6),260,-900,-700,900,450,avoid=lambda x,z: abs(x)<KW/2+20 and abs(z)<KD/2+20)
    if fires:
        for k,(fx,fz) in enumerate([(-30,20),(15,-10),(40,30),(-60,-25),(70,0),(-10,45)]):
            g.add('sphere',(fx,0.5,fz),(5,6,5),(1.0,0.45,0.12),3,emit=9)
            g.add('sphere',(fx,3,fz),(3,4.5,3),(1.0,0.75,0.3),3,emit=14)
    rng=R_(7)
    for i in range(people):
        x=rng.uniform(-80,80); z=rng.uniform(-50,KD/2+40); yw=rng.uniform(0,6.28); c=rng.uniform(0.6,1.3)
        person(g,x,z,yaw=yw,col=tuple(np.array((0.35,0.33,0.3))*c))
    return g

def troops_group(t, n_rows=6, n_cols=8):
    g=G()
    for r in range(n_rows):
        for c in range(n_cols):
            z=KD/2+30+r*1.6-t*1.2; x=(c-n_cols/2)*1.2
            person(g,x,z,yaw=math.pi,col=(0.42,0.38,0.27),pose=math.sin(t*6+r)*0.5)
    return g

def park_world(seed=9):
    rng=np.random.default_rng(seed); g=G()
    g.add('cube',(0,-0.27,0),(KW,0.3,KD),(0.2,0.3,0.16),7,seed=0.5)
    # paths
    for (x,z,w,d) in [(0,0,4,KD),(0,-30,KW-20,4),(0,30,KW-20,4),(-60,0,4,KD-20),(60,0,4,KD-20)]:
        g.add('cube',(x,-0.02,z),(w,0.1,d),(0.55,0.53,0.48),9,seed=0.5)
    g.add('cube',(-70,-0.25,25),(40,0.3,26),(0.05,0.08,0.09),4)
    g.add('cube',(70,-0.25,-20),(30,0.3,30),(0.05,0.08,0.09),4)
    for px,pz in [(-45,20),(48,-35),(80,30)]:
        for cx in (-2,2):
            for cz in (-2,2): g.add('cyl',(px+cx,0,pz+cz),(0.4,3.2,0.4),(0.45,0.12,0.08),0)
        g.add('prism',(px,3.2,pz),(6.5,2.2,6.5),(0.2,0.25,0.22),8)
    yamen(g,0,-10)
    g.add('cube',(0,0,KD/2),(24,1.2,5),(0.45,0.43,0.4),9)
    trees(g,rng,120,-KW/2+5,-KD/2+5,KW/2-5,KD/2-5,avoid=lambda x,z: (abs(x)<17 and -35<z<15) or abs(x)<4,scale=1.1)
    for i in range(30):
        person(g,rng.uniform(-90,90),rng.uniform(-50,50),yaw=rng.uniform(0,6.3),col=tuple(np.array((0.4,0.4,0.42))*rng.uniform(0.6,1.5)))
    return g

# ---------------- alley ----------------
def alley_world(kind='normal', length=140, seed=3, people=6, pz=(-135,-64)):
    """corridor along -z from z=0. returns group and light list"""
    rng=np.random.default_rng(seed); g=G(); lights=[]
    z=0.0; w=1.7; segi=0
    g.add('cube',(0,-0.2,-length/2),(8,0.2,length+20),(0.2,0.2,0.2),2)
    while z>-length:
        seg=rng.uniform(4,9); segi+=1
        for side in (-1,1):
            if rng.random()<0.12:  # side opening (dark passage)
                g.add('cube',(side*(w/2+6),0,z-seg/2),(10,3,seg*0.5),(0.03,0.03,0.03),0)
                g.add('cube',(side*(w/2+4+0.015*(segi%2)),2.6,z-seg/2),(8,40,seg),(0.4,0.39,0.37),1,seed=rng.random(),lit=0.6)
                continue
            col=tuple(np.array((0.42,0.41,0.38))*rng.uniform(0.65,1.1))
            g.add('cube',(side*(w/2+4+0.015*(segi%2)),0,z-seg/2),(8,42,seg+0.04),col,1,seed=rng.random(),lit=0.55)
            # door / gate recess
            if rng.random()<0.6:
                dz=z-rng.uniform(1,seg-1)
                g.add('cube',(side*(w/2-0.03),0.004,dz),(0.06,2.1,1.0),(0.06,0.06,0.07) if rng.random()<0.5 else (0.2,0.22,0.25),0)
                if kind in ('dentist',) and rng.random()<0.8:
                    g.add('cube',(side*(w/2-0.075),0.6,dz),(0.02,1.4,0.9),(1.0,0.85,0.6),3,emit=0.45)
            # wall-mounted boxes, meters
            for k in range(rng.integers(0,3)):
                g.add('cube',(side*(w/2-0.11),rng.uniform(1.4,2.4),z-rng.uniform(0,seg)),(0.2,rng.uniform(0.2,0.6),rng.uniform(0.2,0.5)),(0.35,0.36,0.34),0)
        # dense wall clutter on both sides (Walled City alleys were lined with it): caged windows, pipes, meters, boxes
        for side in (-1, 1):
            wx = side * (w / 2 - 0.02)
            for k in range(int(seg / 1.3)):
                zz = z - (k + 0.5) * seg / max(1, int(seg / 1.3))
                for lvl in range(1, 5):                           # caged windows on the floors above the alley
                    if rng.random() < 0.6:
                        yy = lvl * 2.9 + 0.5
                        g.add('cube', (wx - side * 0.18, yy, zz), (0.36, 1.3, 1.0), (0.3, 0.32, 0.3), 12, seed=rng.random())
                        lit_w = rng.random() < 0.35   # window pane flush with the wall: warm lit glass or dark glass (never 'rusty metal')
                        g.add('cube', (wx + side * 0.005, yy + 0.15, zz), (0.02, 1.0, 0.8), (1.0, 0.72, 0.45) if lit_w else (0.04, 0.045, 0.05), 3 if lit_w else 0, emit=0.6, seed=0.9)
                if rng.random() < 0.5:                             # electricity meters / junction boxes at head height
                    g.add('cube', (wx - side * 0.08, rng.uniform(1.6, 2.3), zz), (0.16, rng.uniform(0.3, 0.55), rng.uniform(0.25, 0.45)), tuple(rng.uniform(0.25, 0.5, 3)), 0, seed=rng.random())
            for k in range(rng.integers(2, 5)):                    # vertical drain / water pipes running up the walls
                g.add('cyl', (wx - side * rng.uniform(0.05, 0.15), 0, z - rng.uniform(0, seg)), (rng.uniform(0.04, 0.09), rng.uniform(6, 14), rng.uniform(0.04, 0.09)), (0.32, 0.3, 0.28) if rng.random() < 0.6 else (0.2, 0.25, 0.22), 0)
        # pipes along corridor (span segment)
        for k in range(rng.integers(3,7)):
            x=rng.uniform(-w/2+0.1,w/2-0.1); y=rng.uniform(2.5,4.2); r=rng.uniform(0.05,0.18)
            col=rng.choice([(0.3,0.31,0.3),(0.35,0.25,0.18),(0.5,0.5,0.48),(0.2,0.2,0.22)])
            g.add('cyl',(x,y,z),(r,seg,r),col,0,rot=(math.pi,math.pi/2))
        for k in range(rng.integers(1,4)):  # cross pipes
            y=rng.uniform(2.6,4.5); zz=z-rng.uniform(0,seg)
            g.add('cyl',(-w/2-0.2,y,zz),(0.09,w+0.4,0.09),(0.3,0.3,0.3),0,rot=(math.pi/2,math.pi/2))
        for k in range(rng.integers(3,9)):  # wires
            x=rng.uniform(-w/2,w/2); y=rng.uniform(2.3,3.8)
            g.add('cyl',(x,y,z),(0.03,seg*1.02,0.03),(0.05,0.05,0.05),0,rot=(math.pi+rng.uniform(-0.25,0.25),math.pi/2+rng.uniform(-0.05,0.05)))
        # fluorescent tube
        if rng.random()<0.75:
            side=rng.choice([-1,1]); lz=z-seg/2; ly=2.55
            col=(0.75,1.0,0.92) if kind!='red' else (1.0,0.25,0.2)
            if kind=='empty' and rng.random()<0.5: col=(0.3,0.35,0.33)
            g.add('cube',(side*(w/2-0.06),ly,lz),(0.06,0.06,1.2),col,3,emit=7.0,rot=(0,0))
            lights.append(((side*(w/2-0.3),ly-0.1,lz),11.0,col,4.0))
        if kind=='red' and rng.random()<0.6:
            lz=z-rng.uniform(0,seg)
            g.add('sphere',(rng.uniform(-0.4,0.4),2.2,lz),(0.4,0.5,0.4),(1.0,0.15,0.08),3,emit=5)
            lights.append(((0,2.0,lz),7.0,(1.0,0.2,0.1),1.6))
        # signs
        nsg={'dentist':3,'normal':1,'red':2,'empty':1}.get(kind,1)
        for k in range(rng.integers(0,nsg+1)):
            side=rng.choice([-1,1]); sz=z-rng.uniform(0,seg)
            idx=rng.integers(64) if kind!='dentist' else rng.choice([0,1,16,17,32,33,48,49,11,27])
            em=2.0 if kind!='empty' else 0.3
            g.add('cube',(side*(w/2-0.35),rng.uniform(2.0,3.2),sz),(0.6,1.9,0.08),(1,1,1),5,emit=em,ext=sign_ext(int(idx)))
        # rubbish
        for k in range(rng.integers(0,3)):
            g.add('sphere',(rng.choice([-1,1])*(w/2-0.25),0,z-rng.uniform(0,seg)),(rng.uniform(0.3,0.6),rng.uniform(0.25,0.45),rng.uniform(0.3,0.6)),(0.08,0.08,0.09),0)
        z-=seg
    if kind!='empty':
        for i in range(people):
            pzz=rng.uniform(pz[0],pz[1])
            person(g,rng.choice([-1,1])*0.45,pzz,yaw=rng.choice([0,math.pi])+rng.uniform(-0.3,0.3),col=tuple(np.array((0.3,0.3,0.32))*rng.uniform(0.5,1.5)))
    return g, lights

# ---------------- cross section ----------------
def cross_world(kind='homes', floors=12, seed=4, cols=7):
    rng=np.random.default_rng(seed); g=G()
    fh=2.9; roomw=4.2; W_=cols*roomw; D=9
    g.add('cube',(0,-0.3,0),(400,0.3,400),(0.12,0.12,0.12),2)
    for side in (-1,1):  # neighbouring buildings
        g.add('cube',(side*(W_/2+9),0,-1),(18,floors*fh+rng.uniform(-6,3),D+6),(0.36,0.36,0.34),1,seed=rng.random())
    g.add('cube',(0,0,-D-0.5),(W_,floors*fh,1),(0.3,0.3,0.29),0)  # back
    g.add('cube',(0,floors*fh,-D/2),(W_+0.4,0.5,D+1),(0.3,0.3,0.3),0)
    pal=[(1.0,0.78,0.5),(0.75,0.95,1.0),(1.0,0.9,0.7),(0.85,1.0,0.9)]
    for f in range(floors):
        y=f*fh
        g.add('cube',(0,y,-D/2),(W_+0.4,0.28,D+0.4),(0.42,0.41,0.39),0)
        g.add('cube',(0,y+0.28,0.05),(W_+0.4,0.12,0.25),(0.5,0.49,0.47),0)
        for c in range(cols):
            x=-W_/2+roomw*(c+0.5)
            on=rng.random()<0.85
            lc=pal[rng.integers(len(pal))]
            em=rng.uniform(0.35,0.75) if on else 0.03
            g.add('cube',(x,y+0.28,-D+0.05),(roomw-0.1,fh-0.3,0.1),tuple(np.array(lc)*0.6),11,emit=em*1.6)
            g.add('cube',(x-roomw/2,y+0.28,-D/2),(0.12,fh-0.3,D),(0.45,0.44,0.41),11,emit=em*0.6)
            if on:
                g.add('cube',(x,y+fh-0.12,-D/2),(1.0,0.05,0.1),(1,1,0.95),3,emit=8)
            k=kind if kind!='mixed' else rng.choice(['homes','homes','factory','school','dentist','temple'])
            if k=='homes':
                g.add('cube',(x-1.2,y+0.28,-D+1.2),(1.0,0.5,2.0),(0.5,0.35,0.3),0)
                g.add('cube',(x-1.2,y+1.6,-D+1.2),(1.0,0.12,2.0),(0.45,0.3,0.25),0)
                g.add('cube',(x+0.8,y+0.28,-D/2),(1.1,0.75,0.8),(0.35,0.25,0.18),0)
                if rng.random()<0.6: g.add('cube',(x+1.5,y+1.1,-D+0.4),(0.6,0.45,0.3),(0.3,0.5,0.9),3,emit=3)
                for p in range(rng.integers(1,4)):
                    person(g,x+rng.uniform(-1.4,1.4),-D/2+rng.uniform(-2,2),y=y+0.28,yaw=rng.uniform(0,6.28),col=tuple(np.array((0.3,0.3,0.33))*rng.uniform(0.6,1.6)),scale=rng.choice([1,1,0.7]))
            elif k=='factory':
                for p in range(3):
                    g.add('cyl',(x-1.3+p*1.3,y+0.28,-D/2-1.5),(0.9,0.9,0.9),(0.45,0.45,0.47),0)
                g.add('cube',(x,y+0.28,-D/2+1),(3.2,0.85,1.0),(0.5,0.5,0.52),0)
                for p in range(2): person(g,x-1+p*2,-D/2+2,y=y+0.28,yaw=math.pi,col=(0.55,0.55,0.6))
            elif k=='school':
                for a in range(3):
                    for b in range(2): g.add('cube',(x-1.2+a*1.2,y+0.28,-D/2+b*1.6),(0.7,0.55,0.5),(0.4,0.3,0.2),0)
                for a in range(5): person(g,x-1.4+a*0.7,-D/2+1.0+(a%2)*1.5,y=y+0.28,yaw=math.pi,col=(0.8,0.8,0.82),scale=0.62)
            elif k=='dentist':
                g.add('cube',(x,y+0.28,-D/2),(0.7,0.6,1.8),(0.7,0.72,0.75),0)
                g.add('cube',(x,y+0.9,-D/2-0.8),(0.7,0.8,0.2),(0.7,0.72,0.75),0,rot=(0,-0.4))
                g.add('sphere',(x+0.6,y+2.1,-D/2),(0.4,0.3,0.4),(1,1,0.95),3,emit=10)
                person(g,x+0.9,-D/2+0.4,y=y+0.28,yaw=-math.pi/2,col=(0.85,0.87,0.9))
            elif k=='temple':
                g.add('cube',(x,y+0.28,-D+1.0),(2.4,1.2,0.8),(0.6,0.12,0.08),0)
                g.add('cube',(x,y+1.5,-D+0.8),(1.6,0.9,0.1),(1,0.3,0.1),3,emit=4)
                for p in range(3): g.add('cyl',(x-0.6+p*0.6,y+1.48,-D+1.1),(0.05,0.3,0.05),(1,0.6,0.2),3,emit=6)
    return g, fh*floors, W_

def apartment_world(seed=2):
    rng=np.random.default_rng(seed); g=G(); lights=[]
    Wd,Dp,Ht=3.4,3.2,2.75
    g.add('cube',(0,-0.1,0),(Wd,0.1,Dp),(0.35,0.3,0.24),2)
    g.add('cube',(0,Ht,0),(Wd,0.1,Dp),(0.5,0.5,0.48),0)
    g.add('cube',(-Wd/2,0,0),(0.1,Ht,Dp),(0.55,0.58,0.52),0)
    g.add('cube',(Wd/2,0,0),(0.1,Ht,Dp),(0.55,0.58,0.52),0)
    # back wall with window
    g.add('cube',(0,0,-Dp/2),(Wd,1.0,0.1),(0.52,0.55,0.5),0); g.add('cube',(0,2.1,-Dp/2),(Wd,Ht-2.1,0.1),(0.52,0.55,0.5),0)
    g.add('cube',(-1.2,1.0,-Dp/2),(1.0,1.1,0.1),(0.52,0.55,0.5),0); g.add('cube',(1.2,1.0,-Dp/2),(1.0,1.1,0.1),(0.52,0.55,0.5),0)
    g.add('cube',(0,1.0,-Dp/2-0.6),(1.4,1.1,0.05),(0.55,0.8,0.75),3,emit=1.5)  # neighbour light through window
    for k in range(7): g.add('cube',(-0.6+k*0.2,1.0,-Dp/2-0.05),(0.025,1.1,0.025),(0.1,0.1,0.1),0)
    # bunk bed
    g.add('cube',(-1.15,0,-0.5),(1.0,0.45,2.0),(0.45,0.3,0.25),0); g.add('cube',(-1.15,0.45,-0.5),(0.95,0.12,1.9),(0.6,0.55,0.5),0)
    g.add('cube',(-1.15,1.5,-0.5),(1.0,0.1,2.0),(0.45,0.3,0.25),0); g.add('cube',(-1.15,1.6,-0.5),(0.95,0.12,1.9),(0.55,0.4,0.4),0)
    for cx in (-1.6,-0.7):
        for cz in (-1.45,0.45): g.add('cube',(cx,0,cz),(0.06,1.75,0.06),(0.4,0.28,0.22),0)
    # table, stools, tv, shelf
    g.add('cube',(0.9,0,-0.2),(0.9,0.72,0.9),(0.42,0.28,0.18),0)
    g.add('cube',(0.9,0.72,-0.2),(0.3,0.08,0.3),(0.85,0.85,0.8),0)
    g.add('cube',(1.45,1.2,-1.3),(0.5,0.38,0.35),(0.12,0.12,0.13),0)
    g.add('cube',(1.45,1.24,-1.12),(0.4,0.3,0.02),(0.4,0.6,1.0),3,emit=3.5)
    g.add('cube',(1.5,1.55,0.4),(0.35,0.05,1.4),(0.4,0.3,0.2),0)
    for k in range(5): g.add('cube',(1.5,1.6,-0.1+k*0.25),(0.25,rng.uniform(0.15,0.35),0.15),tuple(rng.uniform(0.2,0.6,3)),0)
    # lamp
    g.add('cube',(0,Ht-0.08,0),(0.9,0.05,0.12),(1,0.97,0.9),3,emit=6)
    lights.append(((0,Ht-0.3,0),6,(1.0,0.85,0.65),1.2)); lights.append(((1.4,1.4,-0.9),3,(0.4,0.6,1.0),0.35)); lights.append(((0,1.5,-Dp/2-0.3),4,(0.55,0.8,0.75),0.6))
    # family
    person(g,0.6,0.4,yaw=math.pi*0.9,col=(0.35,0.35,0.4)); person(g,1.3,0.45,yaw=-math.pi*0.8,col=(0.55,0.3,0.28),scale=0.95)
    person(g,-1.15,-0.2,y=0.55,yaw=math.pi/2,col=(0.75,0.72,0.6),scale=0.6)
    return g, lights

# ---------------- maps ----------------
MAPW,MAPH=4096,2560
def poly(pts): return [(x*MAPW,y*MAPH) for x,y in pts]
NT=[(0.02,0.14),(0.1,0.12),(0.2,0.15),(0.28,0.12),(0.36,0.13),(0.45,0.1),(0.55,0.12),(0.63,0.1),(0.72,0.12),(0.8,0.1),(0.86,0.16),(0.84,0.24),(0.76,0.27),(0.7,0.33),(0.66,0.3),(0.62,0.36),(0.7,0.4),(0.78,0.38),(0.86,0.42),(0.9,0.5),(0.84,0.58),(0.76,0.56),(0.7,0.6),(0.64,0.57),(0.6,0.6),(0.565,0.585),
    (0.47,0.585),(0.42,0.6),(0.36,0.57),(0.3,0.55),(0.24,0.52),(0.18,0.48),(0.12,0.44),(0.07,0.38),(0.1,0.32),(0.06,0.26),(0.02,0.24)]
KOWLOON=[(0.47,0.585),(0.565,0.585),(0.56,0.62),(0.54,0.655),(0.51,0.665),(0.49,0.645),(0.475,0.62)]
HKI=[(0.41,0.705),(0.46,0.69),(0.52,0.688),(0.58,0.692),(0.63,0.71),(0.64,0.75),(0.6,0.8),(0.54,0.81),(0.48,0.79),(0.43,0.77),(0.4,0.74)]
LANTAU=[(0.08,0.66),(0.15,0.62),(0.24,0.63),(0.32,0.66),(0.34,0.71),(0.28,0.76),(0.18,0.78),(0.1,0.74)]
MAIN=[(0,0),(1,0),(1,0.1),(0.86,0.16),(0.8,0.1),(0.72,0.12),(0.63,0.1),(0.55,0.12),(0.45,0.1),(0.36,0.13),(0.28,0.12),(0.2,0.15),(0.1,0.12),(0.02,0.14),(0,0.14)]
KWC_XY=(0.53,0.575)

def make_map(mode, hl=0.0):
    img=Image.new('RGBA',(MAPW,MAPH),(18,26,34,255)); d=ImageDraw.Draw(img,'RGBA')
    land=(58,60,56,255)
    for P in [MAIN,NT,KOWLOON,HKI,LANTAU]: d.polygon(poly(P),fill=land)
    # subtle land texture
    rng=np.random.default_rng(1)
    noise=Image.fromarray((rng.random((MAPH//8,MAPW//8))*255).astype('uint8')).resize((MAPW,MAPH),Image.BICUBIC).filter(ImageFilter.GaussianBlur(6))
    mask=Image.new('L',(MAPW,MAPH),0); md=ImageDraw.Draw(mask)
    for P in [MAIN,NT,KOWLOON,HKI,LANTAU]: md.polygon(poly(P),fill=40)
    img.paste((90,92,86,255),(0,0),Image.composite(mask,Image.new('L',(MAPW,MAPH),0),noise.point(lambda v:255 if v>128 else 0)))
    red=(196,72,52)
    def fillp(P,a): d.polygon(poly(P),fill=(*red,int(a)))
    if mode in ('1842',): fillp(HKI,200*hl)
    if mode in ('1898','hole','split'):
        fillp(HKI,170); fillp(KOWLOON,170); fillp(NT,200*hl); fillp(LANTAU,200*hl)
    if mode=='1997':
        for P in [NT,KOWLOON,HKI,LANTAU]: d.polygon(poly(P),fill=(214,170,70,int(80+150*hl)))
    # coast outline
    for P in [NT,KOWLOON,HKI,LANTAU]:
        d.line(poly(P+[P[0]]),fill=(150,150,140,200),width=4)
    d.line(poly([(0.0,0.14),(0.02,0.14),(0.1,0.12),(0.2,0.15),(0.28,0.12),(0.36,0.13),(0.45,0.1),(0.55,0.12),(0.63,0.1),(0.72,0.12),(0.8,0.1),(0.86,0.16)]),fill=(220,220,210,160),width=5)
    # boundary street line
    d.line(poly([(0.47,0.585),(0.565,0.585)]),fill=(235,235,225,220),width=5)
    f1=font(FONT_SANS,58,500); f2=font(FONT_SANS,40,400)
    def lab(txt,xy,f=f1,fill=(230,228,220,235),sp=10):
        x,y=xy[0]*MAPW,xy[1]*MAPH
        tw=sum(f.getlength(c)+sp for c in txt)-sp; cx=x-tw/2
        for ch in txt: d.text((cx,y),ch,font=f,fill=fill,anchor='lm'); cx+=f.getlength(ch)+sp
    lab('CHINA',(0.5,0.05),font(FONT_SANS,80,500),sp=24)
    lab('NEW TERRITORIES',(0.42,0.33))
    lab('KOWLOON',(0.515,0.632),f2)
    lab('HONG KONG ISLAND',(0.52,0.745),f2)
    lab('LANTAU',(0.21,0.7),f2)
    lab('SHENZHEN RIVER',(0.32,0.165),font(FONT_SANS,30,400),fill=(200,200,190,170),sp=6)
    # walled city marker
    x,y=KWC_XY[0]*MAPW,KWC_XY[1]*MAPH
    s=10
    c=(255,255,255,255)
    if mode in ('hole','split'): d.rectangle([x-s,y-s,x+s,y+s],fill=(58,60,56,255),outline=c,width=4)
    elif mode=='split':
        pass
    else: d.rectangle([x-s,y-s,x+s,y+s],fill=c)
    return img

def map_world():
    g=G()
    g.add('cube',(0,-1,0),(MAPW,1,MAPH),(1,1,1),10,emit=0.25)
    g.add('cube',(0,-60,0),(30000,1,30000),(0.02,0.03,0.04),0)
    return g

def density_world(prog=1.0):
    g=G()
    g.add('cube',(0,-0.3,0),(600,0.3,600),(0.07,0.075,0.085),2)
    # each tile = 10m x 10m plots; column height proportional to density
    for (x,val,col) in [(-45,28000,(0.55,0.58,0.62)),(45,1200000,(0.85,0.42,0.3))]:
        h=val/1200000*120*prog if x>0 else val/1200000*120
        g.add('cube',(x,0,0),(16,max(h,0.5),16),col,0)
        g.add('cube',(x,0,0),(17,0.15,17),(0.9,0.9,0.85),3,emit=1.5)
    return g
