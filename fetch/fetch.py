import json, os, re, urllib.request, urllib.parse, time, sys
UA={'User-Agent':'Mozilla/5.0 (documentary asset fetch; contact via repo)'}
def get(u,binary=False):
    for i in range(3):
        try:
            r=urllib.request.urlopen(urllib.request.Request(u,headers=UA),timeout=60).read()
            return r if binary else r.decode('utf-8','replace')
        except Exception as e: err=e; time.sleep(2)
    print('FAIL',u,err); return None
def save(u,path):
    if os.path.exists(path): return True
    b=get(u,True)
    if b: os.makedirs(os.path.dirname(path),exist_ok=True); open(path,'wb').write(b); return True
    return False
def main():
    log={}
    # ---------- Poly Haven textures ----------
    tex=json.loads(get('https://api.polyhaven.com/assets?t=textures'))
    want=['concrete','plaster','rust','corrugated','asphalt','metal_plate','dirty','stained','wall','tiles','painted','cracked','grime','road','pavement','roof']
    picked=[]
    for k,v in sorted(tex.items(),key=lambda x:-x[1].get('download_count',0)):
        nm=(k+' '+' '.join(v.get('tags',[]))+' '+' '.join(v.get('categories',[]))).lower()
        if any(w in nm for w in want) and len(picked)<28: picked.append(k)
    for k in picked:
        f=json.loads(get(f'https://api.polyhaven.com/files/{k}'))
        for mp,key in [('Diffuse','diff'),('nor_gl','nor'),('Rough','rough'),('AO','ao')]:
            try: u=f[mp]['2k']['jpg']['url']
            except Exception: continue
            save(u,f'out/tex/{k}/{key}.jpg')
    log['textures']=picked
    # ---------- HDRIs ----------
    hd=json.loads(get('https://api.polyhaven.com/assets?t=hdris'))
    hw=['sunset','dusk','night','overcast','cloudy','evening','urban','city','rooftop','street','golden']
    hp=[]
    for k,v in sorted(hd.items(),key=lambda x:-x[1].get('download_count',0)):
        nm=(k+' '+' '.join(v.get('tags',[]))+' '+' '.join(v.get('categories',[]))).lower()
        if any(w in nm for w in hw) and len(hp)<12: hp.append(k)
    for k in hp:
        f=json.loads(get(f'https://api.polyhaven.com/files/{k}'))
        try: save(f['hdri']['2k']['hdr']['url'],f'out/hdri/{k}.hdr')
        except Exception as e: print('hdri',k,e)
    log['hdris']={k:hd[k].get('categories',[])+hd[k].get('tags',[]) for k in hp}
    # ---------- Poly Haven models ----------
    md=json.loads(get('https://api.polyhaven.com/assets?t=models'))
    mw=['barrel','crate','pipe','air','conditioner','lamp','bucket','box','chair','table','bicycle','pot','sign','cable','fan','vent','tank','gas','plastic','bottle','trash','bin']
    mp_=[k for k,v in sorted(md.items(),key=lambda x:-x[1].get('download_count',0)) if any(w in (k+' '+' '.join(v.get('tags',[]))).lower() for w in mw)][:24]
    for k in mp_:
        f=json.loads(get(f'https://api.polyhaven.com/files/{k}'))
        try:
            g=f['gltf']['1k']['gltf']; save(g['url'],f'out/models/{k}/{k}.gltf')
            for rel,inc in g.get('include',{}).items(): save(inc['url'],f'out/models/{k}/{rel}')
        except Exception as e: print('model',k,e)
    log['models']=mp_
    # ---------- Scott Buckley (CC BY 4.0) ----------
    sb=['katabasis-i','juggernaut','uprising','nightfall','intervention','the-encounter','emergent','eyes-in-the-void','resonance','the-old-ones','red','march-of-midnight','the-endurance']
    log['scottbuckley']={}
    for s in sb:
        h=get(f'https://www.scottbuckley.com.au/library/{s}/') or ''
        m=re.findall(r'https?://[^"\'\s<>]+\.mp3',h)
        if m: save(m[0],f'out/music/sb_{s}.mp3'); log['scottbuckley'][s]=m[0]
        else: log['scottbuckley'][s]=None
    # ---------- Kevin MacLeod catalog (CC BY 4.0) ----------
    pc=json.loads(get('https://incompetech.com/music/royalty-free/pieces.json') or '[]')
    json.dump(pc,open('out/music/incompetech_pieces.json','w'))
    km=[]
    for p in pc:
        feel=(str(p.get('feel',''))+' '+str(p.get('genre',''))+' '+str(p.get('description',''))).lower()
        if ('dark' in feel or 'suspense' in feel or 'epic' in feel or 'tense' in feel or 'ominous' in feel) and ('cinematic' in feel or 'soundtrack' in feel or 'orchestral' in feel or 'epic' in feel):
            km.append(p)
    km=km[:16]
    for p in km: save('https://incompetech.com/music/royalty-free/mp3-royaltyfree/'+urllib.parse.quote(p['filename']),f"out/music/km_{p['filename']}")
    log['macleod']=[(p['title'],p.get('feel'),p.get('length')) for p in km]
    # ---------- Freesound CC0 SFX (preview mp3s) ----------
    qs=['wrecking ball impact','building demolition collapse','concrete debris falling','jet airplane flyby low','airplane landing approach','heavy rain city','water dripping pipe','fluorescent light hum','crowd riot angry','police siren','ticking clock','cinematic boom','cinematic riser','whoosh transition','wind rooftop','city ambience night','old typewriter','paper document handling','footsteps concrete alley','fire crackling large','helicopter','radio static','machinery factory','gong impact deep']
    log['sfx']={}
    for q in qs:
        u='https://freesound.org/search/?q='+urllib.parse.quote(q)+'&f=license%3A%22Creative+Commons+0%22&s=Downloads+desc'
        h=get(u) or ''
        pv=list(dict.fromkeys(re.findall(r'https://cdn\.freesound\.org/previews/\d+/\d+_\d+-hq\.mp3',h)))[:3]
        log['sfx'][q]=pv
        for i,p in enumerate(pv): save(p,f"out/sfx/{q.replace(' ','_')}_{i}.mp3")
    json.dump(log,open('out/manifest.json','w'),indent=1)
    print(json.dumps({k:(len(v) if hasattr(v,'__len__') else v) for k,v in log.items()}))

if __name__ == '__main__':
    main()
