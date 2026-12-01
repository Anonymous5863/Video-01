import json,sys,subprocess,os
idx=int(sys.argv[1]); nw=int(sys.argv[2]) if len(sys.argv)>2 else 4
jobs=json.load(open('jobs.json'))[idx]
bins=[[] for _ in range(nw)]; load=[0]*nw
for k,c in sorted(jobs,key=lambda x:-x[1]):
    i=load.index(min(load)); bins[i].append(k); load[i]+=c
env=dict(os.environ,VROOT='.',LP_NUM_THREADS='1',OMP_NUM_THREADS='1',OPENBLAS_NUM_THREADS='1')
ps=[subprocess.Popen(['python3','render_v2.py',','.join(b)],env=env) for b in bins if b]
rc=[p.wait() for p in ps]; print('rc',rc); sys.exit(max(rc) if rc else 0)
