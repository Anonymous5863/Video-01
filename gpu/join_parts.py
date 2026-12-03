"""Losslessly join <key>.pNNN.mp4 slices (from frame-split rendering) into <key>.mp4."""
import glob, os, re, subprocess, sys, collections
root = sys.argv[1]; groups = collections.defaultdict(list)
for f in glob.glob(os.path.join(root, '**', '*.p[0-9][0-9][0-9].mp4'), recursive=True):
    groups[re.sub(r'\.p\d{3}\.mp4$', '', os.path.basename(f))].append(f)
for key, fs in groups.items():
    fs.sort(key=lambda f: int(re.search(r'\.p(\d{3})\.mp4$', f).group(1)))
    idx = [int(re.search(r'\.p(\d{3})\.mp4$', f).group(1)) for f in fs]
    gaps = sorted(set(range(max(idx) + 1)) - set(idx))
    if gaps: print('WARNING', key, 'missing slices', gaps, flush=True)
    lst = f'/tmp/{key}.txt'; open(lst, 'w').write(''.join(f"file '{os.path.abspath(f)}'\n" for f in fs))
    out = os.path.join(root, key + '.mp4')
    subprocess.run(['ffmpeg', '-v', 'error', '-y', '-f', 'concat', '-safe', '0', '-i', lst, '-c', 'copy', out], check=True)
    for f in fs: os.remove(f)
    print('joined', key, len(fs), 'slices')
