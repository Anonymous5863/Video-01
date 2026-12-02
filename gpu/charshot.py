"""Character shot = two path-traced plates (neutral / red, same set, different pose of the head) + a 2.5D push-in.

  python3 charshot.py plate CFG.json STATE K T     -> renders horizontal strip K of T (border render, padded) as EXR
  python3 charshot.py film  CFG.json OUTDIR         -> stitches strips, projects the slow push for both states -> mp4s

CFG: {"key", "person": {"kind": "scan"|"rp", "fbx", "tex": {...}, "height"}, "pose": {...}, "office_tex", "dur",
      "eye0", "eye1", "tgt", "lens", "fstop", "res": [W, H], "overscan", "samples", "out"}
Blender coordinates (Z up); the projector works in engine coordinates (x, y-up, z) = (x, z, -y).
"""
import json, math, os, subprocess, sys, time
import numpy as np
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)


def eng(p): return (p[0], p[2], -p[1])


def lerp(a, b, u): return tuple(x + (y - x) * u for x, y in zip(a, b))


def ease(u): return u * u * (3 - 2 * u)


def cam(cfg, state):
    """Per-state camera (the reveal can be a different set-up from the establishing shot)."""
    c = dict(eye0=cfg['eye0'], eye1=cfg['eye1'], tgt=cfg['tgt'], lens=cfg['lens'], fstop=cfg['fstop'])
    c.update(cfg.get('cams', {}).get(state, {})); return c


def build(cfg, state):
    import bpy, character as C
    bpy.ops.wm.read_factory_settings(use_empty=True)
    C.scene_setup(samples=cfg.get('samples', 160), noise=cfg.get('noise', 0.008))
    P = cfg.get('person') or {'kind': 'none'}; look = 'down' if state == 'neutral' else 'camera'; arm = None
    if P['kind'] == 'scan': arm, body = C.import_scan(P['fbx'], P['tex'], P.get('height', 1.70))
    elif P['kind'] == 'rp': arm, body = C.import_person(P['fbx'], P['tex'])
    if arm is not None:
        po = cfg.get('pose', {}); C.pose_seated(arm, look=look, ua=tuple(po.get('ua', (0.2, -0.3, -0.95))), la=tuple(po.get('la', (-0.4, -0.9, -0.1))), ha=tuple(po.get('ha', (-0.3, -0.95, -0.12))))
        C.seat(arm, po.get('seat', 0.47))
        if P.get('collar'): C.collar(arm, body, drop=P.get('collar_drop', 0.01))
    ob = C.office(dict(tex=cfg['office_tex'], haze=cfg.get('haze', 0.05), lamp_prop=cfg.get('lamp_prop')), cash=cfg.get('cash', True)); C.set_state(ob, state)
    if arm is not None: head = C.bone_world(arm, 'head'); face = (head.x, head.y - 0.08, head.z + 0.08)
    else: face = tuple(cfg.get('focus', cfg['tgt']))
    if arm is None and cfg.get('chair_turn'):           # the chair he just got up from, left turned toward the door
        import bpy as _b, mathutils as _mu
        piv = _mu.Vector((0, 0.1, 0)); R = _mu.Matrix.Rotation(math.radians(cfg['chair_turn']), 4, 'Z')
        for o in _b.data.objects:
            if o.name.startswith('chair'): o.matrix_world = _mu.Matrix.Translation(piv) @ R @ _mu.Matrix.Translation(-piv) @ o.matrix_world
    for sm in cfg.get('smoke', []): C.smoke(sm['base'], sm.get('height', 0.55), sm.get('seed', 3), sm.get('density', 6.0))
    W, H = cfg['res']; ov = cfg.get('overscan', 1.1); ps = cfg.get('plate_scale', 1.0); c = cam(cfg, state)
    mid = lerp(c['eye0'], c['eye1'], 0.5)
    C.camera(mid, c['tgt'], lens=c['lens'] / ov, fstop=c['fstop'], focus=face, res=(int(W * ps * ov), int(H * ps * ov)))
    return mid, face


def plate(cfg, state, k, T, dev='CPU'):
    import bpy
    mid, face = build(cfg, state); sc = bpy.context.scene
    if dev != 'CPU': sc.cycles.device = 'GPU'
    Hp = sc.render.resolution_y; pad = 24
    r0, r1 = Hp * k // T, Hp * (k + 1) // T; r0p, r1p = max(0, r0 - pad), min(Hp, r1 + pad)
    sc.render.use_border = True; sc.render.use_crop_to_border = True
    sc.render.border_min_x, sc.render.border_max_x = 0.0, 1.0
    sc.render.border_min_y, sc.render.border_max_y = 1 - r1p / Hp, 1 - r0p / Hp
    ims = sc.render.image_settings
    try: ims.media_type = 'MULTI_LAYER_IMAGE'
    except Exception: pass
    ims.file_format = 'OPEN_EXR_MULTILAYER'; ims.color_depth = '32'; ims.exr_codec = 'ZIP'
    os.makedirs(cfg['out'], exist_ok=True)
    sc.render.filepath = os.path.join(cfg['out'], f"{cfg['key']}_{state}_tile_{k:03d}_{r0}_{r1}_{r0p}.exr"); t = time.time()
    bpy.ops.render.render(write_still=True)
    print(f"{state} strip {k}/{T} rows {r0}-{r1} of {Hp} in {time.time()-t:.0f}s", flush=True)


def stitch(cfg, state):
    import exrio as X, glob, re
    tiles = sorted(glob.glob(os.path.join(cfg['out'], f"{cfg['key']}_{state}_tile_*.exr")))
    rows = []
    for t in tiles:
        k, r0, r1, r0p = map(int, re.search(r'_tile_(\d+)_(\d+)_(\d+)_(\d+)\.exr', t).groups())
        rgb, z, _ = X.beauty_depth(t); a = r0 - r0p; rows.append((r0, rgb[a:a + (r1 - r0)], z[a:a + (r1 - r0)]))
    rows.sort(key=lambda x: x[0])
    return np.concatenate([r[1] for r in rows]), np.concatenate([r[2] for r in rows])


def film(cfg, outdir, ffmpeg_bin='ffmpeg'):
    import plate2d, post4 as P, cv2
    W, H = cfg['res']; fps = cfg.get('fps', 30); n = int(round(cfg['dur'] * fps)); ov = cfg.get('overscan', 1.1); exp = None
    for state in ('neutral', 'red'):
        c = cam(cfg, state)
        fov = math.degrees(2 * math.atan(36 * H / W / 2 / c['lens'])); pf = math.degrees(2 * math.atan(math.tan(math.radians(fov) / 2) * ov))
        mid = lerp(c['eye0'], c['eye1'], 0.5)
        rgb, z = stitch(cfg, state)
        pl = plate2d.Plate(rgb[..., :3].astype(np.float32), z, eng(mid), eng(c['tgt']), pf)
        e_state = P.auto_exposure(rgb, cfg.get('env', 'interior'), cfg.get('exposure', 1.0)) if state == 'neutral' else (exp or 1.0) * cfg.get('red_exposure', 1.0)
        exp = exp or e_state
        fr = os.path.join(outdir, f"{cfg['key']}_{state}_frames"); os.makedirs(fr, exist_ok=True)
        for i in range(n):
            acc = None
            for sub in (-0.25, 0.25):
                u = ease(min(1, max(0, (i + 0.5 + sub * 0.5) / n)))
                img, dep, hole = pl.view(eng(lerp(c['eye0'], c['eye1'], u)), eng(c['tgt']), fov, W, H)
                acc = img if acc is None else acc + img
            img = acc / 2
            g = cfg.get('grade_red' if state == 'red' else 'grade')
            out8 = P.finish(img, np.where(dep <= 0, 1e10, dep), cfg.get('env', 'interior'), fog=None, exposure=e_state,
                            bloom=cfg.get('bloom', 0.3), grade=g, vig=cfg.get('vig', 0.42), grain=cfg.get('grain', 0.014), seed=i)
            cv2.imwrite(os.path.join(fr, f'{i:05d}.png'), out8[..., ::-1])
        base = cfg.get('base', cfg['key']); suf = cfg.get('suffix', '_hq')
        tmp = os.path.join(outdir, f"{base}{'' if state == 'neutral' else '_red'}{suf}.tmp.mp4")
        subprocess.run([ffmpeg_bin, '-y', '-v', 'error', '-framerate', str(fps), '-i', os.path.join(fr, '%05d.png'), '-c:v', 'libx264',
                        '-preset', 'slow', '-crf', '14', '-pix_fmt', 'yuv420p', tmp], check=True)
        os.replace(tmp, tmp.replace('.tmp.mp4', '.mp4')); print('wrote', tmp.replace('.tmp.mp4', '.mp4'), flush=True)


if __name__ == '__main__':
    cfg = json.load(open(sys.argv[2]))
    if sys.argv[1] == 'plate': plate(cfg, sys.argv[3], int(sys.argv[4]), int(sys.argv[5]))
    else: film(cfg, sys.argv[3])
