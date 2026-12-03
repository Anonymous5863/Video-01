"""Work-stealing tile queue shared by every farm machine, using git refs as atomic locks.

Why: a fixed "machine k renders strip k" split makes the whole batch wait for its slowest strip (a sky strip is nearly
free, a strip through a lit, rainy alley is 20x heavier). Here the work is cut into many small tiles and every machine
*claims* tiles as it goes. A claim is `git push <unique commit>:refs/q/<run>/<tile>`: creating a ref that another
machine already created is rejected by GitHub, so exactly one machine wins each tile, with no server of our own.
Fast machines simply claim more; everyone finishes within about one tile of each other.

Locality: tiles are grouped by scene geometry, and machines walk the groups in the same order, so each machine still
builds each world once. Inside a group a machine first takes its own lane (tiles i = k, k+W, ...), which never
collides, then steals whatever is still unclaimed (one ls-remote lists every claim, so failed pushes are rare).
"""
import json, math, os, subprocess, time

EMPTY_TREE = '4b825dc642cb6eb9a060e54bf8d69288fbee4904'


def _git(*a, check=True, cwd=None):
    return subprocess.run(['git', *a], capture_output=True, text=True, check=check, cwd=cwd)


class Queue:
    def __init__(self, run, worker, cwd=None):
        self.run, self.worker, self.won, self.lost, self.cwd = run, worker, 0, 0, cwd
        self.prefix = f'refs/q/{run}/'

    def claimed(self):
        r = _git('ls-remote', 'origin', self.prefix + '*', check=False, cwd=self.cwd)
        return {l.split('\t')[1][len(self.prefix):] for l in r.stdout.splitlines() if '\t' in l}

    def claim(self, name):
        sha = _git('commit-tree', EMPTY_TREE, '-m', f'{self.worker} {name} {time.time()}', cwd=self.cwd).stdout.strip()
        for attempt in range(3):
            r = _git('push', '-q', 'origin', f'{sha}:{self.prefix}{name}', check=False, cwd=self.cwd)
            if r.returncode == 0: self.won += 1; return True
            err = (r.stderr or '').lower()
            if 'rejected' in err or 'already exists' in err or 'fetch first' in err or 'non-fast-forward' in err:
                self.lost += 1; return False
            time.sleep(1.5 * (attempt + 1))                     # network hiccup: retry
        return False

    def iterate(self, groups, k, W):
        """groups: list of lists of tile names (one list per geometry group). Yields tile names this machine won."""
        for g in groups:
            for name in g[k::W]:                                 # own lane first: no contention
                if self.claim(name): yield name
            while True:                                          # then steal what is left in this group
                left = [n for n in g if n not in self.claimed()]
                if not left: break
                left = left[(k * 7) % len(left):] + left[:(k * 7) % len(left)]   # spread stealers over the remainder
                got = False
                for name in left[:3]:
                    if self.claim(name): got = True; yield name; break
                if not got and len(left) <= 3: break


def plan(jobs, W, geo_keys, frames_per_tile=15, plate_tiles=16, heal_rows=200):
    """Tiles grouped by geometry. Plates -> `plate_tiles` strips (big enough that rendering, not scene sync, dominates);
    plates with `heal` -> only their missing row ranges; animations -> chunks of ~15 frames."""
    def geo(j): return tuple(json.dumps(j.get(x), sort_keys=True) for x in geo_keys)
    groups = {}
    for ji, j in enumerate(jobs):
        if j.get('mode') == 'mg': continue
        if j.get('mode') == 'char':
            T = j.get('tiles', 8); groups.setdefault(('char', j['key']), []).extend(f'{ji}.c.{st}.{k}.{T}' for st in ('neutral', 'red') for k in range(T)); continue
        if j.get('mode') == 'plate' and j.get('heal') is not None:
            names = []
            for a, b in j['heal']:
                for r in range(a, b, heal_rows): names.append(f'{ji}.h.{r}.{min(b, r + heal_rows)}')
        elif j.get('mode') == 'plate':
            N = j.get('tiles', plate_tiles); names = [f'{ji}.{i}.{N}' for i in range(N)]
        else:
            N = max(1, math.ceil(round(j.get('dur', 4.0) * j.get('fps', 30)) / frames_per_tile)); names = [f'{ji}.{i}.{N}' for i in range(N)]
        # priority lanes: jobs with a lower 'prio' (e.g. the shots of the next preview) form their own group(s) that every
        # machine drains first, so they finish -- and can be stitched and published -- long before the rest of the batch
        groups.setdefault((j.get('prio', 9),) + geo(j), []).extend(names)
    return [groups[g] for g in sorted(groups, key=lambda g: (g[0], json.dumps(g[1:])))]


def cleanup(run):
    refs = [l.split('\t')[1] for l in _git('ls-remote', 'origin', f'refs/q/{run}/*', check=False).stdout.splitlines() if '\t' in l]
    for i in range(0, len(refs), 400): _git('push', '-q', 'origin', *[':' + r for r in refs[i:i + 400]], check=False)
    return len(refs)
