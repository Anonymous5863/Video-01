"""Outbid laugh emote: a batch of natural male laughs. SFX v3 plain recordings + real Eleven voices laughing. Output emote_laugh/. Needs ELEVENLABS_API_KEY."""
import os, sys, json, time, urllib.request, urllib.error
from concurrent.futures import ThreadPoolExecutor
API = 'https://api.elevenlabs.io/v1'; KEY = os.environ.get('ELEVENLABS_API_KEY', '').strip(); OUT = 'emote_laugh'; CAP = 4500
FX = {
 'a': ('A man laughing out loud, "ha ha ha ha", hearty and smug, full voice, isolated vocal, studio recording', 1.8, 6),
 'b': ('Man laughing "heh heh heh haa", arrogant, short, full voice, isolated vocal, dry studio recording', 1.7, 6),
 'c': ('A guy cracking up, short contagious belly laugh, natural voice, isolated vocal, no background', 1.8, 6),
 'd': ('Short villainous male laugh, "ha ha ha haaa", confident baritone, isolated vocal, dry', 1.8, 6),
 'e': ('Male laughter, single person, rhythmic loud ha-ha-ha, isolated', 1.6, 6),
}
WANT = ['Roger', 'Charlie', 'George', 'Liam', 'Will', 'Chris', 'Eric', 'Daniel', 'Bill']
SAY = ['[laughs] Ha ha ha ha!', '[laughs hard] Hahahaha! Haaa!', '[mischievous laugh] Heh heh heh... ha!']
def call(path, body):
    for t in range(5):
        try:
            with urllib.request.urlopen(urllib.request.Request(API + path, method='POST', data=json.dumps(body).encode(), headers={'xi-api-key': KEY, 'Content-Type': 'application/json', 'Accept': 'audio/mpeg'}), timeout=180) as r: return r.read()
        except urllib.error.HTTPError as e:
            m = e.read()[:240]
            if e.code in (409, 429, 500, 503) and t < 4: time.sleep(5 + 4 * t); continue
            print('failed', path.split('?')[0], e.code, m, flush=True); return None
def get(p): return json.load(urllib.request.urlopen(urllib.request.Request(API + p, headers={'xi-api-key': KEY}), timeout=40))
def sub():
    try: s = get('/user/subscription'); return s['character_count'], s['character_limit']
    except Exception as e: return str(e)[:100]
if not KEY: sys.exit('no key')
os.makedirs(OUT, exist_ok=True); V = {}
for v in get('/voices')['voices']:
    n = v['name'].split()[0].strip(',-')
    if n in WANT and n not in V: V[n] = v['voice_id']
print('voices', list(V), 'credits', sub(), flush=True)
J = [(f'{OUT}/fx{i}_{k}.mp3', '/sound-generation?output_format=mp3_44100_192', {'text': t, 'duration_seconds': s, 'prompt_influence': (.3, .6)[k % 2], 'model_id': 'eleven_text_to_sound_v3'}, 40 * s) for i, (t, s, n) in FX.items() for k in range(n)]
J += [(f'{OUT}/{n.lower()}{i}_{m[-1]}.mp3', f'/text-to-speech/{vid}?output_format=mp3_44100_128', {'text': t, 'model_id': m}, len(t)) for n, vid in V.items() for i, t in enumerate(SAY) for m in ('eleven_v3', 'eleven_v4')]
J = [j for j in J if not os.path.exists(j[0])]; est = sum(j[3] for j in J); print('takes', len(J), 'estimate', est, flush=True)
if est > CAP: sys.exit('over cap')
def one(j):
    d = call(j[1], j[2])
    if d: open(j[0], 'wb').write(d)
with ThreadPoolExecutor(3) as ex: list(ex.map(one, J))
print('files', len(os.listdir(OUT)), 'credits', sub())
