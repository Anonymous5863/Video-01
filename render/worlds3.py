import numpy as np, math, sys
from worlds import G, person, sign_ext, KW, KD
import worlds2 as W2

def room_shell(g,Wd,Dp,Ht,wall=(0.5,0.52,0.48),floor=(0.32,0.3,0.27),ceil=(0.45,0.45,0.43),open_front=True):
    g.add('cube',(0,-0.1,0),(Wd,0.1,Dp),floor,2,seed=0.11)
    g.add('cube',(0,Ht,0),(Wd,0.12,Dp),ceil,0,seed=0.12)
    g.add('cube',(-Wd/2,0,0),(0.12,Ht,Dp),wall,0,seed=0.13)
    g.add('cube',(Wd/2,0,0),(0.12,Ht,Dp),wall,0,seed=0.14)
    g.add('cube',(0,0,-Dp/2),(Wd,Ht,0.12),wall,0,seed=0.15)
    if not open_front: g.add('cube',(0,0,Dp/2),(Wd,Ht,0.12),wall,0,seed=0.16)

def tube(g,lights,x,y,z,col=(0.8,1.0,0.92),inten=3.0,length=1.2,along='x'):
    g.add('cube',(x,y,z),(length if along=='x' else 0.06,0.06,0.06 if along=='x' else length),col,3,emit=7,seed=0.2)
    lights.append(((x,y-0.15,z),9.0,col,inten))

def stairwell(seed=1):
    rng=np.random.default_rng(seed); g=G(); L=[]
    fh=2.9; n=10
    for f in range(n):
        y=f*fh
        # landing
        g.add('cube',(0,y,-1.0),(3.2,0.18,1.6),(0.42,0.41,0.38),0,seed=0.3+f*0.01)
        # flight
        for s in range(9):
            sy=y+(s+1)*fh/2/9; sz=-0.2+s*0.28
            g.add('cube',(-0.8,sy-0.18,sz),(1.4,0.18,0.3),(0.45,0.44,0.41),0,seed=0.4)
        for s in range(9):
            sy=y+fh/2+(s+1)*fh/2/9; sz=2.3-s*0.28
            g.add('cube',(0.8,sy-0.18,sz),(1.4,0.18,0.3),(0.45,0.44,0.41),0,seed=0.41)
        g.add('cube',(0,y+fh/2,2.6),(3.2,0.18,1.0),(0.42,0.41,0.38),0,seed=0.42)
        # railing
        g.add('cube',(0,y,1.0),(0.06,fh,2.6),(0.2,0.22,0.24),0,seed=0.43)
        # doors on landing
        g.add('cube',(-1.0,y+0.18,-1.79),(0.9,2.0,0.05),[(0.25,0.32,0.3),(0.45,0.2,0.15),(0.2,0.22,0.3)][f%3],0,seed=0.44)
        g.add('cube',(1.0,y+0.18,-1.79),(0.9,2.0,0.05),(0.12,0.12,0.13),0,seed=0.45)
        tube(g,L,0,y+2.6,-1.6,inten=2.2)
        if rng.random()<0.6:
            g.add('cube',(-1.55,y+1.6,0.5),(0.05,1.4,0.5),(1,1,1),5,emit=1.4,ext=sign_ext(int(rng.integers(64))))
        # mailboxes on ground floor
    for i in range(6):
        for j in range(5):
            g.add('cube',(-1.58,0.9+j*0.32,-0.2+i*0.34),(0.12,0.28,0.3),(0.35,0.37,0.36) if (i+j)%3 else (0.5,0.36,0.25),0,seed=0.5+i*0.03+j*0.07)
    # walls of shaft
    for side in (-1,1):
        g.add('cube',(side*1.65,0,0.8),(0.12,n*fh,5.4),(0.52,0.54,0.5),1,seed=0.61+side*0.1,lit=0.4)
    g.add('cube',(0,0,-1.85),(3.4,n*fh,0.12),(0.5,0.52,0.48),0,seed=0.63)
    g.add('cube',(0,0,3.15),(3.4,n*fh,0.12),(0.5,0.52,0.48),0,seed=0.64)
    # vertical pipes and cables
    for k in range(6):
        g.add('cyl',(rng.uniform(-1.5,1.5),0,rng.choice([-1.75,3.05])),(rng.uniform(0.05,0.14),n*fh,rng.uniform(0.05,0.14)),(0.32,0.3,0.28),0,seed=0.7+k*0.01)
    for p in range(4):
        person(g,rng.uniform(-1,1),rng.uniform(-0.8,0.2),y=p*fh*2.5+0.18,yaw=rng.uniform(0,6.3),col=tuple(rng.uniform(0.2,0.6,3)))
    return g,L

def factory_room(seed=2):
    rng=np.random.default_rng(seed); g=G(); L=[]
    Wd,Dp,Ht=9,6,3.1
    room_shell(g,Wd,Dp,Ht,wall=(0.45,0.46,0.42),floor=(0.3,0.28,0.25))
    # window grille on back wall with daylight
    g.add('cube',(2.5,1.2,-Dp/2+0.07),(2.0,1.2,0.04),(0.8,0.95,1.0),3,emit=2.2,seed=0.2)
    for k in range(9): g.add('cube',(1.6+k*0.22,1.2,-Dp/2+0.1),(0.03,1.2,0.03),(0.08,0.08,0.08),0)
    # vats with burners
    for i,(x,z) in enumerate([(-3,-1.5),(-1.5,-1.5),(0,-1.5),(-3,0.2),(-1.5,0.2)]):
        g.add('cyl',(x,0,z),(1.0,0.55,1.0),(0.25,0.25,0.27),0,seed=0.3+i*0.01)
        g.add('cyl',(x,0.08,z),(0.7,0.08,0.7),(1.0,0.45,0.15),3,emit=6,seed=0.31)
        g.add('cyl',(x,0.6,z),(1.1,0.75,1.1),(0.62,0.62,0.6),0,seed=0.32+i*0.01)
        g.add('cyl',(x,1.33,z),(0.95,0.03,0.95),(0.85,0.8,0.65),0,seed=0.33)
        L.append(((x,0.3,z),3.0,(1.0,0.5,0.2),0.8))
    # tables with trays of fish balls
    for i in range(3):
        x=1.8+i*1.4
        g.add('cube',(x,0,0.8),(1.2,0.85,2.4),(0.55,0.55,0.56),0,seed=0.4+i*0.01)
        for a in range(5):
            for b in range(9):
                g.add('sphere',(x-0.45+a*0.22,0.85,0.0+b*0.18),(0.09,0.09,0.09),(0.92,0.88,0.78),0,seed=0.45)
        person(g,x,1.9+0.1*i,yaw=math.pi,col=(0.8,0.82,0.85))
    person(g,-2.2,-0.6,yaw=0.3,col=(0.85,0.85,0.88)); person(g,-0.6,0.9,yaw=2.5,col=(0.4,0.42,0.48))
    # shelves, sacks
    for k in range(4): g.add('cube',(4.2,0.4+k*0.6,-2.2),(0.6,0.05,1.6),(0.4,0.32,0.22),0,seed=0.5)
    for k in range(5): g.add('sphere',(-4.0+k*0.5,0,2.4),(0.55,0.6,0.45),(0.75,0.7,0.6),0,seed=0.55+k*0.01)
    # hanging bulbs
    for x in (-2.5,0,2.5):
        g.add('cyl',(x,Ht-0.6,0),(0.01,0.6,0.01),(0.05,0.05,0.05),0)
        g.add('sphere',(x,Ht-0.75,0),(0.14,0.18,0.14),(1.0,0.85,0.6),3,emit=14)
        L.append(((x,Ht-0.9,0),9,(1.0,0.82,0.55),2.6))
    # pipes on ceiling
    for k in range(3): g.add('cyl',(-Wd/2,Ht-0.25-k*0.15,-2+k*0.8),(0.08,Wd,0.08),(0.3,0.28,0.26),0,rot=(math.pi/2,math.pi/2))
    return g,L

def clinic(seed=3):
    rng=np.random.default_rng(seed); g=G(); L=[]
    Wd,Dp,Ht=3.6,3.4,2.7
    room_shell(g,Wd,Dp,Ht,wall=(0.62,0.7,0.68),floor=(0.4,0.42,0.4))
    # dental chair
    g.add('cube',(0,0,0),(0.5,0.45,0.5),(0.55,0.56,0.58),0)
    g.add('cube',(0,0.45,0.2),(0.7,0.2,1.6),(0.75,0.82,0.85),0)
    g.add('cube',(0,0.6,-0.65),(0.6,0.9,0.2),(0.75,0.82,0.85),0,rot=(0,-0.45))
    g.add('cube',(0,0.6,1.05),(0.5,0.12,0.5),(0.75,0.82,0.85),0,rot=(0,0.3))
    # lamp arm + lamp
    g.add('cyl',(0.9,0,-0.9),(0.08,2.1,0.08),(0.8,0.8,0.82),0)
    g.add('cube',(0.9,2.05,-0.9),(0.06,0.06,1.0),(0.8,0.8,0.82),0,rot=(0.6,0))
    g.add('sphere',(0.35,1.75,-0.3),(0.38,0.22,0.38),(1.0,1.0,0.95),3,emit=5)
    L.append(((0.3,1.55,-0.2),6,(1.0,0.98,0.92),3.8))
    # tray with tools
    g.add('cube',(-0.8,0.9,0.1),(0.6,0.04,0.4),(0.8,0.82,0.85),0)
    for k in range(6): g.add('cube',(-1.0+k*0.08,0.95,0.1),(0.015,0.01,0.3),(0.85,0.85,0.88),0)
    g.add('cube',(-1.3,0,-1.2),(0.8,1.0,0.6),(0.7,0.72,0.7),0)
    # posters/certificates and glowing sign
    g.add('cube',(-0.6,1.5,-Dp/2+0.07),(0.5,0.65,0.02),(0.85,0.82,0.7),0)
    g.add('cube',(0.5,1.6,-Dp/2+0.07),(0.4,0.5,0.02),(0.8,0.78,0.72),0)
    g.add('cube',(Wd/2-0.08,1.2,0.6),(0.03,1.6,0.5),(1,1,1),5,emit=1.6,ext=(0.0,0.0,1/16.),rot=(math.pi/2,0))
    # people
    person(g,0.75,0.4,yaw=-math.pi/2,col=(0.92,0.93,0.95))
    tube(g,L,0,Ht-0.08,0.8,inten=1.6)
    # window to alley with grille
    g.add('cube',(-Wd/2+0.07,1.2,0.6),(0.04,1.0,1.0),(0.5,0.7,0.65),3,emit=1.2)
    for k in range(6): g.add('cube',(-Wd/2+0.1,1.2,0.15+k*0.18),(0.03,1.0,0.025),(0.08,0.08,0.08),0)
    return g,L

def classroom(seed=4):
    rng=np.random.default_rng(seed); g=G(); L=[]
    Wd,Dp,Ht=7,6,2.9
    room_shell(g,Wd,Dp,Ht,wall=(0.68,0.66,0.55),floor=(0.42,0.33,0.24))
    g.add('cube',(0,0.9,-Dp/2+0.08),(3.6,1.3,0.04),(0.12,0.22,0.17),0,seed=0.2)
    for i,txt_y in enumerate([1.8,1.6,1.4]):
        g.add('cube',(-1.0+i*0.3,txt_y,-Dp/2+0.11),(rng.uniform(0.6,1.4),0.04,0.01),(0.85,0.85,0.8),3,emit=0.6)
    for r in range(4):
        for c in range(5):
            x=-2.4+c*1.2; z=-0.8+r*1.0
            g.add('cube',(x,0,z),(0.8,0.62,0.45),(0.5,0.38,0.25),0,seed=0.3+r*0.05+c*0.01)
            g.add('cube',(x,0,z+0.45),(0.35,0.38,0.35),(0.35,0.3,0.25),0,seed=0.35)
            person(g,x,z+0.45,y=0.0,yaw=math.pi,col=(0.85,0.85,0.88) if (r+c)%2 else (0.3,0.4,0.6),scale=0.6)
    person(g,1.6,-2.2,yaw=0.2,col=(0.4,0.35,0.3))
    for x in (-2,0,2):
        for z in (-1.5,1.0): tube(g,L,x,Ht-0.07,z,inten=1.3)
    g.add('cube',(Wd/2-0.07,1.1,0),(0.04,1.2,3.0),(0.85,0.95,1.0),3,emit=2.0)
    for k in range(14): g.add('cube',(Wd/2-0.1,1.1,-1.4+k*0.22),(0.03,1.2,0.03),(0.08,0.08,0.08),0)
    return g,L

def street_props(seed=5):
    """market stalls, vans, people and street lamps along the south face of the walled city (z ~ +63..+80)"""
    rng=np.random.default_rng(seed); g=G(); L=[]
    zf=KD/2+3.5
    for i in range(18):
        x=-100+i*11.5+rng.uniform(-2,2)
        col=[(0.75,0.2,0.18),(0.2,0.45,0.6),(0.8,0.6,0.2),(0.25,0.55,0.35)][i%4]
        g.add('cube',(x,0,zf+1.2),(3.2,0.9,1.5),(0.35,0.3,0.25),0,seed=0.2+i*0.01)
        g.add('cube',(x,2.3,zf+1.2),(3.6,0.08,2.2),col,0,rot=(0,0.18),seed=0.25)
        for k in range(4): g.add('sphere',(x-1.2+k*0.8,0.9,zf+1.0),(0.5,0.3,0.5),tuple(rng.uniform(0.3,0.9,3)),0,seed=0.27)
        g.add('sphere',(x,2.0,zf+2.0),(0.25,0.3,0.25),(1.0,0.8,0.5),3,emit=10)
        L.append(((x,1.9,zf+2.2),12,(1.0,0.75,0.45),2.0))
    for i in range(6):
        x=-90+i*35; zz=KD/2+14
        g.add('cube',(x,0.35,zz),(4.6,1.6,1.9),[(0.75,0.75,0.72),(0.6,0.15,0.12),(0.2,0.3,0.45)][i%3],0,seed=0.3+i*0.01)
        g.add('cube',(x-0.6,1.95,zz),(2.4,0.7,1.8),(0.15,0.18,0.2),0)
        for s in (-1,1): g.add('cyl',(x+s*1.5,0,zz-1.0),(0.7,0.25,0.7),(0.08,0.08,0.08),0,rot=(0,math.pi/2))
        g.add('sphere',(x+2.3,0.9,zz-0.6),(0.2,0.2,0.2),(1,0.95,0.8),3,emit=20); g.add('sphere',(x+2.3,0.9,zz+0.6),(0.2,0.2,0.2),(1,0.95,0.8),3,emit=20)
    for i in range(50):
        person(g,rng.uniform(-105,105),rng.uniform(zf+2.5,zf+9),yaw=rng.choice([math.pi/2,-math.pi/2])+rng.uniform(-0.3,0.3),col=tuple(rng.uniform(0.15,0.75,3)))
    for i in range(10):
        x=-95+i*21; g.add('cyl',(x,0,KD/2+20),(0.15,7,0.15),(0.25,0.25,0.27),0)
        g.add('sphere',(x,7,KD/2+19.4),(0.5,0.3,0.5),(1.0,0.75,0.45),3,emit=12)
        L.append(((x,6.5,KD/2+18),26,(1.0,0.72,0.42),3.0))
    g.add('cube',(0,0.02,KD/2+12),(260,0.04,16),(0.12,0.12,0.13),2,seed=0.9)
    return g,L

def crane(t, swing=True, x0=-150, z0=40):
    """wrecking-ball crane west of the city; returns group. ball swings toward the building edge"""
    g=G()
    ang=math.radians(-28)
    g.add('cube',(x0,0,z0),(6,2.2,4),(0.85,0.65,0.15),0,seed=0.5)
    g.add('cube',(x0,2.2,z0),(4.5,2.5,3.5),(0.88,0.68,0.18),0,seed=0.51)
    g.add('cube',(x0+1.6,2.2,z0+1.1),(1.4,2.2,1.4),(0.2,0.25,0.3),0)
    Lb=60; pitch=math.radians(38)
    yaw=math.radians(90)  # boom points +x (toward city)
    g.add('cube',(x0+1,3.5,z0),(1.2,Lb,1.2),(0.85,0.62,0.12),0,rot=(yaw,pitch),seed=0.52)
    tipx=x0+1+math.sin(pitch)*Lb; tipy=3.5+math.cos(pitch)*Lb
    phase=math.sin(t*1.25)
    Lc=tipy-14; th=0.55*phase
    bx=tipx+math.sin(th)*Lc; by=tipy-math.cos(th)*Lc
    g.add('cyl',(tipx,tipy,z0),(0.1,Lc,0.1),(0.08,0.08,0.08),0,rot=(math.pi/2, math.pi-th))
    g.add('sphere',(bx,by-1.7,z0),(3.4,3.4,3.4),(0.18,0.18,0.2),0,seed=0.53)
    return g,(bx,by,z0)
