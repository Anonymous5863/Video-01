"""Outbid emotes, casting: four original designed voices each perform every emote themselves (voice design previews; nothing is saved to the account).
Output emote_cast/<voice>_<line>_<n>.mp3 plus emote_cast/sfx_<line>_<n>.mp3 (short plain prompts). Needs ELEVENLABS_API_KEY."""
import os, sys, json, time, base64, urllib.request, urllib.error
from concurrent.futures import ThreadPoolExecutor
API = 'https://api.elevenlabs.io/v1'; KEY = os.environ.get('ELEVENLABS_API_KEY', '').strip(); OUT = 'emote_cast'; MAXSPEND = 8000
CAST = {
 'boss':  'A huge barrel-chested auction house boss in his fifties. Deep, rich, booming voice from the belly. Theatrical, cocky, loves humiliating losers. Big full-throated reactions. Professional video game voice actor, studio quality, dry close microphone.',
 'sly':   'A sly middle-aged con man with a smooth, slightly husky tenor voice. Smug, sneering, quick and wicked, enjoys watching people lose their money. Natural human acting, professional video game voice actor, studio quality, dry close microphone.',
 'brute': 'A very large slow tough guy with an extremely deep gravelly bass voice. Blunt, intimidating, funny because he is so deadpan. Professional video game voice actor, studio quality, dry close microphone.',
 'cool':  'A confident sarcastic guy in his late twenties with a natural clear mid-range voice, the friend who always roasts you. Real, relaxed, very expressive. Professional voice actor, studio quality, dry close microphone.',
}
BASE = "[smug] You really thought you had it, didn't you? [chuckles] Oh, that is adorable. [shouting] SOLD! [laughs loudly] Ha ha ha ha! Better luck next time, my friend."
LINE = {
 'outbid': '[shouting triumphantly] OUTBID! ... [cocky, punchy] OUTBID! ... [smug, savoring it] Ooout-bid. ... [shouting, brash, loud] OUTBIIID! ... [mocking] Outbid. Ha!',
 'laugh':  '[laughing loudly, mocking the loser] HA! Ha ha ha ha! HAAA ha ha ha! ... [laughs even harder] HAAAH ha ha ha ha! ... [mean slow laugh] Heh. Heh. Heh. HAAAA!',
 'smug':   '[smug low chuckle] Heh heh heh. ... [amused through the nose] Hmhmhm. ... [sarcastic, slow] Mm-hmm. ... [mocking praise] Oh, niiice. ... [smug low chuckle] Heh heh. ... Hah.',
 'sob':    '[bawling loudly like a big baby] WAAAAH-hah-hah-haaah! ... [sobbing hard] Huh-huh-huuuh! ... [wailing, heartbroken] Waaaaah! Ooooh-hoo-hoo-hoo! ... [sobbing] Huh-huh-huuuh!',
 'rage':   '[growling through gritted teeth, building up] Grrrrrrrr... [explodes, roaring with rage] RAAAAAAGH! ... [furious growl] Grrrrrrr... [roars] AAAARGH! ... [furious] GRAAAAH!',
 'scream': '[screams in shock] AAAAAAAH! ... [gasps loudly] HUUUH?! ... [panicked scream] WAAAAAH! ... [stunned, loud] WHAAAAT?! ... [screams in shock] AAAAAAAH! ... [gasps] HUH?!',
 'groan':  '[exasperated groan] Uuuuuugh. ... [deeply disappointed] Oh, nooo. ... [long tired groan] Aaaaugh. ... [embarrassed for you] Ooooh boy. ... [exasperated groan] Uuuuuugh.',
 'yawn':   '[yawns very loudly, stretching] Aaaaah-haaaaaaaah... mmm. ... [huge exaggerated bored yawn] Haaaaaaaaaaah... ... [yawning] Aaaaaah-haaaaaah... mm. ... [yawns] Haaaaaaaah...',
 'kiss':   '[big loud exaggerated kiss] Mmmmm-WAH! ... [loud lip smack] MWAH! ... [blows a kiss, teasing] Mmmwah! ... [big loud exaggerated kiss] Mmmmmmmm-WAH! ... [kiss] Mwah!',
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
    if ref: b.update(reference_audio_base64=ref, prompt_strength=0.35)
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
def perf(a):
    c, l = a
    if os.path.exists(f'{OUT}/{c}_{l}_0.mp3') or not os.path.exists(f'{OUT}/{c}_base_0.mp3'): return
    ref = base64.b64encode(open(f'{OUT}/{c}_base_0.mp3', 'rb').read()).decode()
    for k, x in enumerate(design(CAST[c], LINE[l], ref)): open(f'{OUT}/{c}_{l}_{k}.mp3', 'wb').write(x)
with ThreadPoolExecutor(2) as ex: list(ex.map(perf, [(c, l) for c in CAST for l in LINE]))
def fx(a):
    l, k = a; p = f'{OUT}/sfx_{l}_{k}.mp3'
    if os.path.exists(p): return
    d = call('/sound-generation?output_format=mp3_44100_192', {'text': SFX[l][0], 'duration_seconds': SFX[l][1], 'prompt_influence': 0.3, 'model_id': 'eleven_text_to_sound_v3'}, 'audio/mpeg')
    if d: open(p, 'wb').write(d)
with ThreadPoolExecutor(3) as ex: list(ex.map(fx, [(l, k) for l in SFX for k in range(4)]))
print('files', len(os.listdir(OUT)), 'credits used at end', used())
