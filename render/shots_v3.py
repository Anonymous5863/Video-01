import math
import shots_v2 as SV
from shots_v2 import city, withprops, fort, alley, room, cross, DOF, mv, orbit, track, merge
import worlds2 as W2, worlds3 as W3
from worlds import KW, KD

def S():
    s=SV.S()
    for k in list(s):
        s[k].pop('flicker',None)
    s['k_black']=dict(world=lambda ws: city(ws), env='night', post=dict(exposure=0.55), moves=[mv((-900,140,900),(0,20,0),(-820,130,820),(0,20,0),24)])
    s['k_crane']=dict(world=lambda ws: city(ws), env='overcast', crane=True, post=DOF(70,0.5,0.6), moves=[mv((-162,4,100),(-112,22,35),(-156,5,95),(-110,24,34),38)])
    s['k_impact']=dict(world=lambda ws: city(ws), env='overcast', crane=True, impact=True, post=DOF(40,0.6,0.5), moves=[mv((-135,14,75),(-104,20,40),(-130,15,70),(-104,19,40),44)])
    s['k_aerial']=dict(world=lambda ws: city(ws), env='dusk', moves=[mv((-40,58,110),(0,30,0),(-300,300,560),(0,8,0),42,38)])
    s['k_alley']=dict(world=alley('normal',3,pz=(-70,-30)), env='interior', alley=True, moves=[mv((0,1.6,-2),(0,1.7,-20),(0,1.6,-12),(0,1.75,-30),54)])
    s['k_roofjet']=s['c_roofjet']
    s['k_police']=dict(world=lambda ws: withprops(ws,1.0), env='night', police=True, post=DOF(30,0.5,0.6), moves=[mv((70,2.5,95),(20,8,62),(55,2.5,92),(10,10,62),46)])
    s['k_nobody']=dict(world=lambda ws: city(ws), env='overcast', moves=[orbit((0,0,0),1,430,0,18,34)])
    s['k_question']=dict(world=lambda ws: city(ws), env='night', moves=[mv((0,60,700),(0,20,0),(0,45,420),(0,25,0),30)])
    s['k_name']=s['c_name']
    # replace alley-heavy shots with spectacle
    s['alley_maze']=dict(world=lambda ws: city(ws), env='night', envx=dict(win1=(2.4,0.6,0.4),win2=(1.5,1.6,1.4)), moves=[mv((0,160,0.1),(0,0,0),(10,95,0.1),(10,0,0),40,46)])
    s['lightwell']=dict(world=lambda ws: withprops(ws), env='dusk', moves=[mv((-20,46,58),(-14,2,72),(-30,47,59),(-22,2,74),58)])
    s['alley_walk']=dict(world=alley('normal',55), env='interior', alley=True, moves=[mv((0,1.6,-2),(0,1.65,-20),(0,1.6,-9),(0,1.65,-27),55)])
    s['alley_walk2']=dict(world=alley('normal',55), env='interior', alley=True, post=dict(rain=0.08), moves=[mv((0,1.6,-9),(0,1.65,-27),(0,1.6,-40),(0,2.4,-58),55)])
    s['k_impact']['moves']=[mv((-135,14,75),(-104,20,40),(-130,15,70),(-104,19,40),44)]
    s['stairwell']=dict(world=lambda ws: city(ws), env='golden', moves=[mv((-95,47,12),(30,33,14),(65,46.5,16),(190,31,18),58)])
    s['alley_maze']['env']='dusk'; s['alley_maze'].pop('envx',None); s['alley_maze']['envx']=dict(lit=0.6)
    s['lightwell']=dict(world=lambda ws: city(ws), env='golden', moves=[mv((40,72,10),(44,0,12),(52,60,16),(56,0,18),50)])
    s['apartment2']=dict(world=s['apartment']['world'], env='interior', apart=True, post=DOF(2.2,0.35,0.6), moves=[mv((1.5,1.7,2.6),(-0.2,1.0,-0.6),(1.15,1.6,2.2),(-0.3,1.0,-0.8),58)])
    for k in ('final','final3'): s[k]['post']=dict(s[k].get('post',{}),exposure=1.45)
    s['k_question']['post']=dict(exposure=1.3)
    s['raid_after3']=dict(world=lambda ws: city(ws,0.7), env='dawn', moves=[mv((0,14,108),(0,30,0),(0,16,96),(0,34,0),38)])
    return s
MGKEYS=SV.MGKEYS+['k_counter','k_scale','k_answer']
