"""Outbid: the game's sound effects and short score cues, generated once with ElevenLabs.

Sound effects (text to sound effects, v3 and v2 models) and music cues (Eleven Music, instrumental) are made in
several takes each; the game picks one per sound by measurement. Output: outbid/sfx2/<id>_<model>_<n>.mp3,
outbid/music/<id>_<n>.mp3, and outbid/sound.json (prompts, credits before and after).
Needs ELEVENLABS_API_KEY (repo secret). Skips any take already made."""
import os, sys, json, urllib.request, urllib.error

API = 'https://api.elevenlabs.io/v1'
KEY = os.environ.get('ELEVENLABS_API_KEY', '').strip()
DRY = 'close-up, dry studio recording, no room, no music'
SFX = {
    'deal':   (f'A single playing card dealt onto a felt card table: a crisp paper flick and a soft landing, {DRY}', 0.7),
    'flip':   (f'A single stiff playing card flipped face up and snapped down onto a felt table, crisp, {DRY}', 0.6),
    'chip':   (f'One clay poker chip set down on a felt table, a single soft click, quiet, {DRY}', 0.5),
    'gavel':  (f'An auctioneer\'s wooden gavel striking a sound block once, a solid tight knock, {DRY}', 0.8),
    'pass':   (f'A soft quick airy swish, like a hand waving something away, subtle, {DRY}', 0.5),
    'tap':    (f'A tiny soft wooden tap, a subtle interface click, very short, {DRY}', 0.5),
    'tick':   (f'A single crisp mechanical stopwatch tick, {DRY}', 0.5),
    'card':   (f'A judge\'s scorecard, a stiff card, slapped face up onto a wooden table, crisp and decisive, {DRY}', 0.6),
    'impact': ('A deep cinematic impact: one heavy low boom with sub bass and a short dark tail, film trailer hit', 2.0),
    'cheer':  ('A boxing arena crowd erupting into a big cheer and applause, then settling, no music, no announcer', 4.0),
    'ooh':    ('A boxing arena crowd reacting together with a tense rising "ooh", short, no music, no announcer', 1.6),
    'glint':  ('A delicate shimmering sparkle, a single soft magical glint, short, high and clean', 1.0),
}
TAIL = 'Instrumental only. Modern film score, recorded orchestra, big low brass and strings. Starts immediately, ends cleanly, no fade-in.'
MUSIC = {
    'bed':  ('Tense underscore in D minor: low staccato strings in a steady pulse, a soft ticking, a low taiko heartbeat, '
             'suspense held level the whole time, no melody, no build, no ending. ' + TAIL.replace(', ends cleanly', ''), 8000),
    'win':  ('A short triumphant sting in D major: strings and French horns rise in one breath into a single big '
             'sustained major chord that rings out. ' + TAIL, 5000),
    'lose': ('A short gentle sting in D minor: soft low strings and a solo cello sigh down to a quiet minor chord. ' + TAIL, 4000),
    'draw': ('A short sting: strings swell to an unresolved suspended chord and hang there, neither happy nor sad. ' + TAIL, 4000),
}


def post(path, body, accept='audio/mpeg'):
    req = urllib.request.Request(f'{API}{path}', method='POST', data=json.dumps(body).encode(),
                                 headers={'xi-api-key': KEY, 'Content-Type': 'application/json', 'Accept': accept})
    with urllib.request.urlopen(req, timeout=300) as r:
        return r.read()


def credits():
    try:
        req = urllib.request.Request(f'{API}/user/subscription', headers={'xi-api-key': KEY})
        s = json.load(urllib.request.urlopen(req, timeout=30))
        return {k: s.get(k) for k in ('tier', 'character_count', 'character_limit', 'next_character_count_reset_unix')}
    except Exception as e:
        return {'error': str(e)[:200]}


def make(path, fn):
    if os.path.exists(path) and os.path.getsize(path) > 1000: return 0
    try:
        data = fn()
        open(path, 'wb').write(data); print('made', path, flush=True); return 1
    except urllib.error.HTTPError as e:
        print('failed', path, e.code, e.read()[:400], flush=True); return 0


def main():
    if not KEY: sys.exit('ELEVENLABS_API_KEY is not set')
    for d in ('outbid/sfx2', 'outbid/music'): os.makedirs(d, exist_ok=True)
    log = {'before': credits(), 'sfx': SFX, 'music': MUSIC}
    made = 0
    for sid, (text, secs) in SFX.items():
        for model, n in (('eleven_text_to_sound_v3', 3), ('eleven_text_to_sound_v2', 2)):
            for k in range(n):
                made += make(f'outbid/sfx2/{sid}_{model[-2:]}_{k}.mp3', lambda: post(
                    '/sound-generation?output_format=mp3_44100_192',
                    {'text': text, 'duration_seconds': secs, 'prompt_influence': 0.6, 'model_id': model}))
    for mid, (text, ms) in MUSIC.items():
        for k in range(3):
            def go():
                for model in ('music_v2', 'music_v1'):
                    try:
                        return post('/music?output_format=mp3_44100_192', {'prompt': text, 'music_length_ms': ms,
                                    'force_instrumental': True, 'model_id': model})
                    except urllib.error.HTTPError as e:
                        if model == 'music_v1': raise
                        print('music_v2 refused, trying music_v1:', e.code, e.read()[:200], flush=True)
            made += make(f'outbid/music/{mid}_{k}.mp3', go)
    log['after'] = credits(); log['made'] = made
    json.dump(log, open('outbid/sound.json', 'w'), indent=1)
    print('takes made:', made, json.dumps({'before': log['before'], 'after': log['after']}))


if __name__ == '__main__':
    main()
