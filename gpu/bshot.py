"""Render animated photoreal shots with Blender Cycles on whatever GPU this machine has.

usage: python bshot.py jobs.json OUTDIR [worker_index num_workers]
Each job: {key, world, env, night, gain, res, samples, fps, dur, cam:[[eye,tgt,fov],[eye,tgt,fov]],
           ease, mblur, post:{exposure,fog:[[r,g,b],dens]}, plate:true}
Writes OUTDIR/<key>.mp4 plus OUTDIR/<key>_plate.exr (first frame beauty+depth) and a log.
"""
import os, sys, json, time, math, subprocess, shutil, re
import numpy as np
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
import bpy, mathutils
import bcity as B, post4 as P, exrio as X


def setup_gpu(want=None):
    """Enable every CUDA/OptiX device. Returns a short description of what is in use."""
    prefs = bpy.context.preferences.addons['cycles'].preferences
    used = 'CPU'
    for kind in (want or ['OPTIX', 'CUDA']):
        try:
            prefs.compute_device_type = kind
            prefs.get_devices()
            devs = [d for d in prefs.devices if d.type == kind]
            if devs:
                for d in prefs.devices: d.use = (d.type == kind)
                bpy.context.scene.cycles.device = 'GPU'
                used = kind + ':' + ','.join(d.name for d in devs)
                break
        except Exception as e:
            print('gpu', kind, 'unavailable', e)
    return used


from campath import ease, lerp, cam_at


def set_denoiser(sc, dev, gpu=True):
    try: sc.cycles.denoiser = 'OPENIMAGEDENOISE'
    except Exception: pass
    try: sc.cycles.denoising_use_gpu = bool(gpu and dev != 'CPU')
    except Exception: pass
    if dev == 'CPU' and os.environ.get('KWC_GUIDING') == '1':   # path guiding: measured no gain in our alleys (+16% time), opt-in only
        try:
            sc.cycles.use_guiding = True; sc.cycles.use_surface_guiding = True; sc.cycles.use_volume_guiding = True
            sc.cycles.guiding_training_samples = 128
        except Exception: pass


def safe_render(sc, dev):
    """Render; if the GPU denoiser can't be created on this driver, retry with CPU denoising."""
    try:
        bpy.ops.render.render(write_still=True)
    except RuntimeError as e:
        if 'denois' not in str(e).lower(): raise
        print('GPU denoiser unavailable, using CPU denoiser:', e, flush=True); set_denoiser(sc, dev, gpu=False)
        bpy.ops.render.render(write_still=True)


WORLD_CACHE = {}
GEO_KEYS = ('world', 'detail', 'stage', 'demol', 'kind', 'seed', 'length', 'fort', 'sky', 'ratio')
def make_wet(job):
    if not job.get('wet'): return
    for m in bpy.data.materials:
        if not m.use_nodes: continue
        for n in m.node_tree.nodes:
            if n.type == 'BSDF_PRINCIPLED':
                try: n.inputs['Coat Weight'].default_value = job.get('wet_walls', 0.55) if 'ground' not in m.name else 0.9; n.inputs['Coat Roughness'].default_value = 0.04 if 'ground' in m.name else job.get('wet_rough', 0.04)
                except Exception: pass


def relight(job):
    """Same geometry, new lighting: rebuild materials, reassign by name, replace sky and sun."""
    B.materials(night=job.get('night', 0.25), window_gain=job.get('gain', 1.0))
    for ob in bpy.data.objects:
        if ob.type == 'MESH' and ob.data.materials:
            k = 'terrain' if ob.name.startswith('terrain') else ob.name.rsplit('_', 1)[-1]
            if k in B.MATS: ob.data.materials[0] = B.MATS[k]
        if ob.type == 'LIGHT' and ob.name.startswith('sun'): bpy.data.objects.remove(ob, do_unlink=True)
    B.world(job['env']); make_wet(job)
def build_world(job):
    key = (job['world'], job.get('night', 0.25), job.get('gain', 1.0), job['env'])
    if WORLD_CACHE.get('key') == key: return
    geo = tuple(json.dumps(job.get(k), sort_keys=True) for k in GEO_KEYS)
    if WORLD_CACHE.get('geo') == geo and job['world'] in ('kwc', 'kwc_full', 'props', 'demolition'):
        relight(job); WORLD_CACHE['key'] = key; print('relit cached geometry for', job['key'], flush=True); return
    WORLD_CACHE['geo'] = geo
    import worlds as W
    B.reset(); B.materials(night=job.get('night', 0.25), window_gain=job.get('gain', 1.0), mat_scale=job.get('mat_scale', 1.0))
    w = job['world']
    if w in ('kwc', 'kwc_full'):
        B.add_groups(W.kwc_city(job.get('stage', 1.0), detail=job.get('detail', 2)).out(), 'kwc')
        if w == 'kwc_full':
            s = W.surroundings(); W.bay_and_airport(s); B.add_groups(s.out(), 'sur')
            Pm, N, hf = W.terrain_mesh(); B.add_groups({}, 't', terrain_mesh=(Pm, N))
    elif w in ('alley', 'fort', 'apartment', 'factory', 'classroom', 'props', 'demolition', 'park'):
        import worlds2 as W2, worlds3 as W3
        L = []
        if w == 'alley':
            g, L = W2.alley_world(job.get('kind', 'normal'), job.get('length', 140), seed=job.get('seed', 3), people=job.get('people', 0)); g = g.out()
        elif w == 'fort':
            g = W2.fort_world(**job.get('fort', {})).out(); B.add_groups(W.terrain_group().out(), 'terr')
        elif w == 'apartment': g, L = W2.apartment_world(job.get('seed', 2)); g = g.out()
        elif w == 'factory': g, L = W3.factory_room(job.get('seed', 2)); g = g.out()
        elif w == 'classroom': g, L = W3.classroom(job.get('seed', 4)); g = g.out()
        elif w == 'park': g = W2.park_world(job.get('seed', 9)).out()
        else:
            g = W.kwc_city(job.get('stage', 1.0), demol=job.get('demol'), detail=job.get('detail', 2)).out()
            s2 = W.surroundings(); W.bay_and_airport(s2); B.add_groups(s2.out(), 'sur')
            Pm, N, hf = W.terrain_mesh(); B.add_groups({}, 't', terrain_mesh=(Pm, N))
            if w == 'props': pg, L = W3.street_props(); B.add_groups(pg.out(), 'props')
        B.add_groups(g if isinstance(g, dict) else g.out(), w)
        for (pos, rad, col, inten) in L:       # practical lights from the layout: (position, range, colour, intensity)
            ld = bpy.data.lights.new('p', 'POINT'); ld.color = col; ld.energy = inten * rad * rad * job.get('light_gain', 2.0)
            ld.shadow_soft_size = 0.15; ob = bpy.data.objects.new('p', ld); bpy.context.scene.collection.objects.link(ob)
            ob.location = (pos[0], -pos[2], pos[1])
    else:
        import scenes
        if w not in scenes.SCENES: raise ValueError('unknown world ' + w)
        scenes.SCENES[w](job); make_wet(job); WORLD_CACHE['key'] = key; return
    B.world(job['env']); make_wet(job); add_people(job)
    WORLD_CACHE['key'] = key


def add_people(job):
    """Scanned people placed in the world (engine coords); added after the wet pass so skin/cloth keep their own sheen."""
    if not job.get('persons'): return
    import character as CH
    for p in job['persons']:
        x, y, z = p['pos']
        CH.import_static(p['path'], p['tex'], p.get('height'), loc=(x, -z, y), rot_z=p.get('rot', 0.0))


def apply_dof(ob, job):
    d = job.get('dof')
    if not d: return
    ob.data.dof.use_dof = True; ob.data.dof.aperture_fstop = d['fstop']; ob.data.dof.focus_distance = d['focus']; ob.data.dof.aperture_blades = 7


def clean_state():
    """Undo anything a previous tile may have left on this machine's cached scene (layer-split cut-outs, transparency)."""
    for o in bpy.data.objects:
        if getattr(o, 'is_holdout', False): o.is_holdout = False
    try: bpy.context.scene.render.film_transparent = False
    except Exception: pass


def set_cam(ob, eye, tgt, fov):
    E = mathutils.Vector((eye[0], -eye[2], eye[1])); T = mathutils.Vector((tgt[0], -tgt[2], tgt[1]))
    ob.location = E; ob.rotation_mode = 'QUATERNION'
    ob.rotation_quaternion = (T - E).to_track_quat('-Z', 'Y')
    ob.data.sensor_fit = 'VERTICAL'; ob.data.angle_y = math.radians(fov)


def ffmpeg():
    """Guaranteed encoder: system ffmpeg, else bundled imageio-ffmpeg, else install it on the spot."""
    f = shutil.which('ffmpeg')
    if f: return f
    try:
        import imageio_ffmpeg
    except ImportError:
        subprocess.run([sys.executable, '-m', 'pip', 'install', '-q', 'imageio-ffmpeg'], check=True)
        import imageio_ffmpeg
    return imageio_ffmpeg.get_ffmpeg_exe()


assert ffmpeg(), 'no ffmpeg available'


def clear_eye(eye, tgt):
    """Line-of-sight check (job space: y up). If geometry blocks most of the way to the subject, slide the eye toward the
    target and up in small steps until at least 85% of the sight line is clear. Keeps the framing, never moves past it."""
    dg = bpy.context.evaluated_depsgraph_get(); sc = bpy.context.scene
    to_b = lambda p: mathutils.Vector((p[0], -p[2], p[1]))
    e = list(eye)
    for step in range(30):
        E, T_ = to_b(e), to_b(tgt); d = T_ - E; L = d.length
        hit, loc, *_ = sc.ray_cast(dg, E, d.normalized(), distance=L)
        if not hit or (loc - E).length > 0.85 * L: return e
        e = [e[i] + (tgt[i] - e[i]) * 0.06 for i in range(3)]; e[1] += 1.5
    return e


def render_plate_job(job, out, dev, part=None):
    """One path-traced plate (2x output res, with overscan) + depth, then 2.5D camera projection for every frame."""
    import plate2d, cv2
    t0 = time.time(); sc = bpy.context.scene
    if os.environ.get('KWC_PHASE') != 'B': build_world(job)
    clean_state()
    W, H = job.get('res', [1920, 1080]); fps = job.get('fps', 30); n = max(1, int(round(job.get('dur', 4.0) * fps)))
    ps = job.get('plate_scale', 2.0); ov = job.get('overscan', 1.25)
    e0, t0c, f0 = cam_at(job, job.get('plate_at', 0.5))         # mid-move camera by default: smallest parallax error both ways
    if job.get('plate_cam'): e0, t0c, f0 = job['plate_cam']        # or a fixed plate camera (re-film an existing plate with a new move)
    if job.get('clear', True):
        e1 = clear_eye(e0, t0c)
        if e1 != list(e0):
            d = [e1[i] - e0[i] for i in range(3)]; print(f"{job['key']}: camera moved {[round(x, 1) for x in d]} for a clear view", flush=True)
            job['cam'] = [[[k[0][i] + d[i] for i in range(3)], k[1], k[2]] for k in job['cam']]; e0 = e1
    pf = math.degrees(2 * math.atan(math.tan(math.radians(f0) / 2) * ov))
    lo, hi = (0, n) if not part else (n * part[0] // part[1], n * (part[0] + 1) // part[1]); tag = f'.p{part[0]:03d}' if part else ''
    plate_exr = os.path.join(out, job['key'] + '_plate.exr')
    phase = os.environ.get('KWC_PHASE', '')
    Wp, Hp = int(W * ps * ov), int(H * ps * ov)
    if phase == 'B' and not os.path.exists(plate_exr):
        gaps = missing_rows(job['key'], Hp)
        if gaps:                                   # self-heal: a strip went missing (crash/timeout) -> render just those rows here
            print(f"{job['key']}: healing rows {gaps}", flush=True); build_world(job); heal = os.path.join(out, 'heal'); os.makedirs(heal, exist_ok=True)
            for (g0, g1) in gaps: render_rows(job, g0, g1, Hp, heal, dev, e0, t0c, f0, W, H, ps, ov)
            os.environ['KWC_TILES'] = os.environ.get('KWC_TILES', '.') + os.pathsep + heal
        stitch_plate(job['key'], Hp, plate_exr)
    if phase == 'A':
        k, T = part; pad = 32
        if not os.environ.get('KWC_QUEUE'): k = (k + job.get('_plate_index', 0)) % T   # static split: rotate strips per plate
        r0, r1 = Hp * k // T, Hp * (k + 1) // T; r0p, r1p = max(0, r0 - pad), min(Hp, r1 + pad)
        ob = B.camera(e0, t0c, f0, res=(int(W * ps), int(H * ps)), overscan=ov); ob.data.clip_start = job.get('near', 0.05); apply_dof(ob, job)
        sc.render.use_motion_blur = False; sc.view_layers[0].use_pass_z = True
        sc.cycles.samples = job.get('samples', 512); sc.cycles.use_adaptive_sampling = True; sc.cycles.adaptive_threshold = job.get('noise', 0.01); sc.cycles.seed = 3
        set_denoiser(sc, dev)
        sc.render.use_border = True; sc.render.use_crop_to_border = True
        sc.render.border_min_x, sc.render.border_max_x = 0.0, 1.0
        sc.render.border_min_y, sc.render.border_max_y = 1 - r1p / Hp, 1 - r0p / Hp
        ims = sc.render.image_settings
        try: ims.media_type = 'MULTI_LAYER_IMAGE'
        except Exception: pass
        try: ims.file_format = 'OPEN_EXR_MULTILAYER'
        except Exception: ims.file_format = 'OPEN_EXR'
        ims.color_depth = '16'
        try: ims.exr_codec = 'ZIP'
        except Exception: pass
        tile = os.path.join(out, f"{job['key']}_tile_{k:03d}_{r0}_{r1}_{r0p}.exr"); sc.render.filepath = tile; tr = time.time()
        safe_render(sc, dev); sc.render.use_border = False
        print(f"{job['key']} tile {k}/{T} rows {r0}-{r1} of {Hp} in {time.time()-tr:.0f}s", flush=True)
        return dict(key=job['key'], mode='plate-tile', tile=k, rows=[r0, r1])
    if not os.path.exists(plate_exr):
        ob = B.camera(e0, t0c, f0, res=(int(W * ps), int(H * ps)), overscan=ov); ob.data.clip_start = job.get('near', 0.05); apply_dof(ob, job)
        sc.render.use_motion_blur = False; sc.view_layers[0].use_pass_z = True
        sc.cycles.samples = job.get('samples', 512); sc.cycles.use_adaptive_sampling = True; sc.cycles.adaptive_threshold = job.get('noise', 0.01)
        set_denoiser(sc, dev)
        ims = sc.render.image_settings
        try: ims.media_type = 'MULTI_LAYER_IMAGE'
        except Exception: pass
        try: ims.file_format = 'OPEN_EXR_MULTILAYER'
        except Exception: ims.file_format = 'OPEN_EXR'
        ims.color_depth = '16'
        try: ims.exr_codec = 'ZIP'          # lossless half-float: small enough to publish, reusable for new camera moves
        except Exception: pass
        sc.render.filepath = plate_exr; tr = time.time()
        safe_render(sc, dev); print(f"{job['key']} plate {int(W*ps*ov)}x{int(H*ps*ov)} in {time.time()-tr:.0f}s", flush=True)
    rgb, z, _ = X.beauty_depth(plate_exr)
    if job.get('dof'):   # lens blur scatters depth: remove the speckle (near samples sprinkled into blurred background)
        zc = np.minimum(z.astype(np.float32), 30000.0)
        for _ in range(3): zc = cv2.medianBlur(zc, 5)
        z = np.where(z > 29999, z, zc)
    pl = plate2d.Plate(rgb.astype(np.float32), z, e0, t0c, pf)
    eyes = [cam_at(job, u)[0] for u in np.linspace(0, 1, 9)]
    pure_rot = all(np.linalg.norm(np.asarray(e) - np.asarray(e0)) < 1e-6 for e in eyes)
    if pure_rot:   # the eye never moves: every frame is an exact 2D resample of the plate (no depth, no holes, no DOF edge errors)
        pr, pu, pfw = plate2d.basis(e0, t0c)[1:]; Fp = plate2d.focal(pf, Hp); src = rgb[..., :3].astype(np.float32)
        yy, xx = np.mgrid[0:H, 0:W].astype(np.float32)
        def rot_view(e, t, f):
            _, r, u_, fw = plate2d.basis(e, t); F = plate2d.focal(f, H)
            d = ((xx + 0.5 - W / 2) / F)[..., None] * r + (-(yy + 0.5 - H / 2) / F)[..., None] * u_ + fw
            cz = d @ pfw; mx = (d @ pr) / cz * Fp + Wp / 2 - 0.5; my = -(d @ pu) / cz * Fp + Hp / 2 - 0.5
            mx, my = mx.astype(np.float32), my.astype(np.float32)
            im = cv2.remap(src, mx, my, cv2.INTER_LANCZOS4, borderMode=cv2.BORDER_REFLECT)
            dz = cv2.remap(zsrc, mx, my, cv2.INTER_NEAREST, borderMode=cv2.BORDER_REFLECT)    # depth for rain/fog occlusion
            return np.maximum(im, 0), dz
        zsrc = np.minimum(z.astype(np.float32), 30000.0)
        class _RotPlate:
            def view(self, e, t, f, W_, H_):
                im, dz = rot_view(e, t, f); return im, dz, 0.0
        pl = _RotPlate(); print(f"{job['key']}: static eye -> exact 2D resample path", flush=True)
    pp = dict(job.get('post', {})); fog = pp.get('fog'); fog = (tuple(fog[0]), fog[1], 0) if fog else None
    pp['exposure'] = P.auto_exposure(rgb, job['env'], pp.get('exposure', 1.0)); print(f"{job['key']} auto exposure x{pp['exposure']:.2f}", flush=True)
    fr = os.path.join(out, job['key'] + tag + '_frames'); os.makedirs(fr, exist_ok=True); times = []; holes = []
    rainer = make_rain(job)
    for i in range(lo, hi):
        ti = time.time(); acc = None; dsum = None
        for sub in (-0.25, 0.25):                                # two sub-frames per frame = natural motion blur
            u = min(1.0, max(0.0, (i + 0.5 + sub * job.get('mblur', 0.5) * 2) / n)) if n > 1 else 0.0
            e, t, f = cam_at(job, u); img, dep, hole = pl.view(e, t, f, W, H); holes.append(hole)
            if rainer is not None: img = rainer.render(img, np.where(dep <= 0, 1e10, dep), e, t, f, (i + 0.5 + sub) / fps, intensity=job['rain'].get('intensity', 1.0))
            acc = img if acc is None else acc + img; dsum = dep if dsum is None else np.minimum(dsum, dep)
        img = acc / 2; dsum = np.where(dsum <= 0, 1e10, dsum)
        out8 = P.finish(img, dsum, job['env'], fog=fog, exposure=pp.get('exposure', 1.0), bloom=pp.get('bloom', 0.35),
                        vig=pp.get('vig', 0.35), grain=pp.get('grain', 0.012), seed=i)
        cv2.imwrite(os.path.join(fr, f'{i:05d}.png'), out8[..., ::-1]); times.append(time.time() - ti)
        if i % 30 == 0: print(f"{job['key']} frame {i+1}/{n} {times[-1]:.1f}s holes {holes[-1]*100:.2f}%", flush=True)
    tmp = os.path.join(out, job['key'] + tag + '.tmp.mp4')
    subprocess.run([ffmpeg(), '-y', '-v', 'error', '-framerate', str(fps), '-start_number', str(lo), '-i', os.path.join(fr, '%05d.png'),
                    '-c:v', 'libx264', '-preset', 'slow', '-crf', '14', '-pix_fmt', 'yuv420p', tmp], check=True)
    os.replace(tmp, os.path.join(out, job['key'] + tag + '.mp4')); shutil.rmtree(fr)
    return dict(key=job['key'], mode='plate', frames=hi - lo, frame_s=round(float(np.mean(times)), 2) if times else 0,
                max_hole_pct=round(100 * max(holes), 3) if holes else 0, total_s=round(time.time() - t0, 1), device=dev)


def render_mg_job(job, out):
    import importlib, cv2
    os.environ.setdefault('VROOT', B.PKG); sys.path.insert(0, B.PKG); mg = importlib.import_module('mg')
    fn = mg.MG[job['mg']]; fps = job.get('fps', 30); n = int(round(job['dur'] * fps)); t0 = time.time()
    fr = os.path.join(out, job['key'] + '_frames'); os.makedirs(fr, exist_ok=True)
    for i in range(n):
        img = fn(i / fps, job['dur']); cv2.imwrite(os.path.join(fr, f'{i:05d}.png'), img[..., ::-1])
    tmp = os.path.join(out, job['key'] + '.tmp.mp4')
    subprocess.run([ffmpeg(), '-y', '-v', 'error', '-framerate', str(fps), '-i', os.path.join(fr, '%05d.png'), '-c:v', 'libx264', '-preset', 'slow',
                    '-crf', '14', '-pix_fmt', 'yuv420p', tmp], check=True)
    os.replace(tmp, os.path.join(out, job['key'] + '.mp4')); shutil.rmtree(fr)
    return dict(key=job['key'], mode='mg', frames=n, total_s=round(time.time() - t0, 1))


def make_rain(job):
    if not job.get('rain'): return None
    import rain
    rj = job['rain']; e, t, f = cam_at(job, 0.5)
    if job.get('world') == 'alley':
        return rain.Rain(centre=(0, 10, (e[2] + t[2]) / 2), extent=(1.7, 20, 70), n=rj.get('n', 70000), corridor=1.7, seed=rj.get('seed', 1))
    c = [(e[i] * 0.6 + t[i] * 0.4) for i in range(3)]; c[1] = e[1]
    return rain.Rain(centre=c, extent=rj.get('extent', (140, 70, 140)), n=rj.get('n', 120000), seed=rj.get('seed', 1))


def _tiles(key):
    import glob
    out = []
    for d in os.environ.get('KWC_TILES', '.').split(os.pathsep):
        out += glob.glob(os.path.join(d, '**', f'{key}_tile_*.exr'), recursive=True)
    return out


def missing_rows(key, Hp):
    import re
    cov = np.zeros(Hp, bool)
    for t in _tiles(key):
        m = re.search(r'_tile_(\d+)_(\d+)_(\d+)_(\d+)\.exr$', t)
        if m: cov[int(m.group(2)):int(m.group(3))] = True
    gaps, i = [], 0
    while i < Hp:
        if not cov[i]:
            j = i
            while j < Hp and not cov[j]: j += 1
            gaps.append((i, j)); i = j
        else: i += 1
    return gaps


def render_rows(job, r0, r1, Hp, out, dev, e0, t0c, f0, W, H, ps, ov, pad=32):
    clean_state(); sc = bpy.context.scene; r0p, r1p = max(0, r0 - pad), min(Hp, r1 + pad)
    ob = B.camera(e0, t0c, f0, res=(int(W * ps), int(H * ps)), overscan=ov); ob.data.clip_start = job.get('near', 0.05); apply_dof(ob, job)
    sc.render.use_motion_blur = False; sc.view_layers[0].use_pass_z = True
    sc.cycles.samples = job.get('samples', 512); sc.cycles.use_adaptive_sampling = True; sc.cycles.adaptive_threshold = job.get('noise', 0.01); sc.cycles.seed = 3
    set_denoiser(sc, dev)
    sc.render.use_border = True; sc.render.use_crop_to_border = True
    sc.render.border_min_x, sc.render.border_max_x = 0.0, 1.0; sc.render.border_min_y, sc.render.border_max_y = 1 - r1p / Hp, 1 - r0p / Hp
    ims = sc.render.image_settings
    try: ims.media_type = 'MULTI_LAYER_IMAGE'
    except Exception: pass
    try: ims.file_format = 'OPEN_EXR_MULTILAYER'
    except Exception: ims.file_format = 'OPEN_EXR'
    ims.color_depth = '16'
    try: ims.exr_codec = 'ZIP'
    except Exception: pass
    sc.render.filepath = os.path.join(out, f"{job['key']}_tile_{900 + r0 // 8:03d}_{r0}_{r1}_{r0p}.exr"); safe_render(sc, dev); sc.render.use_border = False


def _tile_rank(path):
    """Newest work wins: this run's own strips, then earlier runs newest-first (paths .../prev/<run_id>/...)."""
    m = re.search(r'[\\/]prev[\\/](\d+)[\\/]', path)
    return (1, -int(m.group(1))) if m else (0, 0)


def stitch_plate(key, Hp, plate_exr):
    """Join padded strips into one plate (beauty + depth). Row by row, the highest-priority strip that has a row wins,
    so re-rendered strips replace older ones exactly and partial overlaps never leave gaps."""
    import OpenEXR
    tiles = sorted(_tiles(key), key=lambda p: (_tile_rank(p), int(re.search(r'_tile_\d+_(\d+)_', p).group(1))))
    if not tiles: raise SystemExit(f'no tiles for {key}')
    seen = np.zeros(Hp, bool); rgb_all = z_all = None; used = 0
    for t in tiles:
        k, r0, r1, r0p = map(int, re.search(r'_tile_(\d+)_(\d+)_(\d+)_(\d+)\.exr$', t).groups()); r1 = min(r1, Hp)
        need = ~seen[r0:r1]
        if r1 <= r0 or not need.any(): continue
        rgb, z, _ = X.beauty_depth(t); a = r0 - r0p
        if rgb_all is None:
            rgb_all = np.zeros((Hp, rgb.shape[1], 4), np.float32); z_all = np.zeros((Hp, rgb.shape[1]), np.float32)
        rows = np.arange(r0, r1)[need]
        rgb4 = rgb[..., :4] if rgb.shape[-1] >= 4 else np.dstack([rgb, np.ones(rgb.shape[:2], np.float32)])
        rgb_all[rows] = rgb4[rows - r0 + a]; z_all[rows] = z[rows - r0 + a]; seen[rows] = True; used += 1
    if not seen.all(): raise SystemExit(f'{key}: stitched {int(seen.sum())} rows, expected {Hp} (missing tiles?)')
    hdr = OpenEXR.File({'compression': OpenEXR.ZIP_COMPRESSION, 'type': OpenEXR.scanlineimage},
                       {'ViewLayer.Combined.RGBA': rgb_all, 'ViewLayer.Depth.Z': z_all})
    hdr.write(plate_exr); print(f'{key}: stitched {used} strips -> {rgb_all.shape[1]}x{Hp} plate', flush=True)

def char_cfg(job, out):
    cfg = dict(job['char'], key=job['key'], out=os.path.join(out, job['key'] + '_tiles'))
    if str(cfg.get('office_tex', '')).startswith('$OFFICE'):          # GitHub machines fetch the CC0 office set themselves
        d = '/tmp/office'
        if not os.path.isdir(d):
            subprocess.run(['git', 'clone', '-q', '--depth', '1', '--single-branch', '-b', 'office-assets',
                            f"https://github.com/{os.environ.get('GITHUB_REPOSITORY', 'Anonymous5863/Video-01')}", d], check=True)
        cfg['office_tex'] = os.path.join(d, 'office', 'office_tex')
    return cfg


def render_char_job(job, out, dev):
    import charshot, glob
    cfg = char_cfg(job, out)
    if os.environ.get('KWC_PHASE') == 'B':      # strips were rendered on the queue: find them among the downloaded tiles
        hits = []
        for d in os.environ.get('KWC_TILES', '.').split(os.pathsep): hits += glob.glob(os.path.join(d, '**', f"{job['key']}_neutral_tile_*.exr"), recursive=True)
        if hits:
            import shutil as _sh
            os.makedirs(cfg['out'], exist_ok=True)
            for d in os.environ.get('KWC_TILES', '.').split(os.pathsep):
                for f in glob.glob(os.path.join(d, '**', f"{job['key']}_*_tile_*.exr"), recursive=True): _sh.copy(f, cfg['out'])
    have = lambda st: glob.glob(os.path.join(cfg['out'], f"{job['key']}_{st}_tile_*.exr"))
    for st in ('neutral', 'red'):
        if not have(st): charshot.plate(cfg, st, 0, 1, dev=dev)
    charshot.film(cfg, out, ffmpeg_bin=ffmpeg()); return dict(key=job['key'], mode='char', device=dev)


def render_job(job, out, dev, part=None):
    if job.get('mode') == 'map3d':
        import map3d; j = dict(job); j['_part'] = part; return map3d.render_map_job(j, out, dev)
    if job.get('mode') == 'bars3d':
        import bars3d; j = dict(job); j['_part'] = part; return bars3d.render_bars_job(j, out, dev)
    if job.get('mode') == 'mg': return render_mg_job(job, out)
    if job.get('mode') == 'char': return render_char_job(job, out, dev)
    if job.get('mode') == 'plate': return render_plate_job(job, out, dev, part)
    t0 = time.time(); build_world(job); tb = time.time() - t0
    sc = bpy.context.scene; clean_state()
    W, H = job.get('res', [1920, 1080]); fps = job.get('fps', 30)
    n = max(1, int(round(job.get('dur', 4.0) * fps)))
    ob = B.camera((0, 10, 10), (0, 0, 0), 40, res=(W, H))
    ob.data.clip_start = job.get('near', 0.05); apply_dof(ob, job)
    # keyframe the whole move so Cycles motion blur sees real camera velocity
    for i in range(n):
        e, t, f = cam_at(job, i / max(1, n - 1))
        set_cam(ob, e, t, f)
        ob.keyframe_insert('location', frame=i + 1); ob.keyframe_insert('rotation_quaternion', frame=i + 1)
        ob.data.keyframe_insert('lens', frame=i + 1)
    sc.frame_start, sc.frame_end = 1, n; sc.render.fps = fps
    plane_objs = []
    for o in [o for o in bpy.data.objects if o.parent is None and o.name.startswith('plane')]:   # aircraft from an earlier tile
        for c in list(o.children_recursive) + [o]: bpy.data.objects.remove(c, do_unlink=True)
    if job.get('planes'):
        import scenes
        os.environ['KWC_PLANE_LIGHTS'] = str(1.0 if job.get('env') == 'night' else 0.12)
        for k, pl in enumerate(job['planes']):
            root = scenes.airliner(f'plane{k}', pl.get('scale', 1.0)); scenes.fly(root, pl['path'], n, pl.get('bank', 25.0))
            plane_objs += [root] + list(root.children_recursive)
    sc.render.use_motion_blur = job.get('mblur', 0.5) > 0
    sc.render.motion_blur_shutter = job.get('mblur', 0.5)
    sc.render.use_persistent_data = True
    sc.cycles.samples = job.get('samples', 128); sc.cycles.max_bounces = 6
    sc.cycles.use_adaptive_sampling = True; sc.cycles.adaptive_threshold = job.get('noise', 0.02)
    set_denoiser(sc, dev)
    sc.view_layers[0].use_pass_z = True
    vec_blur = job.get('mblur', 0.5) > 0 and job.get('mb_mode', 'post') == 'post'
    if vec_blur: sc.render.use_motion_blur = False; sc.view_layers[0].use_pass_vector = True
    ims = sc.render.image_settings
    try: ims.media_type = 'MULTI_LAYER_IMAGE'
    except Exception: pass
    try: ims.file_format = 'OPEN_EXR_MULTILAYER'
    except Exception: ims.file_format = 'OPEN_EXR'
    ims.color_depth = '16'; ims.exr_codec = 'DWAA'
    fr = os.path.join(out, job['key'] + '_frames'); os.makedirs(fr, exist_ok=True)
    pp = job.get('post', {}); fog = pp.get('fog'); fog = (tuple(fog[0]), fog[1], 0) if fog else None
    times = []; rtimes = []; lock_exp = job.get('exposure_lock'); rainer = make_rain(job)
    if lock_exp is None:   # identical probe on every worker -> identical exposure across frame slices (no jumps at joins)
        sc.frame_set(n // 2 + 1); rx, ry, smp = sc.render.resolution_x, sc.render.resolution_y, sc.cycles.samples
        sc.render.resolution_x, sc.render.resolution_y, sc.cycles.samples = rx // 4, ry // 4, 16; sc.cycles.seed = 7
        probe = os.path.join(fr, 'probe.exr'); sc.render.filepath = probe; safe_render(sc, dev)
        sc.render.resolution_x, sc.render.resolution_y, sc.cycles.samples = rx, ry, smp
        prgb, _, _ = X.beauty_depth(probe); lock_exp = P.auto_exposure(prgb, job['env'], pp.get('exposure', 1.0))
        print(f"{job['key']} locked exposure x{lock_exp:.3f} (probe frame {n // 2 + 1})", flush=True)
    lo, hi = 0, n; tag = ''
    if part:
        k, m = part; lo, hi = n * k // m, n * (k + 1) // m; tag = f'.p{k:03d}'
        if hi <= lo: return dict(key=job['key'], frames=0, part=k)
    layer = bool(plane_objs) and job.get('layer_split', True) and len(job['cam']) == 1
    if layer:   # static camera + moving aircraft: path-trace the city ONCE, then only the aircraft per frame (city = holdout)
        pset = set(plane_objs)
        for o in plane_objs: o.hide_render = True
        smp = sc.cycles.samples; sc.cycles.samples = job.get('bg_samples', max(256, smp * 3)); sc.cycles.seed = 11
        sc.frame_set(lo + 1); bgp = os.path.join(fr, 'bg.exr'); sc.render.filepath = bgp; tb0 = time.time(); safe_render(sc, dev)
        bg_rgb, bg_z, _ = X.beauty_depth(bgp); print(f"{job['key']} background plate {time.time()-tb0:.0f}s", flush=True)
        for o in bpy.data.objects:
            if o.type in ('MESH', 'CURVE', 'CURVES', 'FONT') and o not in pset: o.is_holdout = True
        for o in plane_objs: o.hide_render = False
        sc.render.film_transparent = True; sc.cycles.samples = smp
    for i in range(lo, hi):
        ti = time.time(); sc.frame_set(i + 1)
        exr = os.path.join(fr, 'f.exr'); sc.render.filepath = exr
        safe_render(sc, dev); tr = time.time() - ti
        rgb, z, _ = X.beauty_depth(exr)
        if layer:
            a = np.clip(rgb[..., 3:4], 0, 1) if rgb.shape[-1] > 3 else np.zeros(rgb.shape[:2] + (1,), np.float32)
            if vec_blur:
                vec = X.vectors(exr)
                if vec is not None:
                    pre = P.vector_blur(np.dstack([rgb[..., :3], np.ones_like(a)]), vec, job.get('mblur', 0.5))[..., :3]
                    a = P.vector_blur(np.dstack([np.repeat(a, 3, -1), np.ones_like(a)]), vec, job.get('mblur', 0.5))[..., :1]
                    rgb = np.dstack([pre, a])
            if os.environ.get('KWC_DEBUG'): print('layer frame', i, 'rgb ch', rgb.shape, 'alpha sum', float(a.sum()), 'plane rgb max', float(rgb[..., :3].max()), flush=True)
            comp = rgb[..., :3] + bg_rgb[..., :3] * (1 - a)
            z = np.where(a[..., 0] > 0.5, z, bg_z); rgb = np.dstack([comp, np.ones_like(a)]).astype(np.float32)
        if rainer is not None:
            ce, ct, cf = cam_at(job, i / max(1, n - 1))
            rgb = rgb.copy(); rgb[..., :3] = rainer.render(rgb[..., :3].astype(np.float32), z, ce, ct, cf, i / fps, intensity=job['rain'].get('intensity', 1.0))
        if vec_blur and not layer:
            vec = X.vectors(exr)
            if vec is not None: rgb = P.vector_blur(rgb, vec, job.get('mblur', 0.5))
        if i == 0 and job.get('plate', True) and not tag: shutil.copy(exr, os.path.join(out, job['key'] + '_plate.exr'))
        if job.get('flash'):
            ft = i / fps - job['flash'][0]
            if 0 <= ft <= job['flash'][1]:
                f = math.exp(-ft * 2.2) * (1 - math.exp(-ft * 30)); hgt, wid = rgb.shape[:2]
                yy, xx = np.mgrid[0:hgt, 0:wid].astype(np.float32); r = np.sqrt(((xx - wid * 0.5) / wid) ** 2 + ((yy - hgt * 0.45) / hgt) ** 2)
                rgb = rgb.copy(); rgb[..., :3] += (np.array([9.0, 4.5, 1.6], np.float32) * f * np.exp(-r * 3.0)[..., None])
                sh = int(14 * f); rgb = np.roll(rgb, (np.random.randint(-sh, sh + 1), np.random.randint(-sh, sh + 1)), (0, 1)) if sh else rgb
        img = P.finish(rgb, z, job['env'], fog=fog, exposure=lock_exp, bloom=pp.get('bloom', 0.35),
                       vig=pp.get('vig', 0.35), grain=pp.get('grain', 0.012), seed=i)
        import cv2; cv2.imwrite(os.path.join(fr, f'{i:05d}.png'), img[..., ::-1])
        times.append(time.time() - ti); rtimes.append(tr)
        print(f"{job['key']} frame {i+1}/{n} {times[-1]:.1f}s (render {tr:.1f}s, post {times[-1]-tr:.1f}s)", flush=True)
    tmp = os.path.join(out, job['key'] + tag + '.tmp.mp4')
    subprocess.run([ffmpeg(), '-y', '-v', 'error', '-framerate', str(fps), '-start_number', str(lo), '-i', os.path.join(fr, '%05d.png'),
                    '-c:v', 'libx264', '-preset', 'slow', '-crf', '14', '-pix_fmt', 'yuv420p', tmp], check=True)
    os.replace(tmp, os.path.join(out, job['key'] + tag + '.mp4'))
    if not job.get('keep_frames'): shutil.rmtree(fr)
    return dict(key=job['key'], frames=n, build_s=round(tb, 1), frame_s=round(float(np.mean(times)), 2) if times else 0, render_s=round(float(np.mean(rtimes)), 2) if rtimes else 0, mb=job.get('mb_mode', 'post'), device=dev)


def heal_rows(job, r0, r1, out, dev):
    W, H = job.get('res', [1920, 1080]); ps = job.get('plate_scale', 2.0); ov = job.get('overscan', 1.25)
    e0, t0c, f0 = cam_at(job, job.get('plate_at', 0.5))
    if job.get('plate_cam'): e0, t0c, f0 = job['plate_cam']
    Hp = int(H * ps * ov); render_rows(job, r0, r1, Hp, out, dev, e0, t0c, f0, W, H, ps, ov)
    print(f"{job['key']} healed rows {r0}-{r1} of {Hp}", flush=True); return dict(key=job['key'], mode='heal', rows=[r0, r1])


def run_queue(jobs, out, dev, k, nw):
    """Phase A through the shared work-stealing queue (see tilequeue.py)."""
    import tilequeue as Q
    q = Q.Queue(os.environ['KWC_QUEUE'], f'gh{k}'); groups = Q.plan(jobs, nw, GEO_KEYS); log = []; t0 = time.time()
    print(f'queue: {sum(map(len, groups))} tiles in {len(groups)} geometry groups', flush=True)
    for name in q.iterate(groups, k, nw):
        parts = name.split('.'); ji = int(parts[0]); j = jobs[ji]; ts = time.time()
        if parts[1] != 'c':
            if WORLD_CACHE.get('geo') != tuple(json.dumps(j.get(x), sort_keys=True) for x in GEO_KEYS) or j.get('world') not in ('kwc', 'kwc_full', 'props', 'demolition'):
                B.reset(); WORLD_CACHE.clear()
            build_world(j)
        else: WORLD_CACHE.clear()                     # the character set replaces the whole scene
        dev = setup_gpu()
        try:
          if parts[1] == 'c':      # character set: one strip of one lighting state
            import charshot
            cfg = char_cfg(j, out); charshot.plate(cfg, parts[2], int(parts[3]), int(parts[4]), dev=dev); r = dict(key=j['key'], mode='char-tile')
          elif parts[1] == 'h':    # heal tile: exact missing rows of an earlier run's plate
            r = heal_rows(j, int(parts[2]), int(parts[3]), out, dev)
          else:
            r = render_job(j, out, dev, (int(parts[1]), int(parts[2])))
        except (Exception, SystemExit) as ex:
            import traceback; traceback.print_exc(); r = dict(key=j['key'], error=str(ex)[:300]); WORLD_CACHE.clear()
        r['tile'] = name; r['tile_s'] = round(time.time() - ts, 1); log.append(r)
        print('DONE', json.dumps(r), flush=True); json.dump(log, open(os.path.join(out, f'log_{k}.json'), 'w'), indent=1)
    print(f'queue finished: won {q.won} tiles, lost {q.lost} races, {time.time()-t0:.0f}s', flush=True)


def main():
    jobs = json.load(open(sys.argv[1])); out = sys.argv[2]; os.makedirs(out, exist_ok=True)
    k, nw = (int(sys.argv[3]), int(sys.argv[4])) if len(sys.argv) > 4 else (0, 1)
    split_frames = os.environ.get('KWC_SPLIT') == 'frames'   # every worker renders a slice of every shot
    phase = os.environ.get('KWC_PHASE', '')
    if phase == 'A':    # every worker: one strip of EVERY plate (geometry grouped so it's built once), then a slice of every animation
        plates = sorted([j for j in jobs if j.get('mode') == 'plate'], key=lambda j: tuple(json.dumps(j.get(x), sort_keys=True) for x in GEO_KEYS))
        for pi, j in enumerate(plates): j['_plate_index'] = pi
        mine = plates + [j for j in jobs if j.get('mode') not in ('plate', 'mg')]
    elif phase == 'B':  # whole plates (stitch + camera move) and motion graphics, spread across workers
        whole = [j for j in jobs if j.get('mode') in ('plate', 'mg', 'char')]; mine = [j for i, j in enumerate(whole) if i % nw == k]
    elif split_frames:  # animated shots: every worker renders a slice; plate shots: whole shot to one worker
        plates = [j for j in jobs if j.get('mode') in ('plate', 'mg', 'char')]; anim = [j for j in jobs if j.get('mode') not in ('plate', 'mg', 'char')]
        mine = [j for i, j in enumerate(plates) if i % nw == k] + anim
    else:
        mine = [j for i, j in enumerate(jobs) if i % nw == k]
    B.reset(); dev = setup_gpu(); print('DEVICE', dev, flush=True)
    if phase == 'A' and os.environ.get('KWC_QUEUE'):
        return run_queue(jobs, out, dev, k, nw)
    if os.environ.get('KWC_REQUIRE_GPU') == '1' and dev == 'CPU':
        print('GPU expected but Cycles found none: refusing to burn GPU quota on CPU', flush=True); sys.exit(5)
    log = []
    for j in mine:
        if j.get('mode') in ('mg', 'char', 'map3d', 'bars3d'):
            try: r = render_job(j, out, dev)
            except (Exception, SystemExit) as ex:
                import traceback; traceback.print_exc(); r = dict(key=j['key'], error=str(ex)[:300]); WORLD_CACHE.clear()
            log.append(r); print('DONE', json.dumps(r), flush=True)
            json.dump(log, open(os.path.join(out, f'log_{k}.json'), 'w'), indent=1); continue
        if not (phase == 'B' and j.get('mode') == 'plate'):
            if WORLD_CACHE.get('geo') != tuple(json.dumps(j.get(k), sort_keys=True) for k in GEO_KEYS) or j.get('world') not in ('kwc', 'kwc_full', 'props', 'demolition'):
                B.reset(); WORLD_CACHE.clear()
            build_world(j); dev = setup_gpu()
        sliced = (phase == 'A') or (split_frames and j.get('mode') not in ('plate', 'mg'))
        try:
            r = render_job(j, out, dev, (k, nw) if sliced and j.get('mode') != 'mg' else None)
        except (Exception, SystemExit) as ex:            # one broken shot must never take the rest of this machine's work down
            import traceback; traceback.print_exc(); r = dict(key=j['key'], error=str(ex)[:300]); WORLD_CACHE.clear()
        log.append(r); print('DONE', json.dumps(r), flush=True)
        json.dump(log, open(os.path.join(out, f'log_{k}.json'), 'w'), indent=1)


if __name__ == '__main__':
    main()
