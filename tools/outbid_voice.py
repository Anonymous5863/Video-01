"""Outbid: the Judge's ring-announcer lines, generated once with ElevenLabs.

No names are ever spoken, so the lines are fixed: the game plays them, the screen supplies the name.
Each line in each candidate voice, then a transcription check. Output: outbid/voice/<voice>/<line>.mp3 and qa.json.
Needs ELEVENLABS_API_KEY (repo secret). Skips any take already made (cache by text+voice+settings)."""
import os, sys, json, hashlib, urllib.request, urllib.error

API = 'https://api.elevenlabs.io/v1'
KEY = os.environ.get('ELEVENLABS_API_KEY', '').strip()
OUT = 'outbid/voice'
LINES = {
    'cards':  'We go to the scorecards.',
    'seen':   'The judges have seen enough.',
    'six':    'Six judges. One decision.',
    'hear':   "Let's hear from the judges.",
    'unan':   'And the winner, by unanimous decision...',
    'split':  'And the winner, by split decision...',
    'maj':    'And the winner, by majority decision...',
    'draw':   'This one is scored... a draw.',
}
VOICES = {'brian': 'nPczCjzI2devNBz1zQrb', 'adam': 'pNInz6obpgDQGcFmaJgB', 'bill': 'pqHfZKP75CvOlQylNhV4',
          'alice': 'Xb7hH8MSUJpSbSDYk0k2', 'laura': 'FGY2WhTYpPnrIDTdsKH5', 'matilda': 'XrExE9yKIg1WjnnlVkGX'}
# sound effects: three takes each, the game picks by measurement
SFX = {'bell': ('A single boxing ring bell strike, clean bright brass bell, one hit ringing out, arena', 2.5),
       'crowd': ('Arena crowd erupting in a short cheer that swells and fades, warm, distant, no music', 3.0)}
SETTINGS = {'stability': 0.38, 'similarity_boost': 0.8, 'style': 0.55, 'use_speaker_boost': True}
MODEL = 'eleven_multilingual_v2'


def tts(voice_id, text):
    body = json.dumps({'text': text, 'model_id': MODEL, 'voice_settings': SETTINGS}).encode()
    req = urllib.request.Request(f'{API}/text-to-speech/{voice_id}?output_format=mp3_44100_128', method='POST', data=body,
                                 headers={'xi-api-key': KEY, 'Content-Type': 'application/json', 'Accept': 'audio/mpeg'})
    with urllib.request.urlopen(req, timeout=120) as r:
        return r.read()


def sfx(text, secs):
    body = json.dumps({'text': text, 'duration_seconds': secs, 'prompt_influence': 0.5}).encode()
    req = urllib.request.Request(f'{API}/sound-generation?output_format=mp3_44100_128', method='POST', data=body,
                                 headers={'xi-api-key': KEY, 'Content-Type': 'application/json', 'Accept': 'audio/mpeg'})
    with urllib.request.urlopen(req, timeout=120) as r:
        return r.read()


def main():
    if not KEY: sys.exit('ELEVENLABS_API_KEY is not set')
    os.makedirs(OUT, exist_ok=True)
    cache_p = f'{OUT}/cache.json'
    cache = json.load(open(cache_p)) if os.path.exists(cache_p) else {}
    made = 0
    for vname, vid in VOICES.items():
        os.makedirs(f'{OUT}/{vname}', exist_ok=True)
        for lid, text in LINES.items():
            h = hashlib.sha1(json.dumps([vid, text, SETTINGS, MODEL]).encode()).hexdigest()[:12]
            path = f'{OUT}/{vname}/{lid}.mp3'
            if cache.get(path) == h and os.path.exists(path): continue
            try:
                open(path, 'wb').write(tts(vid, text)); cache[path] = h; made += 1; print('made', path, flush=True)
            except urllib.error.HTTPError as e:
                print('failed', path, e.code, e.read()[:300], flush=True)
    os.makedirs('outbid/sfx', exist_ok=True)
    for sid, (text, secs) in SFX.items():
        for take in range(3):
            path = f'outbid/sfx/{sid}_{take}.mp3'
            if os.path.exists(path): continue
            try:
                open(path, 'wb').write(sfx(text, secs)); made += 1; print('made', path, flush=True)
            except urllib.error.HTTPError as e:
                print('failed', path, e.code, e.read()[:300], flush=True)
    json.dump(cache, open(cache_p, 'w'), indent=1)
    print('takes made:', made)
    # check every take says its line
    try:
        from faster_whisper import WhisperModel
        m = WhisperModel('base.en', device='cpu', compute_type='int8'); qa = {}
        for vname in VOICES:
            for lid, text in LINES.items():
                p = f'{OUT}/{vname}/{lid}.mp3'
                if os.path.exists(p):
                    segs, _ = m.transcribe(p, language='en'); qa[f'{vname}/{lid}'] = {'want': text, 'heard': ' '.join(s.text.strip() for s in segs)}
        json.dump(qa, open(f'{OUT}/qa.json', 'w'), indent=1)
    except Exception as e:
        print('qa skipped:', e)


# (sfx takes live beside the voices: outbid/sfx/<id>_<n>.mp3)


if __name__ == '__main__':
    main()
