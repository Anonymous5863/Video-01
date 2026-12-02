"""Run the same GPU worker on a Lightning AI Studio, wait, download results, and stop the machine.

usage: python launch.py JOBS.json OUTDIR [--machine T4] [--wait-min 330]
Needs LIGHTNING_API_KEY (and optionally LIGHTNING_USER_ID, LIGHTNING_USERNAME, LIGHTNING_TEAMSPACE).
"""
import os, sys, json, time, argparse, subprocess
from lightning_sdk import Studio, Machine, User

HERE = os.path.dirname(os.path.abspath(__file__))
ap = argparse.ArgumentParser()
ap.add_argument('jobs'); ap.add_argument('out')
ap.add_argument('--machine', default=os.environ.get('LIGHTNING_MACHINE', 'T4'))
ap.add_argument('--wait-min', type=float, default=330)
ap.add_argument('--name', default='kwc-render')
a = ap.parse_args()

repo = os.environ.get('GITHUB_REPOSITORY', 'Anonymous5863/video-01')
sha = os.environ.get('GITHUB_SHA') or subprocess.run('git rev-parse HEAD', shell=True, capture_output=True, text=True).stdout.strip()
jobs = json.load(open(a.jobs))
tpl = open(os.path.join(HERE, '..', 'kaggle', 'kernel_template.py')).read()
code = tpl.replace('__REPO__', repo).replace('__SHA__', sha).replace('__JOBS__', json.dumps(jobs))
open('/tmp/lt_render.py', 'w').write(code)

ts = os.environ.get('LIGHTNING_TEAMSPACE') or None
user = os.environ.get('LIGHTNING_USERNAME') or None
if ts is None:
    u = User(name=user) if user else User()
    tss = u.teamspaces
    print('teamspaces', [t.name for t in tss])
    ts = tss[0].name; user = u.name
s = Studio(name=a.name, teamspace=ts, user=user, create_ok=True)
m = getattr(Machine, a.machine)
print('starting', a.machine, 'in', ts, flush=True)
s.start(m)
try:
    s.upload_file('/tmp/lt_render.py', 'kwc/render.py')
    home = s.run('echo $HOME').strip()
    s.run(f'mkdir -p {home}/kwc/out && rm -f {home}/kwc/out/DONE && cd {home}/kwc && '
          f'(KWC_OUT={home}/kwc/out KWC_TMP={home}/kwc/tmp nohup python3 render.py > out/driver.log 2>&1 &)')
    t0 = time.time()
    while time.time() - t0 < a.wait_min * 60:
        time.sleep(60)
        st = s.run(f'test -f {home}/kwc/out/DONE && cat {home}/kwc/out/DONE || (tail -c 300 {home}/kwc/out/driver.log; tail -n 2 {home}/kwc/out/worker_0.log 2>/dev/null)')
        print(round((time.time() - t0) / 60, 1), 'min |', st.strip()[-300:], flush=True)
        if st.strip().startswith('['): break
    os.makedirs(a.out, exist_ok=True)
    s.run(f'rm -rf {home}/kwc/out/*_frames')
    s.download_folder('kwc/out', a.out)
finally:
    s.stop(); print('studio stopped', flush=True)
