"""Split a job list across the GPU services that are switched on, weighted by their speed.
usage: python split.py run.json "kaggle,lightning" SERVICE OUT.json"""
import json, sys
cfg = json.load(open(sys.argv[1])); on = [s for s in sys.argv[2].split(',') if s]; me = sys.argv[3]
jobs = json.load(open(cfg['jobs']))
pinned = [j for j in jobs if j.get('tier') in on]
jobs = [j for j in jobs if not j.get('tier') or (j.get('tier') not in on and cfg.get('fallback'))]
cost = lambda j: j.get('dur', 4) * j.get('fps', 30) * j['res'][0] * j['res'][1] * j.get('samples', 128) if 'res' in j else 1
w = {s: cfg['weights'].get(s, 1.0) for s in on}; load = {s: 0.0 for s in on}; out = {s: [] for s in on}
if cfg.get('roundrobin'):
    for i, j in enumerate(jobs): out[on[i % len(on)]].append(j)
else:
  for j in sorted(jobs, key=cost, reverse=True):
      s = min(on, key=lambda s: (load[s] + cost(j)) / w[s]); out[s].append(j); load[s] += cost(j)
out.setdefault(me, []); out[me] = [j for j in pinned if j['tier'] == me] + out[me]
json.dump(out.get(me, []), open(sys.argv[4], 'w'))
print(me, [j['key'] for j in out.get(me, [])])
