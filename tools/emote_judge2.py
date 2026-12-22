"""CLAP comparison for the undecided sounds"""
import glob, json, numpy as np, librosa, torch
from transformers import ClapModel, ClapProcessor
C = {'kiss':'a person kissing, a loud kiss smack','mwah':'a woman blowing a kiss, mwah','zip':'a zipper','click':'a mouse click','laugh':'a man laughing out loud','guys':'a group of people laughing','ooh':'a crowd of people shouting oooh in reaction','gasp':'a crowd gasping in shock','aww':'a crowd groaning in disappointment','clap':'a single hand clap','slap':'a face slap','gavel':'a judge banging a wooden gavel','sigh':'a man sighing heavily','yawn':'a person yawning','cartoon':'a silly cartoon sound effect','robot':'a robotic synthetic voice','noise':'distorted static noise','music':'music'}
N = 'laion/larger_clap_general'; M = ClapModel.from_pretrained(N).eval(); P = ClapProcessor.from_pretrained(N); v = lambda x: x if torch.is_tensor(x) else getattr(x, 'pooler_output', x[0]); K = list(C)
with torch.no_grad(): te = v(M.get_text_features(**P(text=list(C.values()), return_tensors='pt', padding=True))); te = (te / te.norm(dim=-1, keepdim=True)).numpy()
R = {}
F = [f for g in ('fx_mwah','fx_smack2','fx_peck','fx_smooch','fx_kiss','fx_laughman','fx_laughguys','fx_oooh','fx_gasps','fx_aww','fx_clap','fx_slap','fx_gavelc','fx_gavel_','adam_groan','brian_groan','callum_groan','adam_yawn','brian_yawn','callum_yawn') for f in sorted(glob.glob(f'emote_real/{g}*.mp3'))]
for f in F:
    y, _ = librosa.load(f, sr=48000)
    with torch.no_grad(): e = v(M.get_audio_features(**P.feature_extractor(y, sampling_rate=48000, return_tensors='pt')))
    s = (e / e.norm(dim=-1, keepdim=True)).numpy()[0] @ te.T; R[f.split('/')[-1]] = {k: round(float(a), 2) for k, a in zip(K, s)}
json.dump(R, open('emote_real/clap.json', 'w'), indent=1); print(len(R), 'compared')
