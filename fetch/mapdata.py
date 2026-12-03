"""Download public map data for the 3D maps into out/map/ (run on a GitHub runner).
 - NASA Blue Marble (public domain) + Black Marble night lights (public domain)
 - AWS Terrain Tiles (terrarium, open data) -> 16-bit heightmaps for Hong Kong
 - Sentinel-2 cloudless 2016 by EOX (CC BY 4.0) -> satellite texture for Hong Kong"""
import os, io, math, json, urllib.request, zipfile, socket, numpy as np
_gai = socket.getaddrinfo
socket.getaddrinfo = lambda h, *a, **k: [r for r in _gai(h, *a, **k) if r[0] == socket.AF_INET] or _gai(h, *a, **k)   # runners have no IPv6
from PIL import Image
Image.MAX_IMAGE_PIXELS = None
O = 'out/map'; os.makedirs(O, exist_ok=True)
def get(url, tries=4, timeout=90):
    for i in range(tries):
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers={'User-Agent': 'kwc-doc/1.0'}), timeout=timeout) as r: return r.read()
        except Exception as e: print('retry', url, e)
    return None
def save_first(name, urls):
    for u in urls:
        b = get(u)
        if b and len(b) > 100000: open(f'{O}/{name}', 'wb').write(b); print('ok', name, len(b) // 1e6, 'MB', u); return True
    print('FAILED', name); return False
save_first('bluemarble.jpg', ['https://eoimages.gsfc.nasa.gov/images/imagerecords/74000/74218/world.200412.3x21600x10800.jpg',
                              'https://eoimages.gsfc.nasa.gov/images/imagerecords/74000/74218/world.200412.3x5400x2700.jpg'])
save_first('blackmarble.jpg', ['https://eoimages.gsfc.nasa.gov/images/imagerecords/144000/144898/BlackMarble_2016_3km.jpg',
                               'https://eoimages.gsfc.nasa.gov/images/imagerecords/144000/144898/BlackMarble_2016_01deg.jpg'])
if not os.path.exists(f'{O}/bluemarble.jpg'):            # Natural Earth I shaded relief (public domain), CDN-hosted
    for u in ['https://naciscdn.org/naturalearth/10m/raster/NE1_HR_LC_SR_W_DR.zip', 'https://naciscdn.org/naturalearth/50m/raster/NE1_50M_SR_W.zip']:
        b = get(u, 3, 600)
        if b and len(b) > 1e6:
            z = zipfile.ZipFile(io.BytesIO(b)); tif = [n for n in z.namelist() if n.lower().endswith('.tif')][0]
            Image.open(io.BytesIO(z.read(tif))).convert('RGB').save(f'{O}/bluemarble.jpg', quality=93); print('ok bluemarble (Natural Earth)', u); break
if os.path.exists(f'{O}/bluemarble.jpg'):
    im = Image.open(f'{O}/bluemarble.jpg')
    if im.width > 16384: im.resize((16384, 8192), Image.LANCZOS).save(f'{O}/bluemarble.jpg', quality=92)
def tile_xy(lon, lat, z):
    n = 2 ** z; x = (lon + 180) / 360 * n; y = (1 - math.asinh(math.tan(math.radians(lat))) / math.pi) / 2 * n; return x, y
def mosaic(name, z, lon0, lat0, lon1, lat1, url_fns, kind):
    x0, y0 = tile_xy(lon0, lat1, z); x1, y1 = tile_xy(lon1, lat0, z)
    X0, Y0, X1, Y1 = int(x0), int(y0), int(x1), int(y1)
    W, H = (X1 - X0 + 1) * 256, (Y1 - Y0 + 1) * 256
    canvas = np.zeros((H, W, 3), np.uint8); miss = 0
    fn = None
    for f in url_fns:                                   # probe once: keep the first URL scheme that answers
        b = get(f(z, X0, Y0), 1, 20)
        if b and len(b) > 500: fn = f; break
    if fn is None: print('NO WORKING SOURCE for', name); return False
    from concurrent.futures import ThreadPoolExecutor
    def one(t):
        tx, ty = t; b = get(fn(z, tx, ty), 3, 30); return t, b
    with ThreadPoolExecutor(16) as ex:
        for (tx, ty), b in ex.map(one, [(tx, ty) for ty in range(Y0, Y1 + 1) for tx in range(X0, X1 + 1)]):
            if not b or len(b) < 500: miss += 1; continue
            canvas[(ty - Y0) * 256:(ty - Y0 + 1) * 256, (tx - X0) * 256:(tx - X0 + 1) * 256] = np.asarray(Image.open(io.BytesIO(b)).convert('RGB'))
    # crop to the exact lon/lat box
    cx0, cy0 = int((x0 - X0) * 256), int((y0 - Y0) * 256); cx1, cy1 = int((x1 - X0) * 256), int((y1 - Y0) * 256)
    canvas = canvas[cy0:cy1, cx0:cx1]
    if kind == 'dem':
        r, g, bb = [canvas[..., i].astype(np.float64) for i in range(3)]
        h = r * 256 + g + bb / 256 - 32768; h = np.clip(h, -50, 1000)
        np.save(f'{O}/{name}.npy', h.astype(np.float32)); print('dem', name, h.shape, 'max', h.max(), 'missing', miss)
    else:
        Image.fromarray(canvas).save(f'{O}/{name}.jpg', quality=93); print('img', name, canvas.shape, 'missing', miss)
    json.dump(dict(lon0=lon0, lat0=lat0, lon1=lon1, lat1=lat1, z=z), open(f'{O}/{name}.json', 'w')); return True
TER = [lambda z, x, y: f'https://s3.amazonaws.com/elevation-tiles-prod/terrarium/{z}/{x}/{y}.png']
SAT = [lambda z, x, y: f'https://tiles.maps.eox.at/wmts/1.0.0/s2cloudless_3857/default/g/{z}/{y}/{x}.jpg',
       lambda z, x, y: f'https://tiles.maps.eox.at/wmts/1.0.0/s2cloudless_3857/default/GoogleMapsCompatible/{z}/{y}/{x}.jpg',
       lambda z, x, y: f'https://tiles.maps.eox.at/wmts/1.0.0/s2cloudless_3857/default/GoogleMapsCompatible_Level16/{z}/{y}/{x}.jpg']
# whole territory (for 1898 lease / 1941 / 1984) and a Kowloon close-up (Kai Tak approach, the Walled City)
mosaic('hk_dem', 12, 113.80, 22.13, 114.50, 22.58, TER, 'dem')
ok_hk = mosaic('hk_sat', 12, 113.80, 22.13, 114.50, 22.58, SAT, 'img')
mosaic('kln_dem', 14, 114.10, 22.28, 114.25, 22.375, TER, 'dem')
ok_kl = mosaic('kln_sat', 15, 114.10, 22.28, 114.25, 22.375, SAT, 'img')
# fallback (or always-available alternative): Fern-style dark shaded relief from the real elevation data
def relief(name, out):
    h = np.load(f'{O}/{name}_dem.npy'); gy, gx = np.gradient(h); sl = np.arctan(np.hypot(gx, gy) / 30.0)
    az, el = np.radians(315), np.radians(40); asp = np.arctan2(-gx, gy)
    hs = np.clip(np.sin(el) * np.cos(sl) + np.cos(el) * np.sin(sl) * np.cos(az - asp), 0, 1)
    land = h > 0.5; base = np.where(land[..., None], np.array([0.20, 0.22, 0.21]) * (0.35 + 0.9 * hs[..., None]), np.array([0.035, 0.06, 0.075]))
    Image.fromarray((np.clip(base, 0, 1) * 255).astype(np.uint8)).save(f'{O}/{out}.jpg', quality=93)
    json.dump(json.load(open(f'{O}/{name}_dem.json')), open(f'{O}/{out}.json', 'w')); print('relief', out)
relief('hk', 'hk_relief'); relief('kln', 'kln_relief')
if not ok_hk: relief('hk', 'hk_sat')
if not ok_kl: relief('kln', 'kln_sat')
