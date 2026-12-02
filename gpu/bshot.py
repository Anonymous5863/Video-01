"""Render animated photoreal shots with Blender Cycles on whatever GPU this machine has.

usage: python bshot.py jobs.json OUTDIR [worker_index num_workers]
Each job: {key, world, env, night, gain, res, samples, fps, dur, cam:[[eye,tgt,fov],[eye,tgt,fov]],
           ease, mblur, post:{exposure,fog:[[r,g,b],dens]}, plate:true}
Writes OUTDIR/<key>.mp4 plus OUTDIR/<key>_plate.exr (first frame beauty+depth) and a log.
"""
import os, sys, json, time, math, subprocess, shutil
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


def safe_render(sc, dev):
    """Render; if the GPU denoiser can't be created on this driver, retry with CPU denoising."""
    try:
        bpy.ops.render.render(write_still=True)
    except RuntimeError as e:
        if 'denois' not in str(e).lower(): raise
        print('GPU denoiser unavailable, using CPU denoiser:', e, flush=True); set_denoiser(sc, dev, gpu=False)
        bpy.ops.render.render(write_still=True)


WORLD_CACHE = {}
def build_world(job):
    key = (job['world'], job.get('night', 0.25), job.get('gain', 1.0), job['env'])
    if WORLD_CACHE.get('key') == key: return
    import worlds as W
    B.reset(); B.materials(night=job.get('night', 0.25), window_gain=job.get('gain', 1.0))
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
            ld = bpy.data.lights.new('p', 'POINT'); ld.color = col; ld.energy = inten * rad * rad * job.get('light_gain', 12.0)
            ld.shadow_soft_size = 0.15; ob = bpy.data.objects.new('p', ld); bpy.context.scene.collection.objects.link(ob)
            ob.location = (pos[0], -pos[2], pos[1])
    else:
        import scenes
        if w not in scenes.SCENES: raise ValueError('unknown world ' + w)
        scenes.SCENES[w](job); WORLD_CACHE['key'] = key; return
    B.world(job['env'])
    WORLD_CACHE['key'] = key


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


def render_plate_job(job, out, dev, part=None):
    """One path-traced plate (2x output res, with overscan) + depth, then 2.5D camera projection for every frame."""
    import plate2d, cv2
    t0 = time.time(); build_world(job); sc = bpy.context.scene
    W, H = job.get('res', [1920, 1080]); fps = job.get('fps', 30); n = max(1, int(round(job.get('dur', 4.0) * fps)))
    ps = job.get('plate_scale', 2.0); ov = job.get('overscan', 1.25)
    e0, t0c, f0 = cam_at(job, 0.5)                               # mid-move camera: smallest parallax error both ways
    pf = math.degrees(2 * math.atan(math.tan(math.radians(f0) / 2) * ov))
    lo, hi = (0, n) if not part else (n * part[0] // part[1], n * (part[0] + 1) // part[1]); tag = f'.p{part[0]:03d}' if part else ''
    plate_exr = os.path.join(out, job['key'] + '_plate.exr')
    if not os.path.exists(plate_exr):
        ob = B.camera(e0, t0c, f0, res=(int(W * ps), int(H * ps)), overscan=ov); ob.data.clip_start = job.get('near', 0.05)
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
    rgb, z, _ = X.beauty_depth(plate_exr); pl = plate2d.Plate(rgb.astype(np.float32), z, e0, t0c, pf)
    pp = job.get('post', {}); fog = pp.get('fog'); fog = (tuple(fog[0]), fog[1], 0) if fog else None
    fr = os.path.join(out, job['key'] + tag + '_frames'); os.makedirs(fr, exist_ok=True); times = []; holes = []
    for i in range(lo, hi):
        ti = time.time(); acc = None; dsum = None
        for sub in (-0.25, 0.25):                                # two sub-frames per frame = natural motion blur
            u = min(1.0, max(0.0, (i + 0.5 + sub * job.get('mblur', 0.5) * 2) / n)) if n > 1 else 0.0
            e, t, f = cam_at(job, u); img, dep, hole = pl.view(e, t, f, W, H); holes.append(hole)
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


def render_job(job, out, dev, part=None):
    if job.get('mode') == 'mg': return render_mg_job(job, out)
    if job.get('mode') == 'plate': return render_plate_job(job, out, dev, part)
    t0 = time.time(); build_world(job); tb = time.time() - t0
    sc = bpy.context.scene
    W, H = job.get('res', [1920, 1080]); fps = job.get('fps', 30)
    n = max(1, int(round(job.get('dur', 4.0) * fps)))
    ob = B.camera((0, 10, 10), (0, 0, 0), 40, res=(W, H))
    ob.data.clip_start = job.get('near', 0.05)
    # keyframe the whole move so Cycles motion blur sees real camera velocity
    for i in range(n):
        e, t, f = cam_at(job, i / max(1, n - 1))
        set_cam(ob, e, t, f)
        ob.keyframe_insert('location', frame=i + 1); ob.keyframe_insert('rotation_quaternion', frame=i + 1)
        ob.data.keyframe_insert('lens', frame=i + 1)
    sc.frame_start, sc.frame_end = 1, n; sc.render.fps = fps
    if job.get('planes'):
        import scenes
        for k, pl in enumerate(job['planes']):
            root = scenes.airliner(f'plane{k}', pl.get('scale', 1.0)); scenes.fly(root, pl['path'], n, pl.get('bank', 25.0))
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
    times = []; rtimes = []
    lo, hi = 0, n; tag = ''
    if part:
        k, m = part; lo, hi = n * k // m, n * (k + 1) // m; tag = f'.p{k:03d}'
        if hi <= lo: return dict(key=job['key'], frames=0, part=k)
    for i in range(lo, hi):
        ti = time.time(); sc.frame_set(i + 1)
        exr = os.path.join(fr, 'f.exr'); sc.render.filepath = exr
        safe_render(sc, dev); tr = time.time() - ti
        rgb, z, _ = X.beauty_depth(exr)
        if vec_blur:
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
        img = P.finish(rgb, z, job['env'], fog=fog, exposure=pp.get('exposure', 1.0), bloom=pp.get('bloom', 0.35),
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


def main():
    jobs = json.load(open(sys.argv[1])); out = sys.argv[2]; os.makedirs(out, exist_ok=True)
    k, nw = (int(sys.argv[3]), int(sys.argv[4])) if len(sys.argv) > 4 else (0, 1)
    split_frames = os.environ.get('KWC_SPLIT') == 'frames'   # every worker renders a slice of every shot
    if split_frames:  # animated shots: every worker renders a slice; plate shots: whole shot to one worker
        plates = [j for j in jobs if j.get('mode') in ('plate', 'mg')]; anim = [j for j in jobs if j.get('mode') not in ('plate', 'mg')]
        mine = [j for i, j in enumerate(plates) if i % nw == k] + anim
    else:
        mine = [j for i, j in enumerate(jobs) if i % nw == k]
    B.reset(); dev = setup_gpu(); print('DEVICE', dev, flush=True)
    if os.environ.get('KWC_REQUIRE_GPU') == '1' and dev == 'CPU':
        print('GPU expected but Cycles found none: refusing to burn GPU quota on CPU', flush=True); sys.exit(5)
    log = []
    for j in mine:
        if j.get('mode') == 'mg':
            r = render_job(j, out, dev); log.append(r); print('DONE', json.dumps(r), flush=True)
            json.dump(log, open(os.path.join(out, f'log_{k}.json'), 'w'), indent=1); continue
        B.reset(); WORLD_CACHE.clear(); build_world(j); dev = setup_gpu()
        r = render_job(j, out, dev, (k, nw) if split_frames and j.get('mode') not in ('plate', 'mg') else None); log.append(r); print('DONE', json.dumps(r), flush=True)
        json.dump(log, open(os.path.join(out, f'log_{k}.json'), 'w'), indent=1)


if __name__ == '__main__':
    main()
