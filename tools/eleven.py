"""ElevenLabs narration for any video in videos/<slug>/, built to spend as few credits as possible.

usage:
  python tools/eleven.py audition SLUG      # first line in 4 candidate voices (~4 x 200 credits)
  python tools/eleven.py narrate  SLUG      # whole script, one request per chapter, cached
  python tools/eleven.py retake   SLUG ID.. # regenerate only these line ids
Needs ELEVENLABS_API_KEY. Output: videos/<slug>/narr/  (line wavs, chapter mp3s, timings.json, cache.json)

Script format (videos/<slug>/script.md):
  ## Chapter title
  [shot_key] Narration line.
  [shot_key] Another line.     (lines without [key] continue the previous shot)
"""
import os, sys, json, re, hashlib, base64, subprocess, time, urllib.request, urllib.error, urllib.parse
import numpy as np

API = 'https://api.elevenlabs.io/v1'
KEY = os.environ.get('ELEVENLABS_API_KEY', '').strip()
CANDIDATES = {'George': 'JBFqnCBsd6RMkjVDRZzb', 'Daniel': 'onwK4e9ZLuTAKqWW03F9',
              'Brian': 'nPczCjzI2devNBz1zQrb', 'Bill': 'pqHfZKP75CvOlQylNhV4'}
SR = 44100


def FF():
    import shutil
    f = shutil.which('ffmpeg')
    if f: return f
    import imageio_ffmpeg; return imageio_ffmpeg.get_ffmpeg_exe()


def call(method, path, body=None, timeout=600):
    req = urllib.request.Request(API + path, method=method, headers={'xi-api-key': KEY, 'Content-Type': 'application/json'},
                                 data=json.dumps(body).encode() if body is not None else None)
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r: return r.status, json.loads(r.read() or b'{}')
    except urllib.error.HTTPError as e:
        return e.code, {'error': e.read().decode(errors='replace')[:600]}


def credits():
    st, d = call('GET', '/user/subscription')
    if st == 200: return d.get('character_limit', 0) - d.get('character_count', 0), d.get('tier')
    return None, f'(could not read credits: {st})'


def parse(slug):
    chapters, cur = [], None
    for raw in open(f'videos/{slug}/script.md', encoding='utf-8'):
        s = raw.strip()
        if not s or s.startswith('<!--'): continue
        if s.startswith('## '): cur = dict(title=s[3:].strip(), lines=[]); chapters.append(cur); continue
        if s.startswith('#'): continue
        m = re.match(r'\[([\w-]+)(?:#(\w+))?\]\s*(.*)', s)     # [shot] text  or  [shot#022a] text (named id: inserted later)
        key, fixed, text = (m.group(1), m.group(2), m.group(3)) if m else (None, None, s)
        if cur is None: cur = dict(title='', lines=[]); chapters.append(cur)
        if not text: continue
        prev = cur['lines'][-1]['shot'] if cur['lines'] else None
        cur['lines'].append(dict(shot=key or prev, text=text, fixed=fixed))
    n = 0                                   # numbered ids skip named lines, so inserting lines never renumbers recorded takes
    for c in chapters:
        for l in c['lines']:
            f = l.pop('fixed', None)
            if f: l['id'] = f
            else: l['id'] = f'{n:03d}'; n += 1
    return chapters


def tts(text, cfg, prev=None, nxt=None, seed=None):
    """Returns (audio_bytes_mp3, alignment). Falls back gracefully if the model rejects optional fields."""
    body = dict(text=text, model_id=cfg['model'])
    if cfg.get('voice_settings'): body['voice_settings'] = cfg['voice_settings']
    if prev: body['previous_text'] = prev
    if nxt: body['next_text'] = nxt
    if seed is not None: body['seed'] = seed
    path = f"/text-to-speech/{cfg['voice_id']}/with-timestamps?output_format={cfg.get('format', 'mp3_44100_128')}"
    for attempt in range(4):
        st, d = call('POST', path, body)
        if st == 200:
            return base64.b64decode(d['audio_base64']), d.get('alignment') or d.get('normalized_alignment')
        err = d.get('error', '')
        print('  tts', st, err[:300], flush=True)
        if st in (400, 422):
            if 'previous_text' in body or 'next_text' in body: body.pop('previous_text', None); body.pop('next_text', None); continue
            if 'voice_settings' in body: body.pop('voice_settings'); continue
            if 'model' in err and cfg['model'] != cfg.get('fallback_model', 'eleven_v3'):
                body['model_id'] = cfg['model'] = cfg.get('fallback_model', 'eleven_v3'); continue
        if st in (401, 403): sys.exit('ElevenLabs rejected the key (needs Text to Speech + User read permissions)')
        if st == 429 or st >= 500: time.sleep(10 * (attempt + 1)); continue
        break
    sys.exit(f'tts failed: {st}')


def decode(mp3):
    p = subprocess.run([FF(), '-v', 'error', '-i', 'pipe:0', '-f', 'f32le', '-ac', '1', '-ar', str(SR), 'pipe:1'],
                       input=mp3, capture_output=True, check=True)
    return np.frombuffer(p.stdout, np.float32)


def write_wav(path, a):
    subprocess.run([FF(), '-v', 'error', '-y', '-f', 'f32le', '-ar', str(SR), '-ac', '1', '-i', 'pipe:0', '-c:a', 'pcm_s24le', path],
                   input=a.astype(np.float32).tobytes(), check=True)


def cfg_for(slug):
    v = json.load(open(f'videos/{slug}/video.json'))
    c = dict(model='eleven_v4', fallback_model='eleven_v3', voice_id=CANDIDATES['George'], format='mp3_44100_128')
    c.update(v.get('voice', {})); return c


def cut_lines(audio, align, spans):
    """spans: list of (char_start, char_end) in the request text. Cut at the middle of the silence between lines."""
    st = align['character_start_times_seconds']; en = align['character_end_times_seconds']
    t = [(st[a], en[min(b, len(en)) - 1]) for a, b in spans]
    cuts = [0.0] + [(t[i][1] + t[i + 1][0]) / 2 for i in range(len(t) - 1)] + [len(audio) / SR]
    segs = []
    for i in range(len(t)):
        a = audio[int(cuts[i] * SR):int(cuts[i + 1] * SR)]
        # trim to speech + short natural tails, with 15 ms fades so cuts never click
        s0 = max(0, int((t[i][0] - cuts[i] - 0.06) * SR)); s1 = min(len(a), int((t[i][1] - cuts[i] + 0.25) * SR))
        a = a[s0:s1].copy(); f = int(0.015 * SR)
        if len(a) > 2 * f: a[:f] *= np.linspace(0, 1, f); a[-f:] *= np.linspace(1, 0, f)
        segs.append(a)
    return segs


def narrate(slug, only=None):
    cfg = cfg_for(slug); out = f'videos/{slug}/narr'; os.makedirs(out, exist_ok=True)
    cache_p = f'{out}/cache.json'; cache = json.load(open(cache_p)) if os.path.exists(cache_p) else {}
    timings_p = f'{out}/timings.json'; timings = json.load(open(timings_p)) if os.path.exists(timings_p) else {}
    chapters = parse(slug); left, tier = credits()
    total = sum(len(l['text']) + 1 for c in chapters for l in c['lines'])
    print(f'script: {total} characters | credits left: {left} ({tier}) | model {cfg["model"]}', flush=True)
    spent = 0
    for ci, c in enumerate(chapters):
        lines = c['lines']; text = '\n\n'.join(l['text'] for l in lines)
        h = hashlib.sha1(json.dumps([cfg['model'], cfg['voice_id'], cfg.get('voice_settings'), text]).encode()).hexdigest()[:16]
        need = [l for l in lines if only is None or l['id'] in only]
        if only is None and cache.get(f'ch{ci}') == h and all(os.path.exists(f"{out}/{l['id']}.wav") for l in lines):
            print(f'chapter {ci} "{c["title"]}": cached, 0 credits'); continue
        if only is None:
            print(f'chapter {ci} "{c["title"]}": {len(text)} chars in one take', flush=True)
            mp3, al = tts(text, cfg); spent += len(text)
            open(f'{out}/chapter_{ci:02d}.mp3', 'wb').write(mp3)
            spans, pos = [], 0
            for l in lines: spans.append((pos, pos + len(l['text']))); pos += len(l['text']) + 2
            segs = cut_lines(decode(mp3), al, spans)
            for l, a in zip(lines, segs):
                write_wav(f"{out}/{l['id']}.wav", a); timings[l['id']] = dict(shot=l['shot'], text=l['text'], dur=round(len(a) / SR, 3), chapter=ci)
            cache[f'ch{ci}'] = h
        else:
            for l in need:
                i = lines.index(l)
                prev = ' '.join(x['text'] for x in lines[max(0, i - 2):i]) or None
                nxt = ' '.join(x['text'] for x in lines[i + 1:i + 3]) or None
                print(f"retake {l['id']}: {l['text'][:60]}", flush=True)
                mp3, al = tts(l['text'], cfg, prev, nxt, seed=int(time.time()) % 100000); spent += len(l['text'])
                a = cut_lines(decode(mp3), al, [(0, len(l['text']))])[0]
                write_wav(f"{out}/{l['id']}.wav", a); timings[l['id']] = dict(shot=l['shot'], text=l['text'], dur=round(len(a) / SR, 3), chapter=ci)
        json.dump(cache, open(cache_p, 'w'), indent=1); json.dump(timings, open(timings_p, 'w'), indent=1)
    left2, _ = credits()
    print(f'done: ~{spent} characters billed | credits left: {left2}')
    if only is None:  # alignment times run slightly late: re-cut every line at the real silences
        subprocess.run([sys.executable, os.path.join(os.path.dirname(__file__), 'recut.py'), out], check=True)


def audition(slug):
    cfg = cfg_for(slug); out = f'videos/{slug}/narr/audition'; os.makedirs(out, exist_ok=True)
    first = parse(slug)[0]['lines'][:2]; text = ' '.join(l['text'] for l in first)[:220]
    st, d = call('GET', '/voices')
    if st == 200: print('your voices:', [(v['name'], v['voice_id']) for v in d.get('voices', [])][:30])
    print('credits left:', credits()[0], '| audition text:', text)
    for name, vid in CANDIDATES.items():
        mp3, _ = tts(text, dict(cfg, voice_id=vid)); open(f'{out}/{name}.mp3', 'wb').write(mp3); print('wrote', name)
    print('credits left:', credits()[0])


def analyse(mp3):
    """Pitch profile of a voice: median F0 (deep = low) and spread in semitones (monotone-but-alive = ~1.5-3)."""
    import librosa
    a = decode(mp3)[:SR * 20]
    f0, vf, _ = librosa.pyin(a, fmin=55, fmax=300, sr=SR, frame_length=2048)
    f0 = f0[vf & ~np.isnan(f0)]
    if len(f0) < 20: return None
    st = 12 * np.log2(f0 / np.median(f0))
    return dict(f0=round(float(np.median(f0)), 1), spread=round(float(np.std(st)), 2))


def score(p):
    deep = -abs(np.log2(p['f0'] / 92.0)) * 12 / 3       # target ~92 Hz: deep male narrator
    tone = -abs(p['spread'] - 2.2)                       # steady delivery, but not robotic
    return round(float(deep + tone + 0.15 * np.log10(1 + p.get('usage', 0))), 3)


def fetch(url):
    with urllib.request.urlopen(url, timeout=60) as r: return r.read()


def voices(slug):
    """Free stage: rank preview clips. Paid stage: top 4 read the cold open (~200 chars each)."""
    cfg = cfg_for(slug); out = f'videos/{slug}/narr/voices'; os.makedirs(out, exist_ok=True)
    left0, tier = credits(); print('credits left:', left0, tier, flush=True)
    cands = {}
    st, d = call('GET', '/voices')
    for v in d.get('voices', []) if st == 200 else []:
        if v.get('labels', {}).get('gender', 'male') == 'male' and v.get('preview_url'):
            cands[v['voice_id']] = dict(name=v['name'], id=v['voice_id'], owner=None, preview=v['preview_url'],
                                        desc=str(v.get('labels', {})), usage=0)
    for q in ['documentary', 'deep narrator', 'narration', 'storyteller', 'deep calm', 'history']:
        qs = urllib.parse.urlencode(dict(page_size=40, gender='male', search=q, sort='usage_character_count_1y', language='en'))
        st, d = call('GET', f'/shared-voices?{qs}')
        if st != 200: print('shared-voices', st, d.get('error', '')[:200]); continue
        for v in d.get('voices', []):
            if v.get('preview_url') and v['voice_id'] not in cands:
                cands[v['voice_id']] = dict(name=v['name'], id=v['voice_id'], owner=v.get('public_owner_id'), preview=v['preview_url'],
                                            desc=(v.get('description') or '')[:120], accent=v.get('accent'), age=v.get('age'),
                                            usage=v.get('usage_character_count_1y') or v.get('cloned_by_count') or 0)
    print(len(cands), 'candidate voices; analysing free previews', flush=True)
    ranked = []
    for c in cands.values():
        try:
            p = analyse(fetch(c['preview']))
        except Exception as e:
            print('  skip', c['name'], e); continue
        if p: c.update(p); c['score'] = score(c); ranked.append(c)
    ranked.sort(key=lambda c: -c['score'])
    json.dump(ranked, open(f'{out}/ranking.json', 'w'), indent=1)
    for c in ranked[:12]: print(f"  {c['score']:6.2f}  {c['name'][:28]:28s} f0={c['f0']}Hz spread={c['spread']}st {c.get('accent')} | {c['desc'][:70]}")
    lines = parse(slug)[0]['lines']; text = ' '.join(l['text'] for l in lines[:2])
    print('audition text', len(text), 'chars:', text, flush=True)
    picks = ranked[:int(os.environ.get('N_AUDITION', 4))]
    for i, c in enumerate(picks):
        vid = c['id']
        if c['owner']:  # shared library voice: add it to the account so the API can use it (free)
            st, d = call('POST', f"/voices/add/{c['owner']}/{vid}", dict(new_name=c['name'][:40]))
            print('  add', c['name'], st, d.get('error', '')[:150]); vid = d.get('voice_id', vid) if st == 200 else vid
        mp3, _ = tts(text, dict(cfg, voice_id=vid))
        fn = f"{out}/{i + 1}_{re.sub(r'[^A-Za-z0-9]+', '_', c['name'])[:30]}.mp3"; open(fn, 'wb').write(mp3)
        c['file'] = fn; c['use_id'] = vid; print('  wrote', fn, flush=True)
    json.dump(picks, open(f'{out}/picks.json', 'w'), indent=1)
    left1, _ = credits()
    if left0 is not None and left1 is not None:
        print(f'audition cost {left0 - left1} credits for {len(text) * len(picks)} characters -> {(left0 - left1) / max(1, len(text) * len(picks)):.2f} credits/char; left {left1}')


def pick(slug, names):
    """Audition specific voices from the saved ranking (no re-ranking)."""
    cfg = cfg_for(slug); out = f'videos/{slug}/narr/voices'; ranked = json.load(open(f'{out}/ranking.json'))
    picks_p = f'{out}/picks.json'; picks = json.load(open(picks_p)) if os.path.exists(picks_p) else []
    text = ' '.join(l['text'] for l in parse(slug)[0]['lines'][:2]); left0, _ = credits()
    for nm in names:
        c = next((r for r in ranked if r['name'].lower().startswith(nm.lower())), None)
        if not c: print('not found', nm); continue
        vid = c['id']
        if c.get('owner'):
            st, d = call('POST', f"/voices/add/{c['owner']}/{vid}", dict(new_name=c['name'][:40])); vid = d.get('voice_id', vid) if st == 200 else vid
        mp3, _ = tts(text, dict(cfg, voice_id=vid))
        fn = f"{out}/{len(picks) + 1}_{re.sub(r'[^A-Za-z0-9]+', '_', c['name'])[:30]}.mp3"; open(fn, 'wb').write(mp3)
        c['file'] = fn; c['use_id'] = vid; picks.append(c); print('wrote', fn, flush=True)
    json.dump(picks, open(picks_p, 'w'), indent=1); print('cost', left0 - credits()[0], 'credits; left', credits()[0])


if __name__ == '__main__':
    if not KEY: sys.exit('ELEVENLABS_API_KEY is not set')
    mode, slug = sys.argv[1], sys.argv[2]
    if mode == 'audition': audition(slug)
    elif mode == 'voices': voices(slug)
    elif mode == 'pick': pick(slug, sys.argv[3:])
    elif mode == 'credits': print('credits left:', credits())
    elif mode == 'narrate': narrate(slug)
    elif mode == 'retake': narrate(slug, only=set(sys.argv[3:]))
