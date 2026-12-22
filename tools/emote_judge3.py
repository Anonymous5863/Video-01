"""Cuts every casting file into its separate performances and tags each one with AudioSet classes."""
import glob, json, librosa, numpy as np, torch
from transformers import ASTFeatureExtractor, ASTForAudioClassification
N = 'MIT/ast-finetuned-audioset-10-10-0.4593'; X = ASTFeatureExtractor.from_pretrained(N); M = ASTForAudioClassification.from_pretrained(N).eval(); R = {}
for f in sorted(glob.glob('emote_cast/*.mp3')):
    if '_base_' in f or not f.split('/')[-1].startswith(('imp_', 'kid_')): continue
    y, _ = librosa.load(f, sr=16000); e = np.sqrt(np.convolve(y * y, np.ones(480) / 480, 'same'))[::160]; m = e > e.max() * .045; ed = np.flatnonzero(np.diff(np.r_[0, m.astype(int), 0])); S = []
    for a, b in zip(ed[::2], ed[1::2]):
        if S and a - S[-1][1] < 30: S[-1][1] = b
        elif b - a > 6: S.append([a, b])
    for a, b in S:
        if b - a < 18: continue
        z = y[max(0, a - 4) * 160:(b + 10) * 160]
        with torch.no_grad(): p = torch.sigmoid(M(**X(z, sampling_rate=16000, return_tensors='pt')).logits)[0]
        R.setdefault(f.split('/')[-1], []).append(dict(a=round(float(a) * .01, 2), b=round(float(b) * .01, 2), tags={M.config.id2label[int(i)]: round(float(p[i]), 3) for i in p.topk(8).indices}))
json.dump(R, open('emote_cast/segments_small.json', 'w'), indent=1); print(len(R), 'files', sum(map(len, R.values())), 'performances')
