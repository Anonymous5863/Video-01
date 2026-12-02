"""Cut narration lines out of the saved chapter takes, exactly, with no credits.

Whisper finds when every word is spoken; script words are aligned to heard words; each line is cut in the
quietest point of the gap before its first word, then trimmed to speech with short natural handles.
usage: python tools/recut.py videos/<slug>/narr
"""
import json, sys, subprocess, shutil, re, difflib
import numpy as np
from num2words import num2words
SR = 44100
DT = 220 / SR   # analysis step: exactly 220 samples (~5 ms), so frame index * DT is exact time
FF = shutil.which('ffmpeg') or __import__('imageio_ffmpeg').get_ffmpeg_exe()


def rd(f, sr=SR):
    return np.frombuffer(subprocess.run([FF, '-v', 'error', '-i', f, '-f', 'f32le', '-ac', '1', '-ar', str(sr), 'pipe:1'],
                                        capture_output=True, check=True).stdout, np.float32).copy()


def wr(f, a):
    subprocess.run([FF, '-v', 'error', '-y', '-f', 'f32le', '-ar', str(SR), '-ac', '1', '-i', 'pipe:0', '-c:a', 'pcm_s24le', f],
                   input=a.astype(np.float32).tobytes(), check=True)


def toks(s):
    s = s.replace(',', '') if re.search(r'\d,\d', s) else s
    s = re.sub(r'(\d+)', lambda m: ' ' + num2words(int(m.group(1))) + ' ', s.replace('-', ' '))
    return re.sub(r'[^a-z ]', ' ', s.lower().replace('-', ' ')).split()


def env_db(a, hop):
    h = int(round(hop * SR)); n = len(a) // h
    return 20 * np.log10(np.sqrt(np.mean(a[:n * h].reshape(n, h) ** 2, axis=1)) + 1e-7)


def centre(db, q, lo, hi, thr, hop=DT):
    """Put the cut in the middle of the silence it sits in (or the nearest silence, if it landed on sound)."""
    k = int(0.03 / hop); sm = np.convolve(db, np.ones(k) / k, mode='same'); q0 = q
    while q > lo + 1 and q0 - q < int(0.8 / hop) and sm[q] > thr: q -= 1   # landed on sound: step back into silence
    a = q
    while a > lo + 1 and sm[a - 1] <= thr: a -= 1
    b = q
    while b < hi - 1 and sm[b + 1] <= thr: b += 1
    return (a + b) // 2


def main(d):
    from faster_whisper import WhisperModel
    m = WhisperModel('small.en', device='cpu', compute_type='int8')
    T = json.load(open(f'{d}/timings.json')); keys = sorted(T)
    for c in sorted({T[k]['chapter'] for k in keys}):
        ks = [k for k in keys if T[k]['chapter'] == c]
        a = rd(f'{d}/chapter_{c:02d}.mp3')
        segs, _ = m.transcribe(rd(f'{d}/chapter_{c:02d}.mp3', 16000), beam_size=5, language='en', word_timestamps=True)
        heard = []  # (token, start, end) – a heard word may expand to several tokens ("33,000")
        for s in segs:
            for w in s.words:
                for t in toks(w.word): heard.append((t, w.start, w.end))
        script, first = [], []
        for k in ks:
            first.append(len(script)); script += toks(T[k]['text'])
        sm = difflib.SequenceMatcher(a=script, b=[h[0] for h in heard], autojunk=False)
        mp = {}
        for blk in sm.get_matching_blocks():
            for i in range(blk.size): mp[blk.a + i] = blk.b + i
        def start_of(i):  # first heard word at or after script token i
            for j in range(i, len(script)):
                if j in mp: return heard[mp[j]][1], j - i
            return None, None
        def end_before(i):
            for j in range(i - 1, -1, -1):
                if j in mp: return heard[mp[j]][2]
            return 0.0
        db = env_db(a, DT); cuts = [0.0]
        for li in range(1, len(ks)):
            st, miss = start_of(first[li]); en = end_before(first[li])
            if st is None: raise SystemExit(f'cannot place line {ks[li]}')
            nxt_i = len(db) - 1
            for j in range(li + 1, len(ks)):
                s2, _ = start_of(first[j])
                if s2 is not None: nxt_i = int(s2 / DT); break
            lo, hi = int(min(en, st) / DT), int(max(en, st) / DT) + 1
            q = lo + int(np.argmin(db[lo:hi])) if hi > lo else int(st / DT)
            q = centre(db, q, int(cuts[-1] / DT), nxt_i, np.percentile(db, 95) - 35)
            cuts.append(max(cuts[-1] + 0.3, q * DT))
            if miss: print(f'  line {ks[li]}: first {miss} word(s) not recognised, placed by the next one')
        cuts.append(len(a) / SR)
        thr = np.percentile(db, 95) - 35
        for i, k in enumerate(ks):
            seg = a[int(cuts[i] * SR):int(cuts[i + 1] * SR)]
            e = env_db(seg, DT); on = np.where(e > thr)[0]
            if len(on):
                seg = seg[max(0, int((on[0] * DT - 0.10) * SR)):min(len(seg), int((on[-1] * DT + 0.30) * SR))].copy()
            f = int(0.012 * SR)
            if len(seg) > 2 * f: seg[:f] *= np.linspace(0, 1, f); seg[-f:] *= np.linspace(1, 0, f)
            wr(f'{d}/{k}.wav', seg); T[k]['dur'] = round(len(seg) / SR, 3)
        print('chapter', c, ': cut', len(ks), 'lines at', [round(x, 2) for x in cuts[1:-1]])
    json.dump(T, open(f'{d}/timings.json', 'w'), indent=1)


if __name__ == '__main__':
    main(sys.argv[1])
