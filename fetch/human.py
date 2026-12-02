"""Fetch CC0 MakeHuman assets (base mesh/targets come from GitHub; skins, eyes, brows, hair, clothes from the CC0 asset packs).
Everything here is CC0, so it can live on a public branch."""
import os, re, sys, zipfile, io, json
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from fetch import get
ROOTS = ['http://files.makehumancommunity.org/asset_packs/', 'http://download.tuxfamily.org/makehuman/asset_packs/',
         'http://files.makehumancommunity.org/']
WANT = re.compile(r'(system_assets|skin|hair|eyebrow|eyelash|eyes|cloth|suit|shirt|shoe|male|asian|teeth|tongue|proxy)', re.I)
seen, zips, listing = set(), [], []
def crawl(u, depth):
    if u in seen or depth > 3: return
    seen.add(u); h = get(u)
    if not h: return
    for l in re.findall(r'href="([^"?#]+)"', h):
        if l.startswith(('..', '/', 'http')) and not l.startswith(u): continue
        v = u + l if not l.startswith('http') else l
        if v.endswith('/'): crawl(v, depth + 1)
        elif v.lower().endswith('.zip'):
            listing.append(v)
            if WANT.search(v) and 'cc0' in v.lower() or 'system_assets' in v.lower(): zips.append(v)
for r in ROOTS:
    crawl(r, 0)
    if listing: break
print('\n'.join(listing)); os.makedirs('out/human/zips', exist_ok=True)
json.dump(listing, open('out/human/listing.json', 'w'), indent=1)
for z in zips:
    b = get(z, True)
    if not b: continue
    print('got', z, len(b) // 1_000_000, 'MB')
    try: zipfile.ZipFile(io.BytesIO(b)).extractall('out/human/' + os.path.basename(z)[:-4])
    except Exception as e: print('bad zip', z, e)
print('zips', len(zips))
