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
