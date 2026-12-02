import json,sys,subprocess,os
idx=int(sys.argv[1]); nw=int(sys.argv[2]) if len(sys.argv)>2 else 4
jobs=json.load(open('jobs.json'))
if idx>=len(jobs) or not jobs[idx]: print('nothing to do'); sys.exit(0)
env=dict(os.environ,VROOT='.',LP_NUM_THREADS='1',OMP_NUM_THREADS='1',OPENBLAS_NUM_THREADS='1')
for k,c in jobs[idx]:
    ps=[subprocess.Popen(['python3','render_v2.py',k],env=dict(env,PART=f'{p}/{nw}')) for p in range(nw)]
    rc=[p.wait() for p in ps]
    sh=json.load(open('timeline.json')); i=[n for n,s in enumerate(sh) if s['key']==k][0]
    parts=[f'clips/{i:03d}_{k}_p{p}.mp4' for p in range(nw)]
    open('/tmp/cc.txt','w').write(''.join(f"file '{os.path.abspath(x)}'\n" for x in parts))
    subprocess.run(['ffmpeg','-y','-loglevel','error','-f','concat','-safe','0','-i','/tmp/cc.txt','-c','copy',f'clips/{i:03d}_{k}.mp4'],check=True)
    for x in parts: os.remove(x)
    print(k,'rc',rc,flush=True)
