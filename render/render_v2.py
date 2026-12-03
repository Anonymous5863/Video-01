import sys, os, json, math, time, subprocess, numpy as np
HERE=os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0,HERE)
os.environ.setdefault('VROOT',HERE)
from PIL import Image
from engine import Renderer, NF
import worlds as W, worlds2 as W2, worlds3 as W3, shots as SH, shots_v3 as SV, mg
from shots import merge, dyn, EMPTY_D, ease, smooth

FPS=int(os.environ.get('FPS',30))
GPOST=dict(ssao=float(os.environ.get('SSAO',0.6)),rays=float(os.environ.get('RAYS',0.35)),grain=0.016,ca=0.006)
SS=float(os.environ.get('SS',1.0)); MB=int(os.environ.get('MB',1)); SHUT=float(os.environ.get('SHUT',0.5))
RW,RH=int(1920*SS)//2*2,int(1080*SS)//2*2
import cv2
SPECS=SV.S()
ENC=['-c:v','libx264','-preset','veryfast','-crf','19','-pix_fmt','yuv420p','-g','60']

def ffopen(path):
    return subprocess.Popen(['ffmpeg','-y','-loglevel','error','-f','rawvideo','-pix_fmt','rgb24','-s','1920x1080','-r',str(FPS),'-i','-']+ENC+[path],stdin=subprocess.PIPE)

def card_alpha(tl,cardT):
    return min(1,max(0,(tl-0.4)/0.6))*min(1,max(0,(cardT-tl-0.2)/0.6))

def comp(img,ov,a):
    if ov is None or a<=0: return img
    o=np.asarray(ov,np.float32); al=o[...,3:4]/255*a
    return (img*(1-al)+o[...,:3]*al)

def render_mg(shot,idx,out,first):
    key=shot['key']; start=0.0 if first else shot['start']; end=shot['end']
    f0=round(start*FPS); nfr=round(end*FPS)-f0; dur=end-start
    chap=shot.get('chapter_card'); cardT=3.6 if chap else 0
    ov=SH.ov_chapter(*chap) if chap else None
    PV=os.environ.get('PREVIEW'); ff=None if PV else ffopen(out+'.tmp.mp4'); fn=mg.MG[key]
    for fi in ([int(nfr*0.6)] if PV else prange(nfr)):
        tl=fi/FPS
        img=sum(fn(max(0,tl-cardT+(j-1)*0.25/FPS),max(dur-cardT,1)).astype(np.float32) for j in range(3))/3
        if chap and tl<cardT:
            a=card_alpha(tl,cardT); img*=1-0.75*min(1,(cardT-tl)/1.0); img=comp(img,ov,a)
        if first: img*=min(1,tl/1.2)
        if PV: Image.fromarray(np.clip(img,0,255).astype(np.uint8)).resize((960,540)).save(out.replace('.mp4','.jpg'),quality=85); return
        ff.stdin.write(np.clip(img,0,255).astype(np.uint8).tobytes())
    ff.stdin.close(); ff.wait()
    if ff.returncode==0: os.replace(out+'.tmp.mp4',out)

def ovr(img):
    return img if (RW,RH)==(1920,1080) or img is None else img.resize((RW,RH),Image.LANCZOS)

def set_dyn(R,groups):
    d=dyn(groups)
    for k in EMPTY_D: R.update_group(k,d.get(k,EMPTY_D[k]),True)

def prange(nfr):
    p=os.environ.get('PART')
    if not p: return range(nfr)
    k,n=map(int,p.split('/')); return range(nfr*k//n, nfr*(k+1)//n)

def render_3d(R,ws,shot,idx,out,first,last):
    key=shot['key']; spec=SPECS[key]
    start=0.0 if first else shot['start']; end=shot['end']; dur=end-start
    f0=round(start*FPS); nfr=round(end*FPS)-f0
    mvf=spec['moves'][0]
    E0=SH.get_env(spec['env']); E0.update(spec.get('envx',{})); E0['shadow_center']=(0,0,0)
    if spec.get('alley') or spec['env']=='interior': E0['shadow_radius']=60
    groups,lights=spec['world'](ws)
    R.set_scene(merge(groups,EMPTY_D))
    R.set_overlay(None,0); R.set_overlay(None,1)
    chap=shot.get('chapter_card'); is_title=key=='title'; cardT=3.6 if chap else 0
    if is_title: R.set_overlay(ovr(SH.ov_title(shot['text'])),0)
    elif chap: R.set_overlay(ovr(SH.ov_chapter(*chap)),0)
    st=spec.get('stamp'); ov1=None
    if st: R.set_overlay(ovr(SH.ov_stamp(st[0],st[1])),1); ov1='stamp'
    year_shown=None; rng=np.random.default_rng(idx)
    PV=os.environ.get('PREVIEW'); ff=None if PV else ffopen(out+'.tmp.mp4')
    for fi in ([int(nfr*0.6)] if PV else prange(nfr)):
      acc=None
      for sb in range(MB):
        tg=(f0+fi+((sb+0.5)/MB-0.5)*SHUT)/FPS; tl=max(0.0,tg-start); u=tl/max(dur,1e-6)
        cam=mvf(u); E=dict(E0); post=dict(GPOST); post.update(spec.get('post',{})); dl=[]; dg={}
        if cam.get('tgt') is None:
            s0,s1=spec['plane']; pp,_=SH.plane_at(s0+(s1-s0)*u); cam['tgt']=(pp[0],pp[1]+3,pp[2])
        if 'plane' in spec:
            s0,s1=spec['plane']; s_=s0+(s1-s0)*u; dg=merge(dg,SH.plane_group(s_,tl)); pos,_=SH.plane_at(s_)
            dl.append((tuple(np.array(pos)-[0,5,0]),220,(1,0.95,0.85),35.0))
        if spec.get('roofkids'):
            g=W.G()
            for k,(px,pz) in enumerate([(55,24),(58,30),(66,20),(70,33),(52,34)]):
                ph=tg*1.3+k*1.7
                W.person(g,px+math.sin(ph)*1.5,pz+math.cos(ph*0.7),y=41.2,yaw=ph,col=[(0.7,0.2,0.2),(0.2,0.3,0.6),(0.8,0.8,0.75),(0.3,0.5,0.3),(0.85,0.6,0.2)][k],scale=0.62,pose=math.sin(tg*7+k))
            for k,(kx,kz,kh) in enumerate([(30,-10,75),(90,-30,68),(55,10,62)]):
                g.add('cube',(kx+math.sin(tg*0.8+k)*2,kh+math.sin(tg*1.1+k*2)*1.5,kz),(1.2,1.2,0.05),[(0.9,0.2,0.15),(0.95,0.8,0.2),(0.2,0.5,0.9)][k],0,rot=(0.3,0.785),seed=0.1*k)
            for k in range(4):
                g.add('cube',(58+k*3,42.8,26),(2.6,0.9,0.05),[(0.8,0.8,0.78),(0.3,0.4,0.6),(0.7,0.3,0.3),(0.85,0.85,0.7)][k],0,rot=(0.2,math.sin(tg*2+k)*0.15),seed=0.2+0.1*k)
            dg=merge(dg,g.out())
        if spec.get('impact'):
            k=max(0.0,u-0.38)
            if k>0:
                amp=0.6*math.exp(-k*9)
                cam['eye']=tuple(cam['eye'][i]+amp*math.sin(tg*(37+i*11)) for i in range(3))
                E['dust']=(-104,16,40,min(0.9,k*6)); E['dustcol']=(0.58,0.55,0.5)
        if spec.get('crane'):
            ct=(tl-0.38*dur)+math.asin(0.6)/1.25 if spec.get('impact') else tg
            if spec.get('impact') and u>0.38: ct=math.asin(0.6)/1.25+0.25*(1-math.exp(-(tl-0.38*dur)*3))
            g,ball=W3.crane(ct); dg=merge(dg,g.out())
            dd=min(1.0,max(0.0,(ball[0]+112)/6.0))
            if dd>0: E['dust']=(-106,ball[1],ball[2],0.35*dd); E['dustcol']=(0.55,0.53,0.5)
        rebuild=None
        if spec.get('build'):
            p=ease(min(1,u/0.85)); rebuild=W2.fort_world(walls=1,inside=p,wall_fall=1-p).out()
        elif spec.get('wallfall'):
            p=u; rebuild=W2.fort_world(walls=1,inside=1,wall_fall=min(1,p*1.25)).out()
            E['dust']=(0,0,0,0.5*math.sin(min(p,1)*math.pi))
        elif spec.get('shackgrow'):
            a,b=spec['shackgrow']; p=a+(b-a)*ease(u)
            rebuild=W2.fort_world(walls=0,inside=0.3*(1-p),shacks=p,wall_fall=1.0,people=int(60*p)).out()
        elif spec.get('troops'):
            rebuild=merge(W2.fort_world(walls=1,inside=1,people=20).out(),W2.troops_group(tl).out())
        elif spec.get('grow'):
            a,b,y0,y1=spec['grow']; p=a+(b-a)*ease(u); rebuild=ws.kwc(round(p,3))
            yr=int(round(y0+(y1-y0)*ease(u)))
            if yr!=year_shown: R.set_overlay(ovr(SH.ov_year(yr)),0); year_shown=yr
            post['ovla']=1.0
        elif spec.get('demol'):
            a,b=spec['demol']; p=a+(b-a)*u; rebuild=ws.kwc(1.0,demol=round(p,3))
            E['dust']=(105-210*min(p,1),10,0,0.55); E['dustcol']=(0.55,0.53,0.5)
        if rebuild is not None:
            set_dyn(R,merge(rebuild,dg)); E['shadow_key']=None
        else:
            set_dyn(R,dg)
            if dg: E['shadow_key']=None
        if spec.get('fire'):
            for k,(fx,fz) in enumerate([(-30,20),(15,-10),(40,30),(-60,-25),(70,0),(-10,45)]):
                fl=0.7+0.3*math.sin(tg*13+k*3)+0.2*math.sin(tg*31+k); dl.append(((fx,3,fz),45,(1.0,0.45,0.15),6*fl))
            E['dust']=(0,15,10,0.3); E['dustcol']=(0.25,0.12,0.06)
        if spec.get('police'):
            for k,(px,pz) in enumerate([(-108,30),(-108,-20),(-60,63),(20,63),(80,63),(108,10)]):
                on=math.sin(tg*9+k*1.3)>0; dl.append(((px,2.5,pz),35,(0.2,0.35,1.0) if on else (1.0,0.15,0.1),5.0))
        if spec.get('empty'):
            a,b=spec['empty'] if isinstance(spec['empty'],tuple) else (0.65,0.01)
            E['lit']=b+(a-b)*(1-ease(u))**1.3
        sl=list(lights)
        if spec.get('flicker'): sl=[(p,r,c,i*(0.15 if rng.random()<0.05 else 1.0)) for (p,r,c,i) in sl]
        d2=[(np.linalg.norm(np.array(l[0])-np.array(cam['eye'])),i) for i,l in enumerate(sl+dl)]
        L=[(sl+dl)[i] for _,i in sorted(d2)[:16]]
        fade=1.0
        if first or chap or is_title: fade=min(1.0,tl/1.0)
        if spec.get('fadeout'): fade*=min(1.0,max(0.0,(end-tg)/spec['fadeout']))
        post['fade']=fade
        if is_title: post['ovla']=min(1,max(0,(tl-1.0)/1.5))*min(1,max(0,(end-tg-0.3)/1.0))
        elif chap and tl<cardT:
            post['ovla']=card_alpha(tl,cardT); post['exposure']=post.get('exposure',1.0)*(1-0.75*min(1,max(0,(cardT-tl)/1.0)))
        if ov1=='stamp':
            s0=cardT+0.6; post['ovl2a']=min(1,max(0,(tl-s0)/0.6))*min(1,max(0,(s0+5.0-tl)/0.6))
        buf=R.render(cam,E,t=tg,lights=L,post=post)
        fr=np.frombuffer(buf,np.uint8).reshape(RH,RW,3).astype(np.float32)
        acc=fr if acc is None else acc+fr
      fr=acc/MB
      if (RW,RH)!=(1920,1080): fr=cv2.resize(fr,(1920,1080),interpolation=cv2.INTER_AREA)
      buf=np.clip(fr+0.5,0,255).astype(np.uint8).tobytes()
      if PV: Image.frombytes('RGB',(1920,1080),buf).save(out.replace('.mp4','.jpg'),quality=92); return
      ff.stdin.write(buf)
    ff.stdin.close(); ff.wait()
    if ff.returncode==0: os.replace(out+'.tmp.mp4',out)

def main():
    shots=json.load(open(os.path.join(HERE,'timeline.json')))
    sel=sys.argv[1].split(',') if len(sys.argv)>1 and sys.argv[1]!='all' else None
    outdir=os.environ.get('OUTDIR',os.path.join(HERE,'clips')); os.makedirs(outdir,exist_ok=True)
    R=None; ws=None
    for i,s in enumerate(shots):
        if sel and s['key'] not in sel: continue
        out=f"{outdir}/{i:03d}_{s['key']}.mp4"
        if os.environ.get('PART'): out=out.replace('.mp4',f"_p{os.environ['PART'].split('/')[0]}.mp4")
        if os.path.exists(out) and not os.environ.get('PREVIEW'): continue
        t=time.time()
        if s['key'] in SV.MGKEYS: render_mg(s,i,out,i==0)
        else:
            if R is None:
                R=Renderer(w=RW,h=RH,samples=0); ws=SH.Worlds(R)
            render_3d(R,ws,s,i,out,i==0,i==len(shots)-1)
        print(f"[{i}] {s['key']} {time.time()-t:.0f}s",flush=True)

if __name__=='__main__': main()
