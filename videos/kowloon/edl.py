"""Edit decision list for City of Darkness: every narration line -> shots, plus the render jobs for shots not yet made.
Run: python videos/kowloon/edl.py  -> videos/kowloon/edl.json, gpu/jobs/batch4.json"""
import json, os
HERE = os.path.dirname(os.path.abspath(__file__))

# ---- shot library -------------------------------------------------------------------------------------------
# B = Blender plate/animation (batch3 or batch4), M = motion graphic (rendered by mg.py at the needed length)
EDL = {
 '000': ['B:open_black'], '001': ['B:open_scale'], '002': ['B:t_opium'], '003': ['B:open_count', 'M:mg_33000'],
 '004': ['B:t_maze'], '005': ['B:open_law'], '006': ['B:open_hook'],
 '007': ['M:m_world'], '008': ['M:m_1898', 'M:m_split'], '009': ['M:doc_a'], '010': ['M:k_answer'],
 '011': ['M:m_split2', 'B:e_ghost_far'], '012': ['M:doc_b'], '013': ['B:m_split', 'B:e_announce'],
 '014': ['M:m_1941'], '015': ['B:g_cap'], '016': ['B:g_grow', 'B:t_after'], '017': ['M:mg_boom'],
 '018': ['M:m_canton'], '019': ['B:e_final3', 'B:g_roof2'],
 '020': ['B:t_vacuum'], '021': ['B:t_rulers'], '022': ['M:mg_154', 'B:t_count'], '023': ['M:mg_court', 'B:t_court'],
 '024': ['B:p_door'], '025': ['M:mg_pullinger'], '026': ['M:mg_card_pullinger', 'B:g_alley'], '027': ['B:p_inside', 'B:g_maze'],
 '028': ['B:p_goko'], '029': ['B:p_protect'], '030': ['B:p_stay'], '031': ['B:t_corrupt', 'B:t_corrupt2'],
 '032': ['B:t_godber', 'M:mg_godber'], '033': ['M:mg_godber_flight'], '034': ['B:t_protest'], '035': ['M:mg_card_icac', 'B:t_icac'],
 '036': ['B:l_bigger'], '037': ['M:mg_card_lok', 'B:l_lok'], '038': ['M:mg_500'], '039': ['M:mg_lok'], '040': ['B:l_never'],
 '041': ['M:mg_raids', 'B:t_raids'], '042': ['B:t_after2'], '043': ['B:t_takeover'],
 '044': ['B:g_up'], '045': ['B:g_grow2', 'B:g_roof'], '046': ['B:g_cap2'], '047': ['B:g_jet', 'B:k_roar'], '048': ['B:g_jet2'],
 '049': ['M:mg_kaitak', 'B:k_turn'], '050': ['B:k_tv'], '051': ['B:k_busy'], '052': ['B:k_roar2'],
 '053': ['B:g_alley2', 'B:m_mei'], '054': ['B:w_water'], '055': ['B:w_wells'], '056': ['M:mg_taps'], '057': ['B:w_post'],
 '058': ['B:g_maze2', 'B:g_maze'], '059': ['B:g_density'], '060': ['B:g_roof3', 'B:g_roof2b'], '061': ['B:e_tease'],
 '062': ['M:m_1984', 'B:e_deal'], '063': ['M:m_1984c'], '064': ['B:e_count'], '065': ['M:mg_27b', 'B:e_empty'], '066': ['B:e_ghost'],
 '067': ['B:e_myth'], '068': ['B:e_heist', 'B:e_heist2'], '069': ['B:e_jackie'], '070': ['B:e_bang'], '071': ['B:e_wreck', 'B:e_wreck2'],
 '072': ['M:mg_park'], '073': ['M:mg_yamen'], '074': ['B:e_final'], '075': ['B:e_final3'],
}
# chapter stings (6-8 s, music + SFX, hook text) use these hero shots
STINGS = {0: 'B:k_roar', 1: 'B:e_ghost_far', 2: 'B:t_opium', 3: 'B:k_tv', 4: 'B:e_wreck2'}

# ---- batch 4 shot definitions (everything referenced above that batch 3 doesn't make) ------------------------
P = dict(world='kwc_full', detail=2, res=[1920, 1080], fps=30, samples=256, noise=0.01, mode='plate', plate_scale=1.5, overscan=1.2, mblur=0.5)
DAY = dict(night=0.06, gain=0.8); DUSK = dict(night=0.15, gain=0.9); NIGHT = dict(night=0.55, gain=1.4)
fd = {"exposure": 0.95, "fog": [[0.5, 0.38, 0.33], 0.0002], "bloom": 0.4}; fn = {"exposure": 1.1, "fog": [[0.05, 0.06, 0.09], 0.00035], "bloom": 0.55}
fg = {"exposure": 1.0, "fog": [[0.62, 0.45, 0.32], 0.00018], "bloom": 0.4}; fo = {"exposure": 1.0, "fog": [[0.6, 0.62, 0.64], 0.0003], "bloom": 0.3}
fw = {"exposure": 1.0, "fog": [[0.6, 0.5, 0.45], 0.00022], "bloom": 0.4}
def plate(key, env, cam, post, **k): return dict(P, key=key, env=env, cam=cam, post=post, **k)
A = dict(world='alley', env='night', res=[1920, 1080], fps=30, samples=64, noise=0.03, mblur=0.5, mb_mode='post', night=0.6, gain=1.3,
         post={"exposure": 1.0, "fog": [[0.05, 0.05, 0.06], 0.008], "bloom": 0.5})
def alley(key, seed, cam, **k): return dict(A, key=key, seed=seed, cam=cam, **k)
F = dict(world='kwc_full', detail=2, res=[1920, 1080], fps=30, samples=96, noise=0.03, mblur=0.5, mb_mode='post')
def flight(key, env, cam, path, post, **k): return dict(F, key=key, env=env, cam=cam, planes=[dict(path=path)], post=post, **k)
B4 = [
 plate('open_black', 'night', [[[0, 240, 620], [0, 15, 0], 26], [[0, 228, 590], [0, 16, 0], 25]], dict(fn, exposure=0.8), **NIGHT),
 plate('e_ghost_far', 'dusk', [[[-520, 160, 380], [0, 20, 0], 26], [[-494, 152, 361], [0, 21, 0], 25]], fd, night=0.0, gain=0.0),
 plate('t_court', 'night', [[[0, 200, -500], [0, 20, 0], 30], [[0, 190, -472], [0, 21, 0], 29]], fn, **NIGHT),
 plate('t_corrupt', 'night', [[[90, 2.2, 70], [60, 16, 40], 46], [[87, 2.2, 67], [58, 17, 40], 45]], fn, world='props', **NIGHT),
 plate('t_corrupt2', 'night', [[[-40, 60, 160], [-10, 30, 40], 36], [[-36, 58, 150], [-10, 31, 40], 35]], fn, **NIGHT),
 plate('t_godber', 'night', [[[160, 40, 180], [0, 30, 0], 34], [[150, 38, 170], [0, 31, 0], 33]], fn, **NIGHT),
 plate('t_protest', 'overcast', [[[-120, 8, 150], [-40, 20, 40], 40], [[-112, 8, 140], [-40, 21, 40], 39]], fo, world='props', **DAY),
 plate('t_icac', 'dawn', [[[260, 120, 200], [0, 20, 0], 30], [[246, 114, 190], [0, 21, 0], 29]], fw, **DAY),
 plate('l_bigger', 'night', [[[0, 380, 80], [0, 0, 0], 40], [[0, 360, 76], [0, 0, 0], 38]], fn, **NIGHT),
 plate('l_lok', 'dusk', [[[-300, 40, -200], [0, 30, 0], 32], [[-286, 39, -190], [0, 31, 0], 31]], fd, **DUSK),
 plate('l_never', 'night', [[[300, 90, 300], [0, 25, 0], 28], [[284, 86, 284], [0, 26, 0], 27]], fn, **NIGHT),
 plate('t_raids', 'night', [[[-70, 2, 100], [-40, 30, 30], 52], [[-66, 2, 95], [-40, 32, 30], 51]], fn, world='props', **NIGHT),
 plate('t_after2', 'dawn', [[[60, 50, 120], [0, 35, 0], 40], [[56, 48, 112], [0, 36, 0], 39]], fw, **DAY),
 plate('t_takeover', 'golden', [[[-260, 70, 60], [0, 25, 0], 30], [[-246, 66, 56], [0, 26, 0], 29]], fg, **DAY),
 plate('g_grow2', 'day', [[[-200, 260, -260], [0, 10, 0], 30], [[-188, 246, -244], [0, 11, 0], 29]], fo, **DAY),
 plate('g_cap2', 'overcast', [[[0, 45, 260], [0, 40, 0], 30], [[-20, 45, 260], [-20, 40, 0], 30]], fo, **DAY),
 plate('w_wells', 'golden', [[[8, 45.5, 4], [30, 40, -25], 54], [[10, 45.5, 2], [32, 40, -27], 54]], fg, **DAY),
 plate('w_post', 'overcast', [[[-75, 2, 105], [-62, 12, 60], 50], [[-72, 2, 101], [-61, 13, 60], 49]], fo, world='props', **DAY),
 plate('g_maze2', 'golden', [[[-20, 46, -10], [20, 44, 10], 50], [[-14, 46, -7], [26, 44, 13], 49]], fg, **DAY),
 plate('g_roof3', 'golden', [[[40, 47, 30], [-10, 44, -20], 48], [[34, 47, 25], [-14, 44, -23], 47]], fg, **DAY),
 plate('g_roof2b', 'dusk', [[[-10, 49, 40], [20, 45, -10], 50], [[-6, 49, 36], [22, 45, -12], 49]], fd, **DUSK),
 plate('e_tease', 'overcast', [[[0, 120, 420], [0, 25, 0], 28], [[0, 114, 398], [0, 26, 0], 27]], fo, **DAY),
 plate('e_deal', 'day', [[[380, 60, 0], [0, 25, 0], 28], [[360, 57, 0], [0, 26, 0], 27]], fo, **DAY),
 plate('e_empty', 'overcast', [[[-70, 2, 100], [-60, 15, 50], 48], [[-68, 2, 96], [-60, 16, 50], 47]], fo, world='props', night=0.0, gain=0.0),
 plate('e_ghost', 'dusk', [[[-150, 30, 180], [0, 30, 0], 34], [[-142, 29, 171], [0, 31, 0], 33]], fd, night=0.0, gain=0.0),
 plate('e_myth', 'night', [[[200, 30, -160], [0, 35, 0], 34], [[190, 29, -152], [0, 36, 0], 33]], fn, night=0.0, gain=0.0),
 plate('e_wreck', 'overcast', [[[-180, 70, 200], [0, 15, 0], 32], [[-171, 66, 190], [0, 16, 0], 31]], fo, world='demolition', demol=0.45, night=0.0, gain=0.0),
 plate('e_wreck2', 'overcast', [[[150, 90, -220], [0, 10, 0], 32], [[142, 85, -208], [0, 11, 0], 31]], fo, world='demolition', demol=0.85, night=0.0, gain=0.0),
 plate('e_final', 'dawn', [[[-60, 140, -300], [0, 25, 0], 30], [[-56, 132, -282], [0, 26, 0], 29]], fw, **DAY),
 alley('p_door', 77, [[[0.3, 1.6, -8], [0.85, 1.5, -12], 50], [[0.2, 1.6, -9.2], [0.85, 1.5, -12.4], 50]], dur=8),
 alley('p_inside', 12, [[[0, 1.6, -20], [0, 1.9, -38], 58], [[0, 1.6, -25], [0, 1.9, -43], 58]], dur=7),
 alley('p_goko', 31, [[[0, 1.7, -40], [0, 1.6, -58], 56], [[0, 1.7, -44], [0, 1.6, -62], 56]], kind='red', dur=7),
 alley('p_protect', 77, [[[-0.4, 1.6, -5], [0.85, 1.5, -12], 46], [[-0.4, 1.6, -5.5], [0.85, 1.5, -12], 44]], dur=8),
 alley('p_stay', 64, [[[0, 1.6, -70], [0, 2.6, -88], 60], [[0, 1.6, -75], [0, 2.8, -93], 60]], dur=8),
 alley('g_alley2', 19, [[[0, 1.6, -100], [0, 3.5, -115], 62], [[0, 1.6, -104], [0, 4.0, -119], 62]], dur=9),
 alley('w_water', 44, [[[0, 1.6, -15], [0, 3.2, -30], 60], [[0, 1.6, -19], [0, 3.6, -34], 60]], dur=8),
 alley('e_heist', 90, [[[0, 1.7, -50], [0, 1.7, -68], 54], [[0, 1.7, -58], [0, 1.7, -76], 54]], kind='empty', dur=7),
 alley('e_heist2', 91, [[[0, 1.6, -20], [0, 1.8, -38], 56], [[0, 1.6, -26], [0, 1.8, -44], 56]], kind='empty', dur=7),
 alley('e_jackie', 92, [[[0, 1.6, -30], [0, 1.7, -48], 56], [[0, 1.6, -34], [0, 1.7, -52], 56]], kind='empty', dur=7),
 alley('e_bang', 93, [[[0, 1.6, -40], [0, 1.8, -58], 58], [[0, 1.6, -43], [0, 1.8, -61], 58]], kind='empty', dur=10, flash=[4.2, 1.6]),
 flight('k_turn', 'dusk', [[[-260, 60, 120], [0, 70, 0], 44]], [[-260, 120, 150], [-60, 100, 40], [120, 85, -80], [220, 75, -160]], fd, dur=8, **DUSK),
 flight('k_tv', 'golden', [[[5, 46, 10], [0, 95, -20], 62]], [[-200, 100, 120], [0, 92, 0], [180, 82, -130]], fg, dur=8, **DAY),
 flight('k_busy', 'night', [[[-70, 2, 100], [-55, 60, 40], 56]], [[-300, 120, 120], [-60, 95, 40], [150, 80, -50]], fn, dur=10, world='props', **NIGHT),
 flight('k_roar2', 'dusk', [[[-600, 30, 500], [0, 60, 0], 14]], [[-150, 110, 40], [0, 95, 0], [150, 82, -40]], fd, dur=8, **DUSK),
 flight('g_jet', 'dusk', [[[300, 80, -300], [0, 50, 0], 34]], [[-300, 130, 60], [0, 110, 0], [260, 95, -80]], fd, dur=6, **DUSK),
 flight('g_jet2', 'golden', [[[-40, 4, 60], [-20, 80, 0], 64]], [[-240, 110, 80], [-20, 96, 0], [200, 84, -90]], fg, dur=4, world='props', **DAY),
]

def main():
    import glob
    json.dump(dict(edl=EDL, stings=STINGS), open(os.path.join(HERE, 'edl.json'), 'w'), indent=1)
    b3 = {j['key'] for j in json.load(open(os.path.join(HERE, '..', '..', 'gpu', 'jobs', 'batch3.json')))}
    b4 = {j['key'] for j in B4}
    need = {c[2:] for v in EDL.values() for c in v if c.startswith('B:')} | {c[2:] for c in STINGS.values() if c.startswith('B:')}
    missing = sorted(need - b3 - b4); print('blender shots needed:', len(need), '| batch3:', len(need & b3), '| batch4:', len(need & b4), '| MISSING:', missing)
    # every batch-4 clip gets enough duration for its longest use, +1 s of handles
    T = json.load(open('/tmp/vb/videos/kowloon/narr/timings.json'))
    use = {}
    for k, clips in EDL.items():
        for c in clips: use[c] = max(use.get(c, 0), T[k]['dur'] / len(clips) + 1.6)
    jobs = []
    for j in B4:
        j = dict(j); j['dur'] = round(max(j.get('dur', 0), use.get('B:' + j['key'], 6.0), 6.0), 1); jobs.append(j)
    mg = sorted({c[2:] for v in EDL.values() for c in v if c.startswith('M:')})
    for m in mg:
        jobs.append(dict(key='mg_' + m if not m.startswith('mg_') else m, mg=m, mode='mg', dur=round(use['M:' + m], 1), fps=30))
    json.dump(jobs, open(os.path.join(HERE, '..', '..', 'gpu', 'jobs', 'batch4.json'), 'w'), indent=1)
    print('batch4:', len(B4), 'blender shots +', len(mg), 'motion graphics =', len(jobs), 'jobs')
main()
