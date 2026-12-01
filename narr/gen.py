import json, sys, os, numpy as np, soundfile as sf, re, time
idx=int(sys.argv[1]); nj=int(sys.argv[2]); takes=int(sys.argv[3])
L=[x for x in json.load(open('lines.json')) if x['i']%nj==idx]
from orpheus_cpp import OrpheusCpp
o=OrpheusCpp(verbose=False,lang='en')
class _M: sr=24000
m=_M()
def synth(text,seed):
    import random; random.seed(seed); np.random.seed(seed)
    sr,s=o.tts(text,options={'voice_id':'dan','temperature':0.6+0.05*(seed%3),'top_p':0.9})
    s=np.asarray(s).astype(np.float32).reshape(-1)
    if np.abs(s).max()>2: s=s/32768.0
    return s
from faster_whisper import WhisperModel
asr=WhisperModel('base.en',device='cpu',compute_type='int8',cpu_threads=4)
import librosa, jiwer
def norm(s): return re.sub(r"[^a-z0-9' ]"," ",s.lower().replace('-',' ')).split()
os.makedirs('out',exist_ok=True); scores={}
for x in L:
    best=None; res=[]
    for k in range(takes):
        w=synth(x['say'],1000*x['i']+k)
        # trim silence
        e=np.abs(w)>0.01; nz=np.where(e)[0]
        if len(nz): w=w[max(0,nz[0]-int(0.05*m.sr)):min(len(w),nz[-1]+int(0.12*m.sr))]
        y=librosa.resample(w,orig_sr=m.sr,target_sr=16000)
        segs,_=asr.transcribe(y,language='en',beam_size=3); hyp=' '.join(s.text for s in segs)
        wer=jiwer.wer(' '.join(norm(x['say'])),' '.join(norm(hyp))) if norm(hyp) else 1.0
        f0,vf,_=librosa.pyin(y,fmin=60,fmax=350,sr=16000,frame_length=1024); v=f0[vf]
        expr=float(np.nanstd(12*np.log2(v/np.nanmedian(v)))) if np.sum(vf)>10 else 0.0
        # longest internal silence (artifact detector)
        fr=librosa.feature.rms(y=y,frame_length=800,hop_length=160)[0]; sil=fr<0.008; run=mx=0
        for s_ in sil: run=run+1 if s_ else 0; mx=max(mx,run)
        gap=mx*0.01; dur=len(w)/m.sr; exp_d=len(x['say'].split())/2.5
        score=-wer*12+min(expr,7)*0.4-max(0,gap-0.9)*3-abs(np.log(dur/exp_d))*1.5
        res.append(dict(k=k,wer=round(wer,3),expr=round(expr,2),gap=round(gap,2),dur=round(dur,2),score=round(score,3),hyp=hyp))
        sf.write(f'out/{x["i"]:03d}_t{k}.wav',w,m.sr)
        if best is None or score>best[0]: best=(score,k)
    scores[x['i']]=dict(best=best[1],takes=res)
    os.replace(f'out/{x["i"]:03d}_t{best[1]}.wav',f'out/{x["i"]:03d}.wav')
    print(x['i'],best,res[best[1]]['hyp'][:60],flush=True)
json.dump(scores,open(f'out/scores_{idx}.json','w'),indent=1)
