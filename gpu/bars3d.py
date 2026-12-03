"""3D density comparison (Fern style): frosted glass columns rise on a dark reflective floor, then the Walled City's
column rises ~45x past Manhattan's while the camera cranes up after it. mode='bars3d'.
job: {key, dur, fps, res, samples, bars:[{name, value, sub, hero}], unit: people/km2 per scene unit}"""
import os, math, json, time, shutil, subprocess
import numpy as np
import bpy, mathutils
from bpy_extras.object_utils import world_to_camera_view
import map3d as M


def glass(name, col, emit=0.0, rough=0.28):
    m = bpy.data.materials.new(name); nt, N, L = M.nodes(m)
    b = N.new('ShaderNodeBsdfPrincipled'); b.inputs['Base Color'].default_value = (*col, 1); b.inputs['Roughness'].default_value = rough
    b.inputs['Transmission Weight'].default_value = 0.65; b.inputs['IOR'].default_value = 1.45
    b.inputs['Emission Color'].default_value = (*col, 1); b.inputs['Emission Strength'].default_value = emit
    o = N.new('ShaderNodeOutputMaterial'); L.new(b.outputs[0], o.inputs[0]); return m


def render_bars_job(job, out, dev='CPU', part=None):
    import cv2
    t0 = time.time(); sc = M.reset(); M.render_map_job.__globals__  # share helpers
    if dev != 'CPU':
        sc.cycles.device = 'GPU'; pr = bpy.context.preferences.addons['cycles'].preferences
        for k in ('OPTIX', 'CUDA'):
            try:
                pr.compute_device_type = k; pr.get_devices()
                if any(d.type == k for d in pr.devices):
                    for d in pr.devices: d.use = d.type == k
                    break
            except Exception: pass
    W, H = job.get('res', [1920, 1080]); fps = job.get('fps', 30); n = int(round(job['dur'] * fps))
    sc.render.resolution_x, sc.render.resolution_y = W, H; sc.cycles.samples = job.get('samples', 128); sc.cycles.use_denoising = True
    sc.view_settings.view_transform = 'AgX'
    unit = job.get('unit', 10000.0); bars = job['bars']; gap = 2.4
    # floor: dark, softly reflective, with a faint grid
    bpy.ops.mesh.primitive_plane_add(size=400); fl = bpy.context.object
    fm = bpy.data.materials.new('floor'); nt, N, L = M.nodes(fm); fl.data.materials.append(fm)
    b = N.new('ShaderNodeBsdfPrincipled'); b.inputs['Base Color'].default_value = (0.012, 0.013, 0.016, 1); b.inputs['Roughness'].default_value = 0.18
    tc = N.new('ShaderNodeTexCoord'); br = N.new('ShaderNodeTexBrick'); br.inputs['Scale'].default_value = 0.25; br.inputs['Mortar Size'].default_value = 0.004
    br.inputs['Color1'].default_value = (0.012, 0.013, 0.016, 1); br.inputs['Color2'].default_value = (0.012, 0.013, 0.016, 1); br.inputs['Mortar'].default_value = (0.05, 0.055, 0.065, 1)
    L.new(tc.outputs['Object'], br.inputs['Vector']); L.new(br.outputs['Color'], b.inputs['Base Color'])
    o = N.new('ShaderNodeOutputMaterial'); L.new(b.outputs[0], o.inputs[0])
    # light: big soft key from above-left, cool rim from behind, faint haze
    bpy.ops.object.light_add(type='AREA', location=(-8, -6, 14)); k = bpy.context.object; k.data.energy = 9000; k.data.size = 10
    k.rotation_euler = (math.radians(35), 0, math.radians(-50))
    bpy.ops.object.light_add(type='AREA', location=(6, 14, 6)); r = bpy.context.object; r.data.energy = 4000; r.data.size = 6; r.data.color = (0.6, 0.75, 1.0)
    r.rotation_euler = (math.radians(-70), 0, math.radians(160))
    w = sc.world.node_tree.nodes['Background']; w.inputs[0].default_value = (0.01, 0.012, 0.018, 1); w.inputs[1].default_value = 1.0
    xs = [(i - (len(bars) - 1) / 2) * gap for i in range(len(bars))]; obs = []
    for i, bar in enumerate(bars):
        bpy.ops.mesh.primitive_cube_add(size=1, location=(xs[i], 0, 0)); c = bpy.context.object
        bev = c.modifiers.new('b', 'BEVEL'); bev.width = 0.03; bev.segments = 3
        c.data.materials.append(glass(f'g{i}', (0.86, 0.12, 0.08) if bar.get('hero') else (0.82, 0.86, 0.92), 1.2 if bar.get('hero') else 0.08))
        obs.append(c)
    hero = [i for i, bar in enumerate(bars) if bar.get('hero')][0]; hmax = bars[hero]['value'] / unit
    others = max(bar['value'] for i, bar in enumerate(bars) if i != hero) / unit
    cam = bpy.data.objects.new('cam', bpy.data.cameras.new('cam')); sc.collection.objects.link(cam); sc.camera = cam
    cam.data.clip_end = 5000; cam.data.lens = 40; cam.data.dof.use_dof = True; cam.data.dof.aperture_fstop = 2.8
    fr = os.path.join(out, job['key'] + '_frames'); os.makedirs(fr, exist_ok=True)
    lo, hi = (n * job['_part'][0] // job['_part'][1], n * (job['_part'][0] + 1) // job['_part'][1]) if job.get('_part') else (0, n)
    for fi in range(lo, hi):
        u = fi / max(1, n - 1); t = fi / fps
        for i, (c, bar) in enumerate(zip(obs, bars)):
            if i == hero: g = M.ease((u - 0.38) / 0.45); hgt = max(0.02, bar['value'] / unit * (g ** 1.6))
            else: g = M.ease((u - 0.04 - 0.07 * i) / 0.22); hgt = max(0.02, bar['value'] / unit * g)
            c.scale = (1.2, 1.2, hgt); c.location.z = hgt / 2
        # camera: settle on the small bars, then drop low and wide while the hero column shoots out of frame
        hh = obs[hero].scale.z; cr = M.ease((u - 0.34) / 0.5); xm = sum(xs[:hero] + xs[hero + 1:]) / max(1, len(xs) - 1)
        eye = mathutils.Vector((xm * (1 - cr) + (xm + xs[hero]) / 2 * cr + 1.5 * (1 - u), -(11 - 2.0 * cr) + 0.6 * u, 2.6 - 1.9 * cr))
        tgt = mathutils.Vector((xm * (1 - cr) + (xm + 2 * xs[hero]) / 3 * cr, 0, (others * 0.5 + 0.6) * (1 - cr) + 3.4 * cr))
        cam.data.lens = 40 - 18 * cr
        cam.location = eye; cam.rotation_mode = 'QUATERNION'; cam.rotation_quaternion = (tgt - eye).to_track_quat('-Z', 'Y')
        cam.data.dof.focus_distance = (tgt - eye).length; cam.data.dof.aperture_fstop = 2.8 + 5 * cr
        sc.render.filepath = os.path.join(fr, 'raw.png'); bpy.ops.render.render(write_still=True)
        rgb = cv2.imread(os.path.join(fr, 'raw.png'))[..., ::-1]
        labs = []
        for i, (c, bar) in enumerate(zip(obs, bars)):
            top = mathutils.Vector((c.location.x, 0, c.scale.z + 0.15)); p = world_to_camera_view(sc, cam, top)
            if i == hero and p.y > 0.8:                       # top is out of frame: pin the label where the column leaves the frame
                zz = c.scale.z
                while zz > 0.5 and world_to_camera_view(sc, cam, mathutils.Vector((c.location.x, 0, zz))).y > 0.72: zz *= 0.93
                p = world_to_camera_view(sc, cam, mathutils.Vector((c.location.x + 0.6, 0, zz)))
            a = min(1, max(0, (u - (0.25 if i != hero else 0.82)) / 0.06))
            if a > 0 and 0 < p.x < 1 and 0 < p.y < 1 and p.z > 0:
                labs.append((p.x * W, (1 - p.y) * H, dict(text=bar['name'], sub=f"{bar['value']:,} / km²", size=24 if i != hero else 30, t0=0), a))
        img = M.frame_post(rgb, labs, t, dict(job, grade_sat=0.9))
        cv2.imwrite(os.path.join(fr, f'{fi:05d}.png'), img[..., ::-1]); print(f"{job['key']} frame {fi + 1}/{n}", flush=True)
    ff = shutil.which('ffmpeg') or __import__('imageio_ffmpeg').get_ffmpeg_exe(); tag = f".p{job['_part'][0]:03d}" if job.get('_part') else ''; tmp = os.path.join(out, job['key'] + tag + '.tmp.mp4')
    subprocess.run([ff, '-y', '-v', 'error', '-framerate', str(fps), '-start_number', str(lo), '-i', os.path.join(fr, '%05d.png'), '-c:v', 'libx264', '-preset', 'slow', '-crf', '14', '-pix_fmt', 'yuv420p', tmp], check=True)
    os.replace(tmp, os.path.join(out, job['key'] + tag + '.mp4')); shutil.rmtree(fr, ignore_errors=True)
    return dict(key=job['key'], mode='bars3d', frames=n, total_s=round(time.time() - t0, 1))
