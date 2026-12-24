"""How natural does each laugh sound to two listening models? AudioSet tags + CLAP comparison."""
import glob, json, librosa, torch
from transformers import ASTFeatureExtractor, ASTForAudioClassification, ClapModel, ClapProcessor
A = 'MIT/ast-finetuned-audioset-10-10-0.4593'; X = ASTFeatureExtractor.from_pretrained(A); M = ASTForAudioClassification.from_pretrained(A).eval()
C = {'real': 'a recording of a real man laughing out loud', 'smug': 'a man laughing mockingly at someone', 'cartoon': 'a silly cartoon character laughing', 'robot': 'a robotic synthetic voice', 'words': 'a man speaking words', 'crowd': 'a crowd of people laughing', 'cough': 'a man coughing or wheezing', 'noise': 'distorted noise'}
N = 'laion/larger_clap_general'; L = ClapModel.from_pretrained(N).eval(); P = ClapProcessor.from_pretrained(N); v = lambda x: x if torch.is_tensor(x) else getattr(x, 'pooler_output', x[0])
with torch.no_grad(): te = v(L.get_text_features(**P(text=list(C.values()), return_tensors='pt', padding=True))); te = te / te.norm(dim=-1, keepdim=True)
R = {}
for f in sorted(glob.glob('emote_laugh/*.mp3')):
    y, _ = librosa.load(f, sr=48000)
    with torch.no_grad():
        p = torch.sigmoid(M(**X(librosa.resample(y, orig_sr=48000, target_sr=16000), sampling_rate=16000, return_tensors='pt')).logits)[0]; e = v(L.get_audio_features(**P.feature_extractor(y, sampling_rate=48000, return_tensors='pt'))); s = (e / e.norm(dim=-1, keepdim=True) @ te.T)[0]
    R[f.split('/')[-1][:-4]] = dict(tags={M.config.id2label[int(i)]: round(float(p[i]), 3) for i in p.topk(7).indices}, clap={k: round(float(x), 2) for k, x in zip(C, s)})
json.dump(R, open('emote_laugh/scores.json', 'w'), indent=1); print(len(R), 'laughs judged')
