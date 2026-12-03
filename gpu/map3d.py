"""Fern-style 3D maps rendered in Cycles: a lit globe (NASA Blue/Black Marble) or real Hong Kong terrain
(AWS terrain tiles + Sentinel-2 cloudless satellite texture), with glowing routes that draw on, pulsing markers,
highlighted regions and crisp labels composited per frame.

Job keys (mode='map3d'):
  kind: 'globe' | 'hk' | 'kln'          dur, fps, res, samples
  cam:  globe -> [[lon, lat, alt, tilt_deg, heading_deg], ...]   (alt in Earth radii above the surface)
        hk/kln -> [[lon, lat, height_m, dist_m, heading_deg, fov], ...]   (orbit camera aimed at lon/lat)
  routes:  [{pts:[[lon,lat(,alt_m)],..], t0, t1, color:[r,g,b], width, arc:0.12, plane:false}]
  markers: [{lon, lat, t0, color, size}]
  labels:  [{lon, lat, text, t0, t1, sub, size}]
  regions: [{name|poly:[[lon,lat],..], t0, t1, color, alpha}]     (name = Natural Earth country name)
  night: 0..1 (globe: night lights on the dark side), sun: [lon, lat]
"""
import os, sys, json, math, time, subprocess, shutil
import numpy as np
import bpy, mathutils
from bpy_extras.object_utils import world_to_camera_view
HERE = os.path.dirname(os.path.abspath(__file__))
ASSETS = os.environ.get('ASSETS', '/tmp/assets/out'); MAP = os.path.join(ASSETS, 'map')
ROOT = os.path.dirname(HERE); FONT = os.path.join(ROOT, 'render', 'fonts', 'Inter%5Bopsz,wght%5D.ttf')
R = 10.0   # globe radius in scene units


def ease(u): u = min(max(u, 0.0), 1.0); return u * u * u * (u * (u * 6 - 15) + 10)


def reset():
    bpy.ops.wm.read_factory_settings(use_empty=True)
    sc = bpy.context.scene; sc.render.engine = 'CYCLES'
    w = bpy.data.worlds.new('w'); sc.world = w; w.use_nodes = True
    w.node_tree.nodes['Background'].inputs[0].default_value = (0.0, 0.0, 0.0, 1); w.node_tree.nodes['Background'].inputs[1].default_value = 0
    return sc


def nodes(mat):
    mat.use_nodes = True; nt = mat.node_tree; [nt.nodes.remove(n) for n in list(nt.nodes)]
    return nt, nt.nodes, nt.links


def img(path, noncolor=False):
    im = bpy.data.images.load(path)
    if noncolor: im.colorspace_settings.name = 'Non-Color'
    return im


def emit_mat(name, col, strength):
    m = bpy.data.materials.new(name); nt, N, L = nodes(m)
    e = N.new('ShaderNodeEmission'); e.inputs[0].default_value = (*col, 1); e.inputs[1].default_value = strength
    o = N.new('ShaderNodeOutputMaterial'); L.new(e.outputs[0], o.inputs[0]); return m


# ------------------------------------------------------------------ region masks (rasterised on the texture grid)
def region_mask(regions, W, H, lon0, lat0, lon1, lat1, merc=False):
    from PIL import Image, ImageDraw
    if not regions: return None
    gj = json.load(open(os.path.join(ROOT, 'render', 'geo', 'ne_50m_admin_0_countries.geojson')))
    def xy(lon, lat):
        x = (lon - lon0) / (lon1 - lon0) * W
        if merc:
            yv = lambda la: math.log(math.tan(math.pi / 4 + math.radians(la) / 2))
            y = (yv(lat1) - yv(lat)) / (yv(lat1) - yv(lat0)) * H
        else: y = (lat1 - lat) / (lat1 - lat0) * H
        return x, y
    masks = []
    for rg in regions:
        im = Image.new('L', (W, H), 0); d = ImageDraw.Draw(im); polys = []
        if 'poly' in rg: polys = [rg['poly']]
        else:
            for f in gj['features']:
                if f['properties'].get('NAME') == rg['name'] or f['properties'].get('ADMIN') == rg['name']:
                    g = f['geometry']; cs = g['coordinates'] if g['type'] == 'MultiPolygon' else [g['coordinates']]
                    polys += [p[0] for p in cs]
        for p in polys: d.polygon([xy(*q[:2]) for q in p], fill=150)
        for p in polys:                                                       # crisp bright edge, Fern-style
            pts = [xy(*q[:2]) for q in p]; d.line(pts + pts[:1], fill=255, width=max(2, W // 700))
        masks.append(np.asarray(im, np.float32) / 255.0)
    return masks


# ------------------------------------------------------------------ globe
def ll2v(lon, lat, r=R):
    lo, la = math.radians(lon), math.radians(lat)
    return mathutils.Vector((r * math.cos(la) * math.cos(lo), r * math.cos(la) * math.sin(lo), r * math.sin(la)))


def build_globe(job):
    bpy.ops.mesh.primitive_uv_sphere_add(segments=256, ring_count=128, radius=R); earth = bpy.context.object
    bpy.ops.object.shade_smooth()
    m = bpy.data.materials.new('earth'); nt, N, L = nodes(m); earth.data.materials.append(m)
    tc = N.new('ShaderNodeTexCoord')
    # equirect lookup from the object-space normal (exact, no UV seams)
    vec = tc.outputs['Normal']; sep = N.new('ShaderNodeSeparateXYZ'); L.new(vec, sep.inputs[0])
    lon = N.new('ShaderNodeMath'); lon.operation = 'ARCTAN2'; L.new(sep.outputs[1], lon.inputs[0]); L.new(sep.outputs[0], lon.inputs[1])
    lat = N.new('ShaderNodeMath'); lat.operation = 'ARCSINE'; L.new(sep.outputs[2], lat.inputs[0])
    u = N.new('ShaderNodeMath'); u.operation = 'MULTIPLY_ADD'; L.new(lon.outputs[0], u.inputs[0]); u.inputs[1].default_value = 1 / (2 * math.pi); u.inputs[2].default_value = 0.5
    v = N.new('ShaderNodeMath'); v.operation = 'MULTIPLY_ADD'; L.new(lat.outputs[0], v.inputs[0]); v.inputs[1].default_value = 1 / math.pi; v.inputs[2].default_value = 0.5
    uv = N.new('ShaderNodeCombineXYZ'); L.new(u.outputs[0], uv.inputs[0]); L.new(v.outputs[0], uv.inputs[1])
    day = N.new('ShaderNodeTexImage'); day.image = img(job['_day']); day.interpolation = 'Cubic'; day.extension = 'EXTEND'; L.new(uv.outputs[0], day.inputs[0])
    bs = N.new('ShaderNodeBsdfPrincipled'); bs.inputs['Roughness'].default_value = 0.75
    # oceans: darker, slightly glossy (water = blue-dominant pixels)
    sc = N.new('ShaderNodeSeparateColor'); L.new(day.outputs[0], sc.inputs[0])
    wtr = N.new('ShaderNodeMath'); wtr.operation = 'SUBTRACT'; L.new(sc.outputs[2], wtr.inputs[0]); L.new(sc.outputs[0], wtr.inputs[1])
    wm = N.new('ShaderNodeMapRange'); L.new(wtr.outputs[0], wm.inputs[0]); wm.inputs[1].default_value = 0.02; wm.inputs[2].default_value = 0.08
    rough = N.new('ShaderNodeMapRange'); L.new(wm.outputs[0], rough.inputs[0]); rough.inputs[3].default_value = 0.8; rough.inputs[4].default_value = 0.32
    L.new(rough.outputs[0], bs.inputs['Roughness'])
    col = day.outputs[0]
    if job.get('_regmask'):
        rm = N.new('ShaderNodeTexImage'); rm.image = img(job['_regmask']); rm.interpolation = 'Linear'; L.new(uv.outputs[0], rm.inputs[0])
        mx = N.new('ShaderNodeMix'); mx.data_type = 'RGBA'; mx.blend_type = 'MIX'
        L.new(rm.outputs['Alpha'], mx.inputs[0]); L.new(col, mx.inputs[6]); L.new(rm.outputs[0], mx.inputs[7]); col = mx.outputs[2]
    hs = N.new('ShaderNodeHueSaturation'); hs.inputs['Saturation'].default_value = job.get('globe_sat', 0.9); hs.inputs['Value'].default_value = job.get('globe_val', 0.55)
    L.new(col, hs.inputs['Color']); col = hs.outputs[0]
    L.new(col, bs.inputs['Base Color'])
    out = N.new('ShaderNodeOutputMaterial'); shader = bs.outputs[0]
    if job.get('night', 0) > 0 and os.path.exists(os.path.join(MAP, 'blackmarble.jpg')):
        nl = N.new('ShaderNodeTexImage'); nl.image = img(os.path.join(MAP, 'blackmarble.jpg')); L.new(uv.outputs[0], nl.inputs[0])
        sunv = ll2v(*job.get('sun', [0, 10]), r=1.0)
        dp = N.new('ShaderNodeVectorMath'); dp.operation = 'DOT_PRODUCT'; L.new(vec, dp.inputs[0]); dp.inputs[1].default_value = sunv
        dark = N.new('ShaderNodeMapRange'); L.new(dp.outputs['Value'], dark.inputs[0]); dark.inputs[1].default_value = 0.08; dark.inputs[2].default_value = -0.12
        lum = N.new('ShaderNodeMath'); lum.operation = 'POWER'; L.new(nl.outputs[0], lum.inputs[0]); lum.inputs[1].default_value = 2.2
        es = N.new('ShaderNodeMath'); es.operation = 'MULTIPLY'; L.new(dark.outputs[0], es.inputs[0]); L.new(lum.outputs[0], es.inputs[1])
        es2 = N.new('ShaderNodeMath'); es2.operation = 'MULTIPLY'; L.new(es.outputs[0], es2.inputs[0]); es2.inputs[1].default_value = 6.0 * job['night']
        em = N.new('ShaderNodeEmission'); em.inputs[0].default_value = (1.0, 0.72, 0.42, 1); L.new(es2.outputs[0], em.inputs[1])
        ad = N.new('ShaderNodeAddShader'); L.new(bs.outputs[0], ad.inputs[0]); L.new(em.outputs[0], ad.inputs[1]); shader = ad.outputs[0]
    L.new(shader, out.inputs[0])
    # atmosphere: thin shell, fresnel-weighted blue emission (limb glow)
    bpy.ops.mesh.primitive_uv_sphere_add(segments=128, ring_count=64, radius=R * 1.018); atm = bpy.context.object; bpy.ops.object.shade_smooth()
    am = bpy.data.materials.new('atm'); nt, N, L = nodes(am); atm.data.materials.append(am)
    lw = N.new('ShaderNodeLayerWeight'); lw.inputs[0].default_value = 0.35
    pw = N.new('ShaderNodeMath'); pw.operation = 'POWER'; L.new(lw.outputs['Facing'], pw.inputs[0]); pw.inputs[1].default_value = 3.0
    em = N.new('ShaderNodeEmission'); em.inputs[0].default_value = (0.35, 0.6, 1.0, 1)
    st = N.new('ShaderNodeMath'); st.operation = 'MULTIPLY'; L.new(pw.outputs[0], st.inputs[0]); st.inputs[1].default_value = 2.2; L.new(st.outputs[0], em.inputs[1])
    tr = N.new('ShaderNodeBsdfTransparent'); ad = N.new('ShaderNodeAddShader'); L.new(tr.outputs[0], ad.inputs[0]); L.new(em.outputs[0], ad.inputs[1])
    o = N.new('ShaderNodeOutputMaterial'); L.new(ad.outputs[0], o.inputs[0])
    # sun
    bpy.ops.object.light_add(type='SUN'); sun = bpy.context.object; sun.data.energy = 4.2; sun.data.angle = math.radians(1.0)
    sv = ll2v(*job.get('sun', [0, 10]), r=1.0); sun.rotation_mode = 'QUATERNION'; sun.rotation_quaternion = (-sv).to_track_quat('-Z', 'Y')
    w = bpy.context.scene.world.node_tree.nodes['Background']; w.inputs[0].default_value = (0.02, 0.025, 0.04, 1); w.inputs[1].default_value = 0.25


def globe_cam(k):
    lon, lat, alt, tilt, heading = (list(k) + [0, 0, 0])[:5]
    tgt = ll2v(lon, lat); n = tgt.normalized()
    east = mathutils.Vector((-math.sin(math.radians(lon)), math.cos(math.radians(lon)), 0)); north = n.cross(east)
    hd = math.radians(heading); fwd = (north * math.cos(hd) + east * math.sin(hd))
    eye = tgt + n * (alt * R) * math.cos(math.radians(tilt)) - fwd * (alt * R) * math.sin(math.radians(tilt))
    return eye, tgt, 34.0


def gc_points(a, b, n=160, arc=0.12, r=R):
    va, vb = ll2v(*a[:2], r=1).normalized(), ll2v(*b[:2], r=1).normalized()
    om = math.acos(max(-1, min(1, va.dot(vb)))); P = []
    for i in range(n):
        t = i / (n - 1)
        v = (va * math.sin((1 - t) * om) + vb * math.sin(t * om)) / math.sin(om) if om > 1e-6 else va
        P.append(v.normalized() * r * (1.004 + arc * om / math.pi * math.sin(math.pi * t)))
    return P


# ------------------------------------------------------------------ Hong Kong terrain
class Terr:
    def __init__(s, name, exag=1.6, scale=1.0):
        s.meta = json.load(open(os.path.join(MAP, f'{name}_sat.json'))); dm = json.load(open(os.path.join(MAP, f'{name}_dem.json')))
        s.h = np.load(os.path.join(MAP, f'{name}_dem.npy')); s.exag = exag
        s.lon0, s.lat0, s.lon1, s.lat1 = s.meta['lon0'], s.meta['lat0'], s.meta['lon1'], s.meta['lat1']
        s.mx = 111320 * math.cos(math.radians((s.lat0 + s.lat1) / 2)); s.my = 110540   # metres per degree
        s.k = 1 / 100.0 * scale                                                           # 1 unit = 100 m
        s.W = (s.lon1 - s.lon0) * s.mx * s.k; s.H = (s.lat1 - s.lat0) * s.my * s.k
    def xy(s, lon, lat):
        return ((lon - (s.lon0 + s.lon1) / 2) * s.mx * s.k, (lat - (s.lat0 + s.lat1) / 2) * s.my * s.k)
    def height(s, lon, lat):
        H, W = s.h.shape; fx = (lon - s.lon0) / (s.lon1 - s.lon0) * (W - 1); fy = (s.lat1 - lat) / (s.lat1 - s.lat0) * (H - 1)
        x, y = int(min(max(fx, 0), W - 1)), int(min(max(fy, 0), H - 1)); return max(0.0, float(s.h[y, x])) * s.exag * s.k
    def v(s, lon, lat, alt_m=0.0):
        x, y = s.xy(lon, lat); return mathutils.Vector((x, y, s.height(lon, lat) + alt_m * s.k))


def build_terrain(job, T):
    import bmesh
    res = job.get('mesh', 900); H0, W0 = T.h.shape; nx = res; ny = max(2, int(res * T.H / T.W))
    ys = np.linspace(0, H0 - 1, ny); xs = np.linspace(0, W0 - 1, nx)
    hh = T.h[np.ix_(ys.astype(int), xs.astype(int))]
    land = hh > 0.5
    verts = []; uvs = []
    for j in range(ny):
        for i in range(nx):
            x = (i / (nx - 1) - 0.5) * T.W; y = (0.5 - j / (ny - 1)) * T.H
            z = max(0.0, hh[j, i]) * T.exag * T.k if land[j, i] else -0.02
            verts.append((x, y, z)); uvs.append((i / (nx - 1), 1 - j / (ny - 1)))
    faces = [(j * nx + i, j * nx + i + 1, (j + 1) * nx + i + 1, (j + 1) * nx + i) for j in range(ny - 1) for i in range(nx - 1)]
    me = bpy.data.meshes.new('terr'); me.from_pydata(verts, [], faces); me.update()
    uvl = me.uv_layers.new();
    for poly in me.polygons:
        for li in poly.loop_indices: uvl.data[li].uv = uvs[me.loops[li].vertex_index]
    for p in me.polygons: p.use_smooth = True
    ob = bpy.data.objects.new('terr', me); bpy.context.scene.collection.objects.link(ob)
    m = bpy.data.materials.new('sat'); nt, N, L = nodes(m); me.materials.append(m)
    t = N.new('ShaderNodeTexImage'); t.image = img(job['_sat']); t.interpolation = 'Cubic'; t.extension = 'EXTEND'
    uvn = N.new('ShaderNodeUVMap'); L.new(uvn.outputs[0], t.inputs[0])
    hsv = N.new('ShaderNodeHueSaturation'); hsv.inputs['Saturation'].default_value = job.get('sat', 0.55); hsv.inputs['Value'].default_value = job.get('val', 0.8)
    L.new(t.outputs[0], hsv.inputs['Color']); col = hsv.outputs[0]
    if job.get('_regmask'):
        rm = N.new('ShaderNodeTexImage'); rm.image = img(job['_regmask']); L.new(uvn.outputs[0], rm.inputs[0])
        mx = N.new('ShaderNodeMix'); mx.data_type = 'RGBA'; L.new(rm.outputs['Alpha'], mx.inputs[0]); L.new(col, mx.inputs[6]); L.new(rm.outputs[0], mx.inputs[7]); col = mx.outputs[2]
    bs = N.new('ShaderNodeBsdfPrincipled'); bs.inputs['Roughness'].default_value = 0.9; L.new(col, bs.inputs['Base Color'])
    o = N.new('ShaderNodeOutputMaterial'); L.new(bs.outputs[0], o.inputs[0])
    # sea: dark, gently reflective water just under the coast
    bpy.ops.mesh.primitive_plane_add(size=1, location=(0, 0, -0.005)); sea = bpy.context.object; sea.scale = (T.W * 3, T.H * 3, 1)
    sm = bpy.data.materials.new('sea'); nt, N, L = nodes(sm); sea.data.materials.append(sm)
    b2 = N.new('ShaderNodeBsdfPrincipled'); b2.inputs['Base Color'].default_value = (0.012, 0.022, 0.03, 1); b2.inputs['Roughness'].default_value = 0.22
    nz = N.new('ShaderNodeTexNoise'); nz.inputs['Scale'].default_value = 60; bump = N.new('ShaderNodeBump'); bump.inputs['Strength'].default_value = 0.05
    L.new(nz.outputs[0], bump.inputs['Height']); L.new(bump.outputs[0], b2.inputs['Normal'])
    o = N.new('ShaderNodeOutputMaterial'); L.new(b2.outputs[0], o.inputs[0])
    bpy.ops.object.light_add(type='SUN'); sun = bpy.context.object; sun.data.energy = job.get('sun_energy', 3.2); sun.data.angle = math.radians(2)
    sun.rotation_euler = (math.radians(job.get('sun_elev', 50)), 0, math.radians(job.get('sun_az', -40)))
    w = bpy.context.scene.world.node_tree.nodes['Background']; w.inputs[0].default_value = (0.42, 0.5, 0.62, 1); w.inputs[1].default_value = 0.35


def terr_cam(T, k):
    lon, lat, hgt, dist, heading, fov = (list(k) + [0] * 6)[:6]
    tgt = T.v(lon, lat); hd = math.radians(heading)
    eye = tgt + mathutils.Vector((-math.sin(hd) * dist * T.k, -math.cos(hd) * dist * T.k, hgt * T.k))
    return eye, tgt, fov or 32.0


# ------------------------------------------------------------------ routes, markers, plane
def tube(name, pts, mat, width):
    cu = bpy.data.curves.new(name, 'CURVE'); cu.dimensions = '3D'; cu.bevel_depth = width; cu.bevel_resolution = 3; cu.use_fill_caps = True
    sp = cu.splines.new('POLY'); sp.points.add(len(pts) - 1)
    for i, p in enumerate(pts): sp.points[i].co = (*p, 1)
    ob = bpy.data.objects.new(name, cu); bpy.context.scene.collection.objects.link(ob); cu.materials.append(mat); return ob


def plane_mesh(scale, mat):
    import bmesh
    bm = bmesh.new()
    def box(c, s):
        r = bmesh.ops.create_cube(bm, size=1.0)
        for v in r['verts']: v.co = mathutils.Vector((v.co.x * s[0] + c[0], v.co.y * s[1] + c[1], v.co.z * s[2] + c[2]))
    box((0, 0, 0), (1.0, 0.11, 0.11)); box((0.05, 0, 0), (0.22, 1.0, 0.025)); box((-0.44, 0, 0.06), (0.1, 0.36, 0.02)); box((-0.44, 0, 0.12), (0.12, 0.02, 0.2))
    me = bpy.data.meshes.new('plane'); bm.to_mesh(me); ob = bpy.data.objects.new('plane', me); bpy.context.scene.collection.objects.link(ob)
    me.materials.append(mat); ob.scale = (scale, scale, scale); return ob


def frame_post(rgb, labels2d, t, job, font_cache={}):
    """Grade (Fern maps: cool, slightly desaturated, soft vignette, fine grain) + crisp labels."""
    from PIL import Image, ImageDraw, ImageFont
    import cv2
    x = rgb.astype(np.float32)
    lum = x.mean(-1, keepdims=True); x = lum + (x - lum) * job.get('grade_sat', 0.85)
    x = x * np.array([0.97, 1.0, 1.05], np.float32)
    H, W = x.shape[:2]; yy, xx = np.mgrid[0:H, 0:W]; r = np.sqrt(((xx - W / 2) / (W / 2)) ** 2 + ((yy - H / 2) / (H / 2)) ** 2)
    x *= (1 - 0.32 * np.clip(r - 0.35, 0, 1) ** 1.6)[..., None]
    x += np.random.default_rng(int(t * 1000)).normal(0, 1.6, x.shape).astype(np.float32)
    im = Image.fromarray(np.clip(x, 0, 255).astype(np.uint8)); d = ImageDraw.Draw(im, 'RGBA')
    for (px, py, lab, a) in labels2d:
        sz = int(lab.get('size', 26) * H / 1080)
        key = sz
        if key not in font_cache:
            f = ImageFont.truetype(FONT, sz)
            try: f.set_variation_by_axes([24, 560])
            except Exception: pass
            font_cache[key] = f
        f = font_cache[key]; txt = lab['text'].upper(); al = int(255 * a)
        n = min(len(txt), int((t - lab.get('t0', 0) * job['dur']) / 0.03) + 1)            # typed on
        tx = ' '.join(txt[:n]) if lab.get('spaced', True) else txt[:n]
        d.ellipse([px - 4, py - 4, px + 4, py + 4], fill=(255, 255, 255, al))
        d.line([px, py, px + 18, py - 18], fill=(255, 255, 255, int(al * 0.8)), width=2)
        d.text((px + 24, py - 30), tx, font=f, fill=(245, 245, 245, al))
        if lab.get('sub'):
            fs = font_cache.setdefault(('s', sz), ImageFont.truetype(FONT, int(sz * 0.62)))
            d.text((px + 24, py - 30 + sz * 1.15), lab['sub'].upper(), font=fs, fill=(200, 205, 215, int(al * 0.85)))
    return np.asarray(im)


def render_map_job(job, out, dev='CPU'):
    import cv2
    t_start = time.time(); sc = reset()
    if dev != 'CPU':
        sc.cycles.device = 'GPU'
        prefs = bpy.context.preferences.addons['cycles'].preferences
        for kind in ('OPTIX', 'CUDA'):
            try:
                prefs.compute_device_type = kind; prefs.get_devices()
                if any(d.type == kind for d in prefs.devices):
                    for d in prefs.devices: d.use = d.type == kind
                    break
            except Exception: pass
    W, H = job.get('res', [1920, 1080]); fps = job.get('fps', 30); n = int(round(job['dur'] * fps))
    sc.render.resolution_x, sc.render.resolution_y = W, H; sc.render.resolution_percentage = 100
    sc.cycles.samples = job.get('samples', 96); sc.cycles.use_denoising = True
    sc.view_settings.view_transform = 'AgX'; sc.view_settings.look = 'AgX - Base Contrast' if False else 'None'
    sc.render.film_transparent = False
    kind = job['kind']; T = None
    regs = job.get('regions', [])
    if kind == 'globe':
        day = os.path.join(MAP, 'bluemarble.jpg'); job['_day'] = day
        if regs:
            from PIL import Image
            im = Image.open(day); Wt, Ht = im.size
            ms = region_mask(regs, Wt // 4, Ht // 4, -180, -90, 180, 90)
            rgba = np.zeros((Ht // 4, Wt // 4, 4), np.float32)
            for rg, m in zip(regs, ms):
                c = rg.get('color', [0.75, 0.18, 0.14]); a = np.clip(rg.get('alpha', 0.65) * m * 1.7, 0, 1)
                rgba[..., :3] = rgba[..., :3] * (1 - a[..., None]) + np.array(c) * a[..., None]; rgba[..., 3] = np.maximum(rgba[..., 3], a)
            p = os.path.join(out, job['key'] + '_reg.png'); Image.fromarray((rgba[::-1] * 255).astype(np.uint8)[::-1]).save(p); job['_regmask'] = p
        build_globe(job); camf = globe_cam
        lift = lambda lon, lat, alt=0: ll2v(lon, lat, R * 1.002 + alt)
    else:
        T = Terr(kind, exag=job.get('exag', 1.6)); job['_sat'] = os.path.join(MAP, f'{kind}_sat.jpg')
        if regs:
            from PIL import Image
            Wt, Ht = Image.open(job['_sat']).size
            ms = region_mask(regs, Wt, Ht, T.lon0, T.lat0, T.lon1, T.lat1, merc=True)
            rgba = np.zeros((Ht, Wt, 4), np.float32)
            for rg, m in zip(regs, ms):
                c = rg.get('color', [0.75, 0.18, 0.14]); a = np.clip(rg.get('alpha', 0.55) * m * 1.7, 0, 1)
                rgba[..., :3] = rgba[..., :3] * (1 - a[..., None]) + np.array(c) * a[..., None]; rgba[..., 3] = np.maximum(rgba[..., 3], a)
            p = os.path.join(out, job['key'] + '_reg.png'); Image.fromarray((rgba * 255).astype(np.uint8)).save(p); job['_regmask'] = p
        build_terrain(job, T); camf = lambda k: terr_cam(T, k)
        lift = lambda lon, lat, alt=0: T.v(lon, lat, alt)
    # routes (drawn on with an animated bevel factor), markers, optional plane riding the route
    routes = []
    for i, rt in enumerate(job.get('routes', [])):
        mat = emit_mat(f'rt{i}', rt.get('color', [1.0, 0.82, 0.45]), rt.get('glow', 3.2))
        if kind == 'globe':
            P = []
            for a, b in zip(rt['pts'][:-1], rt['pts'][1:]): P += gc_points(a, b, arc=rt.get('arc', 0.12))
        else:
            W_ = []
            for q in rt['pts']:
                x_, y_ = T.xy(q[0], q[1]); alt = q[2] if len(q) > 2 else 0
                z_ = alt * T.k * T.exag if len(q) > 2 else T.height(q[0], q[1]) + 0.3
                W_.append(mathutils.Vector((x_, y_, z_)))
            W_ = [W_[0]] + W_ + [W_[-1]]; P = []
            for i_ in range(1, len(W_) - 2):
                p0, p1, p2, p3 = W_[i_ - 1], W_[i_], W_[i_ + 1], W_[i_ + 2]
                for s_ in range(48):
                    t_ = s_ / 48
                    P.append(0.5 * ((2 * p1) + (-p0 + p2) * t_ + (2 * p0 - 5 * p1 + 4 * p2 - p3) * t_ ** 2 + (-p0 + 3 * p1 - 3 * p2 + p3) * t_ ** 3))
            P.append(W_[-2])
        width = rt.get('width', 0.008 if kind == 'globe' else 0.25)
        ob = tube(f'route{i}', [tuple(p) for p in P], mat, width); routes.append((ob, rt, P))
        if rt.get('plane'):
            pm = emit_mat(f'pl{i}', (1, 1, 1), 3.0); rt['_plane'] = plane_mesh(rt.get('plane_scale', 6.0), pm)
    for i, mk in enumerate(job.get('markers', [])):
        p = lift(mk['lon'], mk['lat'], 0)
        bpy.ops.mesh.primitive_uv_sphere_add(radius=mk.get('size', 0.05 if kind == 'globe' else 1.0), location=p); o = bpy.context.object
        o.data.materials.append(emit_mat(f'mk{i}', mk.get('color', [1, 0.35, 0.25]), 20.0)); mk['_ob'] = o
    cam = bpy.data.objects.new('cam', bpy.data.cameras.new('cam')); sc.collection.objects.link(cam); sc.camera = cam
    cam.data.clip_start = 0.01; cam.data.clip_end = 100000; cam.data.sensor_fit = 'VERTICAL'
    keys = job['cam']
    def cam_at(u):
        if len(keys) == 1: return camf(keys[0])
        uu = ease(u) * (len(keys) - 1); i = min(int(uu), len(keys) - 2); f = uu - i
        a, b = camf(keys[i]), camf(keys[i + 1])
        return a[0].lerp(b[0], f), a[1].lerp(b[1], f), a[2] + (b[2] - a[2]) * f
    fr = os.path.join(out, job['key'] + '_frames'); os.makedirs(fr, exist_ok=True)
    lo, hi = 0, n
    if job.get('_part'): k, m = job['_part']; lo, hi = n * k // m, n * (k + 1) // m
    for fi in range(lo, hi):
        t = fi / fps; u = fi / max(1, n - 1)
        e, tg, fov = cam_at(u); cam.location = e; cam.rotation_mode = 'QUATERNION'
        up = tg.normalized() if kind == 'globe' else mathutils.Vector((0, 0, 1))
        cam.rotation_quaternion = (tg - e).to_track_quat('-Z', 'Y')
        cam.data.angle_y = math.radians(fov)
        for ob, rt, P in routes:
            g = ease((u - rt.get('t0', 0.1)) / max(1e-3, rt.get('t1', 0.7) - rt.get('t0', 0.1)))
            ob.data.bevel_factor_start = 0.0; ob.data.bevel_factor_end = max(0.001, g); ob.hide_render = g <= 0.001
            if rt.get('_plane') is not None:
                idx = min(len(P) - 2, int(g * (len(P) - 1))); p0, p1 = P[idx], P[idx + 1]
                po = rt['_plane']; po.location = p0; d = (p1 - p0)
                if d.length > 1e-6: po.rotation_mode = 'QUATERNION'; po.rotation_quaternion = d.to_track_quat('X', 'Z')
                po.hide_render = g <= 0.001 or g >= 0.999
        for mk in job.get('markers', []):
            a = ease((u - mk.get('t0', 0)) / 0.08); pulse = 1 + 0.25 * math.sin(t * 5)
            s = max(0.001, a * pulse); mk['_ob'].scale = (s, s, s); mk['_ob'].hide_render = a <= 0
        sc.render.filepath = os.path.join(fr, 'raw.png'); bpy.ops.render.render(write_still=True)
        rgb = cv2.imread(os.path.join(fr, 'raw.png'))[..., ::-1]
        labs = []
        for lab in job.get('labels', []):
            a = min(1, max(0, (u - lab.get('t0', 0)) / 0.06)) * min(1, max(0, (lab.get('t1', 1.2) - u) / 0.06))
            if a <= 0: continue
            p = lift(lab['lon'], lab['lat'], 0); c = world_to_camera_view(sc, cam, p)
            if c.z > 0 and 0 <= c.x <= 1 and 0 <= c.y <= 1:
                if kind == 'globe' and (p - cam.location).length > (cam.location.length ** 2 - R * R) ** 0.5 + 0.2: continue   # behind the horizon
                labs.append((c.x * W, (1 - c.y) * H, lab, a))
        img2 = frame_post(rgb, labs, t, job)
        cv2.imwrite(os.path.join(fr, f'{fi:05d}.png'), img2[..., ::-1])
        print(f"{job['key']} frame {fi + 1}/{n}", flush=True)
    ff = shutil.which('ffmpeg') or __import__('imageio_ffmpeg').get_ffmpeg_exe()
    tag = f".p{job['_part'][0]:03d}" if job.get('_part') else ''
    tmp = os.path.join(out, job['key'] + tag + '.tmp.mp4')
    subprocess.run([ff, '-y', '-v', 'error', '-framerate', str(fps), '-start_number', str(lo), '-i', os.path.join(fr, '%05d.png'),
                    '-c:v', 'libx264', '-preset', 'slow', '-crf', '14', '-pix_fmt', 'yuv420p', tmp], check=True)
    os.replace(tmp, os.path.join(out, job['key'] + tag + '.mp4')); shutil.rmtree(fr, ignore_errors=True)
    return dict(key=job['key'], mode='map3d', frames=hi - lo, total_s=round(time.time() - t_start, 1))


if __name__ == '__main__':
    jobs = json.load(open(sys.argv[1])); out = sys.argv[2]; os.makedirs(out, exist_ok=True)
    only = sys.argv[3:] or None
    for j in jobs:
        if only and j['key'] not in only: continue
        print(json.dumps(render_map_job(j, out, os.environ.get('KWC_DEV', 'CPU'))))
