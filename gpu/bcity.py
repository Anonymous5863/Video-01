"""Photoreal Kowloon Walled City in Blender/Cycles, built from the same layout as the realtime engine."""
import bpy, numpy as np, math, os, sys
HERE=os.path.dirname(os.path.abspath(__file__))
PKG=os.environ.get('KWC_PKG',os.path.join(os.path.dirname(HERE),'render')); sys.path.insert(0,PKG); os.environ.setdefault('VROOT',PKG)
ASSETS=os.environ.get('ASSETS',os.path.join(HERE,'assets','out'))
import worlds as W, worlds2 as W2, worlds3 as W3
from engine import mesh_cube, mesh_cyl, mesh_sphere, mesh_prism, mesh_cone

def reset():
    bpy.ops.wm.read_factory_settings(use_empty=True)
    sc=bpy.context.scene; sc.render.engine='CYCLES'; sc.cycles.device='CPU'
    sc.view_settings.view_transform='AgX'; sc.view_settings.look='AgX - Medium High Contrast'
    sc.cycles.use_denoising=True
    try: sc.cycles.denoiser='OPENIMAGEDENOISE'
    except Exception: pass
    sc.render.film_transparent=False
    return sc

# ---------------- materials ----------------
def tex(path):
    if path not in bpy.data.images:
        im=bpy.data.images.load(path); im.name=path
    return bpy.data.images[path]
def texset(name):
    d=os.path.join(ASSETS,'tex',name)
    return {k:os.path.join(d,f'{k}.jpg') for k in ('diff','nor','rough','ao') if os.path.exists(os.path.join(d,f'{k}.jpg'))}

class NB:
    def __init__(s,mat):
        mat.use_nodes=True; s.nt=mat.node_tree; s.N=s.nt.nodes; s.L=s.nt.links
        for n in list(s.N): s.N.remove(n)
        s.out=s.N.new('ShaderNodeOutputMaterial')
    def n(s,t,**kw):
        nd=s.N.new(t)
        for k,v in kw.items():
            if k in nd.inputs and not hasattr(v,'bl_idname'): nd.inputs[k].default_value=v
            else: setattr(nd,k,v)
        return nd
    def ln(s,a,b): s.L.new(a,b)
    def attr(s,name):
        a=s.n('ShaderNodeAttribute'); a.attribute_type='GEOMETRY'; a.attribute_name=name; return a.outputs['Fact'] if 'Fact' in a.outputs else a.outputs[2]
    def math(s,op,a,b=None,clamp=False):
        m=s.n('ShaderNodeMath'); m.operation=op; m.use_clamp=clamp
        for i,v in enumerate([a,b]):
            if v is None: continue
            if isinstance(v,(int,float)): m.inputs[i].default_value=v
            else: s.ln(v,m.inputs[i])
        return m.outputs[0]
    def mix(s,fac,a,b,blend='MIX'):
        m=s.n('ShaderNodeMix'); m.data_type='RGBA'; m.blend_type=blend
        for sock,v in [(m.inputs[0],fac),(m.inputs[6],a),(m.inputs[7],b)]:
            if isinstance(v,(int,float)): sock.default_value=v
            elif isinstance(v,tuple): sock.default_value=(*v,1) if len(v)==3 else v
            else: s.ln(v,sock)
        return m.outputs[2]
    def img(s,path,vec,scale=1.0,noncolor=False,box=True):
        t=s.n('ShaderNodeTexImage'); t.image=tex(path)
        if noncolor: t.image.colorspace_settings.name='Non-Color'
        if box: t.projection='BOX'; t.projection_blend=0.25
        mp=s.n('ShaderNodeMapping'); mp.inputs['Scale'].default_value=(scale,scale,scale)
        s.ln(vec,mp.inputs['Vector']); s.ln(mp.outputs[0],t.inputs['Vector']); return t

def pbr_material(name,tset,scale=0.35,tint=True,rough_add=0.0,grime=0.4):
    mat=bpy.data.materials.new(name); b=NB(mat)
    bsdf=b.n('ShaderNodeBsdfPrincipled'); b.ln(bsdf.outputs[0],b.out.inputs[0])
    tc=b.n('ShaderNodeTexCoord'); pos=tc.outputs['Object']
    T=texset(tset) or texset('concrete_floor_02')     # older asset packs: fall back rather than crash
    scale=scale*MAT_SCALE
    col=b.img(T['diff'],pos,scale).outputs[0] if 'diff' in T else None
    if tint:
        rgb=b.n('ShaderNodeCombineColor'); [b.ln(b.attr(c),rgb.inputs[i]) for i,c in enumerate(('cr','cg','cb'))]
        col=b.mix(0.85,col,rgb.outputs[0],'MULTIPLY') if col is not None else rgb.outputs[0]
        col=b.mix(0.5,col,b.math('MULTIPLY',1.0,1.0),'MIX') if False else col
    # grime: large noise darkening + vertical streaks
    nz=b.n('ShaderNodeTexNoise',); nz.inputs['Scale'].default_value=0.08; b.ln(pos,nz.inputs['Vector'])
    sep=b.n('ShaderNodeSeparateXYZ'); b.ln(pos,sep.inputs[0])
    st=b.n('ShaderNodeTexNoise'); st.inputs['Scale'].default_value=1.0
    sv=b.n('ShaderNodeCombineXYZ'); b.ln(b.math('MULTIPLY',b.math('ADD',sep.outputs[0],sep.outputs[1]),3.0),sv.inputs[0]); b.ln(b.math('MULTIPLY',sep.outputs[2],0.05),sv.inputs[1])
    b.ln(sv.outputs[0],st.inputs['Vector'])
    g=b.math('MULTIPLY',b.math('ADD',nz.outputs[0],st.outputs[0]),0.5)
    gr=b.n('ShaderNodeMapRange'); b.ln(g,gr.inputs[0]); gr.inputs[1].default_value=0.35; gr.inputs[2].default_value=0.75; gr.inputs[3].default_value=1.0; gr.inputs[4].default_value=1.0-grime
    col=b.mix(1.0,col,gr.outputs[0],'MULTIPLY')
    if tint and texset('concrete_floor_worn_001'):
        RT=texset('concrete_floor_worn_001'); gn=b.n('ShaderNodeNewGeometry'); gz=b.n('ShaderNodeSeparateXYZ'); b.ln(gn.outputs['Normal'],gz.inputs[0])
        up=b.math('GREATER_THAN',gz.outputs[2],0.6)
        rc=b.img(RT['diff'],pos,0.25*MAT_SCALE).outputs[0]
        tar=b.n('ShaderNodeTexNoise'); tar.inputs['Scale'].default_value=0.35; tar.inputs['Detail'].default_value=6; b.ln(pos,tar.inputs['Vector'])
        tm=b.n('ShaderNodeMapRange'); b.ln(tar.outputs[0],tm.inputs[0]); tm.inputs[1].default_value=0.52; tm.inputs[2].default_value=0.6; tm.inputs[3].default_value=0.62; tm.inputs[4].default_value=0.22
        rc=b.mix(1.0,rc,tm.outputs[0],'MULTIPLY'); rc=b.mix(1.0,rc,gr.outputs[0],'MULTIPLY')
        col=b.mix(up,col,b.mix(1.0,rc,(0.30,0.285,0.27),'MULTIPLY'))
    b.ln(col,bsdf.inputs['Base Color'])
    if 'rough' in T:
        r=b.img(T['rough'],pos,scale,True); rr=b.math('ADD',r.outputs[0],rough_add,True); b.ln(rr,bsdf.inputs['Roughness'])
    if 'nor' in T:
        nmn=b.n('ShaderNodeNormalMap'); nmn.inputs['Strength'].default_value=0.8; b.ln(b.img(T['nor'],pos,scale,True).outputs[0],nmn.inputs['Color']); b.ln(nmn.outputs[0],bsdf.inputs['Normal'])
    return mat,b,bsdf

def facade_material(name,tset='painted_plaster_wall',night=0.5):
    """Plaster/concrete facade with procedural recessed windows and per-window interior light."""
    mat,b,bsdf=pbr_material(name,tset,0.3,True,0.0,0.75)
    tc=b.N.get('Texture Coordinate'); geo=b.n('ShaderNodeNewGeometry')
    pos=geo.outputs['Position']; nrm=geo.outputs['Normal']
    sp=b.n('ShaderNodeSeparateXYZ'); b.ln(pos,sp.inputs[0]); sn=b.n('ShaderNodeSeparateXYZ'); b.ln(nrm,sn.inputs[0])
    # u along facade: x*(-ny)+y*(nx)
    u=b.math('ADD',b.math('MULTIPLY',sp.outputs[0],b.math('MULTIPLY',sn.outputs[1],-1.0)),b.math('MULTIPLY',sp.outputs[1],sn.outputs[0]))
    seed=b.attr('seed'); ww=b.math('ADD',1.7,b.math('MULTIPLY',seed,1.6))
    cu=b.math('DIVIDE',u,ww); cv=b.math('DIVIDE',sp.outputs[2],2.9)
    fu=b.math('FRACT',cu); fv=b.math('FRACT',cv); iu=b.math('FLOOR',cu); iv=b.math('FLOOR',cv)
    side=b.math('LESS_THAN',b.math('ABSOLUTE',sn.outputs[2]),0.5)
    above=b.math('GREATER_THAN',iv,0.5)
    wf=b.math('ADD',0.22,b.math('MULTIPLY',b.math('FRACT',b.math('MULTIPLY',seed,13.7)),0.18))
    inx=b.math('MULTIPLY',b.math('GREATER_THAN',fu,wf),b.math('LESS_THAN',fu,b.math('SUBTRACT',1.0,wf)))
    iny=b.math('MULTIPLY',b.math('GREATER_THAN',fv,0.32),b.math('LESS_THAN',fv,0.82))
    win=b.math('MULTIPLY',b.math('MULTIPLY',inx,iny),b.math('MULTIPLY',side,above))
    # per-window random
    cell=b.n('ShaderNodeCombineXYZ'); b.ln(iu,cell.inputs[0]); b.ln(iv,cell.inputs[1]); b.ln(b.math('MULTIPLY',seed,97.0),cell.inputs[2])
    wn=b.n('ShaderNodeTexWhiteNoise'); wn.noise_dimensions='3D'; b.ln(cell.outputs[0],wn.inputs['Vector'])
    h=wn.outputs['Value']; hc=wn.outputs['Color']
    lit=b.math('LESS_THAN',h,b.math('MULTIPLY',night,b.attr('lit')))
    h2=b.math('FRACT',b.math('MULTIPLY',h,5.17)); h3=b.math('FRACT',b.math('MULTIPLY',h,11.3))
    warm=b.mix(b.math('GREATER_THAN',h2,0.68),(1.0,0.66,0.36),(0.80,0.90,1.0))        # tungsten vs fluorescent tube
    ecol=b.mix(b.math('LESS_THAN',h3,0.04),warm,(0.42,0.55,1.0))                           # the odd TV-blue room
    # inside each window: brighter toward the ceiling (lamp), dimmer at the sill; curtains cut some windows
    room=b.math('ADD',0.35,b.math('MULTIPLY',b.math('SUBTRACT',fv,0.32),1.3))
    cur=b.math('ADD',b.math('MULTIPLY',b.math('LESS_THAN',h2,0.35),0.55),0.45)
    gain=b.math('MULTIPLY',b.math('ADD',0.18,b.math('MULTIPLY',b.math('FRACT',b.math('MULTIPLY',h,3.1)),0.9)),WINDOW_GAIN*0.55)
    est=b.math('MULTIPLY',b.math('MULTIPLY',win,lit),b.math('MULTIPLY',b.math('MULTIPLY',gain,room),cur))
    em=b.n('ShaderNodeEmission'); b.ln(ecol,em.inputs['Color']); b.ln(est,em.inputs['Strength'])
    glass=b.n('ShaderNodeBsdfPrincipled'); glass.inputs['Base Color'].default_value=(0.02,0.022,0.025,1); glass.inputs['Roughness'].default_value=0.08; glass.inputs['Specular IOR Level'].default_value=0.8
    gm=b.n('ShaderNodeAddShader'); b.ln(glass.outputs[0],gm.inputs[0]); b.ln(em.outputs[0],gm.inputs[1])
    # window frame/recess darkening around windows (ambient-occlusion-like band)
    ms=b.n('ShaderNodeMixShader'); b.ln(win,ms.inputs[0]); b.ln(bsdf.outputs[0],ms.inputs[1]); b.ln(gm.outputs[0],ms.inputs[2])
    b.ln(ms.outputs[0],b.out.inputs[0])
    # horizontal floor-slab dark line and window-edge shadow via base color multiply
    band=b.math('MULTIPLY',b.math('LESS_THAN',fv,0.05),side)
    edge=b.math('MULTIPLY',b.math('MULTIPLY',b.math('GREATER_THAN',fv,0.24),b.math('LESS_THAN',fv,0.9)),b.math('MULTIPLY',b.math('GREATER_THAN',fu,b.math('SUBTRACT',wf,0.06)),b.math('LESS_THAN',fu,b.math('ADD',b.math('SUBTRACT',1.0,wf),0.06))))
    dark=b.math('SUBTRACT',1.0,b.math('MULTIPLY',b.math('MAXIMUM',band,b.math('MULTIPLY',edge,above)),0.45))
    base_link=[l for l in b.L if l.to_socket==bsdf.inputs['Base Color']][0]; src=base_link.from_socket; b.L.remove(base_link)
    b.ln(b.mix(1.0,src,b.n('ShaderNodeCombineColor').outputs[0] if False else dark,'MULTIPLY'),bsdf.inputs['Base Color'])
    return mat

def cage_material(name):
    """Rusty steel window cage: wire grid via geometry position, everything between the wires is see-through."""
    mat,b,bsdf=pbr_material(name,'rusty_metal_02',0.8,True,0.1,0.3)
    bsdf.inputs['Metallic'].default_value=0.6
    geo=b.n('ShaderNodeNewGeometry'); sp=b.n('ShaderNodeSeparateXYZ'); b.ln(geo.outputs['Position'],sp.inputs[0])
    sn=b.n('ShaderNodeSeparateXYZ'); b.ln(geo.outputs['Normal'],sn.inputs[0])
    ax=b.math('ABSOLUTE',sn.outputs[0]); ay=b.math('ABSOLUTE',sn.outputs[1]); az=b.math('ABSOLUTE',sn.outputs[2])
    # triplanar grid: each face uses the two axes lying in its plane, so every face (sides, top AND underside) is mesh
    def grid(p_, q_):
        gu=b.math('LESS_THAN',b.math('FRACT',b.math('MULTIPLY',p_,9.0)),0.07); gv=b.math('LESS_THAN',b.math('FRACT',b.math('MULTIPLY',q_,9.0)),0.07)
        return b.math('MAXIMUM',gu,gv)
    gx=grid(sp.outputs[1],sp.outputs[2]); gy=grid(sp.outputs[0],sp.outputs[2]); gz=grid(sp.outputs[0],sp.outputs[1])
    isx=b.math('GREATER_THAN',ax,0.5); isy=b.math('GREATER_THAN',ay,0.5); isz=b.math('GREATER_THAN',az,0.5)
    wire=b.math('MAXIMUM',b.math('MAXIMUM',b.math('MULTIPLY',isx,gx),b.math('MULTIPLY',isy,gy)),b.math('MULTIPLY',isz,gz))
    tr=b.n('ShaderNodeBsdfTransparent'); ms=b.n('ShaderNodeMixShader'); b.ln(wire,ms.inputs[0]); b.ln(tr.outputs[0],ms.inputs[1]); b.ln(bsdf.outputs[0],ms.inputs[2])
    for l in [l for l in b.L if l.to_node==b.out]: b.L.remove(l)
    b.ln(ms.outputs[0],b.out.inputs[0])
    return mat

def emissive_material(name):
    mat=bpy.data.materials.new(name); b=NB(mat)
    rgb=b.n('ShaderNodeCombineColor'); [b.ln(b.attr(c),rgb.inputs[i]) for i,c in enumerate(('cr','cg','cb'))]
    em=b.n('ShaderNodeEmission'); b.ln(rgb.outputs[0],em.inputs['Color']); b.ln(b.attr('emit'),em.inputs['Strength'])
    b.ln(em.outputs[0],b.out.inputs[0]); return mat

def sign_material(name):
    mat=bpy.data.materials.new(name); b=NB(mat)
    uv=b.n('ShaderNodeUVMap'); t=b.n('ShaderNodeTexImage'); t.image=tex(os.path.join(PKG,'atlas.png')); b.ln(uv.outputs[0],t.inputs['Vector'])
    em=b.n('ShaderNodeEmission'); b.ln(t.outputs[0],em.inputs['Color']); b.ln(b.math('MULTIPLY',b.attr('emit'),2.2),em.inputs['Strength'])
    df=b.n('ShaderNodeBsdfPrincipled'); b.ln(t.outputs[0],df.inputs['Base Color'])
    ad=b.n('ShaderNodeAddShader'); b.ln(df.outputs[0],ad.inputs[0]); b.ln(em.outputs[0],ad.inputs[1]); b.ln(ad.outputs[0],b.out.inputs[0]); return mat

def simple_material(name,color,rough=0.6,metal=0.0):
    mat=bpy.data.materials.new(name); b=NB(mat); bs=b.n('ShaderNodeBsdfPrincipled')
    bs.inputs['Base Color'].default_value=(*color,1); bs.inputs['Roughness'].default_value=rough; bs.inputs['Metallic'].default_value=metal
    b.ln(bs.outputs[0],b.out.inputs[0]); return mat

def water_material(name):
    mat=bpy.data.materials.new(name); b=NB(mat); bs=b.n('ShaderNodeBsdfPrincipled')
    bs.inputs['Base Color'].default_value=(0.01,0.02,0.025,1); bs.inputs['Roughness'].default_value=0.04
    nz=b.n('ShaderNodeTexNoise'); nz.inputs['Scale'].default_value=0.6; bp=b.n('ShaderNodeBump'); bp.inputs['Strength'].default_value=0.15
    b.ln(nz.outputs[0],bp.inputs['Height']); b.ln(bp.outputs[0],bs.inputs['Normal']); b.ln(bs.outputs[0],b.out.inputs[0]); return mat

MATS={}
WINDOW_GAIN=1.0
MAT_SCALE=1.0
def materials(night=0.5,window_gain=1.0,mat_scale=1.0):
    global WINDOW_GAIN, MAT_SCALE; WINDOW_GAIN=window_gain; MAT_SCALE=mat_scale
    MATS.clear()
    MATS['facade']=facade_material('facade','concrete_wall_003',night)          # water-stained render (the KWC look)
    MATS['facade2']=facade_material('facade2','cracked_concrete_wall',night)    # peeling paint over cracked concrete
    MATS['facade3']=facade_material('facade3','concrete_layers_02',night)       # board-formed raw concrete
    MATS['plain']=pbr_material('plain','cracked_concrete_wall',0.5,True,0.05,0.7)[0]       # peeling, cracked render
    MATS['plain2']=pbr_material('plain2','concrete_wall_003',0.5,True,0.05,0.8)[0]         # water-stained plaster
    MATS['plain3']=pbr_material('plain3','concrete_layers_02',0.5,True,0.05,0.75)[0]       # board-formed concrete
    MATS['metal']=pbr_material('metal','rusty_metal_04',0.6,True,0.0,0.3)[0]
    MATS['ground']=pbr_material('ground','aerial_asphalt_01' if texset('aerial_asphalt_01') else 'asphalt_02',0.05,False,0.0,0.55)[0]; _gb=[n for n in MATS['ground'].node_tree.nodes if n.type=='BSDF_PRINCIPLED'][0]; _l=[l for l in MATS['ground'].node_tree.links if l.to_socket==_gb.inputs['Base Color']][0]; _m=MATS['ground'].node_tree.nodes.new('ShaderNodeMix'); _m.data_type='RGBA'; _m.blend_type='MULTIPLY'; _m.inputs[0].default_value=1.0; _m.inputs[7].default_value=(0.42,0.42,0.42,1); MATS['ground'].node_tree.links.new(_l.from_socket,_m.inputs[6]); MATS['ground'].node_tree.links.remove(_l); MATS['ground'].node_tree.links.new(_m.outputs[2],_gb.inputs['Base Color'])
    MATS['emit']=emissive_material('emit'); MATS['sign']=sign_material('sign')
    MATS['water']=water_material('water')
    MATS['terrain']=pbr_material('terrain','rock_face_03',0.02,False,0.0,0.2)[0]
    MATS['foliage']=simple_material('foliage',(0.05,0.09,0.03),0.8)
    MATS['tile']=pbr_material('tile','red_brick',0.4,True,0.0,0.3)[0]
    MATS['stone']=pbr_material('stone','granite_tile',0.3,True,0.0,0.3)[0]
    MATS['skin']=simple_material('skin',(0.35,0.22,0.16),0.6)
    MATS['cage']=cage_material('cage')

def matkey(row):
    m=row[11]
    if m>=90: return None
    if m<0.5: return 'metal' if (row[3]<3 and row[4]<3 and row[12]%1<0.35) else ['plain','plain2','plain3'][int(row[12]*7919)%3]
    if m<1.5: return ['facade','facade2','facade3'][int(row[12]*997)%3]
    if m<2.5: return 'ground'
    if m<3.5: return 'emit'
    if m<4.5: return 'water'
    if m<5.5: return 'sign'
    if m<6.5: return 'terrain'
    if m<7.5: return 'foliage'
    if m<8.5: return 'tile'
    if m<9.5: return 'stone'
    if m<10.5: return None
    if 11.5<=m<12.5: return 'cage'
    return 'emit'

_U={}
def unit(mesh):
    if mesh not in _U:
        P,N={'cube':mesh_cube,'cyl':lambda: mesh_cyl(12),'sphere':lambda: mesh_sphere(12,8),'prism':mesh_prism,'cone':mesh_cone}[mesh]()
        _U[mesh]=P.astype(np.float64)
    return _U[mesh]
def rotm(yaw,pitch):
    cy,sy,cp,sp=math.cos(yaw),math.sin(yaw),math.cos(pitch),math.sin(pitch)
    return np.array([[cy,0,sy],[0,1,0],[-sy,0,cy]])@np.array([[1,0,0],[0,cp,-sp],[0,sp,cp]])

def add_groups(groups,name='g',terrain_mesh=None):
    buckets={}
    for mesh,arr in groups.items():
        base=mesh.replace('_d','')
        if base=='terrain' or len(arr)==0: continue
        U=unit(base); nt=len(U)//3
        arr=np.asarray(arr,np.float64)
        keys=[matkey(r) for r in arr]
        for key in set(k for k in keys if k):
            sel=arr[[k==key for k in keys]]
            Vs=[];rows=[];uvs=[]
            for r in sel:
                V=U*r[3:6]
                if abs(r[6])+abs(r[7])>1e-6: V=V@rotm(r[6],r[7]).T
                Vs.append(V+r[0:3]); rows.append(r)
                if key=='sign':
                    uu=np.where(np.abs(U[:,2])>0.49,U[:,0]+0.5,U[:,2]+0.5); vv=U[:,1]
                    uvs.append(np.stack([r[15]+uu*r[17],1-(r[16]+(1-vv)*r[17]*4)],1))
            V=np.concatenate(Vs); n=len(V)//3
            Vb=np.stack([V[:,0],-V[:,2],V[:,1]],1).astype(np.float32)
            me=bpy.data.meshes.new(f'{name}_{base}_{key}')
            me.vertices.add(len(Vb)); me.vertices.foreach_set('co',Vb.ravel())
            me.loops.add(len(Vb)); me.loops.foreach_set('vertex_index',np.arange(len(Vb),dtype=np.int32))
            me.polygons.add(n); me.polygons.foreach_set('loop_start',np.arange(0,len(Vb),3,dtype=np.int32)); me.polygons.foreach_set('loop_total',np.full(n,3,dtype=np.int32))
            per=np.repeat(np.array(rows),nt,0)
            for nm,c in [('seed',12),('emit',13),('lit',14),('cr',8),('cg',9),('cb',10)]:
                a=me.attributes.new(nm,'FLOAT','FACE'); a.data.foreach_set('value',per[:,c].astype(np.float32))
            if key=='sign':
                uvl=me.uv_layers.new(name='UVMap'); uvl.data.foreach_set('uv',np.concatenate(uvs).astype(np.float32).ravel())
            me.validate(); me.update()
            if base in ('cyl','sphere'):
                for p in me.polygons: p.use_smooth=True
            ob=bpy.data.objects.new(me.name,me); bpy.context.scene.collection.objects.link(ob)
            ob.data.materials.append(MATS[key])
    if terrain_mesh is not None:
        P,N=terrain_mesh; V=np.stack([P[:,0],-P[:,2],P[:,1]],1).astype(np.float32); n=len(V)//3
        me=bpy.data.meshes.new('terrain'); me.vertices.add(len(V)); me.vertices.foreach_set('co',V.ravel())
        me.loops.add(len(V)); me.loops.foreach_set('vertex_index',np.arange(len(V),dtype=np.int32))
        me.polygons.add(n); me.polygons.foreach_set('loop_start',np.arange(0,len(V),3,dtype=np.int32)); me.polygons.foreach_set('loop_total',np.full(n,3,dtype=np.int32))
        me.validate(); me.update()
        for p in me.polygons: p.use_smooth=True
        ob=bpy.data.objects.new('terrain',me); bpy.context.scene.collection.objects.link(ob); ob.data.materials.append(MATS['terrain'])

# ---------------- lighting ----------------
SUN={'dusk':(4,250),'golden':(9,250),'day':(42,215),'dawn':(5,80),'overcast':(30,220),'night':(-12,0),'storm':(25,220)}
def world(env,strength=1.0):
    sc=bpy.context.scene; wd=bpy.data.worlds.new('w'); sc.world=wd; wd.use_nodes=True
    nt=wd.node_tree; N=nt.nodes; L=nt.links; [N.remove(n) for n in list(N)]
    out=N.new('ShaderNodeOutputWorld'); bg=N.new('ShaderNodeBackground'); L.new(bg.outputs[0],out.inputs['Surface'])
    hdri={'night':'moonless_golf','overcast':'kloppenheim_02','storm':'kloppenheim_02'}.get(env)
    if hdri and os.path.exists(os.path.join(ASSETS,'hdri',hdri+'.hdr')):
        t=N.new('ShaderNodeTexEnvironment'); t.image=bpy.data.images.load(os.path.join(ASSETS,'hdri',hdri+'.hdr')); L.new(t.outputs[0],bg.inputs['Color'])
        bg.inputs['Strength'].default_value={'night':0.35,'overcast':0.9,'storm':0.5}[env]*strength
        if env=='night':
            sunobj=None
    else:
        sky=N.new('ShaderNodeTexSky')
        try: sky.sky_type='NISHITA'
        except Exception: pass
        el,az=SUN.get(env,(20,220))
        try:
            sky.sun_elevation=math.radians(el); sky.sun_rotation=math.radians(az); sky.air_density=1.4; sky.dust_density=3.0 if env in ('dusk','golden','dawn') else 1.0
        except Exception: pass
        L.new(sky.outputs[0],bg.inputs['Color']); bg.inputs['Strength'].default_value=0.32*strength
    # explicit sun for crisp shadows
    el,az=SUN.get(env,(20,220))
    if el>0:
        ld=bpy.data.lights.new('sun','SUN'); ld.energy={'dusk':2.2,'golden':3.0,'day':4.5,'dawn':2.0,'overcast':0.6,'storm':0.3}.get(env,3); ld.angle=math.radians(0.6)
        ld.color={'dusk':(1.0,0.55,0.3),'golden':(1.0,0.7,0.45),'dawn':(1.0,0.65,0.45)}.get(env,(1,0.97,0.92))
        ob=bpy.data.objects.new('sun',ld); bpy.context.scene.collection.objects.link(ob)
        ob.rotation_euler=(math.radians(90-el),0,math.radians(az))

def camera(eye,tgt,fov=40,res=(1920,1080),overscan=1.0):
    sc=bpy.context.scene
    cd=bpy.data.cameras.new('cam'); cd.sensor_fit='VERTICAL'
    vf=2*math.atan(math.tan(math.radians(fov)/2)*overscan); cd.angle_y=vf; cd.clip_start=0.05; cd.clip_end=12000
    ob=bpy.data.objects.new('cam',cd); sc.collection.objects.link(ob); sc.camera=ob
    E=np.array([eye[0],-eye[2],eye[1]]); T=np.array([tgt[0],-tgt[2],tgt[1]])
    ob.location=E
    d=T-E; ob.rotation_mode='QUATERNION'
    import mathutils
    ob.rotation_quaternion=mathutils.Vector(d).to_track_quat('-Z','Y')
    sc.render.resolution_x=int(res[0]*overscan); sc.render.resolution_y=int(res[1]*overscan)
    return ob

def render(path,samples=64,depth=True):
    sc=bpy.context.scene; sc.cycles.samples=samples; sc.cycles.max_bounces=6; sc.cycles.light_sampling_threshold=0.01
    vl=sc.view_layers[0]; vl.use_pass_z=depth
    ims=sc.render.image_settings
    try: ims.media_type='MULTI_LAYER_IMAGE'
    except Exception: pass
    try: ims.file_format='OPEN_EXR_MULTILAYER'
    except Exception: ims.file_format='OPEN_EXR'
    ims.color_depth='32'
    sc.render.filepath=path; bpy.ops.render.render(write_still=True)
