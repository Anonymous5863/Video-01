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
import os, sys, json, re, hashlib, base64, subprocess, time, urllib.request, urllib.error
import numpy as np

API = 'https://api.elevenlabs.io/v1'
KEY = os.environ.get('ELEVENLABS_API_KEY', '').strip()
CANDIDATES = {'George': 'JBFqnCBsd6RMkjVDRZzb', 'Daniel': 'onwK4e9ZLuTAKqWW03F9',
              'Brian': 'nPczCjzI2devNBz1zQrb', 'Bill': 'pqHfZKP75CvOlQylNhV4'}
SR = 44100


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
        m = re.match(r'\[([\w-]+)\]\s*(.*)', s)
        key, text = (m.group(1), m.group(2)) if m else (None, s)
        if cur is None: cur = dict(title='', lines=[]); chapters.append(cur)
        if not text: continue
        prev = cur['lines'][-1]['shot'] if cur['lines'] else None
        cur['lines'].append(dict(shot=key or prev, text=text))
    n = 0
    for c in chapters:
        for l in c['lines']: l['id'] = f'{n:03d}'; n += 1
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
    p = subprocess.run(['ffmpeg', '-v', 'error', '-i', 'pipe:0', '-f', 'f32le', '-ac', '1', '-ar', str(SR), 'pipe:1'],
                       input=mp3, capture_output=True, check=True)
    return np.frombuffer(p.stdout, np.float32)


def write_wav(path, a):
    subprocess.run(['ffmpeg', '-v', 'error', '-y', '-f', 'f32le', '-ar', str(SR), '-ac', '1', '-i', 'pipe:0', '-c:a', 'pcm_s24le', path],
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


def audition(slug):
    cfg = cfg_for(slug); out = f'videos/{slug}/narr/audition'; os.makedirs(out, exist_ok=True)
    first = parse(slug)[0]['lines'][:2]; text = ' '.join(l['text'] for l in first)[:220]
    st, d = call('GET', '/voices')
    if st == 200: print('your voices:', [(v['name'], v['voice_id']) for v in d.get('voices', [])][:30])
    print('credits left:', credits()[0], '| audition text:', text)
    for name, vid in CANDIDATES.items():
        mp3, _ = tts(text, dict(cfg, voice_id=vid)); open(f'{out}/{name}.mp3', 'wb').write(mp3); print('wrote', name)
    print('credits left:', credits()[0])


if __name__ == '__main__':
    if not KEY: sys.exit('ELEVENLABS_API_KEY is not set')
    mode, slug = sys.argv[1], sys.argv[2]
    if mode == 'audition': audition(slug)
    elif mode == 'narrate': narrate(slug)
    elif mode == 'retake': narrate(slug, only=set(sys.argv[3:]))
