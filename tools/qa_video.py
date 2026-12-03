"""Frame-level QA of a finished video against its timeline: black frames, frozen picture, flicker, judder.
usage: python tools/qa_video.py VIDEO.mp4 TIMELINE.json"""
import json, sys, subprocess, numpy as np
vid, tl = sys.argv[1], json.load(open(sys.argv[2])); FPS = 30; w, h = 320, 180
cuts = set()
for s in tl['segs']: cuts.add(int(round(s['t0'] * FPS))); cuts.add(int(round(s['t1'] * FPS)))
fade = lambda f: f < 1.3 * FPS or f > (tl['total'] - 3.2) * FPS
sting = [(s['t0'], s['t1']) for s in tl['segs'] if s.get('sting') is not None or s.get('title')]
p = subprocess.Popen(['ffmpeg', '-v', 'error', '-i', vid, '-vf', f'scale={w}:{h}', '-f', 'rawvideo', '-pix_fmt', 'gray', '-'], stdout=subprocess.PIPE)
prev = prev2 = None; f = 0; issues = []; still = 0
while True:
    b = p.stdout.read(w * h)
    if len(b) < w * h: break
    g = np.frombuffer(b, np.uint8).astype(np.float32); m = g.mean()
    near_cut = any(abs(f - c) <= 1 for c in cuts)
    if m < 3 and not fade(f): issues.append((f, 'black frame'))
    if prev is not None and not near_cut:
        d = np.abs(g - prev).mean()
        if d < 0.05: still += 1
        else:
            if still > FPS * 0.6 and not any(a * FPS <= f <= b * FPS for a, b in sting): issues.append((f, f'frozen {still / FPS:.1f}s'))
            still = 0
        jump = abs(m - prev.mean())
        if jump > 6 and prev2 is not None and abs(prev.mean() - prev2.mean()) < 1.5 and not any(abs(f - c) <= 3 for c in cuts):
            issues.append((f, f'flicker: brightness jumps {jump:.1f}'))
        if prev2 is not None:
            d1 = np.abs(prev - prev2).mean(); d2 = d
            if d1 > 1.0 and d2 > 1.0 and (d2 > 3.5 * d1 or d1 > 3.5 * d2) and not any(abs(f - c) <= 3 for c in cuts):
                issues.append((f, f'judder: motion {d1:.1f} -> {d2:.1f}'))
    prev2, prev = prev, g; f += 1
print(f'{f} frames ({f / FPS / 60:.2f} min) checked; {len(issues)} issues')
for fr, msg in issues[:80]: print(f'  {fr // FPS // 60:02d}:{fr / FPS % 60:05.2f}  {msg}')
