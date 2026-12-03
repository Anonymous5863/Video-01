"""Batch 11: everything new for the v8 cut.
 - kwc_full plates re-rendered with the upgraded roofs/streets/windows (efficient settings: 1.25x plate, 192 spp + denoise)
 - new detail angles so no shot ever repeats
 - 3D maps + 3D bar chart + Kai Tak re-shoot on the Kaggle GPUs; office close-ups (char) on Kaggle
Run: python videos/kowloon/batch11.py  -> gpu/jobs/batch11.json"""
import json, os
HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.dirname(os.path.dirname(HERE))
J = lambda b: json.load(open(os.path.join(ROOT, 'gpu', 'jobs', b + '.json')))
EFF = dict(plate_scale=1.25, overscan=1.08, samples=192, noise=0.012)       # ~6x cheaper than batch 8-10 at the same 1080p result
fd = {"exposure": 0.95, "fog": [[0.5, 0.38, 0.33], 0.0002], "bloom": 0.35}; fn = {"exposure": 1.05, "fog": [[0.05, 0.06, 0.09], 0.00035], "bloom": 0.45}
fg = {"exposure": 1.0, "fog": [[0.62, 0.45, 0.32], 0.00018], "bloom": 0.35}; fo = {"exposure": 1.0, "fog": [[0.6, 0.62, 0.64], 0.0003], "bloom": 0.25}
DAY = dict(night=0.06, gain=0.8); DUSK = dict(night=0.15, gain=0.9); NIGHT = dict(night=0.55, gain=1.4)
P = dict(world='kwc_full', detail=2, res=[1920, 1080], fps=30, mode='plate', mblur=0.5, tier='github', **EFF)
def plate(key, env, eye, tgt, fov, push=0.06, post=None, **k):
    e2 = [eye[i] + (tgt[i] - eye[i]) * push for i in range(3)]
    return dict(P, key=key, env=env, cam=[[eye, tgt, fov], [e2, tgt, fov * (1 - push * 0.5)]], plate_cam=[eye, tgt, fov], post=post or fo, dur=6.0, **k)

jobs = []
# 1) re-render every kwc_full plate the cut uses, with the new materials and efficient settings
latest = {}
for b in ('batch8', 'batch9', 'batch10'):
    for j in J(b): latest[j['key']] = j
KEEP = ['open_dark', 'open_black', 'open_scale', 'open_count', 'open_hook', 'open_law', 'g_cap', 'g_roof', 't_vacuum', 'e_final3', 'm_split', 'g_up', 'g_grow',
        'e_count', 'e_announce', 't_after', 'g_roof2', 't_rulers', 't_count', 'e_ghost_far', 't_court', 't_corrupt', 't_corrupt2', 't_godber', 't_protest',
        't_icac', 'l_bigger', 'l_never', 't_raids', 't_after2', 't_takeover', 'g_grow2', 'g_cap2', 'w_wells', 'w_post', 'g_maze2', 'g_roof3', 'g_roof2b',
        'e_tease', 'e_deal', 'e_empty', 'e_ghost', 'e_final']
for k in KEEP:
    j = dict(latest[k]); j.pop('heal', None); j.update(EFF); j['tier'] = 'github'; j['key'] = k + '_v11'; jobs.append(j)
# 2) new detail angles (KWC block: x -105..105, z -60..60, roofs ~45 m; y is up)
D = [
 plate('d_signs_n', 'night', [-30, 1.7, 82], [-25, 9, 60], 18, post=fn, **NIGHT, rain={"intensity": 0.7, "seed": 11}, wet=True),
 plate('d_cages_d', 'overcast', [20, 3, 86], [22, 20, 60], 15, **DAY),
 plate('d_tele_g', 'golden', [-150, 10, 105], [-55, 26, 45], 7, post=fg, **DAY),
 plate('d_corner_k', 'dusk', [112, 1.8, 78], [96, 16, 56], 30, post=fd, **DUSK),
 plate('d_up_n', 'night', [2, 1.6, 64], [2, 44, 59], 52, post=fn, **NIGHT),
 plate('d_tanks_g', 'golden', [12, 46.5, 2], [26, 44.5, -14], 42, post=fg, **DAY),
 plate('d_aerials_k', 'dusk', [-28, 47.5, 12], [-52, 46, -12], 34, post=fd, **DUSK),
 plate("d_edge_o", "overcast", [62, 48.5, 64], [72, 0, 92], 42, **DAY),
 plate('d_wall_n', 'night', [320, 40, 260], [40, 30, 40], 4.2, post=fn, **NIGHT),
 plate('d_rain_n', 'night', [-62, 1.7, 98], [-40, 7, 60], 34, post=fn, **NIGHT, rain={"intensity": 1.0, "seed": 31}, wet=True),
 plate('d_tele_n', 'night', [-170, 12, 130], [-40, 24, 40], 9, post=fn, **NIGHT),
 plate('d_west_k', 'dusk', [-150, 3, 0], [-105, 20, -8], 24, post=fd, **DUSK),
 plate('d_north_o', 'overcast', [10, 2.2, -98], [6, 20, -60], 30, **DAY),
 plate('d_roofkids_g', 'golden', [-8, 46.2, -20], [-30, 45.2, -32], 38, post=fg, **DAY),
 plate('d_dawn_hi', 'dawn', [-260, 150, 210], [0, 20, 0], 22, post=fd, **DAY),
 plate('d_rooftops_n', 'night', [30, 49, 40], [-40, 44, -20], 46, post=fn, **NIGHT),
]
jobs += D
# 2b) a ring of extra, genuinely different angles: street-level telephoto details all round the block at five times of day,
#     plus rooftop wanders. Pools in edl2.py draw from these so no shot repeats anywhere in the film.
import math as _m
TOD = [('golden', fg, DAY), ('night', fn, NIGHT), ('dusk', fd, DUSK), ('overcast', fo, DAY), ('dawn', fd, DAY), ('night', fn, NIGHT)]
for i in range(18):
    az = i * 20.0; env, pst, lt = TOD[i % len(TOD)]
    cx, cz = 118 * _m.sin(_m.radians(az)), 76 * _m.cos(_m.radians(az))           # just outside the block edge
    ex, ez = cx * 1.9, cz * 1.9
    k = ('n' if env == 'night' else 'x') + f'_ring{i:02d}'
    extra = dict(rain={"intensity": 0.6, "seed": 40 + i}, wet=True) if (env == 'night' and i % 4 == 1) else {}
    jobs.append(plate(k, env, [ex, 2.0 + (i % 3) * 6, ez], [cx * 0.92, 12 + (i % 4) * 7, cz * 0.92], 9 + (i % 5) * 3, post=pst, **lt, **extra))
for i in range(16):                                                              # second ring: night, higher, longer lenses
    az = 10 + i * 22.5; env, pst, lt = (('night', fn, NIGHT) if i % 4 else ('dusk', fd, DUSK))
    cx, cz = 112 * _m.sin(_m.radians(az)), 70 * _m.cos(_m.radians(az)); ex, ez = cx * 2.6, cz * 2.6
    extra = dict(rain={"intensity": 0.8, "seed": 70 + i}, wet=True) if i % 5 == 2 else {}
    jobs.append(plate(('n' if env == 'night' else 'x') + f'_ring2_{i:02d}', env, [ex, 14 + (i % 3) * 9, ez], [cx, 18 + (i % 5) * 5, cz], 6 + (i % 4) * 2.5, post=pst, **lt, **extra))
for i in range(16):                                                              # third ring: daylight, mid-height, varied lenses
    az = 5 + i * 22.5; env, pst, lt = [('golden', fg, DAY), ('overcast', fo, DAY), ('dawn', fd, DAY), ('dusk', fd, DUSK)][i % 4]
    cx, cz = 110 * _m.sin(_m.radians(az)), 66 * _m.cos(_m.radians(az)); ex, ez = cx * 2.2, cz * 2.2
    jobs.append(plate(f'x_ring3_{i:02d}', env, [ex, 25 + (i % 3) * 6, ez], [cx * 0.95, 10 + (i % 4) * 8, cz * 0.95], 12 + (i % 5) * 4, post=pst, **lt))
for i in range(24):                                                              # fourth ring: low street corners, all times of day
    az = 12 + i * 15; env, pst, lt = TOD[(i + 1) % len(TOD)]
    cx, cz = 108 * _m.sin(_m.radians(az)), 64 * _m.cos(_m.radians(az)); ex, ez = cx * 1.45, cz * 1.45
    jobs.append(plate(('n' if env == 'night' else 'x') + f'_ring4_{i:02d}', env, [ex, 1.7, ez], [cx, 9 + (i % 3) * 10, cz], 26 + (i % 4) * 6, post=pst, **lt))
for i in range(20):
    a = i * 18.0; env, pst, lt = TOD[(i + 2) % len(TOD)]
    x0, z0 = 70 * _m.sin(_m.radians(a)), 38 * _m.cos(_m.radians(a)); env, pst, lt = TOD[(i + 2) % len(TOD)]
    jobs.append(plate(f'r_roof{i:02d}', env, [x0 * (0.6 + 0.4 * (i % 2)), 46.4 + (i % 3) * 0.8, z0 * (0.6 + 0.4 * (i % 2))], [x0 * 0.4 + 15 * _m.cos(_m.radians(a)), 44.6, z0 * 0.4 - 15 * _m.sin(_m.radians(a))], 34 + (i % 4) * 6, post=pst, **lt))
# 3) Kai Tak re-shoot: planes fully path-traced (no layer split), realistic light levels, GPU
F = dict(world='kwc_full', detail=2, res=[1920, 1080], fps=30, samples=160, noise=0.015, mblur=0.5, mb_mode='post', tier='kaggle')
jobs += [
 dict(F, key='k_over', env='golden', cam=[[[22, 47.2, -4], [10, 92, -40], 58], [[22, 47.2, -4], [8, 94, -42], 56]], planes=[dict(path=[[-260, 118, 90], [0, 96, -18], [230, 80, -120]])], post=fg, dur=6.0, **DAY),
 dict(F, key='k_street', env='dusk', cam=[[[-58, 1.7, 96], [-50, 70, 40], 54]], planes=[dict(path=[[-280, 120, 150], [-60, 96, 40], [180, 82, -70]])], post=fd, dur=6.0, **DUSK),
 dict(F, key='k_tele', env='golden', cam=[[[-420, 30, 380], [0, 75, 0], 11]], planes=[dict(path=[[-200, 112, 90], [0, 95, 0], [200, 82, -90]])], post=fg, dur=6.0, **DAY),
]
# 4) 3D maps (Kaggle GPUs)
GLD = [1.0, 0.8, 0.45]; RED = [0.95, 0.25, 0.2]; WHT = [0.95, 0.95, 1.0]
HK = (114.17, 22.32); KWC = (114.1903, 22.3322); LON = (-0.12, 51.5); SIN = (103.85, 1.29); TPE = (121.56, 25.03); VAN = (-123.1, 49.28)
CANTON = (113.26, 23.13); TOKYO = (139.69, 35.69); CHK = (114.1695, 22.3350); RW13 = (114.1955, 22.3300); RWEND = (114.2155, 22.3075)
M = dict(mode='map3d', fps=30, res=[1920, 1080], samples=96, tier='kaggle')
jobs += [
 dict(M, key='M_world', kind='globe', dur=6.5, cam=[[0, 48, 1.1, 10, 0], [60, 35, 1.3, 12, 0], [112, 24, 0.75, 18, 0]], sun=[60, 15],
      routes=[dict(pts=[LON, [32.3, 30.6], [72.9, 19.0], SIN, HK], t0=0.1, t1=0.8, color=GLD, arc=0.05)],
      regions=[dict(name='United Kingdom', color=RED, alpha=0.75)], markers=[dict(lon=LON[0], lat=LON[1], t0=0.05), dict(lon=HK[0], lat=HK[1], t0=0.78)],
      labels=[dict(lon=LON[0], lat=LON[1], text='Britain', t0=0.05, t1=0.5), dict(lon=HK[0], lat=HK[1], text='Hong Kong', sub='British since 1842', t0=0.8)]),
 dict(M, key='M_1898', kind='hk', dur=7.0, cam=[[114.17, 22.40, 26000, 30000, 0, 30], [114.18, 22.37, 18000, 21000, 10, 30]], exag=2.0,
      regions=[dict(poly=[[113.83, 22.336], [114.45, 22.336], [114.45, 22.565], [113.83, 22.565]], t0=0.15, color=RED, alpha=0.4)],
      markers=[dict(lon=KWC[0], lat=KWC[1], t0=0.55, color=GLD, size=1.6)],
      labels=[dict(lon=114.12, lat=22.45, text='The New Territories', sub='leased to Britain for 99 years', t0=0.15), dict(lon=KWC[0], lat=KWC[1], text='The Walled City', sub='kept by China', t0=0.6)]),
 dict(M, key='M_split', kind='kln', dur=6.0, cam=[[KWC[0], KWC[1], 2200, 2800, 20, 32], [KWC[0], KWC[1], 1500, 1800, 35, 32]], exag=1.25,
      markers=[dict(lon=KWC[0], lat=KWC[1], t0=0.05, color=GLD, size=0.9)],
      labels=[dict(lon=KWC[0] - 0.004, lat=KWC[1] + 0.002, text='Claimed by China', t0=0.2), dict(lon=KWC[0] + 0.004, lat=KWC[1] - 0.003, text='Governed by Britain?', t0=0.5)]),
 dict(M, key='M_1941', kind='globe', dur=6.0, cam=[[128, 30, 0.55, 20, -30], [118, 25, 0.42, 25, -30]], sun=[120, 20],
      routes=[dict(pts=[TOKYO, [121.5, 25], HK], t0=0.1, t1=0.75, color=RED, arc=0.04)], regions=[dict(name='Japan', color=RED, alpha=0.6)],
      labels=[dict(lon=TOKYO[0], lat=TOKYO[1], text='Japan', t0=0.05), dict(lon=HK[0], lat=HK[1], text='Hong Kong', sub='December 1941', t0=0.72)]),
 dict(M, key='M_canton', kind='globe', dur=5.5, cam=[[113.8, 22.9, 0.035, 25, -20], [113.6, 22.9, 0.028, 30, -20]], sun=[110, 30],
      routes=[dict(pts=[KWC, CANTON], t0=0.1, t1=0.6, color=RED, arc=0.002, width=0.0008)],
      labels=[dict(lon=CANTON[0], lat=CANTON[1], text='Canton', sub='British consulate burned', t0=0.55), dict(lon=KWC[0], lat=KWC[1], text='Kowloon', t0=0.05)]),
 dict(M, key='M_pullinger', kind='globe', dur=6.0, cam=[[20, 40, 1.2, 10, 0], [90, 20, 1.0, 12, 0]], sun=[60, 10],
      routes=[dict(pts=[[-1.4, 50.9], [-5.6, 36.0], [32.5, 31.3], [43.1, 12.8], [79.9, 6.9], SIN, HK], t0=0.05, t1=0.85, color=WHT, arc=0.01)],
      labels=[dict(lon=-1.4, lat=50.9, text='England', t0=0.05, t1=0.45), dict(lon=HK[0], lat=HK[1], text='Hong Kong', sub='1966', t0=0.82)]),
 dict(M, key='M_godber', kind='globe', dur=6.0, cam=[[30, 20, 2.2, 5, 0], [60, 15, 2.0, 5, 0]], sun=[40, 10], night=0.3,
      markers=[dict(lon=x, lat=y, t0=0.1 + 0.1 * i, size=0.07) for i, (x, y) in enumerate([HK, (-79.4, 43.7), (151.2, -33.9), SIN, (-74, 40.7), LON])],
      labels=[dict(lon=x, lat=y, text=t, t0=0.12 + 0.1 * i) for i, (x, y, t) in enumerate([(*HK, 'Hong Kong'), (-79.4, 43.7, 'Canada'), (151.2, -33.9, 'Australia'), (*SIN, 'Singapore'), (-74, 40.7, 'United States'), (*LON, 'Britain')])]),
 dict(M, key='M_flight', kind='globe', dur=6.5, cam=[[114, 22, 0.6, 15, 0], [60, 30, 1.3, 10, 0], [5, 48, 0.8, 15, 0]], sun=[70, 20],
      routes=[dict(pts=[HK, SIN, LON], t0=0.05, t1=0.85, color=GLD, arc=0.06)],
      labels=[dict(lon=HK[0], lat=HK[1], text='Kai Tak', sub='8 June 1973', t0=0.0, t1=0.45), dict(lon=LON[0], lat=LON[1], text='England', t0=0.85)]),
 dict(M, key='M_lok', kind='globe', dur=6.5, cam=[[118, 24, 0.5, 15, 0], [160, 40, 1.5, 8, 0], [-123, 49, 0.9, 15, 0]], sun=[170, 30],
      routes=[dict(pts=[HK, TPE], t0=0.05, t1=0.3, color=RED, arc=0.02), dict(pts=[TPE, VAN], t0=0.35, t1=0.85, color=RED, arc=0.08)],
      labels=[dict(lon=TPE[0], lat=TPE[1], text='Taiwan', t0=0.28, t1=0.6), dict(lon=VAN[0], lat=VAN[1], text='Canada', sub='never extradited', t0=0.85)]),
 dict(M, key='M_approach', kind='kln', dur=8.0, exag=1.25, cam=[[114.165, 22.322, 3400, 4600, 20, 32], [114.183, 22.324, 2300, 3000, 38, 32]],
      routes=[dict(pts=[[114.105, 22.333, 900], [CHK[0] - 0.004, CHK[1] - 0.0008, 300], [114.181, 22.336, 200], [RW13[0], RW13[1], 20]], t0=0.08, t1=0.85, color=GLD, plane=True, plane_scale=4.0, width=0.25)],
      markers=[dict(lon=CHK[0], lat=CHK[1], t0=0.05, color=[1, 0.5, 0.1], size=0.8), dict(lon=KWC[0], lat=KWC[1], t0=0.4, color=RED, size=0.8)],
      labels=[dict(lon=CHK[0], lat=CHK[1], text='Checkerboard Hill', t0=0.05), dict(lon=114.178, lat=22.338, text='47° turn', t0=0.45), dict(lon=KWC[0], lat=KWC[1], text='The Walled City', t0=0.55), dict(lon=RW13[0] + 0.006, lat=RW13[1] - 0.006, text='Runway 13', t0=0.7)]),
 dict(M, key='M_605', kind='kln', dur=6.5, exag=1.25, cam=[[114.205, 22.318, 1400, 2400, 300, 34], [114.21, 22.313, 1000, 1700, 315, 34]],
      routes=[dict(pts=[[RW13[0], RW13[1], 15], [114.208, 22.315, 0], [114.2125, 22.3105, 0], [114.2105, 22.3095, -5]], t0=0.1, t1=0.75, color=RED, plane=True, plane_scale=3.0, width=0.2)],
      labels=[dict(lon=114.2105, lat=22.3095, text='Victoria Harbour', sub='4 November 1993', t0=0.72)]),
 dict(M, key='M_1984', kind='hk', dur=6.0, cam=[[114.15, 22.38, 32000, 36000, 0, 30], [114.17, 22.36, 26000, 29000, 0, 30]], exag=2.0,
      regions=[dict(poly=[[113.83, 22.15], [114.45, 22.15], [114.45, 22.565], [113.83, 22.565]], color=[0.85, 0.65, 0.2], alpha=0.35)],
      labels=[dict(lon=114.17, lat=22.32, text='1997', sub='Hong Kong returns to China', t0=0.3)]),
 dict(M, key='M_delaware', kind='globe', dur=6.0, cam=[[-90, 35, 1.0, 10, 0], [-76, 39, 0.25, 18, 0]], sun=[-80, 30],
      regions=[dict(poly=[[-75.79, 39.72], [-75.41, 39.80], [-75.05, 39.21], [-75.05, 38.45], [-75.71, 38.45], [-75.79, 39.72]], color=RED, alpha=0.85)],
      labels=[dict(lon=-75.5, lat=39.0, text='Every human alive', sub='at Walled City density', t0=0.55)]),
 dict(key='g_bars', mode='bars3d', dur=9.0, fps=30, res=[1920, 1080], samples=128, tier='kaggle', unit=10000,
      bars=[dict(name='London', value=5800), dict(name='Hong Kong', value=6700), dict(name='Manhattan', value=28600), dict(name='Walled City', value=1255000, hero=True)]),
]
# 5) office close-ups for the corruption story (Kaggle): same lit set as Lui Lok's office, new lenses
base = [j for j in J('people') if j['key'] == 'l_lok'][0]
def office(key, eye0, eye1, tgt, lens, fstop, dur=6.0):
    j = json.loads(json.dumps(base)); j['key'] = key; c = j['char']; c.update(person=None, eye0=eye0, eye1=eye1, tgt=tgt, lens=lens, fstop=fstop, dur=dur, focus=tgt)
    c.pop('cams', None); c['states'] = ['neutral']; return j
jobs += [office('o_cash', [0.62, -1.02, 0.97], [0.55, -0.92, 0.94], [0.28, -0.57, 0.775], 62, 2.0),
         office('o_ash', [0.5, -1.3, 0.9], [0.45, -1.2, 0.88], [0.25, -0.87, 0.80], 75, 2.2),
         office('o_phone', [-0.18, -1.35, 0.98], [-0.22, -1.25, 0.95], [-0.45, -0.84, 0.81], 58, 2.4),
         office('o_file', [0.12, -0.92, 1.42], [0.1, -0.86, 1.36], [0.0, -0.57, 0.755], 45, 3.2),
         office('o_chair', [-0.7, -2.5, 0.72], [-0.62, -2.3, 0.72], [0.1, -0.25, 0.9], 28, 2.8),
         office('o_cash2', [0.05, -0.75, 1.1], [0.1, -0.72, 1.05], [0.3, -0.57, 0.775], 85, 1.8),
         office('o_ash2', [0.25, -1.05, 1.15], [0.25, -1.0, 1.1], [0.25, -0.87, 0.79], 50, 2.8),
         office('o_lamp', [0.9, -1.6, 1.0], [0.85, -1.5, 1.0], [0.35, -0.6, 1.05], 50, 2.4),
         office('o_window', [-0.2, -2.0, 1.3], [-0.15, -1.85, 1.3], [0.2, 1.0, 1.4], 35, 4.0),
         office('o_phone2', [-0.65, -1.05, 0.85], [-0.6, -1.0, 0.84], [-0.45, -0.84, 0.82], 90, 2.0),
         office('o_file2', [-0.25, -0.95, 0.9], [-0.2, -0.9, 0.88], [0.0, -0.57, 0.76], 70, 2.0)]
jobs += [dict(F, key='k_storm', env='storm', cam=[[[-60, 2, 98], [-45, 60, 40], 50]], planes=[dict(path=[[-300, 125, 140], [-60, 100, 40], [180, 86, -70]])], post=fo, dur=6.0, rain={"intensity": 1.4, "seed": 77}, wet=True, **DAY),
         dict(F, key='k_low', env='dusk', cam=[[[60, 48, 50], [20, 90, -10], 64]], planes=[dict(path=[[-240, 104, 120], [10, 92, -5], [240, 80, -130]])], post=fd, dur=6.0, **DUSK),
         dict(F, key='k_side', env='overcast', cam=[[[300, 60, 0], [0, 90, 0], 22]], planes=[dict(path=[[-300, 120, 110], [0, 96, 0], [260, 82, -110]])], post=fo, dur=6.0, **DAY)]
if __name__ == '__main__':
    json.dump(jobs, open(os.path.join(ROOT, 'gpu', 'jobs', 'batch11.json'), 'w'), indent=1)
    print(len(jobs), 'jobs:', {t: sum(1 for j in jobs if j.get('tier') == t) for t in ('github', 'kaggle')})
