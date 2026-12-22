"""Outbid emotes, casting: four original designed voices each perform every emote themselves (voice design previews; nothing is saved to the account).
Output emote_cast/<voice>_<line>_<n>.mp3 plus emote_cast/sfx_<line>_<n>.mp3 (short plain prompts). Needs ELEVENLABS_API_KEY."""
import os, sys, json, time, base64, urllib.request, urllib.error
from concurrent.futures import ThreadPoolExecutor
API = 'https://api.elevenlabs.io/v1'; KEY = os.environ.get('ELEVENLABS_API_KEY', '').strip(); OUT = 'emote_cast'; MAXSPEND = 5000
CAST = {
 'imp':  'A tiny mischievous creature, small and quick. Very high, bright, light, bouncy voice, cheeky and bratty, always up to no good, with fast sharp giggles. Not deep, not gravelly, not growly, not raspy. Lively mobile game mascot performance by a professional voice actor, clean studio quality, dry close microphone.',
 'kid':  'An adult actress voicing a cocky little cartoon troublemaker mascot. High, clear, punchy, bratty and full of attitude, very expressive, crisp short sounds. Not deep, not breathy, not raspy. Lively mobile game mascot performance, clean studio quality, dry close microphone.',
}
BASE = "[smug] You really thought you had it, didn't you? [chuckles] Oh, that is adorable. [shouting] SOLD! [laughs loudly] Ha ha ha ha! Better luck next time, my friend."
LINE = {
 'outbid': '[shouting, gleeful and cocky, high voice] OUTBID! ... [quick, bratty] Outbid! ... [singsong teasing] Out-biiid! ... [shouting, high and excited] OUTBID! ... [smug] Hah! Outbid!',
 'laugh':  '[high cackling laugh, making fun of the loser] Hee hee hee hee! HAA ha ha ha! ... [quick bratty giggle] Hee hee hee hee! ... [laughing hard, high voice] Ah ha ha ha ha! Hee hee! ... Ha ha ha ha!',
 'smug':   '[quick smug giggle] Heh heh! ... [cheeky, sarcastic] Mm-hm! ... [mocking praise, high voice] Niiice! ... [bratty snicker] Hee hee! ... [cheeky] Hm-hm! ... [mocking praise] Oh, wow! ... Heh!',
 'sob':    '[bawling like a spoiled brat, high voice] Waaah! Waah-hah-haaah! ... [high whimpering sobs] Hoo-hoo-hoo! ... [bawling loudly] WAAAAH! ... [sniffling, crying] Hic! Waah-hah-hah!',
 'rage':   '[high furious squeal through clenched teeth, building up] Nnnnnngh! [explodes, high voice] GYAAAAH! ... [furious, throwing a tantrum] Nnnngh! AAAARGH! ... [furious, high voice] Rrrrgh! YAAAAH!',
 'scream': '[high panicked scream] AAAAAH! ... [shocked, high voice] WHAAAT?! ... [high squeaky gasp] HUHH?! ... [panicked, high voice] EEEEK! ... [high panicked scream] WAAAAH! ... [shocked] HUH?!',
 'groan':  '[annoyed, whiny, high voice] Uuugh! ... [embarrassed for you] Oh, nooo! ... [whiny, fed up] Aaaugh! ... [cringing] Yiiikes! ... [annoyed, whiny] Uuugh! ... [disappointed, whiny] Awww, man!',
 'yawn':   '[big squeaky yawn, high voice] Aaaah-haaah! ... [bored, small high yawn] Haaaah! ... [big squeaky yawn] Aaaaaah-haah... ... [bored little yawn, high voice] Aaah-haaah... mm! ... Haaaah!',
 'kiss':   '[big cheeky kiss, high voice] Mmm-WAH! ... [quick playful kiss] Mwah! ... [blowing a kiss, teasing] Mmmwah! ... [cheeky, high voice] MWAH! ... [quick playful kiss] Mwah! ... Mm-wah!',
}
SFX = {'laugh': ('evil king laughing out loud, video game character voice', 2.4), 'sob': ('man bawling and crying loudly, video game character voice', 2.0), 'rage': ('angry warrior roar, video game character voice', 1.6), 'scream': ('man screaming in shock, video game character voice', 1.4), 'groan': ('man groaning in disbelief, video game character voice', 1.6), 'yawn': ('man yawning loudly', 2.0), 'kiss': ('mwah, big kiss', 1.0)}
def call(path, body, accept='application/json'):
    for t in range(5):
        try:
            with urllib.request.urlopen(urllib.request.Request(API + path, method='POST', data=json.dumps(body).encode(), headers={'xi-api-key': KEY, 'Content-Type': 'application/json', 'Accept': accept}), timeout=240) as r: return r.read()
        except urllib.error.HTTPError as e:
            m = e.read()[:400]
            if e.code in (409, 429, 500, 503) and t < 4: time.sleep(6 + 5 * t); continue
            print('failed', path.split('?')[0], e.code, m, flush=True); return None
def used():
    try: return json.load(urllib.request.urlopen(urllib.request.Request(f'{API}/user/subscription', headers={'xi-api-key': KEY}), timeout=30))['character_count']
    except Exception as e: print('sub', str(e)[:100]); return None
def design(desc, text, ref=None):
    b = {'voice_description': desc, 'text': text, 'model_id': 'eleven_ttv_v3'}
    if ref: b.update(reference_audio_base64=ref, prompt_strength=0.5)
    d = call('/text-to-voice/design?output_format=mp3_44100_192', b)
    return [base64.b64decode(p['audio_base_64']) for p in json.loads(d)['previews']] if d else []
if not KEY: sys.exit('no key')
os.makedirs(OUT, exist_ok=True); u0 = used(); print('credits used at start', u0, flush=True)
def base(c):
    p = f'{OUT}/{c}_base_0.mp3'
    if not os.path.exists(p):
        for k, a in enumerate(design(CAST[c], BASE)): open(f'{OUT}/{c}_base_{k}.mp3', 'wb').write(a)
with ThreadPoolExecutor(2) as ex: list(ex.map(base, CAST))
u1 = used(); print('after casting', u1, flush=True)
if u0 is not None and u1 is not None and (u1 - u0) * 9 > MAXSPEND: sys.exit('performances would cost too much, stopping')
def pitch(f):
    import librosa, numpy as np
    y, sr = librosa.load(f, sr=16000); p = librosa.yin(y, fmin=90, fmax=900, sr=sr); e = librosa.feature.rms(y=y)[0]; n = min(len(p), len(e)); return float(np.median(p[:n][e[:n] > e.max() * .15]))
REF = {}
for c in CAST:
    P = sorted((pitch(f'{OUT}/{c}_base_{k}.mp3'), k) for k in range(3) if os.path.exists(f'{OUT}/{c}_base_{k}.mp3')); print(c, 'preview pitch Hz', P, flush=True); REF[c] = P[-1][1] if P else 0      # keep the highest, lightest one
def perf(a):
    c, l = a
    if os.path.exists(f'{OUT}/{c}_{l}_0.mp3') or not os.path.exists(f'{OUT}/{c}_base_0.mp3'): return
    ref = base64.b64encode(open(f'{OUT}/{c}_base_{REF[c]}.mp3', 'rb').read()).decode()
    for k, x in enumerate(design(CAST[c], LINE[l], ref)): open(f'{OUT}/{c}_{l}_{k}.mp3', 'wb').write(x)
with ThreadPoolExecutor(2) as ex: list(ex.map(perf, [(c, l) for c in CAST for l in LINE]))
print('files', len(os.listdir(OUT)), 'credits used at end', used())
