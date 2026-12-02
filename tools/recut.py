"""Re-cut narration lines from the saved chapter takes at real silences (no credits).
usage: python tools/recut.py videos/<slug>/narr"""
import json, sys, subprocess, shutil, os
import numpy as np
SR = 44100
FF = shutil.which('ffmpeg') or __import__('imageio_ffmpeg').get_ffmpeg_exe()


def rd(f):
    return np.frombuffer(subprocess.run([FF, '-v', 'error', '-i', f, '-f', 'f32le', '-ac', '1', '-ar', str(SR), 'pipe:1'],
                                        capture_output=True, check=True).stdout, np.float32).copy()


def wr(f, a):
    subprocess.run([FF, '-v', 'error', '-y', '-f', 'f32le', '-ar', str(SR), '-ac', '1', '-i', 'pipe:0', '-c:a', 'pcm_s24le', f],
                   input=a.astype(np.float32).tobytes(), check=True)


def envelope(a, hop=0.01):
    h = int(hop * SR); n = len(a) // h
    e = np.sqrt(np.mean(a[:n * h].reshape(n, h) ** 2, axis=1))
    return 20 * np.log10(e + 1e-7)


def silences(db, thr, min_len=0.12, hop=0.01):
    q = db < thr; out = []; i = 0
    while i < len(q):
        if q[i]:
            j = i
            while j < len(q) and q[j]: j += 1
            if (j - i) * hop >= min_len: out.append((i * hop, j * hop))
            i = j
        else: i += 1
    return out


def recut_chapter(a, durs):
    """durs: rough per-line speech durations, in order. Returns list of line arrays cut at the silences between them."""
    db = envelope(a); thr = np.percentile(db[db > -100], 95) - 32
    sil = silences(db, thr); total = len(a) / SR
    # speech-only time between silences lets us place each boundary in proportion to the old line lengths
    cuts = [0.0]; t = 0.0; budget = sum(durs)
    speech_t = total - sum(e - s for s, e in sil)
    for d in durs[:-1]:
        target = cuts[-1] + d * speech_t / budget + 0.35
        cands = [((s + e) / 2, e - s) for s, e in sil if (s + e) / 2 > cuts[-1] + 0.4]
        best = min(cands, key=lambda c: abs(c[0] - target) / 0.7 - min(c[1], 0.9)) if cands else (target, 0)
        cuts.append(best[0])
    cuts.append(total)
    segs = []
    for i in range(len(durs)):
        s, e = int(cuts[i] * SR), int(cuts[i + 1] * SR); seg = a[s:e]
        sd = envelope(seg); on = np.where(sd > thr)[0]
        if len(on):  # keep 120 ms before the first sound and 300 ms after the last, with 20 ms fades
            s0 = max(0, int((on[0] * 0.01 - 0.12) * SR)); s1 = min(len(seg), int((on[-1] * 0.01 + 0.01 + 0.30) * SR))
            seg = seg[s0:s1].copy()
        f = int(0.02 * SR)
        if len(seg) > 2 * f: seg[:f] *= np.linspace(0, 1, f) ** 2; seg[-f:] *= np.linspace(1, 0, f) ** 2
        segs.append(seg)
    return segs


if __name__ == '__main__':
    d = sys.argv[1]; T = json.load(open(f'{d}/timings.json'))
    keys = sorted(T); chapters = sorted({T[k]['chapter'] for k in keys})
    for c in chapters:
        ks = [k for k in keys if T[k]['chapter'] == c]
        a = rd(f'{d}/chapter_{c:02d}.mp3')
        segs = recut_chapter(a, [T[k]['dur'] for k in ks])
        for k, s in zip(ks, segs):
            wr(f'{d}/{k}.wav', s); T[k]['dur'] = round(len(s) / SR, 3)
        print('chapter', c, len(ks), 'lines recut')
    json.dump(T, open(f'{d}/timings.json', 'w'), indent=1)
