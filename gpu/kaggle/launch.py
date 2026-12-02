"""Fan a job list out over Kaggle GPU kernels, wait, and download results.

usage: python launch.py JOBS.json N_KERNELS OUTDIR [--accel NvidiaTeslaT4] [--wait-min 330] [--collect-only]
Needs KAGGLE_USERNAME plus KAGGLE_KEY or KAGGLE_API_TOKEN in the environment.
"""
import os, sys, json, subprocess, time, argparse, shutil

HERE = os.path.dirname(os.path.abspath(__file__))
ap = argparse.ArgumentParser()
ap.add_argument('jobs'); ap.add_argument('n', type=int); ap.add_argument('out')
ap.add_argument('--accel', default='NvidiaTeslaT4,NvidiaTeslaP100,NvidiaL4X1')
ap.add_argument('--queue-min', type=float, default=12)
ap.add_argument('--wait-min', type=float, default=330)
ap.add_argument('--collect-only', action='store_true')
ap.add_argument('--prefix', default='kwc-render')
a = ap.parse_args()
user = os.environ['KAGGLE_USERNAME']
repo = os.environ.get('GITHUB_REPOSITORY', 'Anonymous5863/video-01')
sha = os.environ.get('GITHUB_SHA') or subprocess.run('git rev-parse HEAD', shell=True, capture_output=True, text=True).stdout.strip()
jobs = json.load(open(a.jobs))
# balance by estimated cost (frames x pixels x samples), longest first
cost = lambda j: j.get('dur', 4) * j.get('fps', 30) * j.get('res', [1920, 1080])[0] * j.get('res', [1920, 1080])[1] * j.get('samples', 128)
buckets = [[] for _ in range(a.n)]; load = [0.0] * a.n
for j in sorted(jobs, key=cost, reverse=True):
    i = load.index(min(load)); buckets[i].append(j); load[i] += cost(j)
slugs = [f'{user}/{a.prefix}-{i}' for i in range(a.n)]


def k(*args, check=True):
    r = subprocess.run(['kaggle', *args], capture_output=True, text=True)
    print('kaggle', *args[:2], '->', (r.stdout + r.stderr).strip()[-400:], flush=True)
    if check and r.returncode: raise SystemExit(r.returncode)
    return r.stdout + r.stderr


accels = a.accel.split(','); acc_i = {}; pushed_at = {}
tpl = open(os.path.join(HERE, 'kernel_template.py')).read()
def push(i, b, ai=0):
        d = f'/tmp/kernel_{i}'; shutil.rmtree(d, ignore_errors=True); os.makedirs(d)
        code = tpl.replace('__REPO__', repo).replace('__SHA__', sha).replace('__JOBS__', json.dumps(b))
        open(f'{d}/render.py', 'w').write(code)
        json.dump(dict(id=slugs[i], title=f'{a.prefix}-{i}', code_file='render.py', language='python', kernel_type='script',
                       is_private=True, enable_gpu=True, enable_internet=True, dataset_sources=[], competition_sources=[],
                       kernel_sources=[]), open(f'{d}/kernel-metadata.json', 'w'))
        k('kernels', 'push', '-p', d, '--accelerator', accels[ai])
        acc_i[i] = ai; pushed_at[i] = time.time()
        print('pushed', slugs[i], 'on', accels[ai], [j['key'] for j in b], flush=True)
if not a.collect_only:
    for i, b in enumerate(buckets):
        if b: push(i, b, i % len(accels))   # each kernel asks a different GPU pool first: whichever has capacity starts

done = set(); t0 = time.time(); os.makedirs(a.out, exist_ok=True)
active = [i for i, b in enumerate(buckets) if b]
while len(done) < len(active) and time.time() - t0 < a.wait_min * 60:
    time.sleep(60 if not a.collect_only else 0)
    for i in active:
        if i in done: continue
        s = k('kernels', 'status', slugs[i], check=False).lower()
        lg = subprocess.run(['kaggle', 'kernels', 'logs', slugs[i]], capture_output=True, text=True).stdout
        tail = [l for l in lg.splitlines() if 'frame' in l or 'DONE' in l or 'DEVICE' in l or 'rror' in l or 'setup' in l][-3:]
        print(f'  [{slugs[i]}] {round((time.time()-t0)/60,1)} min', *tail, sep='\n    ', flush=True)
        if 'queued' in s and not a.collect_only and time.time() - pushed_at.get(i, time.time()) > a.queue_min * 60:
            nxt = (acc_i.get(i, 0) + 1) % len(accels)
            print(f'  {slugs[i]} still queued on {accels[acc_i[i]]}: trying {accels[nxt]}', flush=True); push(i, buckets[i], nxt); continue
        if 'complete' in s or 'error' in s or 'cancel' in s:
            od = os.path.join(a.out, f'k{i}'); os.makedirs(od, exist_ok=True)
            k('kernels', 'output', slugs[i], '-p', od, check=False)
            done.add(i); print('collected', slugs[i], 'status:', s.strip(), flush=True)
    if a.collect_only: break
print('finished', sorted(done), 'of', active)
sys.exit(0 if len(done) == len(active) else 3)
