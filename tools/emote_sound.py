"""Outbid emotes: sound effect takes, made once with ElevenLabs SFX v3. Output: emote_sfx/<id>_<n>.mp3 + emote_sfx/log.json
Needs ELEVENLABS_API_KEY (repo secret). Skips takes already made. Stops at a credit budget."""
import os, sys, json, urllib.request, urllib.error
from concurrent.futures import ThreadPoolExecutor
API = 'https://api.elevenlabs.io/v1'; KEY = os.environ.get('ELEVENLABS_API_KEY', '').strip(); OUT = 'emote_sfx'; BUDGET = 8000
V = 'voiced by one small cocky cartoon villain with a low raspy gravelly throat'
DRY = 'close-up, dry, punchy mobile game sound, no music, no reverb, no background noise'
# id: (prompt, seconds, takes)
S = {
 'sobb':  (f'A grown man crying like a baby, comically over the top: a high wobbly wail "waaah-hah-hah-haaah" breaking into wet hiccuping sobs, cartoon character, sad and pathetic, not laughing, {DRY}', 2.0, 8),
 'yawnb': (f'A person doing one very big sleepy yawn: a slow deep breath in, a wide open "haaaaaAAAAaahhh" sliding down, ending in a soft little sigh, clean smooth voice, funny cartoon character, {DRY}', 2.4, 8),
 'groanb':(f'A fed-up person letting out one long flat disappointed "ughhhhh" that sinks lower and lower, clean voice, funny cartoon character, {DRY}', 1.6, 6),
 'popb':  ('A finger popped out of a mouth: one loud round hollow "pop", close microphone, dry, no music', 1.0, 5),
 'slapb': ('One loud sharp slap of a bare palm against skin, close microphone, very crisp and meaty, single hit, dry, no music', 1.0, 6),
 'steam': ('A loud burst of hot steam blasting from a train whistle valve, strong and sharp, fading quickly, close, no whistle tone, no music', 1.4, 5),
 'boom':  ('One tight deep punchy kick of sub bass, a single short cinematic hit with a hard attack, no tail, no music', 1.0, 5),
 'horns': ('A short triumphant two-note medieval brass fanfare "ba-DAAH", bold trumpets and low horns with one snare hit, cocky, cartoon game victory, ends clean', 1.4, 6),
 'kissb': (f'One very loud long juicy cartoon smooch: lips squeezed tight with a rising squeaky suction, then a big wet popping smack, {DRY}', 1.2, 6),
 'riffle':('A magician sprays a whole deck of cards from one hand to the other: one loud fast crisp riffle burst, close microphone, dry, no music', 1.0, 5),
 'tickb': ('A loud grandfather clock ticking slowly, three clear wooden tick-tocks, close microphone, dry, no music', 1.6, 4),
 'chimeb':('One warm magical love chime, a soft quick rising sparkle of three notes, cute, short, ends clean', 1.0, 4),
 'laugh':  (f'A mean mocking laugh, {V}: three short tight punches "heh, heh, heh" and then one big loud open-mouthed "HAAAW", {DRY}', 1.5, 9),
 'chuckle':(f'One very short smug nasal chuckle, a single "hmph-heh", {V}, {DRY}', 0.8, 5),
 'gavel':  ('One massive wooden gavel slam on a hardwood block: a tight hard crack with a deep short sub thump under it, one single hit, dry, no ring, no reverb, no music', 1.0, 6),
 'drop':   ('A heavy wooden gavel dropped onto a hard stage floor: one loud woody clunk, then one smaller bounce, then stillness, dry, close, no music', 1.2, 6),
 'clothhand': ('A gloved hand opening and letting go of a wooden handle, one tiny soft release, very short, dry, no music', 0.5, 2),
 'windup': ('A quick heavy wooden mallet swung up through the air: one short thick whoosh rising in pitch, dry, no music', 0.6, 4),
 'stab':   ('One single short punchy stab of low brass and war drum hitting together, bold and cocky, medieval cartoon game, stops dead', 1.0, 5),
 'sob':    (f'Pathetic exaggerated cartoon sobbing, a wobbly whimpering "huu-huu-huuuu" with a wet sniff at the end, {V}, {DRY}', 2.0, 7),
 'water':  ('A steady small stream of water pouring onto wet stone, constant level, close, no birds, no music', 2.0, 3),
 'growl':  (f'Growling through clenched teeth, starts low and swells into fury, "grrrRRRRR", {V}, {DRY}', 1.2, 7),
 'blow':   ('A pressure lid blowing off a boiling pot: one tight hard metallic pop followed at once by a sharp burst of steam hissing out, dry, no music', 1.2, 5),
 'scream': (f'A tiny sharp gasp and then a sudden short panicked comedy scream "WAAAAH!", {V}, {DRY}', 1.4, 7),
 'cards':  ('A whole deck of stiff playing cards springing up and bursting out all at once, fast crisp flutter, dry, no music', 0.8, 4),
 'thump':  ('A soft heavy body squashing down on a table, one short padded thud, dry, no music', 0.5, 3),
 'pop':    ('One clean tight round cork pop, bright and snappy, very short, dry, no music', 0.5, 4),
 'ting':   ('One tiny bright metallic tooth sparkle "ting", clean and high, very short, dry, no music', 0.8, 4),
 'mmhm':   (f'One slow sarcastic self-satisfied "mmm-hmmm", mouth closed, {V}, {DRY}', 1.0, 6),
 'slap':   ('One crisp loud open-hand slap on a forehead, meaty and tight, dry, no reverb, no music', 0.5, 5),
 'groan':  (f'One long tired deeply disappointed groan falling in pitch, "uuuuuugh", {V}, {DRY}', 1.6, 7),
 'tick':   ('Three slow clear ticks of a big mechanical pocket watch, close, dry, no music', 1.2, 4),
 'swish':  ('One quick cloth sleeve swish of an arm lifting, short, dry, no music', 0.5, 3),
 'yawn':   (f'One huge lazy open-mouthed bored yawn, "aaaaAAAAAHHhhh", rising then sinking, {V}, {DRY}', 2.0, 7),
 'kiss':   (f'A big exaggerated cartoon kiss: a short squeezed "mmmm" and then one loud juicy lip smack "MWAH", {DRY}', 1.0, 8),
 'heart':  ('Two soft round deep cartoon heartbeats, "bu-bum", plump and warm, dry, no music', 0.8, 4),
 'bubbles':('A tiny quick cluster of four small bubble pops, light and cute, very short, dry, no music', 0.5, 3),
}
def sub():
    try: s = json.load(urllib.request.urlopen(urllib.request.Request(f'{API}/user/subscription', headers={'xi-api-key': KEY}), timeout=30)); return {k: s.get(k) for k in ('tier', 'character_count', 'character_limit')}
    except Exception as e: return {'error': str(e)[:160]}
def one(a):
    p, text, secs = a
    if os.path.exists(p) and os.path.getsize(p) > 1000: return 0
    body = json.dumps({'text': text, 'duration_seconds': secs, 'prompt_influence': 0.55, 'model_id': 'eleven_text_to_sound_v3'}).encode()
    for t in range(3):
        try:
            with urllib.request.urlopen(urllib.request.Request(f'{API}/sound-generation?output_format=mp3_44100_192', method='POST', data=body, headers={'xi-api-key': KEY, 'Content-Type': 'application/json', 'Accept': 'audio/mpeg'}), timeout=180) as r: d = r.read()
            open(p, 'wb').write(d); return 1
        except urllib.error.HTTPError as e:
            m = e.read()[:300]
            if e.code == 429 and t < 2: import time; time.sleep(6); continue
            print('failed', p, e.code, m, flush=True); return 0
if not KEY: sys.exit('ELEVENLABS_API_KEY is not set')
os.makedirs(OUT, exist_ok=True); b = sub(); jobs = [(f'{OUT}/{i}_{k}.mp3', t, s) for i, (t, s, n) in S.items() for k in range(n)]; cost = sum(40 * s for p, _, s in jobs if not os.path.exists(p)); print('takes', len(jobs), 'estimated credits', cost, b, flush=True)
if cost > BUDGET or (b.get('character_limit') and b['character_limit'] - b['character_count'] < cost): sys.exit('over budget or not enough credits')
with ThreadPoolExecutor(3) as ex: n = sum(x or 0 for x in ex.map(one, jobs))
a = sub(); json.dump({'before': b, 'after': a, 'made': n, 'estimate': cost, 'prompts': S}, open(f'{OUT}/log.json', 'w'), indent=1); print('made', n, a)
