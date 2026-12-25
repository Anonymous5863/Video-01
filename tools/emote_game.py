"""Outbid emotes, game voice. LAUGH round: performed "heh heh heh HAAA" by character-capable voices. Output emote_game/. Needs ELEVENLABS_API_KEY."""
import os, sys, json, time, urllib.request, urllib.error
from concurrent.futures import ThreadPoolExecutor
API = 'https://api.elevenlabs.io/v1'; KEY = os.environ.get('ELEVENLABS_API_KEY', '').strip(); OUT = 'emote_game'; CAP = 1500; KEEP = 1500
VOICE = {'callum': 'N2lVS1w4EtoT3dr4eOWO', 'harry': 'SOYHLrjzK2X1ezoPC6cr', 'charlie': 'IKne3meq5aSn9XLyUdCD', 'george': 'JBFqnCBsd6RMkjVDRZzb', 'bill': 'pqHfZKP75CvOlQylNhV4', 'liam': 'TX3LPaxmHKxFdv7VOQHJ'}
JOBS = json.load(open('tools/emote_game_jobs.json'))      # [name, voice, model, text]
def req(path, body=None):
    for t in range(5):
        try:
            with urllib.request.urlopen(urllib.request.Request(API + path, method='POST' if body else 'GET', data=json.dumps(body).encode() if body else None, headers={'xi-api-key': KEY, 'Content-Type': 'application/json'}), timeout=180) as r: return r.read()
        except urllib.error.HTTPError as e:
            m = e.read()[:240]
            if e.code in (409, 429, 500, 503) and t < 4: time.sleep(5 + 4 * t); continue
            print('failed', path.split('?')[0], e.code, m, flush=True); return None
if not KEY: sys.exit('no key')
os.makedirs(OUT, exist_ok=True); s = json.loads(req('/user/subscription')); left = s['character_limit'] - s['character_count']; J = [j for j in JOBS if not os.path.exists(f'{OUT}/{j[0]}.mp3')]; est = sum(len(j[3]) for j in J)
print('credits used', s['character_count'], 'of', s['character_limit'], '| takes', len(J), 'estimate', est, flush=True)
if est > CAP or left - est < KEEP: sys.exit('over cap or too few credits left')
def one(j):
    d = req(f'/text-to-speech/{VOICE[j[1]]}?output_format=mp3_44100_128', {'text': j[3], 'model_id': j[2], 'voice_settings': {'stability': 0.0 if j[2] == 'eleven_v3' else 0.3, 'similarity_boost': 0.75}})
    if d: open(f'{OUT}/{j[0]}.mp3', 'wb').write(d)
with ThreadPoolExecutor(3) as ex: list(ex.map(one, J))
print('files', len([f for f in os.listdir(OUT) if f.endswith('.mp3')]), 'credits used now', json.loads(req('/user/subscription'))['character_count'])
