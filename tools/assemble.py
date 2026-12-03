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
REVEAL_HOLD = set(CFG.get('reveal_lines', ['022c', '035b', 'n24c', 'n52b', '065b', '071a', '004', '012', '015', '022', '029', '033', '036', '038', '040', '046', '050', '057', '059', '066', '070', '075']))

# ---------------------------------------------------------------- clips
def split_ov(cid):
    if cid and '@' in cid:
        base, spec = cid.split('@', 1); d = dict(kv.split('=', 1) for kv in spec.split(';') if '=' in kv); return base, d
    return cid, None


def clip_path(cid):
    cid, _ov = split_ov(cid)
    kind, key = cid.split(':', 1)
    names = [key] if kind == 'B' else ([key] if key.startswith('mg_') else ['mg_' + key])
    for n in names:
        for pref in (n + '_uhq', n + '_hq', n):           # best available render wins: Kaggle GPU > farm hero > standard
            hits = glob.glob(os.path.join(CLIPS, '**', pref + '.mp4'), recursive=True)
            if hits: return hits[0]
    fb = FALLBACK.get(key) or (key[:-4] if key.endswith('_v11') else None)   # stand-in until the new render lands
    if fb and fb != key:
        r = clip_path(fb if ':' in fb else 'B:' + fb)
        if r: return r
    spare = sorted(glob.glob(os.path.join(CLIPS, '**', '[xnr]_r*.mp4'), recursive=True))      # unused ring/roof angles
    spare = [x for x in spare if x not in _SPARE_USED]
    if spare:
        pick = spare[sum(map(ord, key)) % len(spare)]; _SPARE_USED.add(pick); return pick
    return None
_SPARE_USED = set()
FALLBACK = json.load(open(os.environ['FALLBACK'])) if os.environ.get('FALLBACK') else {}


class Reader:
    cache = {}
    def __init__(s, path):
        s.cap = cv2.VideoCapture(path); s.n = int(s.cap.get(cv2.CAP_PROP_FRAME_COUNT)); s.i = 0; s.last = None; s.off = 0
        for k in range(0, min(s.n - 30, 150), 5):                      # skip any fade-from-black at the head of a clip
            s.cap.set(cv2.CAP_PROP_POS_FRAMES, k); ok, f = s.cap.read()
            if ok and f.mean() > 14: s.off = k; break
        s.cap.set(cv2.CAP_PROP_POS_FRAMES, 0); s.i = 0
    def frame(s, idx):
        idx = max(0, min(s.n - 1, idx + s.off))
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
sys.path.insert(0, os.path.join(ROOT, 'tools'))
import importlib.util as _iu
_sp = _iu.spec_from_file_location('eleven', os.path.join(ROOT, 'tools', 'eleven.py')); _el = _iu.module_from_spec(_sp); _sp.loader.exec_module(_el)
_cur = os.getcwd(); os.chdir(ROOT); _chs = _el.parse(slug); os.chdir(_cur)
_chap_of = {l['id']: ci for ci, c in enumerate(_chs) for l in c['lines']}
keys = [l['id'] for c in _chs for l in c['lines']]
_miss = [k for k in keys if k not in T]
if _miss: sys.exit(f'missing narration takes: {_miss}')
for k in keys: T[k]['chapter'] = _chap_of[k]
segs = []; narr = []; t = 1.2; chap_prev = None; sting_at = {}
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
    '065a': [('Last evictions, July 1992', 'July 1992')], '033r': [('Kai Tak Airport, 8 June 1973', 'Kai Tak')],
    'n24a': [('Beijing protest, January 1963', 'formal protest')], 'n24c': [('Hong Kong Government, confidential', 'confidential')],
    'n40': [('Lee Rock (1991)', 'two blockbuster')], 'n52b': [('China Airlines Flight 605', 'China Airlines')], 'n52a': [('Typhoon Ira, 4 November 1993', 'typhoon')]})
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
FONT_N = os.path.join(ROOT, 'render', 'fonts', 'Inter%5Bopsz,wght%5D.ttf')
_glyph = {}
def glyphs(size):
    """Tabular digit cells (Inter Display, light) so the number never shifts while it counts."""
    if size not in _glyph:
        f = ImageFont.truetype(FONT_N, size)
        try: f.set_variation_by_axes([32, 300])
        except Exception: pass
        dr = ImageDraw.Draw(Image.new('L', (8, 8)))
        gw = max(int(dr.textlength(str(d), font=f)) for d in range(10)) + 2; gh = int(size * 1.3)
        g = {}
        for d in list('0123456789') + list(',.$x+%HK '):
            w = gw if d.isdigit() else int(dr.textlength(d, font=f)) + 2
            im = Image.new('L', (max(w, 1), gh), 0); ImageDraw.Draw(im).text((w / 2, gh * 0.52), d, font=f, fill=255, anchor='mm')
            g[d] = np.asarray(im, np.float32) / 255
        _glyph[size] = (g, gw, gh)
    return _glyph[size]
def counter_overlay(img, spec, u, tt):
    """Fern-style number reveal over a live, defocused, darkened plate: the figure pulls into focus while it
    counts up with a fast ease-out (sharp tabular digits, no jitter), then a tracked caption fades up under it."""
    small = cv2.resize(img, (W // 4, H // 4), interpolation=cv2.INTER_AREA)
    small = cv2.GaussianBlur(small, (0, 0), 5); img = cv2.resize(small, (W, H), interpolation=cv2.INTER_LINEAR) * 0.38
    val = int(spec.get('count', '0').replace(',', '')); pre = spec.get('pre', ''); post_ = spec.get('post', '')
    roll = float(spec.get('roll', 0.5)); p = min(1.0, u / roll); e = 1 - 2 ** (-10 * p) if p < 1 else 1.0
    cur = int(round(val * e)); final = pre + f'{val:,}' + post_; now = pre + f'{cur:,}' + post_
    now = now.rjust(len(final))                                       # right-aligned in the final layout
    size = int(H * float(spec.get('size', 0.15))); g, gw, gh = glyphs(size)
    widths = [gw if c.isdigit() else g[c].shape[1] for c in final]
    canvas = np.zeros((gh, sum(widths)), np.float32); cx = 0
    for c, w in zip(now, widths):
        if c != ' ': gl = g.get(c, g[' ']); canvas[:, cx:cx + min(w, gl.shape[1])] = gl[:, :w]
        cx += w
    a_all = min(1.0, u / 0.06) * min(1.0, max(0.0, (1.0 - u) / 0.05))
    foc = max(0.0, 1 - u / 0.22)                                      # focus pull + 4% scale settle
    if foc > 0.01:
        canvas = cv2.GaussianBlur(canvas, (0, 0), 0.1 + 7 * foc ** 2)
        sc_ = 1 + 0.04 * foc; canvas = cv2.resize(canvas, None, fx=sc_, fy=sc_, interpolation=cv2.INTER_LINEAR)
    pad = int(size * 0.5); canvas = np.pad(canvas, pad)
    ch, cw = canvas.shape; x = int(W / 2 - cw / 2); y = int(H * 0.43 - ch / 2)
    a = np.clip(canvas, 0, 1) * a_all
    glow = cv2.GaussianBlur(a, (0, 0), size * 0.12) * 0.25
    col_ = np.array([232, 236, 242], np.float32) if spec.get('red') is None else np.array([60, 64, 230], np.float32)
    reg = img[y:y + ch, x:x + cw]
    reg[:] = np.minimum(255, reg * (1 - a[..., None]) + col_ * a[..., None] + glow[..., None] * col_)
    for key_, yy, fs, col2, wt in (('label', 0.43 + 0.125, 0.026, (232, 230, 224), 0.05), ('sub', 0.43 + 0.17, 0.018, (165, 172, 184), 0.1)):
        if spec.get(key_):
            la = min(1.0, max(0.0, (u - roll * 0.6 - wt) / 0.1)) * a_all
            ov = text_layer([(' '.join(spec[key_].upper()), FONT_S, int(H * fs), H * yy, (*col2, 255))])[0]
            img = img * (1 - ov[..., 3:4] * la) + ov[..., 2::-1] * 255 * ov[..., 3:4] * la
    return img


def seg_frame(s, tt):
    base, ov = split_ov(s['clip']) if s.get('clip') else (None, None)
    if ov is not None:
        f = seg_frame(dict(s, clip=base), tt).astype(np.float32)
        return np.clip(counter_overlay(f, ov, (tt - s['t0']) / max(0.1, s['t1'] - s['t0']), tt), 0, 255).astype(np.uint8)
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
def rms(a): return float(np.sqrt(np.mean(a.astype(np.float64) ** 2)) + 1e-9)
for t0, k in narr:                                   # every line levelled to the same loudness (speech-gated RMS)
    a = load(os.path.join(NARR, f'{k}.wav')); act = a[np.abs(a).max(1) > 0.02]
    a = a * (0.12 / rms(act if len(act) > SR // 4 else a)); i = int(t0 * SR); voice[i:i + len(a)] += a[:max(0, N - i)]
cues = CFG.get('music_cues', {})
starts = [0.0] + [sting_at[c] for c in sorted(sting_at)]
beat_list = []
if CFG.get('music_beats'):                      # a cue per story beat (fern credits ~18 tracks a film): pre-lap 0.8 s before the line
    lt = {k: t0 for t0, k in narr}
    for lid, f in CFG['music_beats']:
        if lid in lt: beat_list.append((max(0.0, lt[lid] - 0.8) if lid != keys[0] else 0.0, f))
    beat_list.sort(); starts = [b[0] for b in beat_list]; cues = {str(i): b[1] for i, b in enumerate(beat_list)}
for ci, st in enumerate(starts):
    f = cues.get(str(ci))
    if not f or not os.path.exists(os.path.join(MUSIC, f)): continue
    en = min(starts[ci + 1] + 3.0 if ci + 1 < len(starts) else total, total)
    L = int((en - st) * SR); i0 = int(st * SR)
    if L <= int(3.2 * SR): continue
    m = load(os.path.join(MUSIC, f)); m = m * (0.10 / rms(m))                  # every cue to one loudness
    reps = int(math.ceil(L / len(m))); m = np.concatenate([m] * reps)[:L]
    fade = np.ones(L, np.float32); k3 = int(3 * SR); fade[:k3] = np.linspace(0, 1, k3) if ci else 1; fade[-k3:] = np.minimum(fade[-k3:], np.linspace(1, 0, k3))
    music[i0:i0 + L] += (m * fade[:, None])[:max(0, N - i0)]
# sidechain: measure both in 50 ms windows; while anyone speaks, music is held >= 16 dB under the voice,
# with 0.3 s look-ahead so it dips before the first word, and a slow 1.2 s release between sentences
hop = SR // 20; nb = N // hop + 1
def env(x):
    e = np.zeros(nb); y = (x ** 2).mean(1)
    for b in range(nb): seg = y[b * hop:(b + 1) * hop]; e[b] = math.sqrt(seg.mean()) if len(seg) else 0
    return e + 1e-9
ev, em = env(voice), env(music)
speak = ev > 0.02
la = 6; sp = speak.copy()
for d in range(1, la + 1): sp[:-d] |= speak[d:]                                # look-ahead
hold = np.convolve(sp.astype(float), np.ones(24), 'full')[:nb] > 0               # bridge gaps < 1.2 s: stay ducked through a sentence
target = np.where(hold, np.minimum(1.0, (np.maximum(ev, 0.05) * 10 ** (-16 / 20)) / em), 1.0)
target = np.minimum(target, np.where(hold, 0.22, 1.0))
for s in segs:                                                                   # music-only chapter cards: score swells
    if s.get('sting') is not None or s.get('title'):
        b0, b1 = int(s['t0'] * 20), int(s['t1'] * 20); target[b0:b1] = 1.6
g = np.zeros(nb); cur = 1.0
for b in range(nb):
    a_ = 0.45 if target[b] < cur else 0.06                                       # fast down, slow up
    cur += (target[b] - cur) * a_; g[b] = cur
music *= np.repeat(g, hop)[:N, None]
# sound design: only two kinds, both motivated. A deep, clean sub-hit under each chapter card / title,
# and real jet noise only while a plane is actually on screen. No drips, rain, hum, whooshes, typewriters.
def subhit(d=4.0):
    tt = np.arange(int(d * SR)) / SR; f = 52 * np.exp(-tt * 0.9) + 26
    y = np.sin(2 * np.pi * np.cumsum(f) / SR) * np.exp(-tt * 1.3) * np.minimum(1, tt / 0.012)
    return np.stack([y, y], 1).astype(np.float32) * 0.22
for s in ([] if CFG.get('no_sfx', True) else segs):
    if s.get('sting') is not None or s.get('title'):
        h = subhit(); i0 = int((s['t0'] + 0.1) * SR); fx[i0:i0 + len(h)] += h[:max(0, N - i0)]
sfxman = json.load(open(os.path.join(SFX, 'manifest.json'))) if os.path.exists(os.path.join(SFX, 'manifest.json')) else {}
jets = [os.path.join(SFX, f'{i}.mp3') for i, v in sfxman.items() if v['query'] == 'jet']
PLANE_SHOTS = set(CFG.get('plane_shots', EDL.get('plane_shots', [])))
for s in segs:
    c = (s['clip'] or '')[2:]
    if c in PLANE_SHOTS and jets and not CFG.get('no_sfx', True):
        i0 = int(s['t0'] * SR); L = min(int((s['t1'] - s['t0']) * SR), N - i0)
        a = load(jets[sum(map(ord, c)) % len(jets)]); a = a * (0.05 / rms(a))
        a = np.concatenate([a] * int(math.ceil(L / max(1, len(a)))))[:L]; f = min(L // 3, int(0.8 * SR))
        a[:f] *= np.linspace(0, 1, f)[:, None]; a[-f:] *= np.linspace(1, 0, f)[:, None]
        fx[i0:i0 + len(a)] += a
def tape_stop(x, dur):
    n = len(x); m = int(dur * SR)
    if n < m: return x
    pos = np.cumsum(np.linspace(1.0, 0.0, m) ** 1.6); pos = np.clip(pos, 0, n - 1)
    seg = np.stack([np.interp(pos, np.arange(n), x[:, c]) for c in range(2)], 1); seg *= np.linspace(1, 0, m)[:, None] ** 0.5
    return seg
def eerie(dur, seed=3):
    rng = np.random.default_rng(seed); tt = np.arange(int(dur * SR)) / SR
    drone = sum(np.sin(2 * np.pi * f * tt + rng.random() * 6) for f in (36.7, 37.3, 55.0, 73.4)) * 0.18
    swell = np.sin(2 * np.pi * 110 * tt * (1 + 0.002 * tt)) * np.clip(tt / dur, 0, 1) ** 3 * 0.12
    y = (drone + swell) * np.minimum(1, tt / 0.4) * np.minimum(1, (dur - tt) / 1.5)
    return np.stack([y, np.roll(y, 37)], 1).astype(np.float32)
for k, (tr, _pe, tend) in red_t.items():                     # red reveal: the score tape-stops into a low, dark bed
    i0 = int(tr * SR); i1 = min(N, int(tend * SR))
    if i1 - i0 < SR: continue
    ts = tape_stop(music[i0:i0 + int(0.8 * SR)].copy(), 0.6)
    music[i0:i1] *= 0.0; music[i0:i0 + len(ts)] += ts
    e = eerie((i1 - i0) / SR, seed=len(k))[:i1 - i0]
    music[i0:i0 + len(e)] += e * 0.12 * np.repeat(g, hop)[i0:i0 + len(e), None]
# safety pass: in any 50 ms window with speech, music+fx must sit >= 14 dB under the voice
bed = music + fx; eb = env(bed); lim = np.where(speak, np.minimum(1.0, ev * 10 ** (-14 / 20) / eb), 1.0)
gl = np.zeros(nb); cur = 1.0
for b in range(nb): cur += (lim[b] - cur) * (0.6 if lim[b] < cur else 0.08); gl[b] = cur
bed *= np.repeat(gl, hop)[:N, None]
mix = voice + bed
wav = '/tmp/mix.f32'; mix.astype(np.float32).tofile(wav)
subprocess.run(['ffmpeg', '-y', '-v', 'error', '-f', 'f32le', '-ar', str(SR), '-ac', '2', '-i', wav, '-af', 'loudnorm=I=-14:TP=-1.0:LRA=11', '-ar', str(SR), '/tmp/mix.wav'], check=True)
subprocess.run(['ffmpeg', '-y', '-v', 'error', '-i', '/tmp/picture.mp4', '-i', '/tmp/mix.wav', '-map', '0:v', '-map', '1:a', '-c:v', 'copy', '-c:a', 'aac', '-b:a', '256k', '-movflags', '+faststart', OUT], check=True)
print('wrote', OUT, f'{total/60:.2f} min')
