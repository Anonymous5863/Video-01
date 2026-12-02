import math, numpy as np, os, sys
HERE=os.path.dirname(os.path.abspath(__file__))
import shots as SH
from shots import mv, orbit, track, merge, EMPTY_D, get_env
import worlds as W, worlds2 as W2, worlds3 as W3
from worlds import KW, KD

def city(ws,stage=1.0,tall=0.0):
    return merge(ws.city_static(tall),ws.kwc(stage)),[]
def withprops(ws,stage=1.0):
    g,L=W3.street_props(); return merge(ws.city_static(),ws.kwc(stage),g.out()),L
def fort(**k): return lambda ws: (merge(W2.fort_world(**k).out(),W.terrain_group().out()),[])
def alley(kind,seed,**k):
    def f(ws):
        g,L=W2.alley_world(kind,seed=seed,**k); return g.out(),L
    return f
def room(fn):
    def f(ws):
        g,L=fn(); return g.out(),L
    return f
def cross(kind,seed):
    def f(ws):
        g,h,w=W2.cross_world(kind,seed=seed); return g.out(),[]
    return f

R=(62,42.8,28)
DOF=lambda focus,r=0.35,a=1.0: dict(dof=a,focus=focus,frange=r)
FORTLOW=dict(fogdens=0.0005)

def S():
    s={}
    # ---------------- cold open ----------------
    s['c_wreck']=dict(world=lambda ws: city(ws), env='overcast', crane=True, post=DOF(70,0.5),
        moves=[mv((-162,4,100),(-112,22,35),(-156,5,95),(-110,24,34),38)])
    s['c_facade']=dict(world=lambda ws: withprops(ws), env='overcast',
        moves=[mv((-60,2.2,92),(-62,8,60),(-58,2.2,89),(-60,44,60),48)])
    s['c_aerial']=dict(world=lambda ws: city(ws), env='dusk',
        moves=[mv((-40,58,110),(0,30,0),(-300,300,560),(0,8,0),42,38)])
    s['c_alley']=dict(world=alley('normal',3,pz=(-70,-30)), env='interior', alley=True,
        moves=[mv((0,1.6,-2),(0,1.7,-20),(0,1.6,-12),(0,1.75,-30),54)])
    s['c_dentist']=dict(world=room(W3.clinic), env='interior', post=dict(DOF(1.9,0.25),exposure=0.75),
        moves=[mv((1.4,1.5,2.4),(0,0.9,-0.2),(1.0,1.35,1.8),(0,0.95,-0.3),46)])
    s['c_factory']=dict(world=room(W3.factory_room), env='interior', post=DOF(3.0,0.3),
        moves=[mv((-4.2,1.4,3.6),(-2,0.9,-1),(-1.6,1.4,3.6),(0,0.9,-1),48)])
    s['c_roofjet']=dict(world=lambda ws: city(ws), env='golden', plane=(2700,1450), roofkids=True,
        moves=[track((78,44.2,46),(76,44.0,43),52)])
    s['c_orbit']=dict(world=lambda ws: city(ws), env='night', moves=[orbit((0,15,0),320,150,200,228,36)])
    s['c_split']=dict(world=lambda ws: city(ws), env='overcast', moves=[orbit((0,0,0),1,430,0,18,34)])
    s['c_dark']=dict(world=alley('empty',21), env='interior', alley=True, flicker=True,
        moves=[mv((0,1.6,-2),(0,1.6,-30),(0,1.6,-7),(0,1.6,-40),50,42)])
    s['c_name']=dict(world=lambda ws: withprops(ws), env='night', post=DOF(30,0.5,0.7),
        moves=[mv((12,1.7,88),(-8,9,58),(8,1.7,86),(-12,12,58),44)])
    s['title']=dict(world=lambda ws: city(ws), env='night', post=dict(exposure=0.8),
        moves=[mv((-420,240,520),(0,0,0),(-340,195,420),(0,0,0),34)])
    # ---------------- ch1 ----------------
    s['coast']=dict(world=fort(walls=0,inside=0,outside=0.3), env='dawn', envx=FORTLOW,
        moves=[mv((350,55,1450),(0,10,0),(240,48,1180),(0,10,0),40)], stamp=('KOWLOON PENINSULA','EARLY 1800s'))
    s['fort_build']=dict(world=fort(walls=1,inside=1), env='day', build=True, envx=FORTLOW,
        moves=[orbit((0,0,0),330,150,150,175,38)], stamp=('KOWLOON WALLED CITY','BUILT 1847'))
    s['fort_wall']=dict(world=fort(walls=1,inside=1), env='golden', envx=FORTLOW, post=DOF(25,0.6,0.6),
        moves=[mv((-90,2.5,KD/2+14),(-60,5,KD/2),(-30,2.5,KD/2+12),(0,6,KD/2),44)])
    s['fort_close']=dict(world=fort(walls=1,inside=1,people=60), env='golden', envx=FORTLOW,
        moves=[mv((-40,32,-95),(0,4,-10),(40,28,-92),(0,4,-10),40)])
    s['fort_people']=dict(world=fort(walls=1,inside=1,people=80,seed=6), env='golden', envx=FORTLOW, post=DOF(18,0.5,0.7),
        moves=[mv((90,8,75),(0,5,0),(62,7,68),(-20,5,-10),44)], stamp=('POPULATION','APPROX. 700'))
    s['fort_dusk']=dict(world=fort(walls=1,inside=1,people=30,seed=6), env='dusk', envx=FORTLOW,
        moves=[orbit((0,0,0),300,90,-30,-8,36)])
    s['fort_troops']=dict(world=fort(walls=1,inside=1,people=20), env='overcast', troops=True, envx=FORTLOW,
        moves=[mv((40,8,110),(0,3,60),(28,7,94),(0,3,55),42)], stamp=('1899',None))
    s['fort_quiet']=dict(world=fort(walls=1,inside=1,people=40,seed=8), env='day', envx=FORTLOW,
        moves=[mv((-200,45,160),(0,5,0),(-160,40,190),(0,5,0),38)], stamp=('c. 1900',None))
    s['fort_quiet2']=dict(world=fort(walls=1,inside=1,people=40,seed=8), env='day', envx=FORTLOW, post=DOF(30,0.5,0.6),
        moves=[mv((0,3,KD/2+70),(0,6,0),(0,3.5,KD/2+32),(0,7,0),40)])
    s['fort_storm']=dict(world=fort(walls=1,inside=1), env='storm', post=dict(rain=0.6),
        moves=[mv((0,25,300),(0,5,0),(0,22,250),(0,5,0),40)])
    # ---------------- ch2 ----------------
    s['walls_fall']=dict(world=fort(walls=1,inside=1), env='overcast', wallfall=True, envx=FORTLOW,
        moves=[orbit((0,0,0),280,110,200,228,38)], stamp=('JAPANESE OCCUPATION','1941 – 1945'))
    s['fort_nowalls']=dict(world=fort(walls=1,inside=0.6,wall_fall=1.0), env='dusk', envx=FORTLOW,
        moves=[mv((0,260,320),(0,0,0),(0,235,275),(0,0,10),38)])
    s['refugees']=dict(world=fort(walls=0,inside=0.3,wall_fall=1.0), env='day', shackgrow=(0.0,0.45), envx=FORTLOW,
        moves=[orbit((0,0,0),260,140,120,150,40)], stamp=('REFUGEES ARRIVE','1945 – 1948'))
    s['shacks_grow']=dict(world=fort(walls=0,inside=0.3,wall_fall=1.0), env='day', shackgrow=(0.45,0.7), envx=FORTLOW,
        moves=[mv((-80,14,95),(0,3,0),(-62,11,82),(10,3,-10),46)])
    s['shacks_close']=dict(world=fort(walls=0,shacks=1.0,inside=0,wall_fall=1.0,people=60,seed=12), env='golden', envx=FORTLOW, post=DOF(14,0.4,0.8),
        moves=[mv((-30,1.7,KD/2+12),(-12,2.5,KD/2-15),(-20,1.7,KD/2+8),(-4,2.5,KD/2-18),50)])
    s['riot']=dict(world=fort(walls=0,shacks=1.0,inside=0,wall_fall=1.0,people=120,seed=12,lanterns=0.15,fires=True), env='night', fire=True,
        envx=dict(suncol=(0.18,0.22,0.35),skycol=(0.08,0.1,0.16)), moves=[mv((-200,90,220),(0,0,0),(-170,78,188),(0,0,0),38)], stamp=('JANUARY 1948',None))
    s['riot2']=dict(world=fort(walls=0,shacks=1.0,inside=0,wall_fall=1.0,people=120,seed=12,lanterns=0.15,fires=True), env='night', fire=True,
        envx=dict(suncol=(0.18,0.22,0.35),skycol=(0.08,0.1,0.16)), post=DOF(30,0.5,0.7), moves=[mv((40,9,100),(0,2,40),(24,8,88),(0,3,30),46)])
    sh=fort(walls=0,shacks=1.0,inside=0,wall_fall=1.0,people=60,seed=12)
    shl=fort(walls=0,shacks=1.0,inside=0,wall_fall=1.0,seed=12,lanterns=0.45)
    NX=dict(suncol=(0.3,0.36,0.55),skycol=(0.12,0.14,0.22),post=dict(exposure=1.7))
    s['shacks_dusk']=dict(world=sh, env='dusk', envx=FORTLOW, moves=[mv((-50,30,90),(0,0,0),(-240,160,320),(0,0,0),40)])
    s['shacks_dusk2']=dict(world=sh, env='dusk', envx=FORTLOW, moves=[orbit((0,0,0),220,60,30,48,40)])
    s['shacks_black']=dict(world=shl, env='night', envx=dict(NX,exposure=0.3), post=dict(exposure=0.35), moves=[mv((0,60,200),(0,0,0),(0,58,192),(0,0,0),38)])
    s['shacks_night']=dict(world=shl, env='night', envx=NX, moves=[mv((0,500,450),(0,0,0),(0,430,385),(0,0,0),30)])
    s['shacks_night2']=dict(world=shl, env='night', envx=NX, post=DOF(20,0.5,0.7), moves=[mv((20,2,70),(0,3,30),(14,2,62),(-4,3,24),50)])
    s['shacks_night3']=dict(world=shl, env='night', envx=NX, moves=[orbit((0,0,0),200,80,-20,2,40)])
    # ---------------- ch3 ----------------
    TR=dict(win1=(2.4,0.6,0.4),win2=(1.5,1.6,1.4))
    s['lowrise']=dict(world=lambda ws: city(ws,0.45), env='night', envx=TR, moves=[orbit((0,0,0),300,120,60,82,38)], stamp=('1950s',None))
    s['lowrise2']=dict(world=lambda ws: city(ws,0.45), env='night', envx=TR, post=DOF(40,0.5,0.6), moves=[mv((-150,25,90),(0,10,0),(-128,22,70),(0,12,0),44)])
    s['alley_red']=dict(world=alley('red',31), env='interior', alley=True, moves=[mv((0,1.6,-3),(0,1.7,-20),(0,1.6,-11),(0,1.7,-28),52)])
    s['alley_red2']=dict(world=alley('red',37), env='interior', alley=True, post=DOF(3,0.35,0.8), moves=[mv((0.3,1.2,-40),(-0.2,2.2,-50),(0.2,1.3,-46),(-0.3,2.3,-56),56)])
    s['alley_maze']=dict(world=alley('normal',44,people=10,pz=(-138,-96)), env='interior', alley=True, moves=[mv((0,1.6,-2),(0.4,1.6,-15),(0,1.6,-12),(-0.4,1.6,-25),60)])
    s['alley_maze2']=dict(world=alley('normal',47,people=8,pz=(-138,-70)), env='interior', alley=True, moves=[mv((0,1.6,-60),(0,1.6,-75),(0,1.6,-56),(0,1.6,-71),50)])
    s['lowrise3']=dict(world=lambda ws: city(ws,0.5), env='night', envx=TR, moves=[mv((300,60,-200),(0,15,0),(250,52,-160),(0,15,0),36)])
    s['cross_homes']=dict(world=cross('homes',4), env='crossenv', moves=[mv((-10,8,16),(-8,7,0),(4,10,16),(6,9,0),40)])
    s['cross_homes2']=dict(world=cross('homes',4), env='crossenv', moves=[mv((0,2,40),(0,17,0),(0,6,46),(0,17,0),45)])
    s['cross_homes3']=dict(world=cross('homes',4), env='crossenv', post=DOF(9,0.3,0.8), moves=[mv((8,26,9),(10,25,-4),(-4,24,9),(-2,23,-4),40)])
    s['raid']=dict(world=lambda ws: city(ws,0.65), env='night', police=True, moves=[mv((-200,40,180),(-60,5,60),(-180,35,160),(-50,5,55),36)], stamp=('POLICE RAIDS','1973 – 1974'))
    s['raid2']=dict(world=lambda ws: withprops(ws,0.65), env='night', police=True, post=DOF(30,0.5,0.6), moves=[mv((40,3,92),(-10,4,64),(25,3,86),(-20,5,62),46)])
    s['raid_after']=dict(world=lambda ws: city(ws,0.7), env='dawn', moves=[mv((400,120,-300),(0,20,0),(340,100,-250),(0,20,0),38)])
    s['raid_after2']=dict(world=lambda ws: city(ws,0.7), env='dawn', moves=[orbit((0,10,0),260,70,300,320,38)])
    s['raid_after3']=dict(world=lambda ws: city(ws,0.7), env='dawn', moves=[mv((0,14,170),(0,30,0),(0,16,150),(0,34,0),36)])
    # ---------------- ch4 ----------------
    s['grow_a']=dict(world=lambda ws: (ws.city_static(),[]), env='day', grow=(0.08,0.32,1950,1956), moves=[orbit((0,10,0),300,150,140,152,38)])
    s['grow_a2']=dict(world=lambda ws: (ws.city_static(),[]), env='day', grow=(0.32,0.5,1956,1963), moves=[mv((-120,40,170),(0,10,0),(-110,46,160),(0,12,0),40)])
    s['grow_a3']=dict(world=lambda ws: (ws.city_static(),[]), env='day', grow=(0.5,0.6,1963,1966), moves=[mv((150,25,120),(0,20,0),(140,32,112),(0,24,0),40)])
    s['grow_b']=dict(world=lambda ws: (ws.city_static(),[]), env='golden', grow=(0.6,0.8,1966,1974), moves=[orbit((0,15,0),280,110,175,195,38)])
    s['grow_b2']=dict(world=lambda ws: (ws.city_static(),[]), env='golden', grow=(0.8,1.0,1974,1985), moves=[mv((-200,60,-160),(0,20,0),(-180,70,-150),(0,22,0),38)])
    s['fused']=dict(world=lambda ws: city(ws), env='golden', moves=[mv((0,125,0.1),(0,0,0),(0,108,0.1),(0,0,0),50)])
    s['stairwell']=dict(world=room(W3.stairwell), env='interior', post=DOF(6,0.6,0.5), moves=[mv((0.3,0.8,0.6),(0.1,22,5),(0.25,0.8,0.5),(-0.6,22,5.5),70)])
    s['kaitak']=dict(world=lambda ws: city(ws), env='dusk', plane=(2550,2300), moves=[track((330,48,360),(320,47,350),34)])
    s['kaitak2']=dict(world=lambda ws: city(ws), env='dusk', plane=(2300,1450), moves=[track((-60,46,190),(-50,46,175),44)], stamp=('KAI TAK AIRPORT',None))
    s['flat_top']=dict(world=lambda ws: city(ws), env='golden', moves=[mv((-400,30,0),(0,25,0),(-400,30,-80),(0,25,-40),26)], stamp=('HEIGHT LIMIT','APPROX. 14 STOREYS'))
    s['flat_top2']=dict(world=lambda ws: city(ws), env='golden', moves=[mv((0,32,330),(0,30,0),(90,32,330),(40,30,0),24)])
    s['alley_walk']=dict(world=alley('normal',55), env='interior', alley=True, moves=[mv((0,1.6,-2),(0,1.65,-20),(0,1.6,-6),(0,1.65,-24),55)])
    s['alley_walk2']=dict(world=alley('normal',58), env='interior', alley=True, post=dict(rain=0.08), moves=[mv((0.2,1.5,-30),(-0.1,1.6,-45),(0.2,1.5,-37),(-0.1,1.6,-52),50)])
    UP=dict(fogdens=0.008,zenith=(0.55,0.6,0.66),fogcol=(0.12,0.13,0.14))
    s['alley_up']=dict(world=alley('normal',66), env='interior', alley=True, envx=UP, moves=[mv((0,1.5,-10),(0,40,-14),(0,1.5,-14),(0,40,-17),70)])
    s['drip']=dict(world=alley('normal',68), env='interior', alley=True, post=dict(DOF(1.2,0.2,1.0),rain=0.12), moves=[mv((0.3,2.4,-8),(-0.4,3.2,-9.5),(0.25,2.5,-8.3),(-0.4,3.3,-9.8),40)])
    s['roof_tanks']=dict(world=lambda ws: city(ws), env='day', post=DOF(8,0.5,0.6), moves=[mv((58,45.5,44),(72,42,16),(64,45.2,42),(78,42,14),55)])
    s['lightwell']=dict(world=alley('normal',71), env='interior', alley=True, envx=UP, moves=[mv((0,0.4,-20),(0,10,-24),(0,0.4,-22),(0,14,-26),62)])
    s['counter']=dict(world=lambda ws: city(ws), env='night', moves=[mv((0,70,250),(0,20,0),(0,60,215),(0,20,0),36)])
    # ---------------- ch5 ----------------
    s['morning']=dict(world=lambda ws: city(ws), env='dawn', moves=[mv((500,80,-150),(0,30,0),(430,70,-90),(0,30,0),30)], stamp=('1980s',None))
    s['morning2']=dict(world=lambda ws: city(ws), env='dawn', moves=[mv((150,25,-40),(60,35,-30),(140,30,-30),(60,40,-20),42)])
    s['factory']=dict(world=room(W3.factory_room), env='interior', post=DOF(3.5,0.35,0.7),
        moves=[mv((4.6,1.6,4.2),(1,1,0),(2.2,1.5,4.0),(-1.5,0.9,-0.5),46)])
    s['classroom']=dict(world=room(W3.classroom), env='interior', post=DOF(4,0.4,0.6), moves=[mv((2.8,2.2,3.6),(-1,0.9,-1.5),(1.6,2.0,3.4),(-1,0.9,-1.8),48)])
    s['dentists']=dict(world=lambda ws: withprops(ws), env='dusk', post=DOF(26,0.5,0.6), moves=[mv((-20,6,85),(-40,8,62),(10,6,85),(-10,8,62),48)], stamp=('UNLICENSED DENTISTS',None))
    s['dentists2']=dict(world=alley('dentist',12), env='interior', alley=True, moves=[mv((0.2,1.6,-3),(-0.4,2.2,-14),(0.1,1.6,-12),(-0.4,2.2,-22),52)])
    s['clinic']=dict(world=room(W3.clinic), env='interior', post=dict(DOF(2.2,0.3),exposure=0.75), moves=[mv((-1.4,1.6,1.6),(0.2,1.0,-0.4),(-1.0,1.5,1.2),(0.2,1.0,-0.4),50)])
    s['clinic2']=dict(world=room(W3.clinic), env='interior', post=dict(DOF(1.1,0.2),exposure=0.7), moves=[mv((0.5,1.25,0.9),(0.3,1.6,-0.3),(0.4,1.3,0.75),(0.35,1.7,-0.3),46)])
    s['apartment']=dict(world=lambda ws: (lambda g,L:(g.out(),L))(*W2.apartment_world()), env='interior', apart=True, post=DOF(1.8,0.3,0.7),
        moves=[mv((0.2,1.5,1.5),(0,1.2,-1),(-0.3,1.45,1.4),(0.3,1.2,-1),64)])
    s['apartment2']=dict(world=s['apartment']['world'], env='interior', apart=True, post=DOF(1.2,0.3,0.7), moves=[mv((-0.5,1.3,1.45),(1.2,1.0,-0.6),(-0.2,1.25,1.4),(1.2,1.0,-0.9),68)])
    s['apartment3']=dict(world=s['apartment']['world'], env='interior', apart=True, moves=[mv((1.5,2.3,1.5),(-0.5,0.8,-0.8),(1.4,2.2,1.4),(-0.6,0.8,-1.0),70)])
    s['roof_day']=dict(world=lambda ws: city(ws), env='golden', roofkids=True, moves=[mv((48,46,38),(72,42,20),(52,46,42),(74,42,16),50)])
    s['roof_day2']=dict(world=lambda ws: city(ws), env='golden', roofkids=True, moves=[mv((40,90,120),(50,40,20),(22,80,108),(40,40,20),40)])
    s['roof_kite']=dict(world=lambda ws: city(ws), env='golden', roofkids=True, post=DOF(12,0.5,0.6), moves=[mv((70,42.4,8),(60,46,30),(66,42.4,6),(56,48,30),55)])
    s['roof_jet']=dict(world=lambda ws: city(ws), env='golden', plane=(2250,1500), roofkids=True, moves=[track((76,43.6,44),(75,43.6,43),58)])
    SUN=dict(sundir=(-0.8,0.08,0.3),suncol=(3.2,1.4,0.6))
    s['roof_sunset']=dict(world=lambda ws: city(ws), env='golden', envx=SUN, roofkids=True, moves=[mv((R[0],R[1]+3,R[2]),(-200,30,60),(R[0]-4,R[1]+3,R[2]+3),(-200,32,90),40)])
    s['roof_sunset2']=dict(world=lambda ws: city(ws), env='golden', envx=SUN, moves=[mv((-160,70,80),(0,40,0),(-170,65,40),(0,40,0),36)])
    s['roof_sunset3']=dict(world=lambda ws: city(ws), env='golden', envx=SUN, roofkids=True, post=DOF(10,0.5,0.6), moves=[mv((80,44,48),(-100,40,-20),(78,44,40),(-100,42,-40),46)])
    # ---------------- ch6 ----------------
    s['overcast']=dict(world=lambda ws: city(ws), env='overcast', moves=[orbit((0,0,0),340,160,250,272,36)], stamp=('JANUARY 1987','DEMOLITION ANNOUNCED'))
    s['overcast2']=dict(world=lambda ws: withprops(ws), env='overcast', post=DOF(30,0.5,0.6), moves=[mv((-140,4,100),(0,20,0),(-120,6,88),(0,24,0),42)])
    s['overcast3']=dict(world=lambda ws: withprops(ws), env='overcast', moves=[mv((120,3,95),(40,18,55),(100,3,92),(30,20,55),40)])
    s['emptying']=dict(world=lambda ws: city(ws), env='night', empty=True, moves=[mv((-260,60,240),(0,20,0),(-240,55,215),(0,20,0),36)], stamp=('1987 – 1992',None))
    s['emptying2']=dict(world=lambda ws: city(ws), env='night', empty=(0.35,0.0), moves=[mv((120,30,140),(0,25,0),(110,28,128),(0,26,0),40)])
    s['alley_empty']=dict(world=alley('empty',91), env='interior', alley=True, flicker=True, moves=[mv((0,1.6,-2),(0,1.6,-20),(0,1.6,-8),(0,1.6,-26),52)])
    s['alley_empty2']=dict(world=alley('empty',93), env='interior', alley=True, flicker=True, post=DOF(2.5,0.35,0.7), moves=[mv((0,1.3,-30),(0.6,2.5,-38),(0,1.3,-33),(0.6,2.6,-41),60)])
    s['wreck']=dict(world=lambda ws: city(ws), env='overcast', crane=True, moves=[mv((-230,40,160),(-110,20,30),(-215,36,145),(-108,20,32),34)], stamp=('23 MARCH 1993','DEMOLITION BEGINS'))
    s['demolition']=dict(world=lambda ws: (ws.city_static(),[]), env='overcast', demol=(0.0,0.6), moves=[orbit((0,10,0),330,130,230,240,36)])
    s['demolition2']=dict(world=lambda ws: (ws.city_static(),[]), env='overcast', demol=(0.6,1.08), moves=[orbit((0,10,0),330,130,240,250,36)], stamp=('APRIL 1994',None))
    # ---------------- ch7 ----------------
    PK=lambda ws: (merge(W2.park_world().out(),ws.city_static(0.35)),[])
    s['park']=dict(world=PK, env='day', moves=[mv((0,200,330),(0,0,0),(0,160,280),(0,0,0),38)], stamp=('KOWLOON WALLED CITY PARK','TODAY'))
    s['park2']=dict(world=PK, env='day', post=DOF(20,0.5,0.6), moves=[mv((-90,6,40),(-40,3,10),(-70,6,30),(-30,4,0),44)])
    YX=dict(sundir=(-0.3,0.6,0.7))
    s['yamen']=dict(world=PK, env='day', envx=YX, moves=[mv((0,90,140),(0,0,-10),(0,70,110),(0,0,-10),40)])
    s['yamen2']=dict(world=PK, env='day', envx=YX, post=DOF(30,0.5,0.6), moves=[mv((0,4,40),(0,4,0),(0,4,30),(0,4,-5),40)], stamp=('THE YAMEN','BUILT 1847'))
    s['yamen3']=dict(world=PK, env='golden', moves=[mv((25,3,20),(0,4,-4),(18,3,14),(0,4,-6),44)])
    s['yamen4']=dict(world=PK, env='golden', moves=[mv((-30,10,30),(0,4,-6),(-24,9,24),(0,4,-6),42)])
    LG=dict(win1=(2.2,0.6,1.6),win2=(0.5,1.8,2.2),fogcol=(0.08,0.06,0.12))
    s['legacy']=dict(world=lambda ws: city(ws), env='night', envx=LG, post=dict(rain=0.3), moves=[mv((-140,25,110),(0,40,0),(-125,32,95),(0,42,0),42)])
    s['legacy2']=dict(world=lambda ws: withprops(ws), env='night', envx=LG, post=dict(DOF(25,0.5,0.6),rain=0.3), moves=[mv((30,2,92),(-20,12,60),(10,2,90),(-30,14,60),44)])
    s['legacy3']=dict(world=lambda ws: city(ws), env='night', envx=LG, post=dict(rain=0.3), moves=[orbit((0,20,0),230,60,110,130,38)])
    s['final']=dict(world=lambda ws: city(ws), env='night', moves=[mv((-80,46,70),(0,40,0),(-320,260,420),(0,10,0),45,38)])
    s['final2']=dict(world=lambda ws: withprops(ws), env='night', post=DOF(40,0.5,0.6), moves=[mv((-40,1.8,96),(-20,30,60),(-34,1.8,94),(-20,36,60),46)])
    s['final3']=dict(world=lambda ws: city(ws), env='night', fadeout=5.0, moves=[mv((260,90,-260),(0,20,0),(520,360,-560),(0,0,0),38,34)])
    return s

MGKEYS=['c_counter','m_world','m_1842','m_1842b','m_1898','doc_a','doc_b','m_split','m_split2','m_1941','m_canton','density','density2','density3','density4','m_1984','m_1984b','m_1984c']
