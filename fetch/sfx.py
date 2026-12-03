"""Fetch CC0 sound effects from BigSoundBank. Only keeps sounds whose own page states CC0 / royalty-free licensing."""
import urllib.request, urllib.parse, re, json, os, time
Q = ['airplane pass', 'jet', 'plane landing', 'rain', 'heavy rain', 'thunder', 'wind', 'city night', 'city ambience', 'crowd',
     'drip', 'water drop', 'neon', 'fluorescent', 'electric hum', 'metal door', 'door creak', 'footsteps concrete', 'explosion',
     'debris', 'demolition', 'jackhammer', 'excavator', 'siren', 'police', 'typewriter', 'stamp', 'paper', 'whoosh', 'impact',
     'rumble', 'heartbeat', 'radio static', 'clock ticking', 'pipe', 'fire', 'glass break', 'gunshot', 'boat horn', 'ship']
UA = {'User-Agent': 'Mozilla/5.0 (video-01 sfx fetch)'}
def get(u):
    return urllib.request.urlopen(urllib.request.Request(u, headers=UA), timeout=60).read()
os.makedirs('out/sfx', exist_ok=True); man = {}
for q in Q:
    try: html = get('https://bigsoundbank.com/search?q=' + urllib.parse.quote(q)).decode('utf-8', 'replace')
    except Exception as e: print('search fail', q, e); continue
    pages = list(dict.fromkeys(re.findall(r'([a-z0-9][a-z0-9\-]*-s(\d{4})\.html)', html)))[:6]
    mp3ids = re.findall(r'UPLOAD/mp3/(\d{4})\.mp3', html)
    if not pages and mp3ids: pages = [(None, i) for i in dict.fromkeys(mp3ids)][:6]
    if not pages: print('  no results parsed; html', len(html), 'chars; sample:', re.sub(r'\s+', ' ', html[html.find('<body'):][:300]))
    got = []
    for page, sid in pages:
        if sid in man: got.append(sid); continue
        try:
            ph = get('https://bigsoundbank.com/' + page).decode('utf-8', 'replace') if page else html
            if not re.search(r'CC0|Royalty[ -]Free|royalty-free', ph, re.I): print('  skip (license unclear)', page); continue
            title = re.search(r'<title>(.*?)</title>', ph, re.S); title = title.group(1).strip() if title else page
            data = get(f'https://bigsoundbank.com/UPLOAD/mp3/{sid}.mp3')
            open(f'out/sfx/{sid}.mp3', 'wb').write(data); man[sid] = dict(query=q, title=title, page=('https://bigsoundbank.com/' + page) if page else 'https://bigsoundbank.com/search?q=' + urllib.parse.quote(q), license='CC0 (BigSoundBank)')
            got.append(sid); time.sleep(0.5)
        except Exception as e: print('  fail', page, e)
    print(q, '->', len(got))
json.dump(man, open('out/sfx/manifest.json', 'w'), indent=1); print('total sounds', len(man))
