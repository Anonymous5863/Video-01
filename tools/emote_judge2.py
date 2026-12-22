"""AudioSet tagger (AST): what does a trained listener model hear in each take? Saves the full relevant class scores."""
import glob, json, librosa, torch
from transformers import ASTFeatureExtractor, ASTForAudioClassification
N = 'MIT/ast-finetuned-audioset-10-10-0.4593'; X = ASTFeatureExtractor.from_pretrained(N); M = ASTForAudioClassification.from_pretrained(N).eval(); R = {}
for f in sorted(glob.glob('emote_real/*.mp3')) + sorted(glob.glob('outbid_ref/*.mp3')):
    y, _ = librosa.load(f, sr=16000)
    with torch.no_grad(): p = torch.sigmoid(M(**X(y, sampling_rate=16000, return_tensors='pt')).logits)[0]
    R[f.split('/')[-1]] = {M.config.id2label[int(i)]: round(float(p[i]), 3) for i in p.topk(12).indices}
json.dump(R, open('emote_real/tags.json', 'w'), indent=1); print(len(R), 'tagged')
