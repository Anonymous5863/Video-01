"""Add grimy, high-character CC0 wall/floor textures from Poly Haven to the shared asset pack (out/tex/<name>/{diff,nor,rough,ao}.jpg)."""
import json, os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from fetch import get, save
WANT = ['dirty', 'stained', 'damaged', 'old', 'worn', 'grimy', 'peeling', 'weathered', 'rust', 'rusty', 'corrugated', 'tiles', 'tile', 'graffiti', 'cracked']
CATS = ('wall', 'concrete', 'plaster', 'brick', 'metal', 'floor', 'tiles')
md = json.loads(get('https://api.polyhaven.com/assets?t=textures'))
cands = [(k, v) for k, v in md.items() if any(c in ' '.join(v.get('categories', [])).lower() for c in CATS)
         and any(w in (k + ' ' + ' '.join(v.get('tags', []))).lower() for w in WANT)]
cands.sort(key=lambda kv: -kv[1].get('download_count', 0))
have = set(os.listdir('out/tex')) if os.path.isdir('out/tex') else set(); got = []
for k, v in cands[:45]:
    if k in have: continue
    try:
        f = json.loads(get(f'https://api.polyhaven.com/files/{k}'))
        ok = True
        for src, dst in (('Diffuse', 'diff'), ('nor_gl', 'nor'), ('Rough', 'rough'), ('AO', 'ao')):
            if src in f: ok &= save(f[src]['2k']['jpg']['url'], f'out/tex/{k}/{dst}.jpg')
        if ok: got.append(k)
    except Exception as e: print('skip', k, e)
print(len(got), 'new textures:', got)
