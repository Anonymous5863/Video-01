"""Download GSHHG full-resolution shorelines and crop the Hong Kong / Pearl River Delta region to GeoJSON."""
import urllib.request, zipfile, io, json, os, shapefile
URLS = ['https://www.soest.hawaii.edu/pwessel/gshhg/gshhg-shp-2.3.7.zip',
        'https://www.ngdc.noaa.gov/mgg/shorelines/data/gshhg/latest/gshhg-shp-2.3.7.zip',
        'https://www.ngdc.noaa.gov/mgg/shorelines/data/gshhg/oldversions/version2.3.7/gshhg-shp-2.3.7.zip']
BB = (112.8, 21.6, 115.2, 23.6)   # lon0, lat0, lon1, lat1
data = None
for URL in URLS:
    try: data = urllib.request.urlopen(URL, timeout=600).read(); print('downloaded', URL, len(data) // 2**20, 'MB'); break
    except Exception as e: print('mirror failed', URL, e)
if data is None: raise SystemExit('no GSHHG mirror reachable')
z = zipfile.ZipFile(io.BytesIO(data)); os.makedirs('/tmp/g', exist_ok=True)
for n in z.namelist():
    if '/f/' in n.replace('\\', '/') and ('GSHHS_f_L1' in n or 'GSHHS_f_L2' in n): z.extract(n, '/tmp/g')
feats = []
for root, _, files in os.walk('/tmp/g'):
    for f in files:
        if f.endswith('.shp'):
            r = shapefile.Reader(os.path.join(root, f)); lvl = 'land' if 'L1' in f else 'lake'
            for sh in r.iterShapes():
                b = sh.bbox
                if b[2] < BB[0] or b[0] > BB[2] or b[3] < BB[1] or b[1] > BB[3]: continue
                parts = list(sh.parts) + [len(sh.points)]
                for i in range(len(parts) - 1):
                    ring = sh.points[parts[i]:parts[i + 1]]
                    feats.append(dict(type='Feature', properties=dict(level=lvl), geometry=dict(type='Polygon', coordinates=[ring])))
os.makedirs('out', exist_ok=True)
json.dump(dict(type='FeatureCollection', features=feats), open('out/hk_coast_f.geojson', 'w'))
print('features', len(feats), 'size', os.path.getsize('out/hk_coast_f.geojson') // 1024, 'KB')
