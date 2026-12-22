"""Outbid emotes, second direction: real human performances (Eleven v4 voices with acting directions) and realistic foley (SFX v3).
Output emote_real/<voice>_<line>_<n>.mp3, emote_real/fx_<id>_<n>.mp3. Needs ELEVENLABS_API_KEY (repo secret). Skips takes already made."""
import os, sys, json, time, urllib.request, urllib.error
from concurrent.futures import ThreadPoolExecutor
API = 'https://api.elevenlabs.io/v1'; KEY = os.environ.get('ELEVENLABS_API_KEY', '').strip(); OUT = 'emote_real'
VOICE = {'callum': 'N2lVS1w4EtoT3dr4eOWO', 'adam': 'pNInz6obpgDQGcFmaJgB', 'brian': 'nPczCjzI2devNBz1zQrb'}
LINE = {
 'laugh':   ['[laughing cruelly at someone, real belly laugh] Ha ha ha ha HAAA!', '[mocking laugh, slow and mean] Heh heh heh... HAH!', '[bursts out laughing at a loser] Hahaha! HAAAH!'],
 'chuckle': ['[quiet smug chuckle] Heh heh.', '[amused, short breathy laugh through the nose] Hmph. Heh.'],
 'sob':     ['[sobbing uncontrollably, ugly crying] Huhh... huh-huh... huhhh...', '[crying hard, voice breaking] Ohh... huh-huhhh...'],
 'rage':    ['[furious, growling through gritted teeth, then exploding] Grrrrr... RAAAAH!', '[seething with rage, then roars] Mmmmgh... AAARGH!'],
 'scream':  ['[sharp gasp] [screams in total panic] AAAAAAH!', '[terrified, screaming] WAAAAH!'],
 'mmhm':    ['[dripping with sarcasm, smug] Mmm-hmm.', '[sarcastic, slow] Niiice.'],
 'groan':   ['[exhausted, deeply disappointed groan] Uuuugh...', '[long heavy sigh of disappointment] Haaah... ugh.'],
 'yawn':    ['[yawning loudly, extremely bored] Haaaaaaaaah...', '[huge lazy yawn] Aaaaaahhh... mmm.'],
}
R = 'realistic foley recording, natural, close microphone, no music'
FX = {
 'mwah':     ('A woman blowing a kiss: a playful, clear "mwah!", real human voice and lips, close microphone, no music', 1.0, 6),
 'smack2':   ('Kissing sound: one loud long lip smack on a cheek, sound library recording, no music', 0.9, 6),
 'peck':     ('Single quick kiss, soft lips smacking apart with a clear squeaky smack, sound library recording, no music', 0.7, 6),
 'laughman': ('Sound library recording of a real man with a deep voice laughing hard at someone, genuine loud belly laugh, close microphone, no music', 2.8, 8),
 'laughguys':('Sound library recording of a group of guys in a room bursting out laughing at their friend, genuine loud laughter, no music', 2.8, 7),
 'baby':     ('Sound library recording of a real baby crying loudly, full wailing cry, close microphone, no music', 2.2, 7),
 'kettle':   ('Sound library recording of a real stovetop kettle coming to the boil, the whistle rises fast in pitch and volume into a loud piercing shriek, no music', 1.6, 6),
 'subhit':   ('One huge deep bass boom impact, very low sub drop with a dark reverberant tail, clean and powerful, single hit, no music', 2.0, 6),
 'gasps':    ('Sound library recording of a live audience gasping loudly in shock all together, then silence, no music', 1.6, 6),
 'clap':     ('Sound library recording of one man clapping very slowly and sarcastically in a quiet empty hall, separate loud single claps, no music', 3.0, 5),
 'aww':      ('Sound library recording of a live audience groaning together in disappointment, a falling "ohhh", no music', 2.0, 6),
 'oooh':     ('Sound library recording of a rowdy group of young guys reacting to a brutal roast with one loud long "OOOOOOH!", no music', 2.2, 8),
 'gavelc':   ('Sound library recording of a judge banging a wooden gavel once in a courtroom, loud solid bang with natural room echo, no music', 1.8, 6),
 'smooch':   ('Sound library recording of a woman giving one loud wet kiss, lips smacking, very close microphone, no music', 1.0, 8),
 'violin':   ('Solo violin playing one short slow heartbreaking sad phrase, real recording, close', 2.4, 4),
 'gavel':  (f'A judge strikes a real heavy wooden gavel once on its sound block in a quiet wood-panelled courtroom, solid and loud with a natural short room, {R}', 1.4, 5),
 'floor':  (f'A real heavy wooden mallet dropped on a wooden stage floor, one hard knock and a short tumble, {R}', 1.5, 6),
 'slap':   (f'A person slaps their own forehead hard with an open palm, one real skin slap, {R}', 1.0, 6),
 'steam':  (f'A real industrial steam valve releasing a short violent blast of pressure, {R}', 1.6, 4),
 'watch':  (f'A real mechanical wristwatch ticking, held right against the microphone, steady detailed ticks, {R}', 2.0, 5),
 'kiss':   (f'A real person giving one big loud smacking kiss on a cheek, {R}', 1.0, 8),
 'heart':  (f'A real human heartbeat through a stethoscope, two deep beats, {R}', 1.6, 5),
 'cards':  (f'Real playing cards sprayed out of a hand across a table, a quick natural burst, {R}', 1.0, 5),
 'snap':   (f'A person snaps their fingers once, crisp and loud, {R}', 0.8, 5),
 'cloth':  (f'A jacket sleeve moving as a person raises an arm quickly, {R}', 0.8, 3),
}
def req(path, body):
    for t in range(4):
        try:
            with urllib.request.urlopen(urllib.request.Request(API + path, method='POST', data=json.dumps(body).encode(), headers={'xi-api-key': KEY, 'Content-Type': 'application/json', 'Accept': 'audio/mpeg'}), timeout=180) as r: return r.read()
        except urllib.error.HTTPError as e:
            m = e.read()[:300]
            if e.code == 429 and t < 3: time.sleep(5 + 4 * t); continue
            print('failed', path.split('?')[0], e.code, m, flush=True); return None
def sub():
    try: s = json.load(urllib.request.urlopen(urllib.request.Request(f'{API}/user/subscription', headers={'xi-api-key': KEY}), timeout=30)); return {k: s.get(k) for k in ('character_count', 'character_limit')}
    except Exception as e: return {'error': str(e)[:160]}
def tts(a):
    p, vid, text = a
    if os.path.exists(p): return 0
    d = req(f'/text-to-speech/{vid}?output_format=mp3_44100_128', {'text': text, 'model_id': 'eleven_v4'}) or req(f'/text-to-speech/{vid}?output_format=mp3_44100_128', {'text': text, 'model_id': 'eleven_v3'})
    if d: open(p, 'wb').write(d); return 1
def fx(a):
    p, text, secs = a
    if os.path.exists(p): return 0
    d = req('/sound-generation?output_format=mp3_44100_192', {'text': text, 'duration_seconds': secs, 'prompt_influence': 0.4, 'model_id': 'eleven_text_to_sound_v3'})
    if d: open(p, 'wb').write(d); return 1
if not KEY: sys.exit('no key')
os.makedirs(OUT, exist_ok=True); b = sub(); T = [(f'{OUT}/{v}_{l}_{i}{k}.mp3', vid, t) for v, vid in VOICE.items() for l, ts in LINE.items() for i, t in enumerate(ts) for k in range(3)]; F = [(f'{OUT}/fx_{i}_{k}.mp3', t, s) for i, (t, s, n) in FX.items() for k in range(n)]
est = sum(len(t) for p, _, t in T if not os.path.exists(p)) + sum(40 * s for p, _, s in F if not os.path.exists(p)); print('takes', len(T) + len(F), 'estimated credits', est, b, flush=True)
if est > 12000: sys.exit('over budget')
with ThreadPoolExecutor(3) as ex: n = sum(x or 0 for x in list(ex.map(tts, T)) + list(ex.map(fx, F)))
print('made', n, sub())
