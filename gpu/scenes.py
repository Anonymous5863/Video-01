import os
"""Hero motion-graphics scenes built directly in Blender (photoreal Cycles, same pipeline as the city)."""
import bpy, math, os
import bcity as B
from worlds import G

FONT_DIR = os.path.join(B.PKG, 'fonts')


def eng(p):  # engine coords (x, y-up, z) -> Blender (x, -z, y)
    return (p[0], -p[2], p[1])


def emission_mat(name, col, strength):
    m = bpy.data.materials.new(name); m.use_nodes = True; nt = m.node_tree; [nt.nodes.remove(n) for n in list(nt.nodes)]
    o = nt.nodes.new('ShaderNodeOutputMaterial'); e = nt.nodes.new('ShaderNodeEmission')
    e.inputs['Color'].default_value = (*col, 1); e.inputs['Strength'].default_value = strength; nt.links.new(e.outputs[0], o.inputs[0])
    return m


def text(body, pos, size, mat, font='Inter%5Bopsz,wght%5D.ttf', align='CENTER', extrude=0.0):
    cu = bpy.data.curves.new('t', 'FONT'); cu.body = body; cu.size = size; cu.align_x = align; cu.align_y = 'BOTTOM'
    cu.extrude = extrude
    try: cu.font = bpy.data.fonts.load(os.path.join(FONT_DIR, font), check_existing=True)
    except Exception as e: print('font', e)
    ob = bpy.data.objects.new('t', cu); bpy.context.scene.collection.objects.link(ob)
    ob.location = eng(pos); ob.rotation_euler = (math.radians(90), 0, 0)  # stand up, facing the +z (camera) side
    ob.data.materials.append(mat); return ob


def area_light(pos, tgt, size, energy, col=(1, 0.96, 0.9)):
    import mathutils
    ld = bpy.data.lights.new('a', 'AREA'); ld.shape = 'DISK'; ld.size = size; ld.energy = energy; ld.color = col
    ob = bpy.data.objects.new('a', ld); bpy.context.scene.collection.objects.link(ob)
    ob.location = eng(pos); d = mathutils.Vector(eng(tgt)) - mathutils.Vector(eng(pos))
    ob.rotation_mode = 'QUATERNION'; ob.rotation_quaternion = d.to_track_quat('-Z', 'Y')


def blue_hour(sun_el, strength):
    sc = bpy.context.scene; wd = bpy.data.worlds.new('w'); sc.world = wd; wd.use_nodes = True
    nt = wd.node_tree; N = nt.nodes; [N.remove(n) for n in list(N)]
    out = N.new('ShaderNodeOutputWorld'); bg = N.new('ShaderNodeBackground'); sky = N.new('ShaderNodeTexSky')
    try: sky.sky_type = 'NISHITA'
    except Exception: pass
    try: sky.sun_elevation = math.radians(sun_el); sky.sun_rotation = math.radians(250); sky.air_density = 1.6; sky.dust_density = 2.5
    except Exception: pass
    nt.links.new(sky.outputs[0], bg.inputs['Color']); nt.links.new(bg.outputs[0], out.inputs['Surface'])
    bg.inputs['Strength'].default_value = strength


def density(job):
    """Manhattan (28,650 / km2) vs Kowloon Walled City (1,269,000 / km2) as two lit city-block towers: 44x."""
    h1 = 30.0; ratio = job.get('ratio', 44.3); h2 = h1 * ratio; w = 30.0
    g = G()
    g.add('cube', (-26, 0, 0), (w, h1, w), (0.62, 0.64, 0.68), 1, seed=0.13, lit=0.55)       # Manhattan block
    g.add('cube', (26, 0, 0), (w, h2, w), (0.66, 0.6, 0.52), 1, seed=0.61, lit=0.75)         # Walled City block
    g.add('cube', (0, -0.3, 0), (60000, 0.3, 60000), (0.07, 0.07, 0.075), 2)                   # dark ground
    B.add_groups(g.out(), 'density')
    blue_hour(job.get('sun_el', -1.5), job.get('sky', 0.9))
    area_light((-26, 90, 70), (-26, 0, 0), 60, 4e5, (1.0, 0.85, 0.65))   # warm pool on the Manhattan block, readable from the top
    area_light((-160, 260, 260), (0, 120, 0), 160, 2.5e6)           # big soft key from front-left
    area_light((200, h2 * 0.7, -150), (26, h2 * 0.6, 0), 300, 6e6, (0.55, 0.7, 1.0))   # cool rim along the tall tower
    white = emission_mat('label', (1, 0.97, 0.92), 2.2); dim = emission_mat('label2', (0.75, 0.78, 0.82), 1.4)
    gold = emission_mat('gold', (1.0, 0.72, 0.35), 6.0)
    z = w / 2 + 6
    text('MANHATTAN', (-26, 4.2, z), 3.4, white); text('28,650 people / km²', (-26, 0.6, z), 2.2, dim)
    text('KOWLOON WALLED CITY', (26, 4.2, z), 3.4, white); text('1,269,000 people / km²', (26, 0.6, z), 2.2, dim)
    t = text('44×', (26, h2 + 0.4, 6), 18, gold, extrude=0.6)
    t.rotation_euler = (0, 0, 0)  # lie flat on the roof, readable from above


SCENES = {'density': density}


# ---------------- airliner (wide-body, 747-class proportions) ----------------
def _mat(name, col, rough=0.35, metal=0.0, emit=None, estr=0.0):
    m = bpy.data.materials.new(name); m.use_nodes = True; b = m.node_tree.nodes['Principled BSDF']
    b.inputs['Base Color'].default_value = (*col, 1); b.inputs['Roughness'].default_value = rough; b.inputs['Metallic'].default_value = metal
    if emit is not None:
        b.inputs['Emission Color'].default_value = (*emit, 1); b.inputs['Emission Strength'].default_value = estr
    return m


def _cabin_mat():
    """White paint + a cheat line + a row of warm cabin windows, all procedural in object space (x = along fuselage)."""
    m = bpy.data.materials.new('fuselage'); m.use_nodes = True; nt = m.node_tree; N = nt.nodes; L = nt.links
    b = N['Principled BSDF']; b.inputs['Roughness'].default_value = 0.28; b.inputs['Coat Weight'].default_value = 0.6
    tc = N.new('ShaderNodeTexCoord'); sp = N.new('ShaderNodeSeparateXYZ'); L.new(tc.outputs['Object'], sp.inputs[0])
    def M(op, a, bb):
        n = N.new('ShaderNodeMath'); n.operation = op
        (L.new(a, n.inputs[0]) if not isinstance(a, (int, float)) else n.inputs[0].__setattr__('default_value', a))
        (L.new(bb, n.inputs[1]) if not isinstance(bb, (int, float)) else n.inputs[1].__setattr__('default_value', bb))
        return n.outputs[0]
    z = sp.outputs[2]; x = sp.outputs[0]
    win_band = M('MULTIPLY', M('GREATER_THAN', z, 0.55), M('LESS_THAN', z, 0.95))
    win_cell = M('LESS_THAN', M('FRACT', M('MULTIPLY', x, 1.9), 0), 0.38)
    win = M('MULTIPLY', M('MULTIPLY', win_band, win_cell), M('MULTIPLY', M('GREATER_THAN', x, -26), M('LESS_THAN', x, 27)))
    cheat = M('MULTIPLY', M('GREATER_THAN', z, 0.15), M('LESS_THAN', z, 0.42))
    mix = N.new('ShaderNodeMix'); mix.data_type = 'RGBA'; L.new(cheat, mix.inputs['Factor'])
    mix.inputs['A'].default_value = (0.62, 0.63, 0.65, 1); mix.inputs['B'].default_value = (0.08, 0.22, 0.32, 1)
    mix2 = N.new('ShaderNodeMix'); mix2.data_type = 'RGBA'; L.new(win, mix2.inputs['Factor'])
    L.new(mix.outputs['Result'], mix2.inputs['A']); mix2.inputs['B'].default_value = (0.05, 0.05, 0.05, 1)
    L.new(mix2.outputs['Result'], b.inputs['Base Color'])
    b.inputs['Emission Color'].default_value = (1.0, 0.78, 0.5, 1); L.new(M('MULTIPLY', win, 6.0), b.inputs['Emission Strength'])
    return m


def airliner(name='plane', scale=1.0):
    """Returns a parent empty; children are fuselage, wings, tail, engines, lights. Local +X = forward, +Z = up."""
    import bmesh, mathutils
    root = bpy.data.objects.new(name, None); bpy.context.scene.collection.objects.link(root)
    paint = _mat('paint', (0.62, 0.63, 0.65), 0.3); metal = _mat('nacelle', (0.55, 0.56, 0.58), 0.25, 0.8)
    def part(me, mat, loc=(0, 0, 0)):
        ob = bpy.data.objects.new('p', me); bpy.context.scene.collection.objects.link(ob); ob.parent = root
        ob.location = loc; ob.data.materials.append(mat); return ob
    # fuselage: lofted circle sections along x
    bm = bmesh.new(); R = 3.25; secs = [(-35, 0.15, 0.6), (-31, 0.55, 0.9), (-24, 0.95, 0.4), (-10, 1, 0), (20, 1, 0), (27, 0.96, -0.05), (31.5, 0.7, -0.15), (34.5, 0.3, -0.25), (35.6, 0.05, -0.3)]
    rings = []
    for x, r, dz in secs:
        ring = [bm.verts.new((x, R * r * math.cos(a), R * r * math.sin(a) * (1.12 if x > 12 and x < 30 else 1.0) + dz * R)) for a in [2 * math.pi * i / 32 for i in range(32)]]
        rings.append(ring)
    for r0, r1 in zip(rings, rings[1:]):
        for i in range(32): bm.faces.new((r0[i], r0[(i + 1) % 32], r1[(i + 1) % 32], r1[i]))
    bm.faces.new(list(reversed(rings[0]))); bm.faces.new(rings[-1])
    me = bpy.data.meshes.new('fus'); bm.to_mesh(me); bm.free()
    for p in me.polygons: p.use_smooth = True
    part(me, _cabin_mat())
    def wing(span, root_c, tip_c, sweep_deg, x0, z0, dihedral, thick, mirror=True, vertical=False):
        bm = bmesh.new(); sw = math.tan(math.radians(sweep_deg))
        for s in ((1, -1) if mirror else (1,)):
            pts = [(x0, 0, 0), (x0 - root_c, 0, 0), (x0 - span * sw - tip_c, span, 0), (x0 - span * sw, span, 0)]
            top, bot = [], []
            for (px, py, pz) in pts:
                t = thick * (1 - 0.7 * py / span)
                if vertical: top.append(bm.verts.new((px, t, z0 + py))); bot.append(bm.verts.new((px, -t, z0 + py)))
                else:
                    zz = z0 + py * math.tan(math.radians(dihedral)); top.append(bm.verts.new((px, s * py, zz + t))); bot.append(bm.verts.new((px, s * py, zz - t)))
            bm.faces.new(top if s > 0 else top[::-1]); bm.faces.new(bot[::-1] if s > 0 else bot)
            for i in range(4): bm.faces.new((top[i], top[(i + 1) % 4], bot[(i + 1) % 4], bot[i]) if s > 0 else (bot[i], bot[(i + 1) % 4], top[(i + 1) % 4], top[i]))
        me = bpy.data.meshes.new('w'); bm.to_mesh(me); bm.free(); return me
    part(wing(31.5, 14.5, 4.0, 37, 6, -1.2, 6, 0.55), paint)               # main wings
    part(wing(11.0, 7.0, 2.6, 38, -26, 0.6, 7, 0.22), paint)                # tailplanes
    part(wing(12.5, 9.5, 3.2, 45, -24.5, 2.6, 0, 0.3, mirror=False, vertical=True), paint)   # fin
    for side in (1, -1):                                                    # four engines on pylons
        for k, (yy, xx) in enumerate(((12.0, 1.5), (21.5, -5.0))):
            c = bpy.data.meshes.new('eng'); bm = bmesh.new()
            bmesh.ops.create_cone(bm, cap_ends=True, segments=24, radius1=1.35, radius2=1.1, depth=6.5); bm.to_mesh(c); bm.free()
            ob = part(c, metal, (xx + 1.0, side * yy, -2.6 + yy * 0.1)); ob.rotation_euler = (0, math.radians(90), 0)
    # lights: landing lights (forward spots + glowing lenses), nav lights, beacon
    def light(kind, loc, col, energy, rot=None, size=0.3):
        ld = bpy.data.lights.new('l', kind); ld.color = col; ld.energy = energy
        if kind == 'SPOT': ld.spot_size = math.radians(30); ld.spot_blend = 0.6
        ld.shadow_soft_size = size; ob = bpy.data.objects.new('l', ld); bpy.context.scene.collection.objects.link(ob); ob.parent = root
        ob.location = loc
        if rot: ob.rotation_euler = rot
        return ob
    LK = float(os.environ.get('KWC_PLANE_LIGHTS', '1.0'))   # 1 at night; shots in daylight pass ~0.12
    lens = _mat('lens', (1, 1, 1), 0.1, 0, (1, 0.97, 0.9), 60.0 * LK)
    for side in (1, -1):
        light('SPOT', (2.0, side * 6.5, -1.6), (1, 0.97, 0.92), 6e4 * LK, (0, math.radians(-95), 0))
        s = bpy.data.meshes.new('lens'); bm = bmesh.new(); bmesh.ops.create_uvsphere(bm, u_segments=12, v_segments=8, radius=0.32); bm.to_mesh(s); bm.free()
        part(s, lens, (2.2, side * 6.5, -1.5))
    for side, col in ((1, (0.1, 1, 0.2)), (-1, (1, 0.05, 0.05))):
        s = bpy.data.meshes.new('nav'); bm = bmesh.new(); bmesh.ops.create_uvsphere(bm, u_segments=8, v_segments=6, radius=0.25); bm.to_mesh(s); bm.free()
        part(s, _mat('nav', col, 0.2, 0, col, 40.0 * max(LK, 0.25)), (-17.5, side * 31.6, 2.1))
    s = bpy.data.meshes.new('beacon'); bm = bmesh.new(); bmesh.ops.create_uvsphere(bm, u_segments=8, v_segments=6, radius=0.3); bm.to_mesh(s); bm.free()
    part(s, _mat('beacon', (1, 0.1, 0.05), 0.2, 0, (1, 0.1, 0.05), 35.0 * max(LK, 0.25)), (2, 0, 3.6))
    root.scale = (scale, scale, scale)
    return root


def fly(root, path, n, bank_max=25.0):
    """Keyframe the plane along engine-space points path=[(x,y,z),...] (Catmull-Rom), nose along velocity, banked into turns."""
    import mathutils
    from campath import _cr
    P = [list(p) for p in path]
    def at(u):
        uu = u * (len(P) - 1); i = min(int(uu), len(P) - 2); f = uu - i
        return _cr(P[max(i - 1, 0)], P[i], P[i + 1], P[min(i + 2, len(P) - 1)], f)
    prev_h = None
    for fr in range(n):
        u = fr / max(1, n - 1); a = at(u); b = at(min(1, u + 0.01)); c = at(max(0, u - 0.01))
        pos = mathutils.Vector(eng(a)); fwd = (mathutils.Vector(eng(b)) - mathutils.Vector(eng(c))).normalized()
        yaw = math.atan2(fwd.y, fwd.x); pitch = math.asin(max(-1, min(1, fwd.z)))
        dyaw = 0 if prev_h is None else (yaw - prev_h + math.pi) % (2 * math.pi) - math.pi
        prev_h = yaw; bank = max(-bank_max, min(bank_max, -dyaw * 900.0))
        root.location = pos; root.rotation_mode = 'XYZ'; root.rotation_euler = (math.radians(bank), -pitch, yaw)
        root.keyframe_insert('location', frame=fr + 1); root.keyframe_insert('rotation_euler', frame=fr + 1)
