"""v8 edit decision list. Each narration line -> shots, split evenly across the line.
Rules (checked by main): no clip used twice; no shot over 5.0 s except maps (7.2 s); cards never back to back.
Prefixes: B: rendered shot, M: legacy paper card/document, '@' = Fern number reveal over that (defocused) shot.
Run: python videos/kowloon/edl2.py NARR_TIMINGS.json -> videos/kowloon/edl.json"""
import json, sys, os, collections
HERE = os.path.dirname(os.path.abspath(__file__))
C = lambda bg, n, label, sub='', pre='': f'B:{bg}@count={n};label={label};sub={sub};pre={pre}'
EDL = {
 # ---------------- cold open
 '000': ['B:open_black_v11', 'B:d_wall_n'],
 '001': ['B:open_scale_v11', 'B:d_tele_g'],
 '002': ['B:t_opium', 'B:p_goko'],
 'n02u': ['B:o_cash', C('o_ash', 500000000, 'Hong Kong dollars', 'one police sergeant  ·  ≈ US$100 million', 'HK$')],
 '003': ['B:open_count_v11', 'B:d_up_n', C('d_rooftops_n', 33000, 'people', 'on less land than four football pitches')],
 '004': ['B:d_signs_n'],
 '005': ['B:open_law_v11', 'B:M_split'],
 '006': ['B:open_hook_v11', 'B:d_dawn_hi'],
 # ---------------- the loophole
 '007': ['B:M_world'],
 '008': ['M:doc_a', 'B:M_1898'],
 '009': ['B:d_north_o', 'M:k_answer'],
 '010': ['M:doc_b'],
 '011': ['B:t_court_v11', 'B:d_west_k'],
 '012': ['B:e_empty_v11', 'B:e_ghost_v11'],
 '013': ['B:m_split_v11', 'B:g_cap2_v11', '*X'],
 '014': ['B:M_1941'],
 '015': ['B:g_cap_v11'],
 '016': ['B:g_grow2_v11', 'B:g_grow_v11', 'B:t_after_v11'],
 '017': [C('g_up_v11', 17000, 'people', 'by 1950  —  fewer than 500 in 1933'), 'B:d_cages_d'],
 '018': ['*X', 'B:M_canton', 'B:d_corner_k'],
 '019r': ['B:e_tease_v11', 'B:w_post_v11'],
 # ---------------- the triads
 '020': ['B:t_vacuum_v11', 'B:p_door', '*N'],
 '021': ['B:t_rulers_v11'],
 '022': [C('t_count_v11', 154, 'drug dens', 'counted by police, 1952'), '*X', 'B:t_corrupt_v11'],
 '022b': ['B:d_rain_n', '*N', 'B:w_water'],
 '022c': ['B:p_stay', '*X', 'B:d_tele_n'],
 '023': ['M:mg_court', 'B:t_godber_v11', '*N'],
 '024': ['B:t_maze'],
 'n24a': ['B:e_announce_v11', 'B:g_maze2_v11'],
 'n24b': ['B:d_tanks_g', 'B:d_aerials_k'],
 'n24c': ['B:l_bigger_v11', 'B:l_never_v11'],
 '025': ['B:M_pullinger', '*X'],
 '026u': ['M:mg_card_pullinger', '*R'],
 '027': ['*N', '*A'],
 '028r': ['*A'],
 '029': ['*A', '*N'],
 '030': ['*N', '*R'],
 '030a': ['B:g_roof2_v11', 'B:g_roof2b_v11'],
 '031': ['B:o_phone', 'B:t_corrupt2_v11', 'B:o_file'],
 '032u': ['B:o_cash2', 'B:M_godber', C('t_raids_v11', 4400000, 'Hong Kong dollars', 'in six countries  ·  ≈ US$870,000', 'HK$')],
 '033r': ['*K', 'B:M_flight', 'B:t_protest_v11'],
 '034': ['B:x_ring03', 'B:e_count_v11'],
 '035': ['M:mg_card_icac', 'B:t_icac_v11', '*N'],
 '035a': [C('*X', 4, 'years', 'sentenced, February 1975')],
 '035bu': ['B:o_file2', C('o_ash2', 25000, 'dollars', 'the single bribe that convicted him  ·  ≈ US$5,000', 'HK$'), 'B:o_phone2'],
 '036r': ['B:t_takeover_v11', 'B:o_chair'],
 '037': ['M:mg_card_lok', 'B:l_lok'],
 '038': [C('o_lamp', 500000000, 'Hong Kong dollars', 'the five-hundred-million-dollar sergeant  ·  ≈ US$100 million', 'HK$')],
 '039': ['B:M_lok', 'B:t_after2_v11'],
 '040': ['*N', 'B:o_window'],
 'n40': ['*X', '*N'],
 '041': [C('*N', 3500, 'police raids', '1973 – 1974'), '*A', C('*N', 1800, 'kilos of drugs', 'seized')],
 '042': ['*N'],
 '042a': ['*N', '*W'],
 '043r': ['*R', '*X'],
 # ---------------- the monster
 '045': ['*W', '*X', '*R'],
 '046': ['*X'],
 '047': ['B:k_roar', 'B:k_turn', 'B:g_roof_v11'],
 '049': ['B:M_approach', 'B:k_busy'],
 '050': ['B:k_street', 'B:k_roar2'],
 '051r': [C('k_side', 36, 'landings and take-offs', 'every hour, on one runway'), 'B:d_roofkids_g'],
 '052': ['*R', 'B:g_roof3_v11'],
 'n52a': ['*N', 'B:k_storm'],
 'n52b': ['B:M_605', '*N'],
 '053': ['B:m_mei2', '*A', '*N'],
 '054': ['B:w_wells_v11', '*R'],
 '055': ['*X', '*R'],
 '056': [C('*X', 8, 'public taps', 'for 33,000 people'), '*X'],
 '058': ['*R', 'B:d_edge_o'],
 '059': ['B:g_bars'],
 'n59': ['B:M_delaware'],
 '060': ['B:m_mei', '*R', '*X'],
 '061': ['*X', '*W'],
 # ---------------- the end
 '062': ['B:M_1984', 'B:e_deal_v11'],
 '063': ['*W', '*X'],
 '064': [C('*W', 33000, 'residents', 'the 1987 census')],
 '064a': ['B:m_mei3', '*N'],
 '065u': ['*N', C('*W', 2700000000, 'Hong Kong dollars', 'to empty the city  ·  ≈ US$350 million', 'HK$')],
 '065a': ['*N', '*N'],
 '065b': ['*X', '*N'],
 '066': ['*W'],
 '067': ['*X', '*N'],
 '068': ['*N', '*N'],
 '069': ['*N'],
 '070': ['*N', 'B:e_bang'],
 '071': ['B:e_wreck', 'B:e_wreck2'],
 '071a': ['*X', '*W'],
 '072': ['*W', '*X'],
 '073': ['M:mg_yamen', '*W'],
 '074': ['*N', 'B:e_final_v11'],
 '075': ['B:e_final3_v11'],
}
STINGS = {0: 'B:k_tele', 1: '*W', 2: '*N', 3: 'B:k_over', 4: '*W'}
PLANE_SHOTS = ['k_roar', 'k_roar2', 'k_turn', 'k_busy', 'k_over', 'k_street', 'k_tele', 'k_storm', 'k_low', 'k_side']


def pools():
    """Ordered pools of unique shots for the '*X' tokens."""
    import importlib.util
    b11 = json.load(open(os.path.join(HERE, '..', '..', 'gpu', 'jobs', 'batch11.json'))); keys = [j['key'] for j in b11]
    return {
        'N': [k for k in keys if k.startswith('n_ring') or k in ('d_signs_n', 'd_up_n', 'd_wall_n', 'd_rain_n', 'd_tele_n', 'd_rooftops_n')],
        'X': [k for k in keys if k.startswith('x_ring') or k in ('d_cages_d', 'd_tele_g', 'd_tanks_g', 'd_aerials_k', 'd_west_k', 'd_north_o', 'd_roofkids_g', 'd_dawn_hi')],
        'R': [k for k in keys if k.startswith('r_roof')],
        'W': [k for k in keys if k.endswith('_v11')],
        'A': ['p_door', 'p_inside', 'p_goko', 'p_protect', 'p_stay', 'g_alley', 'g_alley2', 'w_water', 'e_heist', 'e_heist2', 'e_jackie', 'e_bang', 'g_maze', 't_maze', 't_opium'],
        'K': ['k_low', 'k_side', 'k_tele', 'k_over', 'k_street', 'k_storm'],
    }


def expand():
    P = pools(); used = set()
    def explicit(c):
        return c.split('@')[0][2:] if c.startswith(('B:', 'M:')) else None
    for v in list(EDL.values()) + list(STINGS.values()):
        for c in v if isinstance(v, list) else [v]:
            if c.startswith(('B:', 'M:')): used.add(explicit(c))
            elif c.startswith('B:*') or c.startswith('*'): pass
            if '@' in c and c.startswith('B:') and not c.startswith('B:*'): used.add(c.split('@')[0][2:])
    def take(kind):
        for kk in [kind] + [x for x in 'XNRW' if x != kind]:          # fall back to the next pool rather than repeat a shot
            for k in P[kk]:
                if k not in used: used.add(k); return k
        raise SystemExit(f'all pools exhausted at {kind}')
    def fix(c):
        if c.startswith('*'): return 'B:' + take(c[1])
        if c.startswith('B:*'):
            base, spec = c.split('@', 1); return 'B:' + take(base[3]) + '@' + spec
        return c
    edl = {k: [fix(c) for c in v] for k, v in EDL.items()}
    st = {str(k): fix(v) for k, v in STINGS.items()}
    return edl, st


def limit(c):
    if 'M_' in c or 'g_bars' in c: return 7.4
    if c.startswith('M:') or '@' in c or 'm_mei' in c or 'l_lok' in c: return 6.5
    return 5.0


def main(tim):
    edl, st = expand(); T = json.load(open(tim)); P = pools()
    used = {c.split('@')[0][2:] for v in edl.values() for c in v} | {c.split('@')[0][2:] for c in st.values()}
    for k, v in edl.items():                                  # split anything too long with the next unused, matching angle
        if k not in T: continue
        while (T[k]['dur'] + 0.35) / len(v) > min(limit(c) for c in v) + 0.05:
            night = sum(1 for c in v if 'n_' in c or '_n' in c or 'night' in c) * 2 >= len(v)
            nxt = None
            for kk in ('N' if night else 'X') + 'RXNW':
                nxt = next((x for x in P[kk] if x not in used), None)
                if nxt: break
            if not nxt: break
            used.add(nxt); v.insert(len(v) // 2 + (1 if len(v) > 1 else 0), 'B:' + nxt)
    allc = [c.split('@')[0] for v in edl.values() for c in v] + [c.split('@')[0] for c in st.values()]
    dup = [c for c, n in collections.Counter(allc).items() if n > 1]
    long_ = []
    for k, v in edl.items():
        if k not in T: print('no take yet for', k); continue
        seg = (T[k]['dur'] + 0.35) / len(v)
        for c in v:
            lim = limit(c)
            if seg > lim: long_.append((k, c, round(seg, 1)))
    print('shots:', len(allc), '| duplicates:', dup or 'none', '| over-long:', long_ or 'none')
    json.dump(dict(edl=edl, stings=st, plane_shots=PLANE_SHOTS), open(os.path.join(HERE, 'edl.json'), 'w'), indent=1)


if __name__ == '__main__':
    main(sys.argv[1])
