"""Fan a job list out over Kaggle GPU kernels, wait, and download results.

usage: python launch.py JOBS.json N_KERNELS OUTDIR [--accel NvidiaTeslaT4] [--wait-min 330] [--collect-only]
Needs KAGGLE_USERNAME plus KAGGLE_KEY or KAGGLE_API_TOKEN in the environment.
"""
import os, sys, json, subprocess, time, argparse, shutil

HERE = os.path.dirname(os.path.abspath(__file__))
ap = argparse.ArgumentParser()
ap.add_argument('jobs'); ap.add_argument('n', type=int); ap.add_argument('out')
ap.add_argument('--accel', default='NvidiaTeslaT4')
ap.add_argument('--queue-min', type=float, default=15)
ap.add_argument('--wait-min', type=float, default=330)
ap.add_argument('--collect-only', action='store_true')
ap.add_argument('--prefix', default='kwc-render')
ap.add_argument('--datasets', default='', help='comma list of dataset names (owner optional) to attach, e.g. kwc-people')
ap.add_argument('--slugs', default='', help='collect these kernel slugs (comma list) instead of the job buckets')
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
if a.slugs:
    slugs = [f'{user}/{x}' for x in a.slugs.split(',')]; buckets = [[{'key': x}] for x in slugs]; a.n = len(slugs)


def k(*args, check=True):
    r = subprocess.run(['kaggle', *args], capture_output=True, text=True)
    print('kaggle', *args[:2], '->', (r.stdout + r.stderr).strip()[-400:], flush=True)
    if check and r.returncode: raise SystemExit(r.returncode)
    return r.stdout + r.stderr


accels = a.accel.split(','); acc_i = {}; pushed_at = {}; waiting = set()
tpl = open(os.path.join(HERE, 'kernel_template.py')).read()
def push(i, b, ai=0):
        d = f'/tmp/kernel_{i}'; shutil.rmtree(d, ignore_errors=True); os.makedirs(d)
        code = tpl.replace('__REPO__', repo).replace('__SHA__', sha).replace('__JOBS__', json.dumps(b))
        open(f'{d}/render.py', 'w').write(code)
        json.dump(dict(id=slugs[i], title=f'{a.prefix}-{i}', code_file='render.py', language='python', kernel_type='script',
                       is_private=True, enable_gpu=True, enable_internet=True, dataset_sources=[x if '/' in x else f'{user}/{x}' for x in a.datasets.split(',') if x], competition_sources=[],
                       kernel_sources=[]), open(f'{d}/kernel-metadata.json', 'w'))
        out = k('kernels', 'push', '-p', d, '--accelerator', accels[ai], check=False)
        acc_i[i] = ai
        if 'error' in out.lower() or 'maximum' in out.lower():
            waiting.add(i); print('  waiting for a free Kaggle GPU slot:', slugs[i], flush=True); return False
        waiting.discard(i); pushed_at[i] = time.time()
        print('pushed', slugs[i], 'on', accels[ai], [j['key'] for j in b], flush=True); return True
if not a.collect_only:                    # clean start: stale queued/running kernels of ours would hold Kaggle's 2 GPU slots
    lst = subprocess.run(['kaggle', 'kernels', 'list', '--mine', '--page-size', '100', '--csv'], capture_output=True, text=True).stdout.splitlines()[1:]
    for row in lst:
        ref = row.split(',')[0]
        if ref.split('/')[-1].startswith('kwc') and ref not in slugs:
            st = k('kernels', 'status', ref, check=False).lower()
            if 'queued' in st or 'running' in st:
                print('freeing slot: deleting stale kernel', ref, flush=True); subprocess.run(['kaggle', 'kernels', 'delete', ref, '-y'], capture_output=True, text=True)
leftover = []
if not a.collect_only:
    for i, b in enumerate(buckets):
        if b: push(i, b, i % len(accels))   # each kernel asks a different GPU pool first: whichever has capacity starts

def publish_status(lines):
    """Live status: force-push a tiny file to branch live-status so progress is visible while jobs run."""
    try:
        d = '/tmp/live'; os.makedirs(d, exist_ok=True)
        open(f'{d}/kaggle.txt', 'w').write(time.strftime('%H:%M:%S UTC\n', time.gmtime()) + '\n'.join(lines) + '\n')
        tok = os.environ.get('GH_PUSH_TOKEN'); repo_url = f'https://x-access-token:{tok}@github.com/{repo}' if tok else None
        if not repo_url: return
        cmds = f"cd {d} && (git init -q 2>/dev/null; git checkout -q -B live-status) && git add kaggle.txt && " \
               f"git -c user.name=bot -c user.email=bot@x commit -qm s --allow-empty && git push -qf {repo_url} live-status"
        subprocess.run(cmds, shell=True, capture_output=True, timeout=60)
    except Exception as e:
        print('status push failed', e)


done = set(); t0 = time.time(); os.makedirs(a.out, exist_ok=True)
active = [i for i, b in enumerate(buckets) if b]
while len(done) < len(active) and time.time() - t0 < a.wait_min * 60:
    time.sleep(60 if not a.collect_only else 0)
    status_lines = []
    for i in active:
        if i in done: continue
        if i in waiting and time.time() - t0 > a.queue_min * 60:
            print(f'  no Kaggle slot for {slugs[i]} after {a.queue_min} min: handing its shots to GitHub', flush=True)
            leftover += buckets[i]; done.add(i); waiting.discard(i); continue
        if i in waiting:
            if not push(i, buckets[i], acc_i.get(i, 0)):
                status_lines.append(f'{slugs[i].split("/")[-1]}: waiting for one of Kaggle\'s 2 GPU slots'); continue
        s = k('kernels', 'status', slugs[i], check=False).lower()
        if '404' in s or 'not found' in s:
            status_lines.append(f'{slugs[i].split("/")[-1]}: starting'); continue
        lg = subprocess.run(['kaggle', 'kernels', 'logs', slugs[i]], capture_output=True, text=True).stdout
        tail = [l for l in lg.splitlines() if 'frame' in l or 'DONE' in l or 'DEVICE' in l or 'rror' in l or 'setup' in l][-3:]
        print(f'  [{slugs[i]}] {round((time.time()-t0)/60,1)} min', *tail, sep='\n    ', flush=True)
        status_lines.append(f'{slugs[i].split("/")[-1]} on {accels[acc_i.get(i, 0)]}: {s.strip().split("status")[-1].strip()} | ' + (tail[-1].strip()[-120:] if tail else ''))
        if 'queued' in s and not a.collect_only and time.time() - pushed_at.get(i, time.time()) > a.queue_min * 60:
            print(f'  {slugs[i]} never started on Kaggle: deleting it and handing its shots to GitHub', flush=True)
            subprocess.run(['kaggle', 'kernels', 'delete', slugs[i], '-y'], capture_output=True, text=True)
            leftover += buckets[i]; done.add(i); continue
        if 'status.error' in s or 'cancel' in s:                       # failed on Kaggle -> GitHub renders it
            leftover += buckets[i]
        if 'complete' in s or 'status.error' in s or 'cancel' in s:
            od = os.path.join(a.out, f'k{i}'); os.makedirs(od, exist_ok=True)
            k('kernels', 'output', slugs[i], '-p', od, check=False)
            done.add(i); print('collected', slugs[i], 'status:', s.strip(), flush=True)
    publish_status(status_lines)
    if a.collect_only: break
for i in active:
    if i not in done: leftover += buckets[i]; subprocess.run(['kaggle', 'kernels', 'delete', slugs[i], '-y'], capture_output=True, text=True)
for j in leftover:                                                   # CPU-friendly settings for the GitHub fallback
    if j.get('mode') in ('map3d', 'bars3d'): j['samples'] = min(j.get('samples', 96), 48)
    elif j.get('mode') not in ('plate', 'char', 'mg'): j['samples'] = min(j.get('samples', 160), 96)
    j['tier'] = 'github'
json.dump(leftover, open('/tmp/kaggle_leftover.json', 'w'))
print('finished', sorted(done), 'of', active, '| handed to GitHub:', [j['key'] for j in leftover])
sys.exit(0)
