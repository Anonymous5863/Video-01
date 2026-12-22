"""Scores every take with CLAP: does it sound like the thing asked for, and is it free of music / speech / noise."""
import glob, json, numpy as np, librosa, torch, importlib.util
from transformers import ClapModel, ClapProcessor
CAP = {'sobb':'a person crying and wailing','yawnb':'a person yawning','groanb':'a person groaning in disappointment','popb':'a mouth pop','slapb':'a loud slap','steam':'a burst of steam','boom':'a deep bass impact','horns':'a trumpet fanfare','kissb':'a loud smooch kiss','riffle':'a deck of cards being riffled','tickb':'a clock ticking loudly','chimeb':'a magical chime sparkle','laugh':'a man laughing in a mean mocking evil way','chuckle':'a man giving a short smug chuckle','gavel':'a wooden gavel hitting a block hard','drop':'a wooden object dropped on the floor','clothhand':'a soft rustle','windup':'a whoosh','stab':'a short brass and drum hit','rasp':'someone blowing a raspberry with their tongue','nyeh':'a cartoon character taunting nyeh nyeh','sob':'a man sobbing and crying','water':'water pouring','growl':'an angry man growling','blow':'a pop and steam hissing','scream':'a man screaming in panic','cards':'playing cards being shuffled','thump':'a dull thud','pop':'a cork pop','ting':'a small bell ting','mmhm':'a man humming mm-hmm in agreement','slap':'a hand slap','groan':'a man groaning in annoyance','tick':'a clock ticking','swish':'cloth swishing','yawn':'a man yawning loudly','kiss':'a loud kiss','heart':'a heartbeat','bubbles':'bubbles popping'}
NEG = ['music playing','static noise and distortion','a woman speaking','silence','a person talking normally']; COM = 'a funny cartoon character voice'
N = 'laion/larger_clap_general'; M = ClapModel.from_pretrained(N).eval(); P = ClapProcessor.from_pretrained(N)
T = list(CAP.values()) + NEG + [COM]
def vec(x): return x if torch.is_tensor(x) else getattr(x, 'pooler_output', x[0])
with torch.no_grad(): te = vec(M.get_text_features(**P(text=T, return_tensors='pt', padding=True)))
te = (te / te.norm(dim=-1, keepdim=True)).numpy(); R = {}
for f in sorted(glob.glob('emote_sfx/*.mp3')):
    y, _ = librosa.load(f, sr=48000); k = f.split('/')[-1].rsplit('_', 1)[0]
    with torch.no_grad():
        i = P.feature_extractor(y, sampling_rate=48000, return_tensors='pt'); e = vec(M.get_audio_features(**i))
    s = (e / e.norm(dim=-1, keepdim=True)).numpy()[0] @ te.T; o = [T[j] for j in np.argsort(-s)[:3]]; q = list(CAP).index(k)
    R[f.split('/')[-1]] = dict(want=round(float(s[q]), 3), neg=round(float(s[len(CAP):len(CAP) + len(NEG)].max()), 3), cartoon=round(float(s[-1]), 3), rank=int((s[:len(CAP)] > s[q]).sum()), top=o)
json.dump(R, open('emote_sfx/scores.json', 'w'), indent=1); print(len(R), 'scored')
