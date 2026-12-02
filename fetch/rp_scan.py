"""List what is inside Renderpeople's FREE collections (direct links from renderpeople.com/free-3d-model).
Only names and small preview thumbnails leave the runner; the licensed models are never committed."""
import io, os, sys, zipfile, urllib.request, json
from PIL import Image
L = {
 'posed_new_obj': 'https://renderpeople.com/?rp_dl=AWcrGlD7gpG2-MvBpH86oXwhGmLlOJ35qXK5RCHoCthRR-xvRYyxbvj-4ulRIIo7JTYmkKw3zVzhqNPEVwA79HLG3yBv8THCJhHr_rt6Ng',
 'posed_plus': 'https://renderpeople.com/?rp_dl=AfgV-EATPUKNGs0rZxvWH4lOvgFW3hgrccYXl8MA-UrEr6E_0nDnoEbqpX7fb5_BNzoAbHVe44eL0u6r0O0kZm5UzpdEDdOp_BXExw-pJw',
 'posed_classic_blend': 'https://renderpeople.com/?rp_dl=AVmfpLWrqRw8yavbUxM3JOEkQvcM8nEa3Q6wsJ-W_ZMAQF4gurfjV5d2es_zKBoK2a6VHMyekI9kQ4gEeV3AsFj351aOCmmsH3qViP3WuwE7iRKitKG8zvoUGhY',
 'animated_c4d': 'https://renderpeople.com/?rp_dl=AenSmPU5lLGGgmJ1mgsNi5O2y0v--6j5b3TgmrwwlLCHk09NQQrMuFMwQ-Mne-5QDTpuAWdUwN9hIGwcQP-mjwZjsRU6yD44KtBenRiLzfyOFAZDsXuKUGIUFFM6Wt4',
 'rigged_unity': 'https://renderpeople.com/?rp_dl=AZDmyd8gXetVDxbLH22SZS1oaN4vq3Q5yKu2JMS0mb2f7_fcfCdEC3sY7kW1Xni6YMp9Qr3TVIzxwGCJGtvSoFDX7Dg_Z1wnz6RLBcFncKq9WjH0ET_H4Yp1cn_k',
}
os.makedirs('/tmp/rpview', exist_ok=True); report = {}
for k, u in L.items():
    try:
        b = urllib.request.urlopen(urllib.request.Request(u, headers={'User-Agent': 'Mozilla/5.0'}), timeout=300).read()
        print(k, len(b) // 1_000_000, 'MB', flush=True)
        z = zipfile.ZipFile(io.BytesIO(b)); names = z.namelist(); report[k] = names
        def walk(zf, prefix):
            for n in zf.namelist():
                if n.lower().endswith('.zip'):
                    try: walk(zipfile.ZipFile(io.BytesIO(zf.read(n))), prefix + os.path.basename(n)[:-4] + '/'); report.setdefault(k + ':' + n, zipfile.ZipFile(io.BytesIO(zf.read(n))).namelist())
                    except Exception as e: print('inner', n, e)
                elif n.lower().endswith(('.jpg', '.png')) and ('_a.' in n.lower() or 'preview' in n.lower() or n.count('/') <= 1) and 'tex/' not in n.lower():
                    try:
                        im = Image.open(io.BytesIO(zf.read(n))).convert('RGB'); im.thumbnail((240, 360))
                        im.save('/tmp/rpview/' + (prefix + os.path.basename(n)).replace('/', '__') + '.jpg', quality=80)
                    except Exception as e: print('img', n, e)
        walk(z, k + '__')
    except Exception as e: print('FAIL', k, e)
json.dump(report, open('/tmp/rpview/contents.json', 'w'), indent=1)
for k, v in report.items(): print(k, [n for n in v if not n.endswith('/')][:40])
