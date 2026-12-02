"""Transcribe every narration line and compare with the script. Flags lines worth a retake."""
import json, sys, re, subprocess, shutil
import numpy as np
from faster_whisper import WhisperModel
from num2words import num2words
slug = sys.argv[1]; d = f'videos/{slug}/narr'; T = json.load(open(f'{d}/timings.json'))
m = WhisperModel('small.en', device='cpu', compute_type='int8')
def norm(s):
    s = re.sub(r'(\d+(?:\.\d+)?)', lambda x: ' ' + num2words(float(x.group(1)) if '.' in x.group(1) else int(x.group(1))) + ' ', s)
    return re.sub(r'[^a-z ]', ' ', s.lower().replace('-', ' ')).split()
def wer(a, b):
    D = list(range(len(b) + 1))
    for i, x in enumerate(a, 1):
        P, D[0] = D[:], i
        for j, y in enumerate(b, 1): D[j] = min(P[j] + 1, D[j - 1] + 1, P[j - 1] + (x != y))
    return D[-1] / max(1, len(a))
bad = []; out = {}
for k in sorted(T):
    ff = shutil.which('ffmpeg') or __import__('imageio_ffmpeg').get_ffmpeg_exe()
    pcm = subprocess.run([ff, '-v', 'error', '-i', f'{d}/{k}.wav', '-f', 'f32le', '-ac', '1', '-ar', '16000', 'pipe:1'], capture_output=True, check=True).stdout
    segs, _ = m.transcribe(np.frombuffer(pcm, np.float32), beam_size=5, language='en')
    heard = ' '.join(s.text for s in segs); w = wer(norm(T[k]['text']), norm(heard))
    out[k] = dict(wer=round(w, 3), heard=heard.strip(), dur=T[k]['dur'])
    if w > 0.12: bad.append(k); print(f'FLAG {k} wer={w:.2f}\n  script: {T[k]["text"]}\n  heard:  {heard.strip()}')
json.dump(out, open(f'{d}/qa.json', 'w'), indent=1)
print(f'QA: {len(T) - len(bad)}/{len(T)} lines clean; flagged: {" ".join(bad) or "none"}')
