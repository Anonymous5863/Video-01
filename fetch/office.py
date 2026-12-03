"""Fetch CC0 Poly Haven props for a 1970s office set (desk, files, lamp, typewriter, phone, cabinet, books...)."""
import json, os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from fetch import get, save   # reuse the retrying downloader
WANT = ['desk', 'office', 'book', 'lamp', 'cabinet', 'file', 'folder', 'paper', 'typewriter', 'telephone', 'phone', 'clock', 'fan',
        'shelf', 'bookshelf', 'chair', 'ashtray', 'mug', 'cup', 'radio', 'binder', 'drawer', 'stool', 'globe', 'pen', 'notebook', 'safe']
md = json.loads(get('https://api.polyhaven.com/assets?t=models'))
pick = [k for k, v in sorted(md.items(), key=lambda x: -x[1].get('download_count', 0))
        if any(w in (k + ' ' + ' '.join(v.get('tags', [])) + ' ' + ' '.join(v.get('categories', []))).lower() for w in WANT)][:40]
got = {}
for k in pick:
    try:
        f = json.loads(get(f'https://api.polyhaven.com/files/{k}')); g = f['gltf'].get('2k', f['gltf'].get('1k'))['gltf']
        ok = save(g['url'], f'out/office/{k}/{k}.gltf')
        for rel, inc in g.get('include', {}).items(): ok &= save(inc['url'], f'out/office/{k}/{rel}')
        if ok: got[k] = md[k].get('name', k)
    except Exception as e: print('skip', k, e)
for k in ['wood_floor_worn', 'herringbone_parquet', 'painted_plaster_wall', 'beige_wall_001', 'leather_red_02']:
    try:
        f = json.loads(get(f'https://api.polyhaven.com/files/{k}'))
        for m in ('Diffuse', 'nor_gl', 'Rough'):
            if m in f: save(f[m]['2k']['jpg']['url'], f'out/office_tex/{k}/{k}_{m}.jpg')
    except Exception as e: print('tex', k, e)
for k in ['brown_photostudio_02', 'small_empty_room_1', 'office_1', 'empty_warehouse_01']:
    try:
        f = json.loads(get(f'https://api.polyhaven.com/files/{k}')); save(f['hdri']['2k']['hdr']['url'], f'out/office_hdri/{k}.hdr')
    except Exception as e: print('hdri', k, e)
json.dump(got, open('out/office/manifest.json', 'w'), indent=1); print(len(got), 'office models:', list(got.values()))
