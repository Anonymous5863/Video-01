"""Fern-style character shots: a scanned/rigged person seated at a 1970s Hong Kong police desk.

Two lighting states of the same set are rendered as plates (neutral office -> blood-red reveal) with the camera's
depth of field, volumetric haze and light shafts through venetian blinds; the 2.5D projector then does the slow push-in.
Usage (inside bpy):  build(cfg); set_state('neutral'|'red'); camera(...)
Blender coordinates here: Z up, the sitter faces -Y, desk in front of him, window behind him.
"""
import math, os, random
import numpy as np
import bpy, mathutils
from mathutils import Vector, Matrix

V = Vector


def _link(ob):
    bpy.context.scene.collection.objects.link(ob); return ob


def mat(name, col, rough=0.5, metal=0.0, tex=None, nrm=None, rtex=None, scale=1.0, emit=None, estr=0.0, coat=0.0, tint=None):
    m = bpy.data.materials.new(name); m.use_nodes = True; nt = m.node_tree; b = nt.nodes['Principled BSDF']
    b.inputs['Base Color'].default_value = (*col, 1); b.inputs['Roughness'].default_value = rough; b.inputs['Metallic'].default_value = metal
    if coat: b.inputs['Coat Weight'].default_value = coat; b.inputs['Coat Roughness'].default_value = 0.08
    if tex or nrm or rtex:
        tc = nt.nodes.new('ShaderNodeTexCoord'); mp = nt.nodes.new('ShaderNodeMapping'); mp.inputs['Scale'].default_value = (scale,) * 3
        nt.links.new(tc.outputs['Object'], mp.inputs['Vector'])
        def img(p, non_color=False):
            n = nt.nodes.new('ShaderNodeTexImage'); n.image = bpy.data.images.load(p, check_existing=True)
            n.projection = 'BOX'; n.projection_blend = 0.25
            if non_color: n.image.colorspace_settings.name = 'Non-Color'
            nt.links.new(mp.outputs['Vector'], n.inputs['Vector']); return n
        if tex:
            t = img(tex)
            if tint:
                mx = nt.nodes.new('ShaderNodeMix'); mx.data_type = 'RGBA'; mx.blend_type = 'MULTIPLY'; mx.inputs['Factor'].default_value = 1.0
                nt.links.new(t.outputs['Color'], mx.inputs[6]); mx.inputs[7].default_value = (*tint, 1); nt.links.new(mx.outputs[2], b.inputs['Base Color'])
            else: nt.links.new(t.outputs['Color'], b.inputs['Base Color'])
        if rtex: nt.links.new(img(rtex, True).outputs['Color'], b.inputs['Roughness'])
        if nrm:
            nm = nt.nodes.new('ShaderNodeNormalMap'); nm.inputs['Strength'].default_value = 0.8
            nt.links.new(img(nrm, True).outputs['Color'], nm.inputs['Color']); nt.links.new(nm.outputs['Normal'], b.inputs['Normal'])
    if emit:
        b.inputs['Emission Color'].default_value = (*emit, 1); b.inputs['Emission Strength'].default_value = estr
    return m


def box(name, c, s, m, bevel=0.0, rot=(0, 0, 0)):
    me = bpy.data.meshes.new(name); ob = _link(bpy.data.objects.new(name, me))
    import bmesh; bm = bmesh.new(); bmesh.ops.create_cube(bm, size=1.0); bm.to_mesh(me); bm.free()
    ob.location = c; ob.scale = s; ob.rotation_euler = [math.radians(a) for a in rot]; me.materials.append(m)
    if bevel:
        md = ob.modifiers.new('b', 'BEVEL'); md.width = bevel; md.segments = 3; md.limit_method = 'NONE'
        for p in me.polygons: p.use_smooth = True
    return ob


def cyl(name, c, r, h, m, verts=48, rot=(0, 0, 0), r2=None):
    bpy.ops.mesh.primitive_cone_add(vertices=verts, radius1=r, radius2=r if r2 is None else r2, depth=h, location=c,
                                    rotation=[math.radians(a) for a in rot])
    ob = bpy.context.active_object; ob.name = name; ob.data.materials.append(m)
    for p in ob.data.polygons: p.use_smooth = True
    return ob


def light(name, kind, loc, energy, col, size=0.2, rot=None, spot=None):
    ld = bpy.data.lights.new(name, kind); ld.energy = energy; ld.color = col
    if kind == 'AREA': ld.size = size if not isinstance(size, tuple) else size[0]; ld.shape = 'RECTANGLE' if isinstance(size, tuple) else 'SQUARE'
    if isinstance(size, tuple): ld.size_y = size[1]
    if kind in ('POINT', 'SPOT'): ld.shadow_soft_size = size
    if kind == 'SUN': ld.angle = math.radians(size)
    if spot: ld.spot_size = math.radians(spot[0]); ld.spot_blend = spot[1]
    ob = _link(bpy.data.objects.new(name, ld)); ob.location = loc
    if rot: ob.rotation_euler = [math.radians(a) for a in rot]
    return ob


def aim_light(ob, tgt):
    d = V(tgt) - ob.location; ob.rotation_mode = 'QUATERNION'; ob.rotation_quaternion = d.to_track_quat('-Z', 'Y')


# ---------------------------------------------------------------- the person
def import_person(fbx, tex):
    before = set(bpy.data.objects)
    bpy.ops.import_scene.fbx(filepath=fbx)
    new = [o for o in bpy.data.objects if o not in before]
    arm = [o for o in new if o.type == 'ARMATURE'][0]; body = [o for o in new if o.type == 'MESH'][0]
    m = body.data.materials[0]; nt = m.node_tree; b = nt.nodes['Principled BSDF']
    for n in list(nt.nodes):
        if n.type in ('TEX_IMAGE', 'NORMAL_MAP'): nt.nodes.remove(n)
    uv = nt.nodes.new('ShaderNodeUVMap')
    def img(p, nc=False):
        n = nt.nodes.new('ShaderNodeTexImage'); n.image = bpy.data.images.load(p, check_existing=True)
        if nc: n.image.colorspace_settings.name = 'Non-Color'
        nt.links.new(uv.outputs['UV'], n.inputs['Vector']); return n
    dif = img(tex['dif'])
    # muted, slightly desaturated wardrobe/skin (Fern look) without touching the scan's detail
    hs = nt.nodes.new('ShaderNodeHueSaturation'); hs.inputs['Saturation'].default_value = 0.88; hs.inputs['Value'].default_value = 0.95
    nt.links.new(dif.outputs['Color'], hs.inputs['Color']); nt.links.new(hs.outputs['Color'], b.inputs['Base Color'])
    g = img(tex['gloss'], True)
    mr = nt.nodes.new('ShaderNodeMapRange'); mr.inputs['To Min'].default_value = 0.92; mr.inputs['To Max'].default_value = 0.32
    nt.links.new(g.outputs['Color'], mr.inputs['Value']); nt.links.new(mr.outputs['Result'], b.inputs['Roughness'])
    nm = nt.nodes.new('ShaderNodeNormalMap'); nm.inputs['Strength'].default_value = 1.0; nm.uv_map = body.data.uv_layers[0].name
    nt.links.new(img(tex['norm'], True).outputs['Color'], nm.inputs['Color']); nt.links.new(nm.outputs['Normal'], b.inputs['Normal'])
    if tex.get('skin'):     # subsurface only where the scan is skin
        sk = img(tex['skin'], True); mul = nt.nodes.new('ShaderNodeMath'); mul.operation = 'MULTIPLY'; mul.inputs[1].default_value = 0.35
        nt.links.new(sk.outputs['Color'], mul.inputs[0]); nt.links.new(mul.outputs[0], b.inputs['Subsurface Weight'])
        b.inputs['Subsurface Radius'].default_value = (1.0, 0.35, 0.2); b.inputs['Subsurface Scale'].default_value = 0.012
        try: b.subsurface_method = 'RANDOM_WALK_SKIN'
        except Exception: pass
        sp = nt.nodes.new('ShaderNodeMath'); sp.operation = 'MULTIPLY_ADD'; sp.inputs[1].default_value = 0.15; sp.inputs[2].default_value = 0.4
        nt.links.new(sk.outputs['Color'], sp.inputs[0]); nt.links.new(sp.outputs[0], b.inputs['Specular IOR Level'])
    for p in body.data.polygons: p.use_smooth = True
    return arm, body


def import_scan(fbx, tex, height=1.70):
    """Photoscanned person on a Mixamo rig with one baked albedo (outfit already restyled in texture space)."""
    import io_scene_fbx.import_fbx as IF
    IF.blen_read_geom_layer_edge_crease = lambda *a, **k: False      # this export carries an empty crease layer
    before = set(bpy.data.objects); bpy.ops.import_scene.fbx(filepath=fbx)
    new = [o for o in bpy.data.objects if o not in before]
    arm = [o for o in new if o.type == 'ARMATURE'][0]; body = [o for o in new if o.type == 'MESH'][0]; arm['rig'] = 'mixamo'
    _upd(); zs = [(body.matrix_world @ v.co).z for v in body.data.vertices]; z0, z1 = min(zs), max(zs)
    k = height / (z1 - z0); arm.scale = tuple(c * k for c in arm.scale); _upd(); arm.location.z -= z0 * k; _upd()
    m = bpy.data.materials.new('scan'); m.use_nodes = True; nt = m.node_tree; b = nt.nodes['Principled BSDF']; body.data.materials.clear(); body.data.materials.append(m)
    uv = nt.nodes.new('ShaderNodeUVMap')
    def img(p, nc=False):
        n = nt.nodes.new('ShaderNodeTexImage'); n.image = bpy.data.images.load(p, check_existing=True)
        if nc: n.image.colorspace_settings.name = 'Non-Color'
        nt.links.new(uv.outputs['UV'], n.inputs['Vector']); return n
    hs = nt.nodes.new('ShaderNodeHueSaturation'); hs.inputs['Saturation'].default_value = 0.9
    nt.links.new(img(tex['dif']).outputs['Color'], hs.inputs['Color']); nt.links.new(hs.outputs['Color'], b.inputs['Base Color'])
    if tex.get('rough'): nt.links.new(img(tex['rough'], True).outputs['Color'], b.inputs['Roughness'])
    # micro-detail the scan lacks: fine fabric/skin bump
    nz = nt.nodes.new('ShaderNodeTexNoise'); nz.inputs['Scale'].default_value = 900; nz.inputs['Detail'].default_value = 4
    bp = nt.nodes.new('ShaderNodeBump'); bp.inputs['Strength'].default_value = 0.08; bp.inputs['Distance'].default_value = 0.0005
    nt.links.new(nz.outputs['Fac'], bp.inputs['Height']); nt.links.new(bp.outputs['Normal'], b.inputs['Normal'])
    if tex.get('skin'):
        sk = img(tex['skin'], True); mul = nt.nodes.new('ShaderNodeMath'); mul.operation = 'MULTIPLY'; mul.inputs[1].default_value = 0.3
        nt.links.new(sk.outputs['Color'], mul.inputs[0]); nt.links.new(mul.outputs[0], b.inputs['Subsurface Weight'])
        b.inputs['Subsurface Radius'].default_value = (1.0, 0.35, 0.2); b.inputs['Subsurface Scale'].default_value = 0.01
    for p in body.data.polygons: p.use_smooth = True
    if tex.get('hair', True): grow_hair(body, tex['dif'])
    return arm, body


def import_static(path, tex, height=None, loc=(0, 0, 0), rot_z=0.0):
    """Posed (unrigged) scan as OBJ/FBX: albedo + normal + roughness + skin mask for subsurface."""
    before = set(bpy.data.objects)
    if path.lower().endswith('.obj'): bpy.ops.wm.obj_import(filepath=path)
    else: bpy.ops.import_scene.fbx(filepath=path)
    new = [o for o in bpy.data.objects if o not in before and o.type == 'MESH']; body = new[0]
    _upd(); zs = [(body.matrix_world @ v.co).z for v in body.data.vertices]; z0, z1 = min(zs), max(zs)
    if height: k = height / (z1 - z0); body.scale = tuple(c * k for c in body.scale); _upd(); z0 *= k
    body.location = (loc[0], loc[1], loc[2] - z0); body.rotation_euler[2] += math.radians(rot_z)
    m = bpy.data.materials.new('person'); m.use_nodes = True; nt = m.node_tree; b = nt.nodes['Principled BSDF']
    body.data.materials.clear(); body.data.materials.append(m)
    uv = nt.nodes.new('ShaderNodeUVMap')
    def img(p, nc=False):
        n = nt.nodes.new('ShaderNodeTexImage'); n.image = bpy.data.images.load(p, check_existing=True)
        if nc: n.image.colorspace_settings.name = 'Non-Color'
        nt.links.new(uv.outputs['UV'], n.inputs['Vector']); return n
    hs = nt.nodes.new('ShaderNodeHueSaturation'); hs.inputs['Saturation'].default_value = 0.9
    nt.links.new(img(tex['dif']).outputs['Color'], hs.inputs['Color']); nt.links.new(hs.outputs['Color'], b.inputs['Base Color'])
    if tex.get('rough'): nt.links.new(img(tex['rough'], True).outputs['Color'], b.inputs['Roughness'])
    if tex.get('norm'):
        nm = nt.nodes.new('ShaderNodeNormalMap'); nm.uv_map = body.data.uv_layers[0].name
        nt.links.new(img(tex['norm'], True).outputs['Color'], nm.inputs['Color']); nt.links.new(nm.outputs['Normal'], b.inputs['Normal'])
    if tex.get('skin'):
        sk = img(tex['skin'], True); mul = nt.nodes.new('ShaderNodeMath'); mul.operation = 'MULTIPLY'; mul.inputs[1].default_value = 0.3
        nt.links.new(sk.outputs['Color'], mul.inputs[0]); nt.links.new(mul.outputs[0], b.inputs['Subsurface Weight'])
        b.inputs['Subsurface Radius'].default_value = (1.0, 0.35, 0.2); b.inputs['Subsurface Scale'].default_value = 0.01
    for p in body.data.polygons: p.use_smooth = True
    return body


def grow_hair(body, dif_path, head_groups=('Head', 'HeadTop_End'), length=0.014, count=45000, dark=0.16, melanin=0.92):
    """Real strands where the scan's albedo is hair: a short, dense crop with a proper hair shader.
    Scans bake hair into a smooth shell; strands give the hairline, texture and silhouette back."""
    import numpy as np
    from PIL import Image
    Image.MAX_IMAGE_PIXELS = None
    im = np.asarray(Image.open(dif_path).convert('L').resize((1024, 1024))).astype(np.float32) / 255
    me = body.data; uv = me.uv_layers.active.data
    hg = {g.index for g in body.vertex_groups if g.name.split(':')[-1].startswith(head_groups)}
    w = np.zeros(len(me.vertices), np.float32); n = np.zeros(len(me.vertices), np.float32)
    for p in me.polygons:
        for li in p.loop_indices:
            vi = me.loops[li].vertex_index; u, v = uv[li].uv
            w[vi] += im[min(1023, int((1 - v) * 1024)), min(1023, int(u * 1024))]; n[vi] += 1
    lum = w / np.maximum(n, 1)
    vg = body.vertex_groups.new(name='scalp')
    for vtx in me.vertices:
        inhead = any(g.group in hg and g.weight > 0.5 for g in vtx.groups)
        if inhead and lum[vtx.index] < dark: vg.add([vtx.index], float(min(1.0, (dark - lum[vtx.index]) / 0.06)), 'REPLACE')
    k = body.matrix_world.to_scale()[0]                 # strand sizes are in the mesh's local units
    md = body.modifiers.new('hair', 'PARTICLE_SYSTEM'); ps = md.particle_system; st = ps.settings
    st.type = 'HAIR'; st.count = count; st.hair_length = length / k; st.use_advanced_hair = True
    st.emit_from = 'FACE'; st.use_emit_random = True; st.child_type = 'INTERPOLATED'; st.child_percent = 4; st.rendered_child_count = 10
    st.child_length = 1.0; st.roughness_1 = 0.004 / k; st.roughness_endpoint = 0.003 / k; st.kink = 'NO'; st.clump_factor = 0.15
    st.normal_factor = 1.0 / k; st.tangent_factor = 0.0; st.factor_random = 0.25 / k
    st.root_radius = 1.0; st.tip_radius = 0.0; st.radius_scale = 0.00005 / k; st.use_close_tip = True
    ps.vertex_group_density = 'scalp'; ps.vertex_group_length = 'scalp'
    hm = bpy.data.materials.new('hair'); hm.use_nodes = True; nt = hm.node_tree
    for nn in list(nt.nodes):
        if nn.type != 'OUTPUT_MATERIAL': nt.nodes.remove(nn)
    hb = nt.nodes.new('ShaderNodeBsdfHairPrincipled'); hb.parametrization = 'MELANIN'
    hb.inputs['Melanin'].default_value = melanin; hb.inputs['Melanin Redness'].default_value = 0.25
    hb.inputs['Roughness'].default_value = 0.32; hb.inputs['Radial Roughness'].default_value = 0.45; hb.inputs['Random Roughness'].default_value = 0.3
    nt.links.new(hb.outputs[0], [nn for nn in nt.nodes if nn.type == 'OUTPUT_MATERIAL'][0].inputs['Surface'])
    body.data.materials.append(hm); st.material = len(body.data.materials)
    # comb: short crops lie back along the scalp rather than standing straight up
    st.use_hair_bspline = True
    return ps


def _upd(): bpy.context.view_layer.update()


RIGS = {   # generic name -> rig bone name (side 'l'/'r' substituted)
    'rp': dict(upperleg='upperleg_{s}', lowerleg='lowerleg_{s}', foot='foot_{s}', upperarm='upperarm_{s}', lowerarm='lowerarm_{s}',
               hand='hand_{s}', middle_01='middle_01_{s}', spine_01='spine_01', spine_02='spine_02', neck='neck', head='head', hip='hip',
               finger='{f}_{j}_{s}', thumb='thumb_02_{s}'),
    'mixamo': dict(upperleg='mixamorig:{S}UpLeg', lowerleg='mixamorig:{S}Leg', foot='mixamorig:{S}Foot', upperarm='mixamorig:{S}Arm',
                   lowerarm='mixamorig:{S}ForeArm', hand='mixamorig:{S}Hand', middle_01='mixamorig:{S}HandMiddle1', spine_01='mixamorig:Spine',
                   spine_02='mixamorig:Spine1', neck='mixamorig:Neck', head='mixamorig:Head', hip='mixamorig:Hips',
                   finger='mixamorig:{S}Hand{F}{J}', thumb='mixamorig:{S}HandThumb2'),
}


def B(arm, g, side='l', f='index', j='01'):
    rig = arm.get('rig', 'rp'); t = RIGS[rig][g]
    return t.format(s=side, S='Left' if side == 'l' else 'Right', f=f, F=f.capitalize(), j=j, J=str(int(j)))


CHILD = {'upperleg': 'lowerleg', 'lowerleg': 'foot', 'upperarm': 'lowerarm', 'lowerarm': 'hand', 'hand': 'middle_01'}


def aim(arm, name, d):
    """Rotate a pose bone (about its head, in armature space) so the limb (head -> next joint) points along d.
    Scanned rigs often have bone axes that do not follow the limb, so the limb direction comes from the joints."""
    base, side = name.rsplit('_', 1) if name.endswith(('_l', '_r')) else (name, 'l')
    pb = arm.pose.bones[B(arm, base, side)]; _upd()
    ch = arm.pose.bones.get(B(arm, CHILD[base], side)) if base in CHILD else None
    cur = ((ch.head - pb.head) if ch else (pb.matrix.to_3x3() @ V((0, 1, 0)))).normalized(); q = cur.rotation_difference((arm.matrix_world.to_3x3().inverted() @ V(d)).normalized())
    h = pb.matrix.translation.copy(); pb.matrix = Matrix.Translation(h) @ q.to_matrix().to_4x4() @ Matrix.Translation(-h) @ pb.matrix; _upd()


def turn(arm, name, axis, deg):
    pb = arm.pose.bones[B(arm, name)]; _upd(); h = pb.matrix.translation.copy()
    ax = (arm.matrix_world.to_3x3().inverted() @ V(axis)).normalized()
    pb.matrix = Matrix.Translation(h) @ Matrix.Rotation(math.radians(deg), 4, ax) @ Matrix.Translation(-h) @ pb.matrix; _upd()


def curl(arm, side, deg=18):
    for f in ('index', 'middle', 'ring', 'pinky'):
        for j in ('01', '02', '03'):
            pb = arm.pose.bones.get(B(arm, 'finger', side, f, j))
            if pb: pb.rotation_mode = 'XYZ'; pb.rotation_euler[0] += math.radians(deg * (0.6 if j == '01' else 1.0))
    pb = arm.pose.bones.get(B(arm, 'thumb', side))
    if pb: pb.rotation_mode = 'XYZ'; pb.rotation_euler[0] += math.radians(10)
    _upd()


def pose_seated(arm, look='down', hands='desk', ua=(0.20, -0.30, -0.95), la=(-0.40, -0.9, -0.10), ha=(-0.30, -0.95, -0.12)):
    """Seated at a desk, forearms resting on it. look: 'down' (reading the file) or 'camera' (the reveal)."""
    for pb in arm.pose.bones: pb.matrix_basis = Matrix.Identity(4)
    _upd()
    for s, x in (('l', 1), ('r', -1)):
        aim(arm, f'upperleg_{s}', (0.10 * x, -1.0, 0.02)); aim(arm, f'lowerleg_{s}', (0.02 * x, -0.12, -1.0))
    turn(arm, 'spine_01', (1, 0, 0), 7); turn(arm, 'spine_02', (1, 0, 0), 4)
    for s, x in (('l', 1), ('r', -1)):
        aim(arm, f'upperarm_{s}', (ua[0] * x, ua[1], ua[2]))
        aim(arm, f'lowerarm_{s}', (la[0] * x, la[1], la[2]))
        aim(arm, f'hand_{s}', (ha[0] * x, ha[1], ha[2]))
        curl(arm, s, 22 if arm.get('rig', 'rp') == 'rp' else 6)
    if look == 'down': turn(arm, 'neck', (1, 0, 0), 9); turn(arm, 'head', (1, 0, 0), 14)
    else: turn(arm, 'neck', (1, 0, 0), 3); turn(arm, 'head', (1, 0, 0), -4)
    _upd()


def collar(arm, body, col=(0.78, 0.77, 0.73), h=0.045, drop=0.01):
    """Fitted shirt collar band at the base of the neck (covers the scan's ragged clothing/skin seam)."""
    _upd(); nb = bone_world(arm, 'neck'); hd = bone_world(arm, 'head')
    ax = (hd - nb).normalized(); c0 = nb - ax * drop
    dg = body.evaluated_get(bpy.context.evaluated_depsgraph_get()); me = dg.to_mesh(); mw = body.matrix_world
    rs = []
    for v in me.vertices:
        p = mw @ v.co; d = p - c0; t = d.dot(ax)
        if 0.02 < t < 0.05:
            rr = (d - ax * t).length
            if rr < 0.11: rs.append(rr)
    dg.to_mesh_clear()
    r = min(0.075, max(0.05, float(np.median(rs)) + 0.006)) if rs else 0.062
    print('collar radius', round(r, 3), 'from', len(rs), 'verts')
    bpy.ops.mesh.primitive_cylinder_add(vertices=64, radius=r + 0.004, depth=h, end_fill_type='NOTHING', location=c0 + ax * (h * 0.35))
    ob = bpy.context.active_object; ob.name = 'collar'; ob.rotation_mode = 'QUATERNION'; ob.rotation_quaternion = ax.to_track_quat('Z', 'Y')
    ob.scale = (1.0, 1.08, 1.0)                                    # necks are a little deeper than wide
    sol = ob.modifiers.new('s', 'SOLIDIFY'); sol.thickness = 0.003; sol.offset = 1.0
    bv = ob.modifiers.new('b', 'BEVEL'); bv.width = 0.0012; bv.segments = 2
    m = mat('collar', col, 0.75); nz = m.node_tree.nodes.new('ShaderNodeTexNoise'); nz.inputs['Scale'].default_value = 600
    bp = m.node_tree.nodes.new('ShaderNodeBump'); bp.inputs['Strength'].default_value = 0.05
    m.node_tree.links.new(nz.outputs['Fac'], bp.inputs['Height']); m.node_tree.links.new(bp.outputs['Normal'], m.node_tree.nodes['Principled BSDF'].inputs['Normal'])
    ob.data.materials.append(m)
    for p in ob.data.polygons: p.use_smooth = True
    return ob


def seat(arm, seat_h=0.47):
    """Drop the posed body so the pelvis sits on the chair."""
    _upd(); mw = arm.matrix_world
    hz = (mw @ arm.pose.bones[B(arm, 'hip')].head).z
    arm.location.z += (seat_h + arm.get('seat_off', 0.10)) - hz; _upd()
    return (arm.matrix_world @ arm.pose.bones[B(arm, 'hip')].head)


def bone_world(arm, name, tail=False):
    _upd(); pb = arm.pose.bones[B(arm, *name.rsplit('_', 1)) if name.endswith(('_l', '_r')) else B(arm, name)]; return arm.matrix_world @ (pb.tail if tail else pb.head)


# ---------------------------------------------------------------- the set
def office(A, seed=7, cash=True):
    """1970s Hong Kong police office: pale green plaster, worn wood floor, steel cabinets, blinds, banker's lamp, files."""
    R = random.Random(seed); T = A['tex']; ob = {}
    wall = mat('wall', (0.62, 0.66, 0.56), 0.85, tex=T + '/painted_plaster_wall/painted_plaster_wall_Diffuse.jpg',
               nrm=T + '/painted_plaster_wall/painted_plaster_wall_nor_gl.jpg', scale=0.45, tint=(0.80, 0.92, 0.78))
    floor = mat('floor', (0.3, 0.2, 0.12), 0.5, tex=T + '/wood_floor_worn/wood_floor_worn_Diffuse.jpg',
                nrm=T + '/wood_floor_worn/wood_floor_worn_nor_gl.jpg', rtex=T + '/wood_floor_worn/wood_floor_worn_Rough.jpg', scale=0.5)
    ceil = mat('ceil', (0.55, 0.55, 0.5), 0.9)
    W, D, Hh = 5.2, 5.0, 2.9; y0, y1 = -3.4, 1.7
    box('floor', (0, (y0 + y1) / 2, -0.05), (W, y1 - y0, 0.1), floor)
    box('ceil', (0, (y0 + y1) / 2, Hh + 0.05), (W, y1 - y0, 0.1), ceil)
    box('wall_l', (-W / 2 - 0.05, (y0 + y1) / 2, Hh / 2), (0.1, y1 - y0, Hh), wall)
    box('wall_r', (W / 2 + 0.05, (y0 + y1) / 2, Hh / 2), (0.1, y1 - y0, Hh), wall)
    box('wall_f', (0, y0 - 0.05, Hh / 2), (W, 0.1, Hh), wall)
    # back wall with a window opening behind-left of the sitter
    wx0, wx1, wz0, wz1 = -1.55, -0.15, 0.95, 2.45
    box('wall_b1', ((-W / 2 + wx0) / 2, y1 + 0.05, Hh / 2), (wx0 + W / 2, 0.1, Hh), wall)
    box('wall_b2', ((wx1 + W / 2) / 2, y1 + 0.05, Hh / 2), (W / 2 - wx1, 0.1, Hh), wall)
    box('wall_b3', ((wx0 + wx1) / 2, y1 + 0.05, wz0 / 2), (wx1 - wx0, 0.1, wz0), wall)
    box('wall_b4', ((wx0 + wx1) / 2, y1 + 0.05, (wz1 + Hh) / 2), (wx1 - wx0, 0.1, Hh - wz1), wall)
    skirt = mat('skirt', (0.16, 0.12, 0.08), 0.4)
    for nm, c, s in (('sk_b', (0, y1 - 0.01, 0.06), (W, 0.03, 0.12)), ('sk_l', (-W / 2 + 0.01, (y0 + y1) / 2, 0.06), (0.03, y1 - y0, 0.12)),
                     ('sk_r', (W / 2 - 0.01, (y0 + y1) / 2, 0.06), (0.03, y1 - y0, 0.12))): box(nm, c, s, skirt)
    frame = mat('wframe', (0.75, 0.74, 0.68), 0.6)
    for nm, c, s in (('wf_t', ((wx0 + wx1) / 2, y1, wz1), (wx1 - wx0 + 0.1, 0.14, 0.05)), ('wf_b', ((wx0 + wx1) / 2, y1 - 0.04, wz0), (wx1 - wx0 + 0.16, 0.22, 0.04)),
                     ('wf_l', (wx0, y1, (wz0 + wz1) / 2), (0.05, 0.14, wz1 - wz0)), ('wf_r', (wx1, y1, (wz0 + wz1) / 2), (0.05, 0.14, wz1 - wz0)),
                     ('wf_m', ((wx0 + wx1) / 2, y1 + 0.02, (wz0 + wz1) / 2), (0.03, 0.05, wz1 - wz0))): box(nm, c, s, frame)
    glass = bpy.data.materials.new('glass'); glass.use_nodes = True; gb = glass.node_tree.nodes['Principled BSDF']
    gb.inputs['Transmission Weight'].default_value = 1.0; gb.inputs['Roughness'].default_value = 0.05; gb.inputs['Base Color'].default_value = (0.9, 0.95, 0.92, 1)
    box('glass', ((wx0 + wx1) / 2, y1 + 0.04, (wz0 + wz1) / 2), (wx1 - wx0, 0.006, wz1 - wz0), glass)
    # venetian blinds, slats slightly open so the sun cuts through in bars
    slat = mat('slat', (0.78, 0.76, 0.68), 0.45, metal=0.3)
    z = wz1 - 0.03; k = 0
    while z > wz0 + 0.55:      # blinds 2/3 drawn: the lower window stays clear
        box(f'slat{k}', ((wx0 + wx1) / 2, y1 - 0.05, z), (wx1 - wx0 - 0.04, 0.045, 0.002), slat, rot=(28, 0, 0)); z -= 0.038; k += 1
    box('blind_rail', ((wx0 + wx1) / 2, y1 - 0.05, z - 0.01), (wx1 - wx0 - 0.04, 0.05, 0.012), slat)
    # outside: overcast HK street glow + facade opposite
    sky = mat('outside', (0, 0, 0), 1.0, emit=(0.85, 0.9, 1.0), estr=4.0); box('outside', ((wx0 + wx1) / 2, y1 + 3.0, 1.7), (6, 0.1, 5), sky)
    ob['outside'] = sky
    fac = mat('facade', (0.4, 0.38, 0.33), 0.9)
    for i in range(6): box(f'fac{i}', (-2.5 + i * 0.9, y1 + 2.2, 1.0 + R.random()), (0.7, 0.3, 3 + R.random() * 2), fac)
    # desk (Poly Haven wooden table if present, else a procedural slab desk)
    wood = mat('deskwood', (0.20, 0.11, 0.06), 0.35, coat=0.35, tex=T + '/wood_floor_worn/wood_floor_worn_Diffuse.jpg', scale=0.8, tint=(0.75, 0.55, 0.42))
    dy = A.get('desk_y', -0.62); dz = 0.75
    box('desk_top', (0, dy, dz - 0.02), (1.7, 0.85, 0.04), wood, bevel=0.006)
    box('desk_ped_l', (-0.62, dy, (dz - 0.04) / 2), (0.42, 0.78, dz - 0.04), wood, bevel=0.004)
    box('desk_ped_r', (0.62, dy, (dz - 0.04) / 2), (0.42, 0.78, dz - 0.04), wood, bevel=0.004)
    box('desk_modesty', (0, dy - 0.36, 0.45), (0.85, 0.02, 0.55), wood)
    brass = mat('brass', (0.75, 0.55, 0.25), 0.3, metal=1.0)
    for sx in (-0.62, 0.62):
        for zz in (0.18, 0.42, 0.62): box('handle', (sx, dy - 0.40, zz), (0.10, 0.012, 0.012), brass)
    blotter = mat('blotter', (0.05, 0.12, 0.07), 0.8); box('blotter', (0, dy + 0.02, dz + 0.001), (0.75, 0.5, 0.002), blotter)
    # paperwork: manila folders, typed sheets, the file under his hands
    paper = mat('paper', (0.82, 0.80, 0.72), 0.75); manila = mat('manila', (0.62, 0.48, 0.28), 0.8); red = mat('redtape', (0.45, 0.05, 0.04), 0.6)
    box('file', (0.0, dy + 0.05, dz + 0.005), (0.24, 0.33, 0.004), manila, rot=(0, 0, -4))
    box('file_sheet', (0.01, dy + 0.04, dz + 0.008), (0.21, 0.29, 0.001), paper, rot=(0, 0, -6))
    for i in range(7):
        box(f'stack{i}', (-0.55 + R.uniform(-0.02, 0.02), dy + 0.12, dz + 0.01 + i * 0.012), (0.25, 0.33, 0.011), manila if i % 2 else paper, rot=(0, 0, R.uniform(-5, 5)))
    box('tape', (-0.55, dy + 0.12, dz + 0.055), (0.03, 0.335, 0.088), red)
    # warm practical (banker's lamp): the prop is optional; its light always plays, from just off-frame right when hidden
    lx, ly = 0.55, dy - 0.05
    if A.get('lamp_prop') == 'banker':
        cyl('lamp_base', (lx, ly, dz + 0.012), 0.08, 0.025, brass); cyl('lamp_stem', (lx, ly + 0.02, dz + 0.2), 0.008, 0.38, brass)
        shade = mat('shade', (0.02, 0.22, 0.08), 0.12, coat=0.8)
        bpy.ops.mesh.primitive_cylinder_add(vertices=64, radius=0.075, depth=0.36, location=(lx, ly - 0.06, dz + 0.36), rotation=(0, math.radians(90), 0))
        s = bpy.context.active_object; s.name = 'lamp_shade'; s.data.materials.append(shade); s.scale = (0.55, 1, 1)
        bm_ = s.modifiers.new('solid', 'SOLIDIFY'); bm_.thickness = 0.004
        import bmesh
        bm = bmesh.new(); bm.from_mesh(s.data); bmesh.ops.delete(bm, geom=[v for v in bm.verts if v.co.y < -0.01 and False], context='VERTS')
        bisect = bmesh.ops.bisect_plane(bm, geom=bm.verts[:] + bm.edges[:] + bm.faces[:], plane_co=(0, 0, 0), plane_no=(1, 0, 0), clear_outer=True)
        bm.to_mesh(s.data); bm.free()
        for p in s.data.polygons: p.use_smooth = True
    if A.get('lamp_prop') == 'cone':      # black enamel desk lamp: weighted base, two-section arm, cone shade aimed at the papers
        enamel = mat('enamel', (0.015, 0.015, 0.016), 0.5, coat=0.15); chrome = mat('chrome', (0.8, 0.8, 0.8), 0.15, metal=1.0)
        bx, by = 0.62, dy + 0.05
        cyl('lamp_base', (bx, by, dz + 0.015), 0.075, 0.03, enamel); cyl('lamp_knuckle', (bx, by, dz + 0.04), 0.012, 0.03, chrome)
        p0 = V((bx, by, dz + 0.05)); p1 = V((bx + 0.02, by - 0.04, dz + 0.36)); p2 = V((bx - 0.12, by - 0.14, dz + 0.46))
        for a_, b_ in ((p0, p1), (p1, p2)):
            d_ = b_ - a_; mid = (a_ + b_) / 2
            bpy.ops.mesh.primitive_cylinder_add(vertices=24, radius=0.007, depth=d_.length, location=mid)
            arm_ = bpy.context.active_object; arm_.rotation_mode = 'QUATERNION'; arm_.rotation_quaternion = d_.to_track_quat('Z', 'Y'); arm_.data.materials.append(chrome)
        cyl('lamp_joint', tuple(p1), 0.012, 0.025, chrome, rot=(0, 90, 0))
        aimv = (V((0.15, dy - 0.05, dz)) - p2).normalized()
        bpy.ops.mesh.primitive_cone_add(vertices=64, radius1=0.085, radius2=0.025, depth=0.16, end_fill_type='NOTHING', location=tuple(p2 + aimv * 0.06))
        sh_ = bpy.context.active_object; sh_.rotation_mode = 'QUATERNION'; sh_.rotation_quaternion = (-aimv).to_track_quat('Z', 'Y')
        so_ = sh_.modifiers.new('s', 'SOLIDIFY'); so_.thickness = 0.002; sh_.data.materials.append(enamel)
        for p_ in sh_.data.polygons: p_.use_smooth = True
        bpy.ops.mesh.primitive_cylinder_add(vertices=48, radius=0.028, depth=0.03, location=tuple(p2 + aimv * (0.06 - 0.08)))
        cap_ = bpy.context.active_object; cap_.rotation_mode = 'QUATERNION'; cap_.rotation_quaternion = aimv.to_track_quat('Z', 'Y'); cap_.data.materials.append(enamel)
        inner = mat('lamp_inner', (0.9, 0.85, 0.7), 0.4, emit=(1.0, 0.75, 0.45), estr=6.0)
        bpy.ops.mesh.primitive_uv_sphere_add(radius=0.022, location=tuple(p2 + aimv * 0.07)); bulb_ = bpy.context.active_object; bulb_.data.materials.append(inner)
        ob['lamp'] = light('lamp_bulb', 'SPOT', tuple(p2 + aimv * 0.09), 30, (1.0, 0.62, 0.30), size=0.02, spot=(105, 0.6))
        ob['lamp'].rotation_mode = 'QUATERNION'; ob['lamp'].rotation_quaternion = aimv.to_track_quat('-Z', 'Y')
    else:
        ob['lamp'] = light('lamp_bulb', 'POINT', (lx + (0 if A.get('lamp_prop') == 'banker' else 0.55), ly - 0.12, dz + 0.42), 22, (1.0, 0.62, 0.30), size=0.05)
    # rotary phone, ashtray with a burning cigarette, glass of tea
    blk = mat('bakelite', (0.012, 0.012, 0.012), 0.18, coat=0.6)
    box('phone_body', (-0.45, dy - 0.22, dz + 0.045), (0.2, 0.22, 0.09), blk, bevel=0.025)
    box('phone_hand', (-0.45, dy - 0.22, dz + 0.105), (0.24, 0.05, 0.035), blk, bevel=0.015)
    cyl('phone_dial', (-0.45, dy - 0.31, dz + 0.07), 0.055, 0.01, mat('dial', (0.75, 0.73, 0.68), 0.3), rot=(-60, 0, 0))
    gl = bpy.data.materials.new('ashglass'); gl.use_nodes = True; g2 = gl.node_tree.nodes['Principled BSDF']
    g2.inputs['Transmission Weight'].default_value = 1.0; g2.inputs['Roughness'].default_value = 0.02; g2.inputs['Base Color'].default_value = (0.8, 0.85, 0.82, 1)
    pewter = mat('pewter', (0.42, 0.41, 0.39), 0.35, metal=1.0)
    cyl('ashtray', (0.25, dy - 0.25, dz + 0.012), 0.065, 0.024, pewter, r2=0.058)
    cyl('ash', (0.25, dy - 0.25, dz + 0.022), 0.05, 0.006, mat('ash', (0.30, 0.29, 0.27), 0.95))
    for i_ in range(3): cyl(f'butt{i_}', (0.23 + i_ * 0.018, dy - 0.24 - i_ * 0.012, dz + 0.027), 0.004, 0.025, mat(f'butt{i_}', (0.75, 0.6, 0.38), 0.7), rot=(0, 85, 40 * i_))
    cig = mat('cig', (0.85, 0.83, 0.78), 0.6); ember = mat('ember', (0.1, 0.02, 0), 0.5, emit=(1.0, 0.25, 0.05), estr=12)
    cyl('cig', (0.32, dy - 0.25, dz + 0.035), 0.0045, 0.09, cig, rot=(0, 80, 15)); cyl('ember', (0.365, dy - 0.237, dz + 0.04), 0.0047, 0.006, ember, rot=(0, 80, 15))
    cyl('teaglass', (-0.22, dy - 0.3, dz + 0.05), 0.032, 0.1, gl)
    tea = mat('tea', (0.35, 0.12, 0.02), 0.05); cyl('tea', (-0.22, dy - 0.3, dz + 0.035), 0.029, 0.065, tea)
    if cash:   # the reveal: bundles of HK$100 notes half out of an envelope
        note = mat('note', (0.24, 0.10, 0.08), 0.8); env = mat('envelope', (0.70, 0.58, 0.38), 0.8)
        box('envelope', (0.22, dy + 0.12, dz + 0.012), (0.24, 0.13, 0.02), env, rot=(0, 0, 12))
        for i in range(4):
            box(f'cash{i}', (0.25 + i * 0.03, dy + 0.08 - i * 0.012, dz + 0.016 + i * 0.006), (0.15, 0.072, 0.007), note, rot=(0, 0, 18 + i * 6), bevel=0.0015)
        bnd = mat('band', (0.85, 0.82, 0.7), 0.6)
        for i in range(4): box(f'band{i}', (0.25 + i * 0.03, dy + 0.08 - i * 0.012, dz + 0.017 + i * 0.006), (0.022, 0.0735, 0.0078), bnd, rot=(0, 0, 18 + i * 6))
    # chair: high-backed dark leather
    lea = mat('leather', (0.06, 0.035, 0.025), 0.42, coat=0.2, nrm=T + '/leather_red_02/leather_red_02_nor_gl.jpg', scale=3.0)
    box('chair_back', (0, 0.30, 0.95), (0.56, 0.12, 0.85), lea, bevel=0.05, rot=(-8, 0, 0))
    box('chair_seat', (0, 0.0, 0.42), (0.56, 0.55, 0.1), lea, bevel=0.04)
    # steel filing cabinets + shelves along the back wall (soft in the DOF)
    steel = mat('steel', (0.30, 0.34, 0.27), 0.45, metal=0.6)
    for i, x in enumerate((0.55, 1.05)):
        box(f'cab{i}', (x, y1 - 0.38, 0.66), (0.47, 0.62, 1.32), steel, bevel=0.01)
        for j in range(4):
            box(f'drw{i}{j}', (x, y1 - 0.70, 0.18 + j * 0.32), (0.43, 0.01, 0.29), steel, bevel=0.004)
            box(f'dh{i}{j}', (x, y1 - 0.71, 0.27 + j * 0.32), (0.12, 0.02, 0.018), brass)
            box(f'lbl{i}{j}', (x, y1 - 0.71, 0.22 + j * 0.32), (0.08, 0.005, 0.04), paper)
    for i in range(14):   # box files on top of the cabinets
        box(f'bf{i}', (0.37 + i * 0.065, y1 - 0.4, 1.47 + R.uniform(-0.01, 0.01)), (0.06, 0.32, 0.29), manila if R.random() < 0.6 else mat(f'bfc{i}', (0.12, 0.16, 0.25), 0.7))
    frame2 = mat('pframe', (0.25, 0.17, 0.08), 0.4); pic = mat('pic', (0.30, 0.30, 0.27), 0.8)   # a portrait frame, image unreadable in DOF
    box('picframe', (0.85, y1 - 0.02, 2.15), (0.48, 0.03, 0.6), frame2); box('picture', (0.85, y1 - 0.04, 2.15), (0.40, 0.01, 0.52), pic)
    clock = mat('clockface', (0.85, 0.84, 0.78), 0.4); cyl('clock', (1.9, y1 - 0.03, 2.3), 0.16, 0.04, clock, rot=(90, 0, 0))
    # ceiling fan-light fixture + a hanging fluorescent (off) for period feel
    box('tube_fix', (0, -1.0, Hh - 0.08), (1.25, 0.18, 0.06), mat('fix', (0.7, 0.7, 0.66), 0.5))
    # haze in the room: light shafts through the blinds
    vol = box('haze', (0, (y0 + y1) / 2, Hh / 2), (W - 0.02, y1 - y0 - 0.02, Hh - 0.02), bpy.data.materials.new('haze'))
    vm = vol.data.materials[0]; vm.use_nodes = True; nt = vm.node_tree; nt.nodes.remove(nt.nodes['Principled BSDF'])
    pv = nt.nodes.new('ShaderNodeVolumePrincipled'); pv.inputs['Density'].default_value = A.get('haze', 0.06); pv.inputs['Anisotropy'].default_value = 0.55
    pv.inputs['Color'].default_value = (0.92, 0.92, 0.9, 1)
    nt.links.new(pv.outputs['Volume'], nt.nodes['Material Output'].inputs['Volume']); ob['haze'] = pv
    # lights (state set later)
    ob['sun'] = light('sun', 'SUN', (0, 6, 6), 7.0, (1.0, 0.93, 0.82), size=1.2)
    aim_light(ob['sun'], (0.25, -1.2, 0.3))
    ob['fill'] = light('fill', 'AREA', (-1.6, -2.4, 1.6), 60, (0.75, 0.85, 1.0), size=(1.6, 1.2)); aim_light(ob['fill'], (0, 0, 1.2))
    ob['key_red'] = light('key_red', 'AREA', (0.9, -1.3, 0.85), 0, (1.0, 0.03, 0.015), size=(0.35, 0.35)); aim_light(ob['key_red'], (0, -0.05, 1.25))
    ob['wash_red'] = light('wash_red', 'AREA', (0, 0.9, 2.7), 0, (1.0, 0.04, 0.02), size=(3.5, 0.6)); aim_light(ob['wash_red'], (0, 1.7, 1.2))
    ob['rim'] = light('rim', 'AREA', (-0.9, 1.1, 1.9), 25, (1.0, 0.9, 0.78), size=(0.6, 0.6)); aim_light(ob['rim'], (0, 0, 1.35))
    return ob


def smoke(base, height=0.55, seed=3, density=6.0):
    """A single cigarette smoke plume: thin rising filament that widens, wavers and breaks up (volume shader)."""
    import bmesh
    me = bpy.data.meshes.new('smoke'); o = _link(bpy.data.objects.new('smoke', me))
    bm = bmesh.new(); bmesh.ops.create_cube(bm, size=1.0); bm.to_mesh(me); bm.free()
    o.scale = (0.42, 0.42, height); o.location = (base[0], base[1], base[2] + height / 2)
    m = bpy.data.materials.new('smoke'); m.use_nodes = True; nt = m.node_tree; nt.nodes.remove(nt.nodes['Principled BSDF'])
    N, Ln = nt.nodes, nt.links
    tc = N.new('ShaderNodeTexCoord'); sep = N.new('ShaderNodeSeparateXYZ'); Ln.new(tc.outputs['Object'], sep.inputs[0])
    def M(op, a, b=None):
        n = N.new('ShaderNodeMath'); n.operation = op
        for i, v in enumerate((a, b)):
            if v is None: continue
            if isinstance(v, (int, float)): n.inputs[i].default_value = v
            else: Ln.new(v, n.inputs[i])
        return n.outputs[0]
    h = M('ADD', sep.outputs[2], 0.5)                                   # 0 at the ember, 1 at the top
    # the column wanders more as it rises (two sines + noise), and spreads from a thread into a haze
    nz = N.new('ShaderNodeTexNoise'); nz.inputs['Scale'].default_value = 3.0; nz.inputs['Detail'].default_value = 6; nz.inputs['Roughness'].default_value = 0.6
    Ln.new(tc.outputs['Object'], nz.inputs['Vector'])
    wob = M('MULTIPLY', M('SUBTRACT', nz.outputs['Fac'], 0.5), M('MULTIPLY', M('POWER', h, 1.4), 0.55))
    cx = M('ADD', M('MULTIPLY', M('SINE', M('MULTIPLY', h, 9.0 + seed)), M('MULTIPLY', h, 0.07)), wob)
    cy = M('MULTIPLY', M('COSINE', M('MULTIPLY', h, 6.5 + seed * 0.7)), M('MULTIPLY', h, 0.06))
    dx = M('SUBTRACT', sep.outputs[0], cx); dy = M('SUBTRACT', sep.outputs[1], cy)
    r = M('SQRT', M('ADD', M('MULTIPLY', dx, dx), M('MULTIPLY', dy, dy)))
    width = M('ADD', 0.006, M('MULTIPLY', M('POWER', h, 1.5), 0.12))
    core = M('MAXIMUM', M('SUBTRACT', 1.0, M('DIVIDE', r, width)), 0.0)
    fine = N.new('ShaderNodeTexNoise'); fine.inputs['Scale'].default_value = 14.0; fine.inputs['Detail'].default_value = 8; Ln.new(tc.outputs['Object'], fine.inputs['Vector'])
    breakup = M('POWER', M('MAXIMUM', M('SUBTRACT', fine.outputs['Fac'], M('MULTIPLY', h, 0.12)), 0.0), 1.2)
    fade = M('MULTIPLY', M('POWER', M('MAXIMUM', M('SUBTRACT', 1.0, h), 0.0), 0.6), M('MINIMUM', M('MULTIPLY', h, 25.0), 1.0))
    dens = M('MULTIPLY', M('MULTIPLY', M('MULTIPLY', core, core), M('ADD', 0.25, breakup)), M('MULTIPLY', fade, density))
    pv = N.new('ShaderNodeVolumePrincipled'); pv.inputs['Color'].default_value = (0.82, 0.84, 0.88, 1); pv.inputs['Anisotropy'].default_value = 0.65
    Ln.new(dens, pv.inputs['Density']); Ln.new(pv.outputs['Volume'], N['Material Output'].inputs['Volume'])
    o.data.materials.append(m); return o


def set_state(ob, state):
    """neutral: grey overcast daylight through blinds, warm lamp.  red: the same room drowned in red, lamp off, window dark."""
    bpy.context.scene.world.node_tree.nodes['Background'].inputs['Strength'].default_value = 0.0
    if state == 'neutral':
        ob['sun'].data.energy = 11.0; ob['sun'].data.color = (1.0, 0.93, 0.82); ob['lamp'].data.energy = 26 if ob['lamp'].data.type == 'POINT' else 35; ob['fill'].data.energy = 22
        ob['key_red'].data.energy = 0; ob['wash_red'].data.energy = 0; ob['rim'].data.energy = 25; ob['rim'].data.color = (1.0, 0.9, 0.78)
        ob['outside'].node_tree.nodes['Principled BSDF'].inputs['Emission Strength'].default_value = 4.0
        ob['outside'].node_tree.nodes['Principled BSDF'].inputs['Emission Color'].default_value = (0.85, 0.9, 1.0, 1)
        ob['haze'].inputs['Color'].default_value = (0.92, 0.92, 0.9, 1); ob['haze'].inputs['Density'].default_value = 0.04
    else:   # Fern-style reveal: saturated red room, the man carved out by a low red key and a hot rim, little haze
        ob['sun'].data.energy = 9.0; ob['sun'].data.color = (1.0, 0.10, 0.03); ob['lamp'].data.energy = 0; ob['fill'].data.energy = 0
        ob['key_red'].data.energy = 2; ob['key_red'].data.color = (1.0, 0.16, 0.06)       # face stays in shadow: silhouette
        ob['wash_red'].data.energy = 35; ob['wash_red'].data.color = (1.0, 0.06, 0.01)
        ob['rim'].data.energy = 160; ob['rim'].data.color = (1.0, 0.22, 0.08)             # hot rim carves the outline
        ob['outside'].node_tree.nodes['Principled BSDF'].inputs['Emission Strength'].default_value = 9.0      # the window behind him blazes
        ob['outside'].node_tree.nodes['Principled BSDF'].inputs['Emission Color'].default_value = (1.0, 0.10, 0.03, 1)
        ob['haze'].inputs['Color'].default_value = (1.0, 0.6, 0.55, 1); ob['haze'].inputs['Density'].default_value = 0.012


def camera(eye, tgt, lens=70, fstop=2.0, focus=None, res=(1920, 1080)):
    sc = bpy.context.scene; cd = bpy.data.cameras.new('cam'); co = _link(bpy.data.objects.new('cam', cd)); sc.camera = co
    co.location = eye; d = V(tgt) - V(eye); co.rotation_mode = 'QUATERNION'; co.rotation_quaternion = d.to_track_quat('-Z', 'Y')
    cd.lens = lens; cd.sensor_width = 36; cd.sensor_fit = 'HORIZONTAL'; cd.clip_start = 0.05
    cd.dof.use_dof = True; cd.dof.aperture_fstop = fstop; cd.dof.focus_distance = (V(focus or tgt) - V(eye)).length; cd.dof.aperture_blades = 7
    sc.render.resolution_x, sc.render.resolution_y = res; sc.render.resolution_percentage = 100
    return co


def scene_setup(samples=256, noise=0.01):
    sc = bpy.context.scene; sc.render.engine = 'CYCLES'; sc.cycles.samples = samples
    sc.cycles.use_adaptive_sampling = True; sc.cycles.adaptive_threshold = noise; sc.cycles.use_denoising = True
    try: sc.cycles.denoiser = 'OPENIMAGEDENOISE'
    except Exception: pass
    sc.cycles.max_bounces = 8; sc.cycles.volume_bounces = 1; sc.cycles.volume_step_rate = 4.0; sc.cycles.transmission_bounces = 8
    sc.cycles.caustics_reflective = False; sc.cycles.caustics_refractive = False; sc.cycles.sample_clamp_indirect = 8
    sc.view_settings.view_transform = 'AgX'; sc.view_settings.look = 'AgX - Base Contrast' if 'AgX - Base Contrast' in [l for l in ()] else 'None'
    if sc.world is None: sc.world = bpy.data.worlds.new('w')
    sc.world.use_nodes = True; sc.view_layers[0].use_pass_z = True
