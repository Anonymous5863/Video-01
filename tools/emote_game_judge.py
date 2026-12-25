"""Compare takes with how real game voice lines sound. AudioSet tags + CLAP. Reference recordings are only measured on the runner, never saved or reused."""
import glob, json, os, sys, librosa, torch, numpy as np
from transformers import ASTFeatureExtractor, ASTForAudioClassification, ClapModel, ClapProcessor
A = 'MIT/ast-finetuned-audioset-10-10-0.4593'; X = ASTFeatureExtractor.from_pretrained(A); M = ASTForAudioClassification.from_pretrained(A).eval()
C = {'game': 'a video game character laughing', 'mock': 'a person laughing mockingly', 'words': 'a person speaking words', 'robot': 'a robotic synthetic voice', 'cough': 'a man coughing or wheezing', 'cry': 'a person crying loudly', 'rage': 'an angry character roaring', 'scream': 'a character screaming in shock', 'gasp': 'a person gasping in surprise', 'yawn': 'a person yawning', 'smug': 'a smug character chuckling', 'groan': 'a character groaning in disappointment', 'kiss': 'a loud kiss', 'fakecry': 'a man fake crying dramatically, boo hoo', 'wail': 'a man bawling and wailing', 'tsk': 'a person tutting, tsk tsk tsk', 'snore': 'a man snoring', 'laughing': 'a person laughing', 'crickets': 'crickets chirping at night', 'slap': 'a loud slap on skin', 'boom': 'a deep bass boom', 'ahem': 'a man clearing his throat', 'drumf': 'fingers tapping on a table', 'music': 'elevator music', 'scratch': 'a record scratch', 'bruh': 'a man saying bruh', 'sigh': 'a person sighing', 'moan': 'a man moaning'}
N = 'laion/larger_clap_general'; L = ClapModel.from_pretrained(N).eval(); P = ClapProcessor.from_pretrained(N); v = lambda x: x if torch.is_tensor(x) else getattr(x, 'pooler_output', x[0])
with torch.no_grad(): te = v(L.get_text_features(**P(text=list(C.values()), return_tensors='pt', padding=True))); te = (te / te.norm(dim=-1, keepdim=True)).numpy()
OUTF = sys.argv[1]; PATS = sys.argv[2:]; F = sorted(sum((glob.glob(p) for p in PATS), [])); H = sorted(glob.glob('/tmp/hw/share/hedgewars/Data/Sounds/voices/*/Laugh.ogg')); ALL = F + H; E = {}; T = {}
for i in range(0, len(ALL), 8):
    b = ALL[i:i + 8]; ys = [librosa.load(f, sr=48000)[0] for f in b]
    with torch.no_grad():
        p = torch.sigmoid(M(**X([librosa.resample(y, orig_sr=48000, target_sr=16000) for y in ys], sampling_rate=16000, return_tensors='pt')).logits)
        e = v(L.get_audio_features(**P.feature_extractor(ys, sampling_rate=48000, return_tensors='pt'))); e = (e / e.norm(dim=-1, keepdim=True)).numpy()
    for f, q, z in zip(b, p, e): T[f] = {M.config.id2label[int(k)]: round(float(q[k]), 3) for k in q.topk(6).indices}; E[f] = z
R = {}
for f in ALL:
    o = [h for h in H if h != f and not ('Default/' in h and 'Classic/' in f) and not ('Classic/' in h and 'Default/' in f)]; s = sorted((float(E[f] @ E[h]) for h in o), reverse=True)
    n = 'REF_' + f.split('/')[-2] if f in H else os.path.basename(f).rsplit('.', 1)[0]
    if f not in H and 'emote_game/' not in f and 'emote_in/' not in f: n = f.split('/')[0] + ':' + n
    R[n] = dict(ref=round(float(np.mean(s[:5])), 3) if s else 0, tags=T[f], clap={k: round(float(x), 2) for k, x in zip(C, E[f] @ te.T)})
json.dump(R, open(OUTF, 'w')); print(len(R), 'judged,', len(H), 'references')
