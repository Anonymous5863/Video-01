"""Fetch CC0 MakeHuman asset packs (skins incl. Asian male, suits/shirts/pants/shoes, hair, brows, lashes, poses).
Everything here is CC0, so it can live on a public branch."""
import os, re, sys, zipfile, io, json
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from fetch import get
BASE = 'https://static.makehumancommunity.org/assets/assetpacks/'
PACKS = ['makehuman_system_assets', 'skins02', 'skins01', 'suits01', 'suits02', 'suits03', 'suits04', 'suits05',
         'shirts01', 'shirts02', 'shirts03', 'pants01', 'shoes01', 'shoes02', 'hair01', 'hair02', 'hair03',
         'eyebrows01', 'eyelashes01', 'system_hair_materials01', 'system_hair_materials02', 'system_eye_materials01',
         'system_clothes_materials01', 'clothes_materials01', 'poses01', 'cheek01', 'nose01', 'ears01']
got = {}
for p in PACKS:
    h = get(BASE + p + '.html') or ''
    links = sorted(set(re.findall(r'href="([^"]+\.zip)"', h)))
    print(p, links)
    for l in links:
        u = l if l.startswith('http') else BASE + l
        b = get(u, True)
        if not b and 'files.' in u: b = get(u.replace('http://files.', 'http://files2.').replace('https://files.', 'http://files2.'), True)
        if not b: continue
        print('  got', u, len(b) // 1_000_000, 'MB')
        try: zipfile.ZipFile(io.BytesIO(b)).extractall('out/human/packs'); got[p] = u
        except Exception as e: print('  bad zip', e)
os.makedirs('out/human', exist_ok=True); json.dump(got, open('out/human/packs.json', 'w'), indent=1)
print(len(got), 'packs')
