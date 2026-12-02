import numpy as np, math, functools
from PIL import Image, ImageDraw, ImageFilter, ImageFont
import worlds as W, worlds2 as W2
from worlds import G, smooth, KW, KD, person
from engine import NF

FS=W2.FONT_SANS; FR=W2.FONT_SERIF
CJK='/usr/share/fonts/opentype/noto/NotoSerifCJK-Bold.ttc'

def ease(u): u=min(max(u,0.),1.); return 0.3*(0.5-0.5*math.cos(math.pi*u))+0.7*u
def lerp(a,b,u): return tuple(np.array(a,float)*(1-u)+np.array(b,float)*u)
def mv(e0,t0,e1,t1,fov=40,fov1=None,e=True):
    def f(u):
        uu=ease(u) if e else u
        return dict(eye=lerp(e0,e1,uu),tgt=lerp(t0,t1,uu),fov=fov+((fov1 or fov)-fov)*uu)
    return f
def track(e0,e1,fov=40):
    def f(u):
        uu=ease(u); return dict(eye=lerp(e0,e1,uu),tgt=None,fov=fov)
    f.track=True
    return f

def orbit(c,r,h,a0,a1,fov=40,r1=None,h1=None,th=None):
    def f(u):
        uu=ease(u); a=math.radians(a0+(a1-a0)*uu); rr=r+((r1 or r)-r)*uu; hh=h+((h1 if h1 is not None else h)-h)*uu
        return dict(eye=(c[0]+rr*math.sin(a),hh,c[2]+rr*math.cos(a)),tgt=(c[0],th if th is not None else c[1],c[2]),fov=fov)
    return f

# ---------------- text overlays ----------------
def spaced(d,xy,txt,f,fill,sp,anchor='l'):
    tw=sum(f.getlength(c) for c in txt)+sp*(len(txt)-1)
    x,y=xy
    if anchor=='m': x-=tw/2
    elif anchor=='r': x-=tw
    for ch in txt: d.text((x,y),ch,font=f,fill=fill,anchor='ls'); x+=f.getlength(ch)+sp
    return tw

def shadowed(draw_fn):
    img=Image.new('RGBA',(1920,1080),(0,0,0,0)); d=ImageDraw.Draw(img); draw_fn(d,(255,255,255,255))
    sh=Image.new('RGBA',(1920,1080),(0,0,0,0)); ds=ImageDraw.Draw(sh); draw_fn(ds,(0,0,0,150))
    sh=sh.filter(ImageFilter.GaussianBlur(8))
    return Image.alpha_composite(sh,img)

@functools.lru_cache(None)
def ov_stamp(text,sub=None):
    def fn(d,c):
        f=W2.font(FS,26,500); spaced(d,(110,960),text,f,c,7)
        d.rectangle([110,925,150,927],fill=c)
        if sub: spaced(d,(110,1000),sub,W2.font(FS,20,400),(c[0],c[1],c[2],int(c[3]*0.7)),5)
    return shadowed(fn)

NUMW=['ZERO','ONE','TWO','THREE','FOUR','FIVE','SIX','SEVEN']
@functools.lru_cache(None)
def ov_chapter(n,name):
    def fn(d,c):
        spaced(d,(960,470),'CHAPTER '+NUMW[n],W2.font(FS,24,500),c,14,'m')
        f=W2.font(FR,118,500); d.text((960,600),name,font=f,fill=c,anchor='ms')
        d.rectangle([930,648,990,650],fill=c)
    return shadowed(fn)

@functools.lru_cache(None)
def ov_title(text):
    import os
    p=os.path.join(os.environ.get('VROOT','.'),'title_ov.png')
    if os.path.exists(p): return Image.open(p).convert('RGBA')
    return _ov_title(text)
def _ov_title(text):
    def fn(d,c):
        f=W2.font(FR,150,500)
        spaced(d,(960,600),text,f,c,10,'m')
        cj=ImageFont.truetype(CJK,44,index=1)
        spaced(d,(960,430),'九龍城寨',cj,(c[0],c[1],c[2],int(c[3]*0.8)),34,'m')
        spaced(d,(960,690),'HAK NAM',W2.font(FS,24,500),(c[0],c[1],c[2],int(c[3]*0.75)),18,'m')
    return shadowed(fn)

@functools.lru_cache(None)
def ov_year(y,label=''):
    def fn(d,c):
        f=W2.font(FR,120,500); d.text((110,980),str(y),font=f,fill=c,anchor='ls')
        if label: spaced(d,(118,860),label,W2.font(FS,22,500),c,7)
    return shadowed(fn)

@functools.lru_cache(None)
def ov_labels(items):
    """items: tuple of (text, x, y, size, weight, serif)"""
    def fn(d,c):
        for (t,x,y,sz,wt,serif) in items:
            if serif: d.text((x,y),t,font=W2.font(FR,sz,wt),fill=c,anchor='ms')
            else: spaced(d,(x,y),t,W2.font(FS,sz,wt),c,max(2,sz//5),'m')
    return shadowed(fn)

# ---------------- world cache ----------------
class Worlds:
    def __init__(s,R):
        s.R=R; s.cache={}
        P,N,hf=W.terrain_mesh(); R.add_mesh('terrain',P,N); s.hf=hf
        import os
        ap=os.path.join(os.environ.get('VROOT','.'),'atlas.png')
        R.set_atlas(Image.open(ap) if os.path.exists(ap) else W.make_atlas())
        s.lots=W.kwc_lots(7)
    def city_static(s,tall=0.0):
        k=('cs',tall)
        if k not in s.cache:
            g=W.surroundings(tall=tall); W.bay_and_airport(g); g.merge(W.terrain_group()); s.cache[k]=g.out()
        return s.cache[k]
    def kwc(s,stage=1.0,demol=None,lit=None,details=True):
        k=('kwc',round(stage,3),None if demol is None else round(demol,3),details)
        if k in s.cache: return s.cache[k]
        o=W.kwc_city(stage,demol=demol,lots=s.lots,details=details,lot_lit=lit).out()
        if len(s.cache)>40: s.cache={kk:v for kk,v in s.cache.items() if kk[0]!='kwc'}
        s.cache[k]=o; return o

def dyn(groups):
    return {k+'_d':v for k,v in groups.items()}
def merge(*gs):
    out={}
    for g in gs:
        for k,v in g.items(): out[k]=np.concatenate([out[k],v]) if k in out else v
    return out
EMPTY_D={k+'_d':np.zeros((0,NF),'f4') for k in ['cube','cyl','sphere','prism','cone']}

def plane_at(s_):
    hd=math.radians(45); return (1200-math.sin(hd)*s_, 15+0.06*s_, 1150-math.cos(hd)*s_), hd

def plane_group(s_,t):
    g=G(); pos,hd=plane_at(s_); W.add_plane(g,pos,hd,t=t); return g.out()

# ---------------- shot specifications ----------------
# each spec: world(ws)->(groups,lights) ; env ; moves ; dyn(ws,R,tl,u,frame)->(env_over,lights_extra,groups_dyn or None); stamp
def city_world(ws,stage=1.0,tall=0.0,**k):
    return merge(ws.city_static(tall),ws.kwc(stage,**k)), []

ROOF=(62,42.8,28)
def S():
    sp={}
    # ---- cold open
    sp['open_dolly']=dict(world=lambda ws: city_world(ws), env='dusk',
        moves=[mv((-900,90,700),(0,30,0),(-520,75,420),(0,28,0),32), mv((-170,30,150),(-40,25,40),(-140,26,120),(-30,26,30),45)])
    sp['open_orbit']=dict(world=lambda ws: city_world(ws), env='night',
        moves=[orbit((0,15,0),360,170,200,235,36), orbit((0,20,0),180,60,95,118,42)])
    sp['open_alley']=dict(world=lambda ws: W2.alley_world('normal',seed=3), env='interior', alley=True,
        moves=[mv((0,1.6,-4),(0,1.7,-20),(0,1.6,-12),(0,1.75,-28),55)])
    sp['open_signs']=dict(world=lambda ws: W2.alley_world('dentist',seed=8), env='interior', alley=True,
        moves=[mv((0.2,2.4,-6),(-0.5,2.7,-14),(0.1,2.2,-15),(-0.6,2.6,-23),50), mv((-0.4,1.4,-30),(0.5,1.5,-34),(-0.3,1.4,-36),(0.6,1.6,-40),58)])
    sp['open_roof']=dict(world=lambda ws: roof_world(ws), env='golden', plane=(2700,1500), roofkids=True,
        moves=[track((78,44.2,46),(76,44.0,43),50)])
    sp['open_wide']=dict(world=lambda ws: city_world(ws), env='dusk',
        moves=[mv((-60,70,140),(0,30,0),(-260,260,520),(0,10,0),40,46), mv((300,140,-380),(0,10,0),(380,190,-450),(0,0,0),34)])
    sp['open_split']=dict(world=lambda ws: city_world(ws), env='overcast',
        moves=[mv((0,520,1),(0,0,0),(0,470,1),(0,0,0),32), orbit((0,0,0),1,420,0,25,34)], stamp=None)
    sp['open_dark']=dict(world=lambda ws: W2.alley_world('empty',seed=21), env='interior', alley=True, flicker=True,
        moves=[mv((0,1.6,-2),(0,1.6,-30),(0,1.6,-9),(0,1.6,-40),50,40)])
    sp['title']=dict(world=lambda ws: city_world(ws), env='night', post=dict(exposure=0.8),
        moves=[mv((-420,240,520),(0,0,0),(-330,190,410),(0,0,0),34)])
    # ---- chapter 1
    fort=lambda ws,**k: (merge(W2.fort_world(**k).out(), W.terrain_group().out()),[])
    sp['coast']=dict(world=lambda ws: fort(ws,walls=0,inside=0,outside=0.3), env='dawn',
        moves=[mv((300,60,1400),(0,10,0),(200,50,1100),(0,10,0),40), mv((-500,120,300),(0,0,-400),(-450,110,200),(100,0,-500),42)], stamp=('KOWLOON PENINSULA','EARLY 1800s'))
    sp['map_1842']=dict(map=('base','1842'), env='map', mapmix=(0.0,1.0,0.3,0.7),
        moves=[mv((0,3300,1500),(0,0,250),(0,2700,1300),(0,0,250),40)], labels=(('1842',960,170,64,500,True),('HONG KONG ISLAND CEDED TO BRITAIN',960,215,22,500,False)))
    sp['fort_build']=dict(world=lambda ws: fort(ws,walls=1,inside=1), env='day', build=True,
        moves=[orbit((0,0,0),330,160,150,185,38), mv((-60,14,140),(0,8,60),(-20,12,110),(10,9,40),46)], stamp=('KOWLOON WALLED CITY','1847'))
    sp['fort_close']=dict(world=lambda ws: fort(ws,walls=1,inside=1,people=60), env='golden',
        moves=[mv((-40,30,-90),(0,4,-10),(40,28,-90),(0,4,-10),40)])
    sp['map_1898']=dict(map=('1898','1898'), env='map', mapmix=(0.0,1.0,0.2,0.6),
        moves=[mv((0,3400,1300),(0,0,0),(0,3000,1150),(0,0,0),42)], labels=(('1898',960,170,64,500,True),('NEW TERRITORIES LEASED FOR 99 YEARS',960,215,22,500,False)))
    sp['map_hole']=dict(map=('1898h','hole'), env='map', mapmix=(1.0,1.0,0,1),
        moves=[mv((123,1500,700),(123,0,192),(123,200,330),(123,0,192),40,30)], labels=(('THE WALLED CITY',960,470,26,500,False),('EXCLUDED FROM THE LEASE',960,640,20,400,False)))
    sp['fort_people']=dict(world=lambda ws: fort(ws,walls=1,inside=1,people=80,seed=6), env='golden',
        moves=[mv((90,9,75),(0,5,0),(60,8,70),(-20,5,-10),44), orbit((0,0,0),300,120,-30,-5,36), mv((-20,40,-120),(0,0,0),(20,60,-160),(0,0,0),40)], stamp=('POPULATION','APPROX. 700'))
    sp['fort_troops']=dict(world=lambda ws: fort(ws,walls=1,inside=1,people=20), env='overcast', troops=True,
        moves=[mv((40,8,110),(0,3,60),(30,7,95),(0,3,55),42), mv((-150,90,260),(0,0,40),(-120,80,220),(0,0,40),40)], stamp=('1899',None))
    sp['map_split']=dict(map=('hole','split'), env='map', mapmix=(0,0,0,1),
        moves=[mv((123,700,420),(123,0,192),(123,600,380),(123,0,192),36)], labels=(('BRITAIN',600,520,40,500,False),('CLAIMED CONTROL',600,565,20,400,False),('CHINA',1320,520,40,500,False),('CLAIMED SOVEREIGNTY',1320,565,20,400,False)))
    sp['fort_quiet']=dict(world=lambda ws: fort(ws,walls=1,inside=1,people=40,seed=8), env='day',
        moves=[mv((-200,45,160),(0,5,0),(-160,40,190),(0,5,0),38)], stamp=('c. 1900',None))
    sp['fort_storm']=dict(world=lambda ws: fort(ws,walls=1,inside=1), env='storm', post=dict(rain=0.6),
        moves=[mv((0,25,300),(0,5,0),(0,22,240),(0,5,0),40)])
    # ---- chapter 2
    sp['walls_fall']=dict(world=lambda ws: fort(ws,walls=1,inside=1), env='overcast', wallfall=True,
        moves=[orbit((0,0,0),280,110,200,230,38), mv((-120,20,80),(0,3,60),(-100,18,70),(20,3,55),44)], stamp=('JAPANESE OCCUPATION','1941 – 1945'))
    sp['fort_nowalls']=dict(world=lambda ws: fort(ws,walls=1,inside=0.6,wall_fall=1.0), env='dusk',
        moves=[mv((0,260,320),(0,0,0),(0,240,280),(0,0,10),38)])
    sp['shacks_grow']=dict(world=lambda ws: fort(ws,walls=0,inside=0.3,wall_fall=1.0), env='day', shackgrow=True,
        moves=[orbit((0,0,0),260,140,120,160,40), mv((-80,12,90),(0,3,0),(-60,10,80),(10,3,-10),48), mv((60,60,-140),(0,0,0),(90,55,-150),(0,0,0),40)], stamp=('REFUGEES ARRIVE','1945 – 1948'))
    sp['riot']=dict(world=lambda ws: fort(ws,walls=0,shacks=1.0,inside=0,wall_fall=1.0,people=120,seed=12,lanterns=0.15,fires=True), env='night', envx=dict(suncol=(0.18,0.22,0.35),skycol=(0.08,0.1,0.16)), fire=True,
        moves=[mv((40,10,100),(0,2,40),(25,9,90),(0,3,30),46), mv((-200,90,220),(0,0,0),(-170,80,190),(0,0,0),38)], stamp=('JANUARY 1948',None))
    sp['shacks_dusk']=dict(world=lambda ws: fort(ws,walls=0,shacks=1.0,inside=0,wall_fall=1.0,people=60,seed=12), env='dusk',
        moves=[mv((-50,30,90),(0,0,0),(-260,170,330),(0,0,0),40), orbit((0,0,0),220,60,30,55,40)])
    sp['shacks_night']=dict(world=lambda ws: fort(ws,walls=0,shacks=1.0,inside=0,wall_fall=1.0,seed=12,lanterns=0.3), env='night', envx=dict(suncol=(0.2,0.25,0.4),skycol=(0.08,0.1,0.16)),
        moves=[mv((0,500,450),(0,0,0),(0,420,380),(0,0,0),30), orbit((0,0,0),200,80,-20,10,40)])
    # ---- chapter 3
    sp['lowrise_night']=dict(world=lambda ws: city_world(ws,0.45), env='night', envx=dict(win1=(2.4,0.6,0.4),win2=(1.5,1.6,1.4)),
        moves=[orbit((0,0,0),300,120,60,90,38), mv((-150,25,90),(0,10,0),(-130,22,70),(0,12,0),44)], stamp=('1950s',None))
    sp['alley_red']=dict(world=lambda ws: W2.alley_world('red',seed=31), env='interior', alley=True,
        moves=[mv((0,1.6,-3),(0,1.7,-20),(0,1.6,-11),(0,1.7,-28),52), mv((0.3,1.2,-40),(-0.2,2.2,-50),(0.2,1.3,-46),(-0.3,2.3,-56),56)])
    sp['alley_maze']=dict(world=lambda ws: W2.alley_world('normal',seed=44,people=10,pz=(-138,-96)), env='interior', alley=True,
        moves=[mv((0,1.6,-2),(0.4,1.6,-15),(0,1.6,-12),(-0.4,1.6,-25),60), mv((0,1.6,-50),(-0.6,1.7,-60),(0,1.6,-58),(0.6,1.6,-68),56), mv((0,1.6,-80),(0,1.6,-95),(0,1.6,-88),(0,1.6,-103),50)])
    sp['cross_homes']=dict(world=lambda ws: cross(ws,'homes'), env='crossenv',
        moves=[mv((-10,8,16),(-8,7,0),(4,10,16),(6,9,0),40), mv((0,2,40),(0,17,0),(0,6,46),(0,17,0),45), mv((8,26,10),(10,25,-4),(-4,24,10),(-2,23,-4),40)])
    sp['raid']=dict(world=lambda ws: city_world(ws,0.65), env='night', police=True,
        moves=[mv((-200,40,180),(-60,5,60),(-180,35,160),(-50,5,55),36), orbit((0,0,0),260,140,20,45,38), mv((40,8,90),(-10,4,64),(30,7,85),(-20,4,62),46)], stamp=('POLICE RAIDS','1973 – 1974'))
    sp['raid_after']=dict(world=lambda ws: city_world(ws,0.7), env='dawn',
        moves=[mv((400,120,-300),(0,20,0),(340,100,-250),(0,20,0),38)])
    # ---- chapter 4
    sp['grow_a']=dict(world=lambda ws: (ws.city_static(),[]), env='day', grow=(0.08,0.55,1950,1965),
        moves=[orbit((0,10,0),300,150,140,175,38)])
    sp['grow_b']=dict(world=lambda ws: (ws.city_static(),[]), env='golden', grow=(0.55,1.0,1965,1985),
        moves=[orbit((0,15,0),280,110,175,215,38)])
    sp['fused']=dict(world=lambda ws: city_world(ws), env='golden',
        moves=[mv((-120,60,-30),(0,40,-20),(60,58,-30),(150,40,-20),48), mv((0,120,0),(0,0,0),(0,105,0.1),(0,0,0),50), mv((110,30,-70),(40,30,-40),(95,40,-75),(40,34,-38),44)])
    sp['kaitak']=dict(world=lambda ws: city_world(ws), env='dusk', plane=(2400,1450),
        moves=[track((330,48,360),(310,46,340),34), track((-60,46,190),(-50,46,175),44)], stamp=('KAI TAK AIRPORT',None))
    sp['flat_top']=dict(world=lambda ws: city_world(ws), env='golden',
        moves=[mv((-400,30,0),(0,25,0),(-400,30,-80),(0,25,-40),26), mv((0,32,330),(0,30,0),(90,32,330),(40,30,0),24)], stamp=('HEIGHT LIMIT','APPROX. 14 STOREYS'))
    sp['alley_walk']=dict(world=lambda ws: W2.alley_world('normal',seed=55), env='interior', alley=True, post=dict(rain=0.08),
        moves=[mv((0,1.6,-2),(0,1.65,-20),(0,1.6,-10),(0,1.65,-28),55), mv((0.2,1.5,-30),(-0.1,1.6,-45),(0.2,1.5,-37),(-0.1,1.6,-52),50)])
    sp['alley_up']=dict(world=lambda ws: W2.alley_world('normal',seed=66), env='interior', alley=True, post=dict(rain=0.15), envx=dict(fogdens=0.008,zenith=(0.55,0.6,0.66),fogcol=(0.12,0.13,0.14)),
        moves=[mv((0,1.5,-10),(0,40,-14),(0,1.5,-14),(0,40,-17),70)])
    sp['roof_tanks']=dict(world=lambda ws: roof_world(ws), env='day',
        moves=[mv((58,45.5,44),(72,42,16),(64,45.2,42),(78,42,14),55)])
    sp['lightwell']=dict(world=lambda ws: W2.alley_world('normal',seed=71), env='interior', alley=True, envx=dict(fogdens=0.008,zenith=(0.55,0.6,0.66),fogcol=(0.12,0.13,0.14)),
        moves=[mv((0,0.4,-20),(0,10,-24),(0,0.4,-22),(0,14,-26),62)])
    sp['density']=dict(world=lambda ws: (W2.density_world(1.0).out(),[]), env='studio', densitygrow=True,
        moves=[mv((0,30,200),(0,25,0),(0,55,240),(0,58,0),38)])
    # ---- chapter 5
    sp['morning']=dict(world=lambda ws: city_world(ws), env='dawn',
        moves=[mv((500,80,-150),(0,30,0),(420,70,-80),(0,30,0),30), mv((150,25,-40),(60,35,-30),(140,30,-30),(60,40,-20),42)], stamp=('1980s',None))
    sp['cross_factory']=dict(world=lambda ws: cross(ws,'factory',seed=9), env='crossenv',
        moves=[mv((-12,4,15),(-9,3,0),(6,5,15),(8,4,0),42), mv((0,15,40),(0,17,0),(0,15,34),(0,17,0),45)], swap=('mixed',30))
    sp['dentists']=dict(world=lambda ws: city_world(ws), env='dusk', alt=('alley','dentist',12),
        moves=[mv((-20,6,85),(-40,8,62),(10,6,85),(-10,8,62),48), 'ALLEY', mv((80,3,90),(60,6,62),(50,3,90),(30,6,62),48), 'ALLEY'], stamp=('UNLICENSED DENTISTS',None))
    sp['apartment']=dict(world=lambda ws: W2.apartment_world(), env='interior', apart=True,
        moves=[mv((0.2,1.5,1.5),(0,1.2,-1),(-0.3,1.45,1.4),(0.3,1.2,-1),64), mv((-0.5,1.3,1.45),(1.2,1.0,-0.6),(-0.2,1.25,1.4),(1.2,1.0,-0.9),68)])
    sp['roof_day']=dict(world=lambda ws: roof_world(ws), env='golden', roofkids=True,
        moves=[mv((ROOF[0]-14,ROOF[1]+2,ROOF[2]+10),(ROOF[0]+10,ROOF[1],ROOF[2]-8),(ROOF[0]-10,ROOF[1]+1.5,ROOF[2]+14),(ROOF[0]+12,ROOF[1],ROOF[2]-4),50), mv((40,90,120),(50,40,20),(20,80,110),(40,40,20),40), mv((ROOF[0]+8,ROOF[1]+0.5,ROOF[2]-2),(ROOF[0]-6,ROOF[1]+6,ROOF[2]-20),(ROOF[0]+6,ROOF[1]+0.5,ROOF[2]),(ROOF[0]-10,ROOF[1]+6,ROOF[2]-18),55)])
    sp['roof_jet']=dict(world=lambda ws: roof_world(ws), env='golden', plane=(2250,1500), roofkids=True,
        moves=[track((76,43.6,44),(75,43.6,43),58)])
    sp['roof_sunset']=dict(world=lambda ws: roof_world(ws), env='golden', envx=dict(sundir=(-0.8,0.08,0.3),suncol=(3.2,1.4,0.6)), roofkids=True,
        moves=[mv((ROOF[0],ROOF[1]+3,ROOF[2]),(-200,30,60),(ROOF[0]-4,ROOF[1]+3,ROOF[2]+3),(-200,32,90),40), mv((-160,70,80),(0,40,0),(-170,65,40),(0,40,0),36)])
    # ---- chapter 6
    sp['map_1997']=dict(map=('1997a','1997'), env='map', mapmix=(0,1,0.3,0.8),
        moves=[mv((0,3400,1300),(0,0,0),(0,3000,1150),(0,0,0),42)], labels=(('1984',960,170,64,500,True),('SINO-BRITISH JOINT DECLARATION',960,215,22,500,False)))
    sp['overcast']=dict(world=lambda ws: city_world(ws), env='overcast',
        moves=[orbit((0,0,0),340,160,250,280,36), mv((-140,20,100),(0,20,0),(-120,22,85),(0,24,0),42), mv((0,300,250),(0,0,0),(0,260,220),(0,0,0),36)], stamp=('JANUARY 1987','DEMOLITION ANNOUNCED'))
    sp['emptying']=dict(world=lambda ws: city_world(ws), env='night', empty=True,
        moves=[mv((-260,60,240),(0,20,0),(-240,55,215),(0,20,0),36)], stamp=('1987 – 1992',None))
    sp['alley_empty']=dict(world=lambda ws: W2.alley_world('empty',seed=91), env='interior', alley=True, flicker=True,
        moves=[mv((0,1.6,-2),(0,1.6,-20),(0,1.6,-8),(0,1.6,-26),52), mv((0,1.3,-30),(0.6,2.5,-38),(0,1.3,-33),(0.6,2.6,-41),60)])
    sp['demolition']=dict(world=lambda ws: (ws.city_static(),[]), env='overcast', demol=True,
        moves=[orbit((0,10,0),330,130,230,250,36)], stamp=('23 MARCH 1993','DEMOLITION BEGINS'))
    # ---- epilogue
    sp['park']=dict(world=lambda ws: (merge(W2.park_world().out(),ws.city_static(0.35)),[]), env='day',
        moves=[mv((0,200,330),(0,0,0),(0,160,280),(0,0,0),38), mv((-90,6,40),(-40,3,10),(-70,6,30),(-30,4,0),44)], stamp=('KOWLOON WALLED CITY PARK','TODAY'))
    sp['yamen']=dict(world=lambda ws: (merge(W2.park_world().out(),ws.city_static(0.35)),[]), env='day', envx=dict(sundir=(-0.3,0.6,0.7)),
        moves=[mv((0,4,40),(0,4,0),(0,4,30),(0,4,-5),40), mv((25,3,20),(0,4,-4),(18,3,14),(0,4,-6),44), mv((0,90,140),(0,0,-10),(0,70,110),(0,0,-10),40), mv((-30,10,30),(0,4,-6),(-24,9,24),(0,4,-6),42)], stamp=('THE YAMEN','BUILT 1847'))
    sp['legacy']=dict(world=lambda ws: city_world(ws), env='night', envx=dict(win1=(2.2,0.6,1.6),win2=(0.5,1.8,2.2),fogcol=(0.08,0.06,0.12)), post=dict(rain=0.35),
        moves=[mv((-140,25,110),(0,40,0),(-125,32,95),(0,42,0),42), orbit((0,20,0),230,60,110,140,38)])
    sp['final']=dict(world=lambda ws: city_world(ws), env='night',
        moves=[mv((-80,46,70),(0,40,0),(-500,420,620),(0,0,0),45,38)], fadeout=4.0)
    for k in ['coast','fort_build','fort_close','fort_people','fort_troops','fort_quiet','walls_fall','fort_nowalls','shacks_grow','shacks_dusk']:
        sp[k].setdefault('envx',{}); sp[k]['envx'].setdefault('fogdens',0.0005)
    import json as _j
    try: _tl={x['key']:x['end']-x['start'] for x in _j.load(open('timeline.json'))}
    except Exception: _tl={}
    _r=np.random.default_rng(77)
    for k,v in sp.items():
        dur=_tl.get(k,0); nm=len(v['moves'])
        if 'map' in v or k in ('apartment','density','title','final','grow_a','grow_b','demolition','emptying','roof_jet','open_roof','kaitak') or v.get('track'): continue
        want=int(dur/7.0)
        if want<=nm: continue
        fortk=k in ('coast','fort_build','fort_close','fort_people','fort_troops','fort_quiet','fort_storm','walls_fall','fort_nowalls','shacks_grow','riot','shacks_dusk','shacks_night')
        for j in range(want-nm):
            if v.get('alley') or v.get('apart'):
                if not v.get('alley'): break
                z0=-_r.uniform(5,38); sx=_r.uniform(-0.25,0.25)
                v['moves'].append(mv((sx,1.6,z0),(-sx,1.7,z0-15),(sx,1.6,z0-6),(-sx,1.7,z0-21),_r.uniform(48,58)))
            elif k.startswith('cross'):
                x0=_r.uniform(-9,9); y0=_r.uniform(3,28); d=_r.choice([-1,1])
                v['moves'].append(mv((x0,y0,_r.uniform(12,18)),(x0+2*d,y0-0.5,0),(x0+5*d,y0+0.8,_r.uniform(12,18)),(x0+7*d,y0,0),_r.uniform(38,46)))
            elif fortk:
                a0=_r.uniform(0,360); v['moves'].append(orbit((0,0,0),_r.uniform(150,300),_r.uniform(40,120),a0,a0+_r.choice([-1,1])*22,_r.uniform(34,42)))
            else:
                a0=_r.uniform(0,360); v['moves'].append(orbit((0,15,0),_r.uniform(200,380),_r.uniform(75,190),a0,a0+_r.choice([-1,1])*20,_r.uniform(32,42)))
        # interleave new moves between originals for variety
        mvs=v['moves']; orig=mvs[:nm]; new=mvs[nm:]; inter=[]
        while orig or new:
            if orig: inter.append(orig.pop(0))
            if new: inter.append(new.pop(0))
        v['moves']=inter
    return sp

def roof_world(ws):
    g,l=city_world(ws)
    return g,l

def cross(ws,kind,seed=4):
    g,h,w=W2.cross_world(kind,seed=seed)
    return g.out(),[]

ENVX={
 'map': dict(sundir=(0.1,1,0.2), suncol=(0.4,0.4,0.4), skycol=(0.9,0.9,0.92), gndcol=(0.5,0.5,0.5), fogcol=(0.02,0.03,0.04), zenith=(0.02,0.03,0.04),
             fogdens=0.00012, foghf=0.0, shadows=False, aomin=1.0, cloud=0, sundisc=0, maprect=(-2048,-1280,4096,2560)),
 'studio': dict(sundir=(-0.4,0.8,0.5), suncol=(1.2,1.15,1.1), skycol=(0.12,0.13,0.16), gndcol=(0.04,0.04,0.05), fogcol=(0.03,0.035,0.045), zenith=(0.02,0.025,0.035),
             fogdens=0.004, foghf=0.0, shadows=True, shadow_radius=120, aomin=1.0, cloud=0, sundisc=0),
 'crossenv': dict(sundir=(0.2,0.9,0.4), suncol=(0.12,0.13,0.16), skycol=(0.1,0.11,0.14), gndcol=(0.05,0.05,0.05), fogcol=(0.05,0.055,0.07), zenith=(0.03,0.035,0.05),
             fogdens=0.003, foghf=0.0, shadows=False, aomin=1.0, cloud=0.2, sundisc=0, stars=0.3, lit=0.5),
}
def get_env(name):
    if name in ENVX:
        E=W.env('night'); E.update(ENVX[name]); return E
    E=W.env(name)
    if name=='interior': E.update(fogdens=0.03, aoh=10, aomin=0.35, skycol=(0.09,0.1,0.11), gndcol=(0.03,0.03,0.03), lit=0.35, win1=(1.6,1.1,0.6), win2=(0.9,1.3,1.2), wet=1.0, fogcol=(0.03,0.035,0.035))
    return E
