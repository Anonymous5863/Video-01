"""Assemble a finished video from: narration takes, the edit decision list, rendered clips, music and SFX.

usage: python tools/assemble.py SLUG CLIPS_DIR NARR_DIR MUSIC_DIR SFX_DIR OUT.mp4
Picture is composited frame by frame (OpenCV) and piped to ffmpeg; audio is mixed in numpy at 48 kHz.
"""
import json, os, sys, subprocess, re, math, glob, shutil
import numpy as np, cv2
from PIL import Image, ImageDraw, ImageFont

FPS = 30; W, H = 1920, 1080; SR = 48000
slug, CLIPS, NARR, MUSIC, SFX, OUT = sys.argv[1:7]
os.makedirs(os.path.dirname(os.path.abspath(OUT)), exist_ok=True)
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
V = os.path.join(ROOT, 'videos', slug)
EDL = json.load(open(os.path.join(V, 'edl.json'))); T = json.load(open(os.path.join(NARR, 'timings.json')))
CFG = json.load(open(os.path.join(V, 'video.json')))
FONT_T = os.path.join(ROOT, 'render', 'fonts', 'PlayfairDisplay%5Bwght%5D.ttf'); FONT_S = os.path.join(ROOT, 'render', 'fonts', 'Inter%5Bopsz,wght%5D.ttf')
CH_TITLES = CFG.get('chapters', ['', 'The Loophole', 'The Triads', 'The Monster', 'The End'])
CH_HOOKS = CFG.get('hooks', ['', 'Why did two empires leave one fort alone?', 'Who really ran the City of Darkness?',
                             'How do 33,000 people fit on four football pitches?', 'What happens when the argument ends?'])
RED_REVEALS = CFG.get('red_reveals', {'032': 0.30, '037': 0.72})   # line key -> fraction into the line where it turns
REVEAL_HOLD = set(CFG.get('reveal_lines', ['022c', '035b', '056d', '065b', '071a', '004', '012', '015', '022', '029', '033', '036', '038', '040', '046', '050', '057', '059', '066', '070', '075']))

# ---------------------------------------------------------------- clips
def clip_path(cid):
    kind, key = cid.split(':', 1)
    names = [key] if kind == 'B' else ([key] if key.startswith('mg_') else ['mg_' + key])
    for n in names:
        for pref in (n + '_uhq', n + '_hq', n):           # best available render wins: Kaggle GPU > farm hero > standard
            hits = glob.glob(os.path.join(CLIPS, '**', pref + '.mp4'), recursive=True)
            if hits: return hits[0]
    return None


class Reader:
    cache = {}
    def __init__(s, path): s.cap = cv2.VideoCapture(path); s.n = int(s.cap.get(cv2.CAP_PROP_FRAME_COUNT)); s.i = 0; s.last = None
    def frame(s, idx):
        idx = max(0, min(s.n - 1, idx))
        if idx < s.i - 1 or idx > s.i + 90: s.cap.set(cv2.CAP_PROP_POS_FRAMES, idx); s.i = idx
        while s.i <= idx:
            ok, f = s.cap.read(); s.i += 1
            if ok: s.last = f
            else: break
        f = s.last if s.last is not None else np.zeros((H, W, 3), np.uint8)
        return f if f.shape[:2] == (H, W) else cv2.resize(f, (W, H), interpolation=cv2.INTER_AREA)


def text_layer(lines):
    """lines: [(text, font, size, y, rgba)] -> RGBA overlay (H,W,4) float."""
    im = Image.new('RGBA', (W, H), (0, 0, 0, 0)); d = ImageDraw.Draw(im)
    for txt, fp, size, y, col in lines:
        f = ImageFont.truetype(fp, size)
        try: f.set_variation_by_axes([500] if 'Playfair' in fp else [32, 500])
        except Exception: pass
        d.text((W / 2, y), txt, font=f, fill=col, anchor='mm')
    a = np.asarray(im).astype(np.float32) / 255.0
    sh = np.asarray(im.filter(__import__('PIL.ImageFilter', fromlist=['x']).GaussianBlur(8))).astype(np.float32) / 255.0
    return a, sh


# ---------------------------------------------------------------- timeline
keys = sorted(T); segs = []; narr = []; t = 1.2; chap_prev = None; sting_at = {}
for k in keys:
    ch = T[k]['chapter']
    if chap_prev is not None and ch != chap_prev:
        sting_at[ch] = t; segs.append(dict(t0=t, t1=t + 7.0, clip=EDL['stings'][str(ch)], sting=ch)); t += 7.0
    chap_prev = ch
    d = T[k]['dur']; hold = 0.35 + (1.3 if k in REVEAL_HOLD else 0.0) + (0.5 if T[k]['text'].rstrip().endswith('?') else 0.0)
    narr.append((t, k)); clips = EDL['edl'][k]; span = d + hold; n = len(clips)
    for i, c in enumerate(clips): segs.append(dict(t0=t + span * i / n, t1=t + span * (i + 1) / n, clip=c, line=k))
    t += span
    if k == '006':   # title sequence after the cold open
        segs.append(dict(t0=t, t1=t + 7.0, clip=EDL['stings']['0'], title=True)); t += 7.0
total = t + 3.0
segs.append(dict(t0=t, t1=total, clip=None, end=True))
red_t = {}
for i, (t0n, k) in enumerate(narr):
    if k in RED_REVEALS:
        start = t0n + T[k]['dur'] * RED_REVEALS[k]
        seg = next((sg for sg in segs if sg.get('line') == k and sg['t0'] <= start < sg['t1']), None)
        pic_end = seg['t1'] if seg else start + 3.0                                  # picture: red only for the character's shot
        snd_end = narr[i + 2][0] if i + 2 < len(narr) else total                     # sound: eerie bed runs on under the next line
        red_t[k] = (start, pic_end, snd_end)
# Fern-style captions: a name/place/date in a monospace face inside a thin blue frame, typed on at first mention
CAPTIONS = CFG.get('captions', {
    '001': [('Kowloon Walled City, Hong Kong', 'A patch')], '018': [('Kowloon, 1948', 'In 1948')],
    '021': [('14K  /  Sun Yee On', 'The 14K')], '022': [('154 drug dens', 'one hundred and fifty-four drug')],
    '026': [('Jackie Pullinger', 'Jackie Pullinger')], '029': [('Goko', 'Goko')],
    '032': [('Ch. Supt. Peter Godber', 'Chief Superintendent')], '035': [('ICAC, 1974', 'anti-corruption')],
    '037': [('Lui Lok', 'Lui Lok')], '047': [('Kai Tak Airport', 'Kai Tak')], '069': [('Jackie Chan', 'Jackie Chan')],
    '070': [('Crime Story (1993)', 'Crime Story')], '071': [('23 March 1993', 'twenty-third')], '073': [('The Yamen', 'The yamen')],
    '022a': [('Royal Hong Kong Police report, 1955', 'police report')], '053c': [('Tung Tau Tsuen Road', 'Tung Tau')], '035a': [('Sentenced: 4 years', 'four years')],
    '065a': [('Last evictions, July 1992', 'July 1992')], '072a': [('Kowloon Walled City Park, 1995', 'December 1995')]})
caps = []
for t0n, k in narr:
    for txt, word in CAPTIONS.get(k, []):
        i = T[k]['text'].find(word); frac = max(0.0, i / max(1, len(T[k]['text']))) if i >= 0 else 0.0
        caps.append((t0n + T[k]['dur'] * frac - 0.15, txt))
FONT_M = os.path.join(ROOT, 'render', 'fonts', 'JetBrainsMono-Regular.ttf')
_capcache = {}
def caption_patch(txt, n):
    """Small RGBA patch (just the framed caption) + its top-left position; cached per typed length, freed when done."""
    key = (txt, n)
    if key not in _capcache:
        f = ImageFont.truetype(FONT_M, int(H * 0.034)); px, py = int(H * 0.012), int(H * 0.008)
        bw = int(ImageDraw.Draw(Image.new('RGBA', (8, 8))).textlength(txt, font=f)); asc, desc = f.getmetrics()
        pw, ph = bw + 2 * px + 4, asc + desc + 2 * py + 4
        im = Image.new('RGBA', (pw, ph), (0, 0, 0, 0)); d = ImageDraw.Draw(im)
        d.rectangle([0, 0, pw - 1, ph - 1], fill=(8, 10, 22, 70), outline=(84, 104, 255, 255), width=max(2, H // 400))
        d.text((px + 2, py + 2), txt[:n], font=f, fill=(242, 242, 245, 255))
        _capcache[key] = (np.asarray(im).astype(np.float32) / 255.0, (int(W * 0.245) - px - 2, int(H * 0.715) - py - 2))
    return _capcache[key]
if os.environ.get('LIMIT_SEC'): total = min(total, float(os.environ['LIMIT_SEC']))
print(f'timeline: {total/60:.2f} min, {len(segs)} picture segments, {len(narr)} narration lines')
json.dump(dict(total=total, segs=segs, narr=narr), open(OUT.rsplit('.', 1)[0] + '_timeline.json', 'w'), indent=1)
with open(OUT.rsplit('.', 1)[0] + '_chapters.txt', 'w') as fch:
    fch.write('00:00 Cold open\n')
    for c in sorted(sting_at): fch.write(f'{int(sting_at[c] // 60):02d}:{int(sting_at[c] % 60):02d} {CH_TITLES[c]}\n')
missing = sorted({s['clip'] for s in segs if s['clip'] and not clip_path(s['clip'])})
if missing: print('MISSING CLIPS (shown as black):', missing)

# ---------------------------------------------------------------- picture
ff = subprocess.Popen(['ffmpeg', '-y', '-v', 'error', '-f', 'rawvideo', '-pix_fmt', 'bgr24', '-s', f'{W}x{H}', '-r', str(FPS), '-i', '-',
                       '-c:v', 'libx264', '-preset', os.environ.get('PRESET', 'slow'), '-crf', '17', '-pix_fmt', 'yuv420p', '/tmp/picture.mp4'], stdin=subprocess.PIPE)
readers = {}; overlays = {}
def rd(cid):
    p = clip_path(cid) if cid else None
    if not p: return None
    if p not in readers:
        while len(readers) >= 6:                      # keep few decoders open: each holds frame pools
            old_p = next(iter(readers)); readers.pop(old_p).cap.release()
        readers[p] = Reader(p)
    else: readers[p] = readers.pop(p)                 # most recently used goes to the back
    return readers[p]
def seg_frame(s, tt):
    r = rd(s['clip'])
    if r is None: return np.zeros((H, W, 3), np.uint8)
    seg_len = s['t1'] - s['t0']; clip_len = r.n / FPS
    speed = min(1.0, clip_len / seg_len) if clip_len < seg_len else 1.0   # slow a short clip by up to 25%, else hold the last frame
    speed = max(speed, 0.8)
    off = max(0.0, (clip_len - seg_len * speed) / 2)                          # centre the used part of the clip
    return r.frame(int((off + (tt - s['t0']) * speed) * FPS))
NF = int(total * FPS); si = 0
for fi in range(NF):
    tt = fi / FPS
    while si < len(segs) - 1 and tt >= segs[si]['t1']: si += 1
    s = segs[si]; img = seg_frame(s, tt).astype(np.float32)
    if s.get('sting') is not None or s.get('title') or s.get('end'):
        u = (tt - s['t0']) / (s['t1'] - s['t0'])
        if s.get('end'): img *= 0
        key = ('t', s.get('sting'), s.get('title'))
        if key not in overlays:
            if s.get('title'): overlays[key] = text_layer([('CITY OF DARKNESS', FONT_T, 120, H / 2 - 20, (240, 236, 226, 255)), ('THE KOWLOON WALLED CITY', FONT_S, 26, H / 2 + 80, (210, 205, 195, 255))])
            elif s.get('sting'): overlays[key] = text_layer([(f'CHAPTER {s["sting"]}', FONT_S, 24, H / 2 - 110, (210, 205, 195, 255)), (CH_TITLES[s['sting']].upper(), FONT_T, 96, H / 2 - 20, (240, 236, 226, 255)),
                                                              (CH_HOOKS[s['sting']], FONT_S, 30, H / 2 + 90, (225, 215, 195, 255))])
            else: overlays[key] = None
        ov = overlays[key]
        if ov is not None:
            a = min(1, u / 0.15) * min(1, (1 - u) / 0.15); img *= (1 - 0.35 * a)       # darken the plate under the type
            tx, sh = ov; img = img * (1 - sh[..., 3:4] * 0.6 * a) ; img = img * (1 - tx[..., 3:4] * a) + tx[..., 2::-1] * 255 * tx[..., 3:4] * a
    # dissolve into and out of stings/title (0.5 s), hard cuts everywhere else
    if si > 0 and (s.get('sting') is not None or s.get('title') or segs[si - 1].get('sting') is not None or segs[si - 1].get('title')) and tt - s['t0'] < 0.5:
        prev = seg_frame(segs[si - 1], tt).astype(np.float32); a = (tt - s['t0']) / 0.5; img = prev * (1 - a) + img * a
    for rk, frac in RED_REVEALS.items():
        if rk not in red_t: continue
        tr, tend, _ = red_t[rk]
        if tr - 0.05 <= tt <= tend:
            rv = clip_path(s['clip'] + '_red') if s.get('clip') else None
            if rv and tt >= tr:                                                          # a truly relit plate exists: cut to it on the glitch
                img = seg_frame(dict(s, clip=s['clip'] + '_red'), tt).astype(np.float32)
            else:
                a = min(1.0, max(0.0, (tt - tr) / 1.0)) * min(1.0, max(0.0, (tend - tt) / 0.6))
                lum = img @ np.array([0.114, 0.587, 0.299], np.float32)
                red = np.stack([lum * 0.05, lum * 0.12, lum * 1.35 + 6], -1)           # BGR: crush to blood red, lift the reds
                img = img * (1 - a) + red * a
            if abs(tt - tr) < 0.14:                                                      # 4 frames of RGB-split glitch on the hit
                sh = 18 if int(tt * FPS) % 2 else -12
                img = np.dstack([np.roll(img[..., 0], sh, 1), img[..., 1], np.roll(img[..., 2], -sh, 1)])
    for (tc, txt) in caps:
        on_card = (s.get('clip') or '').startswith('M:') or s.get('sting') is not None or s.get('title')
        if tc <= tt <= tc + 3.6 and not on_card:         # never type a name over a card that already shows it
            u = tt - tc; n = min(len(txt), int(u / 0.035) + 1)                          # typed on, ~28 characters per second
            a = min(1.0, u / 0.12) * min(1.0, (tc + 3.6 - tt) / 0.35)
            P_, (x0, y0) = caption_patch(txt, n); al = P_[..., 3:4] * a; ph, pw = P_.shape[:2]
            reg = img[y0:y0 + ph, x0:x0 + pw]; img[y0:y0 + ph, x0:x0 + pw] = reg * (1 - al) + P_[..., 2::-1] * 255 * al
        elif tt > tc + 3.6 and any(k[0] == txt for k in _capcache):
            for k in [k for k in _capcache if k[0] == txt]: del _capcache[k]
    if tt < 1.2: img *= tt / 1.2                                                     # fade up from black
    ff.stdin.write(np.clip(img, 0, 255).astype(np.uint8).tobytes())
    if fi % 900 == 0: print(f'  picture {tt/60:.1f}/{total/60:.1f} min', flush=True)
ff.stdin.close(); ff.wait()

# ---------------------------------------------------------------- audio
def load(path, sr=SR):
    p = subprocess.run(['ffmpeg', '-v', 'error', '-i', path, '-f', 'f32le', '-ac', '2', '-ar', str(sr), 'pipe:1'], capture_output=True, check=True)
    return np.frombuffer(p.stdout, np.float32).reshape(-1, 2).copy()
N = int(total * SR); voice = np.zeros((N, 2), np.float32); music = np.zeros((N, 2), np.float32); fx = np.zeros((N, 2), np.float32)
for t0, k in narr:
    a = load(os.path.join(NARR, f'{k}.wav')); i = int(t0 * SR); voice[i:i + len(a)] += a[:max(0, N - i)]
# music: one cue per chapter, crossfaded 3 s, starting at the chapter's sting (cold open starts at 0)
cues = CFG.get('music_cues', {})
starts = [0.0] + [sting_at[c] for c in sorted(sting_at)]
for ci, st in enumerate(starts):
    f = cues.get(str(ci))
    if not f or not os.path.exists(os.path.join(MUSIC, f)): continue
    en = min(starts[ci + 1] + 3.0 if ci + 1 < len(starts) else total, total)
    L = int((en - st) * SR); i0 = int(st * SR)
    if L <= int(3.2 * SR): continue
    m = load(os.path.join(MUSIC, f))
    reps = int(math.ceil(L / len(m))); m = np.concatenate([m] * reps)[:L]
    fade = np.ones(L, np.float32); k3 = int(3 * SR); fade[:k3] = np.linspace(0, 1, k3) if ci else 1; fade[-k3:] = np.minimum(fade[-k3:], np.linspace(1, 0, k3))
    music[i0:i0 + L] += (m * fade[:, None])[:max(0, N - i0)]
# ducking: music sits ~-15 dB under speech, swells in stings; smooth envelope (attack 0.25 s, release 0.9 s)
env = np.abs(voice).max(1); hop = SR // 100; e = np.array([env[i:i + hop].max() for i in range(0, N, hop)])
talk = (e > 0.02).astype(np.float32)
g = np.zeros_like(talk); a_up, a_dn = 1 - math.exp(-1 / 25), 1 - math.exp(-1 / 90); cur = 0
for i, x in enumerate(talk): cur += (x - cur) * (a_up if x > cur else a_dn); g[i] = cur
duck = 1.0 - 0.82 * g
for s in segs:
    if s.get('sting') is not None or s.get('title'):
        i0, i1 = int(s['t0'] * 100), int(s['t1'] * 100); duck[i0:i1] = np.maximum(duck[i0:i1], 1.25)
duck = np.repeat(duck, hop)[:N]; music *= duck[:, None] * 0.55
# SFX beds per shot (matched by keyword) at low level
sfxman = json.load(open(os.path.join(SFX, 'manifest.json'))) if os.path.exists(os.path.join(SFX, 'manifest.json')) else {}
def sfx_for(q):
    ids = [i for i, v in sfxman.items() if v['query'] == q]; return [os.path.join(SFX, f'{i}.mp3') for i in ids]
RULES = [(r'k_|g_jet', 'jet', 0.55), (r'alley|maze|opium|p_|w_water|e_heist|e_jackie', 'drip', 0.22), (r'alley|maze|opium|p_', 'electric hum', 0.10),
         (r'open_dark|t_vacuum|t_rulers|t_count|t_corrupt|t_raids|k_busy|l_never|t_godber|t_court', 'city night', 0.18),
         (r'open_scale|open_hook|g_grow|e_count|e_announce|t_after|g_roof|g_cap|e_tease|e_deal|t_takeover|w_wells', 'wind', 0.12),
         (r'e_wreck', 'excavator', 0.35), (r'e_wreck', 'jackhammer', 0.18), (r'e_bang', 'explosion', 0.75), (r't_protest|t_rulers', 'crowd', 0.12),
         (r'open_dark|open_black|t_maze', 'rain', 0.16)]
for s in segs:
    if not s['clip'] or not s['clip'].startswith('B:'): continue
    key = s['clip'][2:]
    for pat, q, gain in RULES:
        if re.search(pat, key):
            fs = sfx_for(q)
            if not fs: continue
            i0 = int(s['t0'] * SR); L = min(int((s['t1'] - s['t0']) * SR), N - i0)
            if L <= SR // 4: continue
            a = load(fs[sum(map(ord, key)) % len(fs)])
            if q == 'explosion': i0 += int(4.0 * SR)
            a = np.concatenate([a] * int(math.ceil(L / max(1, len(a)))))[:L]; f = min(L // 4, int(0.4 * SR))
            if f > 0: a[:f] *= np.linspace(0, 1, f)[:, None]; a[-f:] *= np.linspace(1, 0, f)[:, None]
            fx[i0:i0 + len(a)] += a[:max(0, N - i0)] * gain
def put(q, t0, gain, maxlen=None, pick=0):
    fs = sfx_for(q)
    if not fs: return
    if int(t0 * SR) >= N or t0 < 0: return
    a = load(fs[pick % len(fs)]);
    if maxlen: a = a[:int(maxlen * SR)]; f = min(len(a) // 4, int(0.3 * SR)); a[-f:] *= np.linspace(1, 0, f)[:, None]
    i0 = int(t0 * SR); fx[i0:i0 + len(a)] += a[:max(0, N - i0)] * gain
for s in segs:
    c = s['clip'] or ''
    if s.get('sting') is not None or s.get('title'):
        put('whoosh', s['t0'] - 0.6, 0.35, 1.5); put('impact', s['t0'] + 0.15, 0.5, 3.0); put('rumble', s['t0'], 0.3, 6.5)
    elif re.search(r'mg_court|mg_card', c):
        put('typewriter', s['t0'] + 0.9, 0.25, 2.0); put('stamp', s['t0'] + 2.4, 0.5, 1.0)
    elif c.startswith('M:') and re.search(r'm_|mg_godber|mg_lok|mg_pullinger|mg_kaitak|mg_park', c):
        put('whoosh', s['t0'], 0.12, 1.2, pick=3)
def tape_stop(x, dur):
    n = len(x); m = int(dur * SR)
    if n < m: return x
    pos = np.cumsum(np.linspace(1.0, 0.0, m) ** 1.6); pos = np.clip(pos, 0, n - 1)
    seg = np.stack([np.interp(pos, np.arange(n), x[:, c]) for c in range(2)], 1); seg *= np.linspace(1, 0, m)[:, None] ** 0.5
    return seg
def eerie(dur, seed=3):
    rng = np.random.default_rng(seed); tt = np.arange(int(dur * SR)) / SR
    drone = sum(np.sin(2 * np.pi * f * tt + rng.random() * 6) for f in (36.7, 37.3, 55.0, 73.4)) * 0.18
    noise = np.convolve(rng.standard_normal(len(tt)), np.ones(800) / 800, 'same') * 3.0 * (0.5 + 0.5 * np.sin(2 * np.pi * 0.11 * tt))
    swell = np.sin(2 * np.pi * 110 * tt * (1 + 0.002 * tt)) * np.clip(tt / dur, 0, 1) ** 3 * 0.12
    y = (drone + noise + swell) * np.minimum(1, tt / 0.4) * np.minimum(1, (dur - tt) / 1.5)
    return np.stack([y, np.roll(y, 37)], 1).astype(np.float32)
duck_curve = duck
for k, (tr, _pe, tend) in red_t.items():
    i0 = int(tr * SR); i1 = min(N, int(tend * SR))
    if i1 - i0 < SR: continue
    ts = tape_stop(music[i0:i0 + int(0.8 * SR)].copy(), 0.6)
    stut = np.concatenate([music[i0 - int(0.09 * SR):i0].copy() * g for g in (0.9, 0.7, 0.5)]) if i0 > SR else np.zeros((0, 2), np.float32)
    music[i0:i1] *= 0.0                                                          # score cut away during the reveal
    music[i0:i0 + len(ts)] += ts * 0.55
    if len(stut): j = i0 + len(ts) // 3; music[j:j + len(stut)] += stut[:max(0, i1 - j)]
    e = eerie((i1 - i0) / SR, seed=len(k))[:i1 - i0]; music[i0:i0 + len(e)] += e * (duck_curve[i0:i0 + len(e)] * 0.55)[:, None]
    fx_ = sfx_for('impact')
    if fx_: a = load(fx_[2 % len(fx_)])[:int(2.5 * SR)]; fx[i0:i0 + len(a)] += a[:max(0, N - i0)] * 0.6
mix = voice * 1.0 + music + fx * 0.8
wav = '/tmp/mix.f32'; mix.astype(np.float32).tofile(wav)
subprocess.run(['ffmpeg', '-y', '-v', 'error', '-f', 'f32le', '-ar', str(SR), '-ac', '2', '-i', wav, '-af', 'loudnorm=I=-14:TP=-1.0:LRA=11', '-ar', str(SR), '/tmp/mix.wav'], check=True)
subprocess.run(['ffmpeg', '-y', '-v', 'error', '-i', '/tmp/picture.mp4', '-i', '/tmp/mix.wav', '-map', '0:v', '-map', '1:a', '-c:v', 'copy', '-c:a', 'aac', '-b:a', '256k', '-movflags', '+faststart', OUT], check=True)
print('wrote', OUT, f'{total/60:.2f} min')
