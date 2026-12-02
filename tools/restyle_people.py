"""Re-create the period wardrobe for the scanned people from the ORIGINAL licensed files (kept in a private Kaggle dataset,
never in this repo).

  python3 restyle_people.py SRC_DIR OUT_DIR
SRC_DIR holds kuratchi-japan.zip and rp_mei_posed_001_OBJ.zip (any of the Renderpeople Mei zips with tex/ works).
OUT_DIR gets  lok/{fbx, suit_dif.png, rough.png, skin.png}  and  mei/{obj, dif.jpg, norm.png, rough.png, skin.png}

Lui Lok (scan on a Mixamo rig): faces are labelled by their dominant bone and rasterised into UV masks, so head and hands
keep the scan's own colour while the jacket becomes a brown-grey 1970s plaid suit, jeans become dark wool trousers and
sneakers become dark leather (white shirt cuffs/collar survive).  Mei (Renderpeople, posed): the per-material spec maps
are exact masks; the office pinstripe blouse becomes a faded jade cotton samfu top, jeans plain dark cotton, the binder
an old oxblood ledger.
"""
import glob, os, subprocess, sys, zipfile
import numpy as np, cv2
from PIL import Image
Image.MAX_IMAGE_PIXELS = None
S = 4096


def unzip(z, d):
    os.makedirs(d, exist_ok=True); zipfile.ZipFile(z).extractall(d)
    for inner in glob.glob(os.path.join(d, '**', '*.zip'), recursive=True): zipfile.ZipFile(inner).extractall(os.path.dirname(inner))


def recolor(out, L, m, base, ref, gam, lo=0, hi=2.4):
    t = np.clip((L / ref) ** gam, lo, hi)[..., None] * np.array(base, np.float32)[None, None]
    return out * (1 - m[..., None]) + t * m[..., None]


LUM = np.array([0.2126, 0.7152, 0.0722], np.float32)


def lok(src, out):
    d = os.path.join(out, 'lok_src'); unzip(glob.glob(os.path.join(src, '**', '*uratchi*.zip'), recursive=True)[0], d)
    fbx = glob.glob(os.path.join(d, '**', '*.fbx'), recursive=True)[0]; texp = glob.glob(os.path.join(d, '**', '*TXTR*.png'), recursive=True)[0]
    o = os.path.join(out, 'lok'); os.makedirs(o, exist_ok=True)
    masks = os.path.join(o, 'masks'); os.makedirs(masks, exist_ok=True)
    code = f'''
import bpy, numpy as np, cv2
bpy.ops.wm.read_factory_settings(use_empty=True)
import io_scene_fbx.import_fbx as IF
IF.blen_read_geom_layer_edge_crease = lambda *a, **k: False
bpy.ops.import_scene.fbx(filepath={fbx!r})
me = [o for o in bpy.data.objects if o.type == 'MESH'][0]; m = me.data
names = {{g.index: g.name.split(':')[-1] for g in me.vertex_groups}}
def cls(n):
    if n.startswith('Neck'): return 5
    if n.startswith('Head'): return 1
    if 'Hand' in n and 'Fore' not in n: return 1
    if n.startswith(('LeftFoot', 'RightFoot', 'LeftToe', 'RightToe')): return 4
    if n.startswith(('LeftUpLeg', 'RightUpLeg', 'LeftLeg', 'RightLeg')): return 3
    return 2
vc = np.zeros(len(m.vertices), np.int32); vz = np.array([v.co.z for v in m.vertices])
for v in m.vertices:
    vc[v.index] = cls(names[max(v.groups, key=lambda g: g.weight).group]) if v.groups else 2
S = {S}; mk = {{k: np.zeros((S, S), np.uint8) for k in (1, 2, 3, 4, 5)}}; uv = m.uv_layers.active.data; p46 = np.percentile(vz, 46)
nz = vz[vc == 5]; cut = np.percentile(nz, 72) if len(nz) else -1e9
for p in m.polygons:
    cs = [vc[i] for i in p.vertices]; c = max(set(cs), key=cs.count)
    if c == 2 and 3 in cs: c = 3 if np.mean([vz[i] for i in p.vertices]) < p46 else 2
    if c == 5 and np.mean([vz[i] for i in p.vertices]) < cut: c = 2     # lower neck -> high jacket collar (hides the scan's collar seam)
    cv2.fillPoly(mk[c], [np.array([[uv[l].uv[0] * S, (1 - uv[l].uv[1]) * S] for l in p.loop_indices], np.int32)], 255)
for k, a in mk.items(): cv2.imwrite({masks!r} + f'/mask{{k}}.png', a)
'''
    subprocess.run([sys.executable, '-c', code], check=True)
    d0 = np.asarray(Image.open(texp).convert('RGB').resize((S, S), Image.LANCZOS)).astype(np.float32) / 255; L = d0 @ LUM
    raw = {k: cv2.imread(f'{masks}/mask{k}.png', 0) for k in (1, 2, 3, 4, 5)}
    head = cv2.GaussianBlur(((raw[1] > 0) | (raw[5] > 0)).astype(np.float32), (0, 0), 1.2)
    reg = lambda k: cv2.GaussianBlur(cv2.dilate(raw[k], np.ones((9, 9), np.uint8)).astype(np.float32) / 255, (0, 0), 1.5) * (1 - head)
    o_ = d0.copy()
    o_ = recolor(o_, L, reg(2), (0.25, 0.215, 0.17), float(np.median(L[raw[2] > 0])), 1.35)
    o_ = recolor(o_, L, reg(3), (0.10, 0.09, 0.08), float(np.median(L[raw[3] > 0])), 1.0)
    o_ = recolor(o_, L, reg(4), (0.045, 0.028, 0.018), float(np.median(L[raw[4] > 0])), 1.3)
    Image.fromarray((np.clip(o_, 0, 1) * 255).astype(np.uint8)).save(f'{o}/suit_dif.png')
    r = np.full(L.shape, 0.55, np.float32)
    for k, v in ((2, 0.8), (3, 0.75), (4, 0.28)): m = reg(k); r = r * (1 - m) + v * m
    cv2.imwrite(f'{o}/rough.png', (r * 255).astype(np.uint8))
    hsv = cv2.cvtColor((d0 * 255).astype(np.uint8), cv2.COLOR_RGB2HSV); sk = (((hsv[..., 0] < 20) | (hsv[..., 0] > 165)) & (hsv[..., 1] > 50)).astype(np.float32) * head
    cv2.imwrite(f'{o}/skin.png', (cv2.GaussianBlur(sk, (0, 0), 2) * 255).astype(np.uint8))
    os.replace(fbx, f'{o}/person.fbx'); print('lok ready', o)


def mei(src, out):
    d = os.path.join(out, 'mei_src'); unzip(glob.glob(os.path.join(src, '**', '*mei_posed_001*OBJ*.zip'), recursive=True)[0], d)
    T = lambda n: glob.glob(os.path.join(d, '**', f'*{n}*'), recursive=True)[0]
    o = os.path.join(out, 'mei'); os.makedirs(o, exist_ok=True)
    d0 = np.asarray(Image.open(T('dif_8k')).convert('RGB').resize((S, S), Image.LANCZOS)).astype(np.float32) / 255; L = d0 @ LUM
    def mk(n): return cv2.GaussianBlur((np.asarray(Image.open(T('spec_' + n)).convert('L').resize((S, S))) > 40).astype(np.float32), (0, 0), 1.5)
    shirt, pants, binder, skin, hair = mk('shirt'), mk('pants'), mk('binder'), mk('skin'), mk('hair')
    o_ = d0.copy(); put = lambda o_, m, new: o_ * (1 - m[..., None]) + new * m[..., None]
    Ls = cv2.GaussianBlur(L, (0, 0), 5); rng = np.random.default_rng(3)
    weave = 1 + 0.035 * cv2.GaussianBlur(rng.standard_normal((S, S)).astype(np.float32), (0, 0), 0.7)
    o_ = put(o_, shirt, np.clip((Ls / float(np.median(Ls[shirt > 0.5]))) ** 1.15, 0, 1.6)[..., None] * np.array([0.50, 0.57, 0.53], np.float32) * weave[..., None])
    Lp = cv2.GaussianBlur(L, (0, 0), 2)
    o_ = put(o_, pants, np.clip((Lp / float(np.median(Lp[pants > 0.5]))) ** 0.8, 0, 2)[..., None] * np.array([0.085, 0.08, 0.075], np.float32))
    o_ = put(o_, binder, np.clip((L / float(np.median(L[binder > 0.5]))) ** 0.9, 0, 1.8)[..., None] * np.array([0.30, 0.11, 0.08], np.float32) * np.array([0.41, 0.47, 0.47], np.float32))
    valid = np.abs(d0 - np.array([0.40, 0.42, 0.62])).sum(-1) > 0.12
    shoes = cv2.GaussianBlur((valid & (L < 0.25) & (shirt < 0.5) & (pants < 0.5) & (binder < 0.5) & (skin < 0.5) & (hair < 0.5)).astype(np.float32), (0, 0), 1.5)
    o_ = put(o_, shoes, (np.clip(L / 0.12, 0, 2) * 0.035)[..., None] * np.ones(3, np.float32))
    Image.fromarray((np.clip(o_, 0, 1) * 255).astype(np.uint8)).save(f'{o}/dif.jpg', quality=95)
    Image.open(T('norm_8k')).resize((S, S), Image.LANCZOS).save(f'{o}/norm.png')
    r = np.full((S, S), 0.6, np.float32)
    for m, v in ((shirt, 0.85), (pants, 0.8), (binder, 0.7), (skin, 0.45), (hair, 0.35)): r = r * (1 - m) + v * m
    cv2.imwrite(f'{o}/rough.png', (r * 255).astype(np.uint8)); cv2.imwrite(f'{o}/skin.png', (skin * 255).astype(np.uint8))
    os.replace(T('100k.obj'), f'{o}/person.obj')
    mtl = glob.glob(os.path.join(d, '**', '*100k.mtl'), recursive=True)
    if mtl: os.replace(mtl[0], f'{o}/person.mtl')
    print('mei ready', o)


if __name__ == '__main__':
    src, out = sys.argv[1], sys.argv[2]
    for f in (lok, mei):
        try: f(src, out)
        except Exception as e: print('restyle', f.__name__, 'failed:', e)
