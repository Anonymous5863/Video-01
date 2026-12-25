"""Outbid emotes, game voice. LAUGH round: performed "heh heh heh HAAA" by character-capable voices. Output emote_game/. Needs ELEVENLABS_API_KEY."""
import os, sys, json, time, urllib.request, urllib.error
from concurrent.futures import ThreadPoolExecutor
API = 'https://api.elevenlabs.io/v1'; KEY = os.environ.get('ELEVENLABS_API_KEY', '').strip(); OUT = 'emote_game'; CAP = 1700; KEEP = 3000
VOICE = {'adam': 'pNInz6obpgDQGcFmaJgB', 'brian': 'nPczCjzI2devNBz1zQrb', 'callum': 'N2lVS1w4EtoT3dr4eOWO', 'harry': 'SOYHLrjzK2X1ezoPC6cr', 'charlie': 'IKne3meq5aSn9XLyUdCD', 'george': 'JBFqnCBsd6RMkjVDRZzb', 'bill': 'pqHfZKP75CvOlQylNhV4', 'liam': 'TX3LPaxmHKxFdv7VOQHJ'}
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
os.makedirs(OUT, exist_ok=True); s = json.loads(req('/user/subscription')); left = s['character_limit'] - s['character_count']; J = [j for j in JOBS if not os.path.exists(f'{OUT}/{j[0]}.mp3')]; est = sum(int(40 * float(j[1])) if j[2] == 'sfx' else 60 if j[2] == 'sts' else len(j[3]) for j in J)
print('credits used', s['character_count'], 'of', s['character_limit'], '| takes', len(J), 'estimate', est, flush=True)
if est > CAP or left - est < KEEP: sys.exit('over cap or too few credits left')
def sts(j):
    b = 'xOutbidx'; m = b''.join(f'--{b}\r\nContent-Disposition: form-data; name="{k}"\r\n\r\n{x}\r\n'.encode() for k, x in (('model_id', 'eleven_multilingual_sts_v2'), ('voice_settings', '{"stability":0.35,"similarity_boost":0.7}')))
    m += f'--{b}\r\nContent-Disposition: form-data; name="audio"; filename="a.mp3"\r\nContent-Type: audio/mpeg\r\n\r\n'.encode() + open(f'emote_perf/{j[3]}.mp3', 'rb').read() + f'\r\n--{b}--\r\n'.encode()
    try:
        with urllib.request.urlopen(urllib.request.Request(f'{API}/speech-to-speech/{VOICE[j[1]]}?output_format=mp3_44100_128', method='POST', data=m, headers={'xi-api-key': KEY, 'Content-Type': f'multipart/form-data; boundary={b}'}), timeout=180) as r: open(f'{OUT}/{j[0]}.mp3', 'wb').write(r.read())
    except urllib.error.HTTPError as e: print('failed sts', e.code, e.read()[:240], flush=True)
def one(j):
    if j[2] == 'sts': return sts(j)
    if j[2] == 'sfx':
        d = req('/sound-generation?output_format=mp3_44100_192', {'text': j[3], 'duration_seconds': float(j[1]), 'prompt_influence': 0.4, 'model_id': 'eleven_text_to_sound_v3'})
        if d: open(f'{OUT}/{j[0]}.mp3', 'wb').write(d)
        return
    d = req(f'/text-to-speech/{VOICE[j[1]]}?output_format=mp3_44100_128', {'text': j[3], 'model_id': j[2], 'voice_settings': {'stability': 0.0 if j[2] == 'eleven_v3' else 0.3, 'similarity_boost': 0.75}})
    if d: open(f'{OUT}/{j[0]}.mp3', 'wb').write(d)
with ThreadPoolExecutor(3) as ex: list(ex.map(one, J))
print('files', len([f for f in os.listdir(OUT) if f.endswith('.mp3')]), 'credits used now', json.loads(req('/user/subscription'))['character_count'])
