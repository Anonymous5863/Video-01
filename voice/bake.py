import sys, os, numpy as np, soundfile as sf, time
eng=sys.argv[1]; lines=[l.strip() for l in open('bake_lines.txt') if l.strip()]
os.makedirs('out',exist_ok=True); t0=time.time()
def save(name,wav,sr): sf.write(f'out/{eng}_{name}.wav',np.asarray(wav,np.float32),sr)
if eng=='chatterbox':
    import torch; torch.set_num_threads(4)
    from chatterbox.tts import ChatterboxTTS
    m=ChatterboxTTS.from_pretrained(device='cpu')
    for name,kw in [('ex50',dict(exaggeration=0.5,cfg_weight=0.35)),('ex80',dict(exaggeration=0.8,cfg_weight=0.25))]:
        out=[]
        for l in lines: out+= [m.generate(l,**kw).squeeze(0).numpy(), np.zeros(int(m.sr*0.7))]
        save(name,np.concatenate(out),m.sr)
elif eng=='orpheus':
    from orpheus_cpp import OrpheusCpp
    o=OrpheusCpp(verbose=False,lang='en')
    for v in ['leo','dan','zac']:
        out=[]; sr=24000
        for l in lines:
            sr,s=o.tts(l,options={'voice_id':v}); s=np.asarray(s).astype(np.float32).reshape(-1)
            if np.abs(s).max()>2: s=s/32768.0
            out+=[s,np.zeros(int(sr*0.7))]
        save(v,np.concatenate(out),sr)
print(eng,'done',time.time()-t0,flush=True)
# retry 1796166999
