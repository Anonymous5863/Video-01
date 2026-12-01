import sys, torch, torchaudio, os
from chatterbox.tts import ChatterboxTTS
torch.set_num_threads(4)
m=ChatterboxTTS.from_pretrained(device='cpu')
lines=[l.strip() for l in open('lines.txt') if l.strip()]
os.makedirs('out',exist_ok=True)
for name,kw in [('default_calm',dict(exaggeration=0.4,cfg_weight=0.4)),('default_dramatic',dict(exaggeration=0.7,cfg_weight=0.3)),
                ('kokoroprompt_calm',dict(audio_prompt_path='ref_kokoro.wav',exaggeration=0.45,cfg_weight=0.4))]:
    wavs=[]
    for l in lines:
        w=m.generate(l,**kw); wavs+= [w, torch.zeros(1,int(m.sr*0.6))]
    torchaudio.save(f'out/{name}.wav',torch.cat(wavs,1),m.sr); print('done',name,flush=True)
