# SPDX-License-Identifier: GPL-3.0-or-later
bl_info = {"name":"Sky Details for Blenda 4D", "version":(1,5,9),
           "blender":(5,2,0), "category":"Lighting", "location":"Sky > Details"}
import bpy, sys, tempfile, os
from bpy.app.handlers import persistent
from bpy.props import FloatProperty, BoolProperty, PointerProperty
from array import array

channels = [('camera','Camera'),('diffuse','Diffuse'),('reflection','Reflection'),
            ('transmission','Transmission'),('transparent','Alpha × Camera'),('scatter','Volume Scatter')]
binding = {}
engines = {}
prefix = 'SD • '

def sky_module():
    return next((m for k,m in tuple(sys.modules.items()) if k.endswith('.blenda4d.sky') and hasattr(m,'kinds')),None)

def redraw():
    for win in bpy.context.window_manager.windows:
        for area in win.screen.areas:
            if area.type in {'VIEW_3D','PROPERTIES'}:
                area.tag_redraw()

def update(self, context):
    scene = self.id_data
    sky = sky_module()
    if sky and scene.render.engine == 'CYCLES' and sky.find(scene):
        sky.apply(scene)
        redraw()

def sky_group_get(self):
    world=self.id_data.world
    return world.lightgroup if world else ''
def sky_group_set(self,value):
    s=self.id_data
    w=s.world
    if not w or w.library or bpy.app.is_job_running('RENDER'):return
    old=w.lightgroup
    key=value.strip()
    if old==key:return
    if not key:
        w.lightgroup=''
        redraw()
        return
    if any(sc!=s and sc.world==w for sc in bpy.data.scenes):return
    if old and any(v.lightgroups.get(key) and v.lightgroups.get(old) for v in s.view_layers):return
    managed=[o for o in s.objects if o.get('_dlrv_plate') or o.get(rig_tag) is not None]
    shared=any(o.lightgroup==old and o not in managed for o in s.objects) if old else False
    import json
    flags=json.loads(s.get('_sd_pass_off','{}'))
    w.lightgroup=key
    key=w.lightgroup
    for v in s.view_layers:
        group=v.lightgroups.get(old) if old else None
        if group is not None:
            if shared:v.lightgroups.add(name=key)
            else:group.name=key
        off=flags.get(v.name,[])
        if old in off:
            if not shared:off.remove(old)
            if key not in off:off.append(key)
        v.update_render_passes()
    if flags:s['_sd_pass_off']=json.dumps(flags)
    for ob in managed:
        if not ob.library:ob.lightgroup=key if not ob.get('_dlrv_plate') or not ob.hide_render else ''
    if old and getattr(s,'dl_pass_name','')==old and not shared:s.dl_pass_name=key
    redraw()
class SD_Settings(bpy.types.PropertyGroup):
    sky_group:bpy.props.StringProperty(name='Light Group',get=sky_group_get,set=sky_group_set,options=set(),description='Use a unique name. Make a shared World single-user before renaming')
    first: FloatProperty(name="Near scatter", default=1,min=0,max=1, update=update,
        description="Volume ray at path depths up to two (approximation)")
    later: FloatProperty(name="Deep scatter", default=1,min=0,max=1, update=update,
        description="Volume ray above path depth two, including surface bounces")
    cast: BoolProperty(name="Cast Shadow",default=True,update=update)
    transparency: FloatProperty(name="Transparency",subtype='PERCENTAGE',min=0,max=100,
        default=0,update=update,description="Approximate direct HDRI shadow fade")
    shadow_strength: FloatProperty(name="Shadow Strength",subtype="PERCENTAGE",min=0,max=100,
        get=lambda self:100.0-self.transparency,
        set=lambda self,v:setattr(self,'transparency',100.0-v),
        description="Approximate HDRI shadows. Volume fade pauses Light Tree. Isolated paths can increase noise.")
    gi: FloatProperty(name="Indirect multiplier",min=0,soft_max=1,max=10,default=1,update=update,
        description="Scale sky light above path depth two, including refracted paths")

for key,label in channels:
    SD_Settings.__annotations__[key] = FloatProperty(name=label,min=0,soft_max=1,max=10,default=1,update=update,
        description="Sky multiplier in Cycles. Zero removes the contribution and one keeps the original")

tag='sd_shadow_owner'
def cleanup(scene):
    if not scene.get('sd_fade'):return
    for m in {slot.material for ob in scene.objects for slot in ob.material_slots if slot.material}:
        if m.library or not m.node_tree:continue
        t=m.node_tree
        owned={n.get(tag):n for n in t.nodes if n.get(tag)}
        mix=owned.get('mix')
        if not mix or not mix.inputs[1].links:continue
        original=mix.inputs[1].links[0].from_socket
        for link in list(mix.outputs[0].links):t.links.new(original,link.to_socket)
        for n in owned.values():t.nodes.remove(n)
    del scene['sd_fade']

def sample_dome(s):
    import numpy as np
    from mathutils import Vector
    from math import pi,cos,sin,sqrt
    im=s.b4d_sky_image
    W,H=im.size
    a=np.empty(W*H*im.channels,dtype='f')
    im.pixels.foreach_get(a)
    a=a.reshape(H,W,im.channels)[:,:,:3]
    sat=s.b4d_sky_saturation*.01
    gamma=2**(s.b4d_sky_contrast*.01)
    for j in range(4):
        y0,y1=H*j//4,H*(j+1)//4
        w=np.sin((np.arange(y0,y1)+.5)*pi/H)[:,None,None]
        for i in range(8):
            c=a[y0:y1,W*i//8:W*(i+1)//8]
            if sat!=1:
                peak=c.max(2,keepdims=True)
                c=np.maximum(0,peak+(c-peak)*sat)
            if gamma!=1:c=.18*np.power(np.maximum(c,0)/.18,gamma)
            energy=(c*w).sum((0,1))*(2*pi*pi/(W*H))
            angle=(.5-(i+.5)/8)*2*pi
            z=sin(((j+.5)/4-.5)*pi)
            xy=sqrt(1-z*z)
            yield Vector((xy*cos(angle),xy*sin(angle),z)),energy

rig_tag='sd_hdr_fill_v14'
cache={}
def rigs(s):
    return [c for c in s.collection.children if c.get(rig_tag) and not c.library]
def shared(s,c):
    return any(other!=s and c in list(other.collection.children_recursive) for other in bpy.data.scenes)
def manage_tree(s,needed):
    if not hasattr(s,'cycles') or not hasattr(s.cycles,'use_light_tree'):return
    key='sd_restore_light_tree'
    if needed:
        if key not in s:s[key]=bool(s.cycles.use_light_tree)
        if s.cycles.use_light_tree:s.cycles.use_light_tree=False
    elif key in s:
        s.cycles.use_light_tree=bool(s[key])
        del s[key]

def clear_rig(s):
    manage_tree(s,False)
    for c in rigs(s):
        if shared(s,c):
            s.collection.children.unlink(c)
            continue
        for ob in list(c.objects):
            if ob.get(rig_tag) is None or ob.type!='LIGHT':continue
            l=ob.data
            c.objects.unlink(ob)
            if not ob.users:bpy.data.objects.remove(ob)
            if not l.users:bpy.data.lights.remove(l)
        if not c.objects and not c.children:bpy.data.collections.remove(c)
def attach(s):
    g=s.get('sd_occlusion_group')
    if not g:
        g=bpy.data.node_groups.new('Sky | Occlusion','ShaderNodeTree')
        g['sd_sky_only']=True
        g.interface.new_socket(name='Original',in_out='INPUT',socket_type='NodeSocketShader')
        g.interface.new_socket(name='Surface',in_out='OUTPUT',socket_type='NodeSocketShader')
        def node(typ,x,y):
            n=g.nodes.new(typ);n.location=(x,y);return n
        link=g.links.new
        def op(kind,a,b,x,y):
            n=node('ShaderNodeMath',x,y);n.operation=kind
            for i,v in enumerate((a,b)):
                if isinstance(v,(float,int)):n.inputs[i].default_value=v
                else:link(v,n.inputs[i])
            return n.outputs[0]
        lp=node('ShaderNodeLightPath',-1250,170).outputs
        f=node('ShaderNodeValue',-1200,-370);f.name='Unblocked';f.outputs[0].default_value=0
        mask=op('MAXIMUM',lp['Is Diffuse Ray'],lp['Is Volume Scatter Ray'],-940,220)
        direct=op('LESS_THAN',lp['Diffuse Depth'],1.5,-940,0)
        mask=op('MULTIPLY',mask,direct,-690,200)
        more=op('GREATER_THAN',lp['Transparent Depth'],.5,-940,-210)
        enable=op('GREATER_THAN',f.outputs[0],0.,-940,-430)
        more=op('MULTIPLY',more,enable,-680,-250)
        weight=op('MAXIMUM',more,f.outputs[0],-450,-210)
        mix=node('ShaderNodeMixShader',90,180)
        link(op('MULTIPLY',mask,weight,-220,180),mix.inputs[0])
        link(node('NodeGroupInput',-220,-40).outputs[0],mix.inputs[1])
        link(node('ShaderNodeBsdfTransparent',-220,-200).outputs[0],mix.inputs[2])
        link(mix.outputs[0],node('NodeGroupOutput',330,180).inputs[0])
    count=0
    for m in {slot.material for o in s.objects for slot in o.material_slots if slot.material}:
        if not m.node_tree or m.library:continue
        t=m.node_tree;out=t.get_output_node('CYCLES')
        if not out or not out.inputs['Surface'].is_linked:continue
        prev=out.inputs['Surface'].links[0].from_socket
        if getattr(prev.node,'node_tree',None)==g:continue
        n=t.nodes.new('ShaderNodeGroup');n.node_tree=g;n.location=out.location.copy();out.location.x+=230
        t.links.new(prev,n.inputs[0]);t.links.new(n.outputs[0],out.inputs['Surface']);count+=1
    s['sd_occlusion_group']=g
    s.cycles.transparent_max_bounces=max(64,s.cycles.transparent_max_bounces)
    print('attached',count,flush=True)

class SD_OT_SkyOnly(bpy.types.Operator):
    bl_idname='blenda4d.sd_sky_only'
    bl_label='Prepare Sky Only Shadows'
    bl_description='Single-scene HDRI test. Wrap local material outputs for diffuse and volume visibility. Run again after adding materials. Does not fade mirror reflections'
    bl_options={'REGISTER','UNDO'}
    def execute(self,context):
        s=context.scene
        if bpy.app.is_job_running('RENDER') or len(bpy.data.scenes)!=1 or not s.b4d_sky_image:
            self.report({'ERROR'},'Requires one idle scene with an HDRI')
            return {'CANCELLED'}
        if any(o.type=='LIGHT' and o.get(rig_tag) is None and not (o.hide_viewport and o.hide_render) for o in s.objects):
            self.report({'ERROR'},'Disable other lights in viewport and render first')
            return {'CANCELLED'}
        if any(slot.material and slot.material.library for o in s.objects for slot in o.material_slots):
            self.report({'ERROR'},'Requires local materials')
            return {'CANCELLED'}
        clear_rig(s)
        attach(s)
        sky_module().apply(s)
        redraw()
        return {'FINISHED'}

def fill(s,sky,active):
    g=s.get('sd_occlusion_group')
    if g and g.get('sd_sky_only'):
        cfg=s.b4d_sd
        val=(cfg.transparency*.01 if cfg.cast else 1.) if active else 0.
        socket=g.nodes['Unblocked'].outputs[0]
        if abs(socket.default_value-val)>1e-7:socket.default_value=val
        return 0.
    return legacy_fill(s,sky,active)

def legacy_fill(s,sky,active):
    from mathutils import Matrix
    cfg=s.b4d_sd
    im=s.b4d_sky_image
    fraction=(cfg.transparency*.01 if cfg.cast else 1.) if active and im else 0.
    # Keep Cycles' sample population stable at the full-shadow endpoint.
    if active and im and fraction==0.0:fraction=1e-7
    ob=sky.find(s)
    view,render=sky.shown(ob) if ob else (False,False)
    cols=rigs(s)
    if not fraction and not cols:return 0.
    if not active or not im or not ob:
        for c in cols:c.hide_viewport=c.hide_render=True
        return 0.
    if not fraction:
        for c in cols:
            c.hide_viewport=c.hide_render=True
        return 0.
    if not im.size[0] or im.channels<3:return 0.
    key=(im.as_pointer(),im.filepath,tuple(im.size),s.b4d_sky_saturation,s.b4d_sky_contrast)
    if key not in cache:
        cache.clear()
        cache[key]=list(sample_dome(s))
    if not cols or shared(s,cols[0]):
        if cols:clear_rig(s)
        c=bpy.data.collections.new('Sky • Shadow samples')
        c[rig_tag]=True
        s.collection.children.link(c)
    else:c=cols[0]
    members={o.get(rig_tag):o for o in c.objects if o.type=='LIGHT'}
    rot=Matrix.Rotation(-s.b4d_sky_rotation,3,'Z')
    for j,(kind,weight) in enumerate([('Diffuse',cfg.diffuse),('Reflection',cfg.reflection),('Transmission',cfg.transmission),('Scatter',cfg.scatter*cfg.first)]):
        for index,(vec,rgb) in enumerate(cache[key]):
            i=32*j+index
            o=members.get(i)
            if not o:
                if not weight:continue
                l=bpy.data.lights.new('Sky • '+kind,'SUN')
                o=bpy.data.objects.new('Sky • '+kind,l)
                o[rig_tag]=i
                c.objects.link(o)
                o.hide_select=True
                o.location=(0,0,-1000)
            l=o.data
            o.visible_camera=False
            o.visible_diffuse=j==0
            o.visible_glossy=j==1
            o.visible_transmission=j==2
            o.visible_volume_scatter=j==3
            l.use_shadow=False
            l.angle=0.
            l.diffuse_factor=float(j==0)
            l.specular_factor=float(j==1)
            l.transmission_factor=float(j==2)
            l.volume_factor=float(j==3)
            l.cycles.max_bounces=0
            o.rotation_euler=(rot@vec).to_track_quat('Z','Y').to_euler()
            l.color=tuple(rgb/max(1e-8,max(rgb)))
            l.energy=float(max(rgb))*s.b4d_sky_intensity*weight*fraction
    c.hide_viewport=not view
    c.hide_render=not render
    return fraction

def setup(scene,sky,hidden=False):
    w = scene.b4d_sky_world
    if not w or w != scene.world or not w.node_tree: return
    t=w.node_tree
    bg=t.nodes.get(sky.PREFIX+'Background')
    if not bg: return
    cfg=scene.b4d_sd
    active=not hidden and scene.render.engine=='CYCLES'
    if active and not bpy.app.is_job_running('RENDER'):cleanup(scene)
    fade=fill(scene,sky,active)
    manage_tree(scene, bool(active and scene.b4d_sky_image and scene.b4d_sd.scatter and scene.b4d_sd.first))
    changed=active and (any(getattr(cfg,k)!=1 for k,_ in channels) or cfg.gi!=1 or cfg.first!=1 or cfg.later!=1)
    def node(name,typ,x,y):
        n=t.nodes.get(prefix+name)
        if not n:
            n=t.nodes.new(typ)
            n.name=prefix+name
            n.label=name
            n.location=(x,y)
        return n
    def wire(src,dst):
        if not dst.is_linked or dst.links[0].from_socket != src:
            t.links.new(src,dst)
    if active and hasattr(w,'cycles'):
        desired=True
        if not desired or 'sd_old_cast' in w or cfg.is_property_set('cast'):
            if 'sd_old_cast' not in w: w['sd_old_cast']=w.cycles.use_shadows
            w.cycles.use_shadows=desired
            w.update_tag()
    solid = not scene.b4d_sky_image and not scene.get('b4d_sky_physical')
    force_map = active and solid and (not cfg.cast or cfg.transparency>0)
    strict=active
    if strict:changed=True
    if strict or force_map:
        if 'sd_sampling' not in w:
            w['sd_sampling']=w.cycles.sampling_method
        w.cycles.sampling_method='NONE' if strict else 'MANUAL'
    elif 'sd_sampling' in w:
        w.cycles.sampling_method=w['sd_sampling']
        del w['sd_sampling']
    if not changed and not force_map:
        for n in list(t.nodes):
            if n.name.startswith(prefix): t.nodes.remove(n)
        return
    lp=node('Ray','ShaderNodeLightPath',-1700,-700).outputs
    def math(name,op,x,y,a,b):
        n=node(name,'ShaderNodeMath',x,y)
        n.operation=op
        for i,v in enumerate([a,b]):
            if isinstance(v,(float,int)): n.inputs[i].default_value=v
            else: wire(v,n.inputs[i])
        return n.outputs[0]
    deep=math('Indirect','GREATER_THAN',-1850,-1150,lp['Ray Depth'],2.5)
    scatter_deep=deep
    delta=math('Scatter delta','MULTIPLY',-1630,-1150,scatter_deep,cfg.later-cfg.first)
    fraction=math('Scatter depth','ADD',-1440,-1150,delta,cfg.first)
    scatter=math('Scatter factor','MULTIPLY',-1210,-1150,fraction,cfg.scatter)
    # Direct unoccluded samples replace non-delta first hits only.
    # Keep camera, mirror, refraction through solid objects and later bounces.
    direct=math('First event','LESS_THAN',-2200,-1310,lp['Ray Depth'],1.5)
    rough=math('Non delta','SUBTRACT',-2200,-1480,1.,lp['Is Singular Ray'])
    blendable=math('Direct rough','MULTIPLY',-2000,-1310,direct,rough)
    retain=math('Shadowed part','MULTIPLY',-1800,-1310,blendable,-fade)
    retain=math('Keep environment','ADD',-1600,-1310,retain,1.)
    # Environment samples without a BSDF flag (notably direct shadow rays)
    # follow Diffuse. Never pass unclassified rays at full power.
    prev=0. if strict else cfg.diffuse
    for i,(key,flag) in enumerate([('reflection','Is Reflection Ray'),('diffuse','Is Diffuse Ray'),
                                  ('transmission','Is Transmission Ray'),('scatter','Is Volume Scatter Ray'),('camera','Is Camera Ray')]):
        n=node(key,'ShaderNodeMix',-1450+i*195,-700)
        n.data_type='FLOAT'
        wire(lp[flag],n.inputs[0])
        if i: wire(prev,n.inputs[2])
        else: n.inputs[2].default_value=prev
        if key=='diffuse':
            # Direct diffuse uses the shadow samples. Matte objects behind
            # glass are beyond the reach of those zero-bounce lamps.
            pane_depth=math('Pane depth','GREATER_THAN',-1620,-2440,lp['Transmission Depth'],.5)
            pane_fill=math('Pane contribution','MULTIPLY',-1410,-2440,pane_depth,fade)
            keep=math('Diffuse retention','ADD',-1190,-2440,pane_fill,1.-fade)
            wire(math('Diffuse gain','MULTIPLY',-970,-2440,keep,cfg.diffuse),n.inputs[3])
        elif key in ('reflection','transmission','scatter'):
            source=scatter if key=='scatter' else getattr(cfg,key)
            wire(math(key+' shadow','MULTIPLY',-1350+i*230,-1250,retain,source),n.inputs[3])
        else: n.inputs[3].default_value=getattr(cfg,key)
        prev=n.outputs[0]
    transparent=math('Alpha depth','GREATER_THAN',-920,-1510,lp['Transparent Depth'],0.5)
    alpha_cam=math('Alpha camera','MULTIPLY',-740,-1510,transparent,lp['Is Camera Ray'])
    select=node('Through Alpha','ShaderNodeMix',-430,-1360)
    select.data_type='FLOAT'
    wire(alpha_cam,select.inputs[0])
    wire(prev,select.inputs[2])
    select.inputs[3].default_value=cfg.camera*cfg.transparent
    prev=select.outputs[0]
    # Discard mixed surface paths rather than coupling slider weights.
    hits=[]
    for i,depth in enumerate(('Diffuse Depth','Glossy Depth','Transmission Depth')):
        hits.append(math(depth+' hit','GREATER_THAN',-1700+240*i,-1950,lp[depth],0.5))
    count=math('Surface types','ADD',-980,-1950,hits[0],hits[1])
    count=math('Path types','ADD',-780,-1950,count,hits[2])
    count=math('With volume','ADD',-580,-1950,count,lp['Is Volume Scatter Ray'])
    single=math('Single type','LESS_THAN',-380,-1950,count,1.5)
    # Retain the matte surface seen through a pane. Reject glossy cross-paths.
    pane=math('Through pane','MULTIPLY',-480,-2180,hits[2],lp['Is Diffuse Ray'])
    matte=math('No glossy','SUBTRACT',-480,-2340,1.,hits[1])
    viewed=math('Viewed matte','MULTIPLY',-240,-2180,pane,matte)
    # Gate diffuse surfaces seen through glass by transmission exactly once.
    viewed=math('Pane transmission','MULTIPLY',-180,-2370,viewed,cfg.transmission)
    visible=math('Allowed paths','MAXIMUM',-40,-2080,single,viewed)
    prev=math('Pure path','MULTIPLY',140,-1950,prev,visible)
    extra=math('Indirect gain','MULTIPLY',-650,-1040,deep,cfg.gi-1)
    gain=math('Bounce gain','ADD',-460,-1040,extra,1.0)
    factor=math('Weight','MULTIPLY',-450,-680,prev,gain)
    value=math('Strength','MULTIPLY',-230,-610,factor,bg.inputs['Strength'].default_value)
    if force_map:
        coords=node('Direction','ShaderNodeTexCoord',-860,-1540)
        z=node('Sky latitude','ShaderNodeSeparateXYZ',-645,-1540)
        wire(coords.outputs['Generated'],z.inputs[0])
        eps=math('Uniform sampling','MULTIPLY',-450,-1540,z.outputs[2],0.000001)
        base=math('Uniform factor','ADD',-250,-1540,eps,1.0)
        value=math('Uniform sky','MULTIPLY',-40,-1040,base,value)
    else:
        for key in ('Direction','Sky latitude','Uniform sampling','Uniform factor','Uniform sky'):
            n=t.nodes.get(prefix+key)
            if n: t.nodes.remove(n)
    wire(value,bg.inputs['Strength'])
    t.update_tag()
    w.update_tag()

def sync_frame(scene,*args):
    sky=sky_module()
    w=getattr(scene,'b4d_sky_world',None)
    if not sky or not w or not w.node_tree: return
    t=w.node_tree
    n=t.nodes.get(prefix+'Strength')
    bg=t.nodes.get(sky.PREFIX+'Background')
    if n and bg: n.inputs[1].default_value=bg.inputs['Strength'].default_value
sync_frame=persistent(sync_frame)

def apply(scene,render_hidden=False):
    ok=binding['original'](scene,render_hidden)
    if binding['sky'].find(scene): setup(scene,binding['sky'],render_hidden)
    return ok

def render_pixels(scene):
    if 'FINISHED' not in bpy.ops.render.render(scene=scene.name):
        raise RuntimeError("Render cancelled")
    with tempfile.TemporaryDirectory() as tmp:
        path=os.path.join(tmp,'result.exr')
        image=scene.render.image_settings
        old=(image.file_format,image.color_mode,image.color_depth)
        try:
            image.file_format='OPEN_EXR'
            image.color_mode='RGBA'
            image.color_depth='32'
            bpy.data.images['Render Result'].save_render(path,scene=scene)
        finally:
            image.file_format,image.color_mode,image.color_depth=old
        im=bpy.data.images.load(path,check_existing=False)
        try:
            buf=array('f',[0.0])*len(im.pixels)
            im.pixels.foreach_get(buf)
            return tuple(im.size),buf
        finally: bpy.data.images.remove(im)

class SD_OT_reset(bpy.types.Operator):
    bl_idname='blenda4d.sd_reset'
    bl_label='Reset Sky Details'
    bl_options={'UNDO'}
    def execute(self,c):
        s=c.scene
        for k in ('cast','transparency','gi','first','later',*(key for key,_ in channels)): s.b4d_sd.property_unset(k)
        update(s.b4d_sd,c)
        return {'FINISHED'}

class SD_OT_Group(bpy.types.Operator):
    bl_idname='blenda4d.sd_lightgroup'
    bl_label='Add Sky Light Group Pass'
    bl_description='Register this World light group on the active View Layer. Save as multi-layer EXR to keep the pass'
    bl_options={'REGISTER','UNDO'}
    def execute(self,context):
        s=context.scene
        w=s.world
        if not w or w!=getattr(s,'b4d_sky_world',None) or s.render.engine!='CYCLES' or bpy.app.is_job_running('RENDER'):
            return {'CANCELLED'}
        key=w.lightgroup.strip()
        if not key:
            self.report({'ERROR'},'Enter a Sky light group name')
            return {'CANCELLED'}
        vl=context.view_layer
        if vl.lightgroups.get(key) is None:
            vl.lightgroups.add(name=key)
        if vl.lightgroups.get(key) is None:return {'CANCELLED'}
        w.lightgroup=key
        vl.update_render_passes()
        redraw()
        self.report({'INFO'},'Combined_'+key+' on '+vl.name)
        return {'FINISHED'}

def draw_group(l,ctx):
    w=ctx.scene.world
    l.prop(ctx.scene.b4d_sd,'sky_group',text='Light Group')
    if any(sc!=ctx.scene and sc.world==w for sc in bpy.data.scenes):
        l.label(text='Make World single-user to rename',icon='INFO')
    if w.lightgroup.strip():
        if ctx.view_layer.lightgroups.get(w.lightgroup) is None:
            l.operator('blenda4d.sd_lightgroup',text='Add Sky Pass',icon='ADD')
        else:l.label(text='Combined_'+w.lightgroup,icon='CHECKMARK')

def current_groups(ctx):
    names={g.name for g in ctx.view_layer.lightgroups}
    for ob in ctx.view_layer.objects:
        if ob.lightgroup and not ob.get('_dlrv_plate') and ob.get(rig_tag) is None:names.add(ob.lightgroup)
    world=ctx.scene.world
    if world and world.lightgroup:names.add(world.lightgroup)
    return sorted(names, key=str.casefold)

class SD_OT_PassToggle(bpy.types.Operator):
    bl_idname='blenda4d.sd_pass_toggle'
    bl_label='Toggle Light Group Pass'
    bl_description='Include this light group in the next render without changing its lighting'
    bl_options={'UNDO'}
    group:bpy.props.StringProperty()
    def execute(self,ctx):
        import json
        if bpy.app.is_job_running('RENDER') or self.group not in current_groups(ctx):return {'CANCELLED'}
        vl=ctx.view_layer
        key=self.group
        flags=json.loads(ctx.scene.get('_sd_pass_off','{}'))
        off=set(flags.get(vl.name,[]))
        if vl.lightgroups.get(key):
            old=vl.active_lightgroup_index
            if not bpy.ops.scene.view_layer_remove_lightgroup.poll():return {'CANCELLED'}
            vl.active_lightgroup_index=vl.lightgroups.find(key)
            if vl.active_lightgroup_index<0 or vl.lightgroups[vl.active_lightgroup_index].name!=key:return {'CANCELLED'}
            if 'FINISHED' not in bpy.ops.scene.view_layer_remove_lightgroup():return {'CANCELLED'}
            if len(vl.lightgroups):vl.active_lightgroup_index=max(0,min(old,len(vl.lightgroups)-1))
            off.add(key)
        else:
            vl.lightgroups.add(name=key)
            off.discard(key)
        flags[vl.name]=sorted(off)
        ctx.scene['_sd_pass_off']=json.dumps(flags)
        vl.update_render_passes()
        return {'FINISHED'}

def group_menu(self,ctx):
    if ctx.scene.render.engine!='CYCLES':return
    l=self.layout
    l.separator()
    l.label(text='Light Groups')
    names=current_groups(ctx)
    if not names:l.label(text='No assigned light groups',icon='INFO')
    for name in names:
        on=ctx.view_layer.lightgroups.get(name) is not None
        l.operator('blenda4d.sd_pass_toggle',text=name,icon='CHECKBOX_HLT' if on else 'CHECKBOX_DEHLT').group=name

def hook_menu():
    menu=getattr(bpy.types,'BLENDA4D_MT_rs_multipass',None)
    if menu and binding.get('menu') is not menu:
        menu.append(group_menu)
        binding['menu']=menu

def details(col,ob):
    sc=bpy.context.scene
    if sc.render.engine!='CYCLES':
        col.label(text="Sky Details requires Cycles",icon='INFO')
        col.prop(sc.render,'engine',text='Engine')
        return
    w=sc.b4d_sky_world
    if not w or not hasattr(w,'cycles'): return
    cfg=sc.b4d_sd
    col.operator('blenda4d.sd_sky_only',text='Refresh Sky Only Materials' if sc.get('sd_occlusion_group') else 'Prepare Sky Only Shadows')
    col.label(text='Shadow')
    col.prop(cfg,'cast')
    row=col.row()
    row.active=cfg.cast
    row.prop(cfg,'shadow_strength',slider=True)
    col.label(text='Contribution')
    for k,label in channels:
        col.prop(cfg,k,slider=True)
    r=col.row(align=True)
    r.use_property_split=False
    r.prop(cfg,'first',slider=True)
    r.prop(cfg,'later',slider=True)
    col.prop(cfg,'gi',slider=True)
    if w.cycles.sampling_method!='NONE':col.prop(w.cycles,'max_bounces',text='Max Bounces')
    if hasattr(w,'lightgroup'):draw_group(col,bpy.context)
    col.operator('blenda4d.sd_reset',text='Reset Contributions and Shadow',icon='LOOP_BACK')

    if not sc.b4d_sky_image:col.label(text='Shadow fade requires HDRI',icon='INFO')
    if sc.b4d_sky_hide_camera:col.label(text='Hide from Camera overrides Camera',icon='INFO')

def fold_samples(s):
    if not hasattr(bpy.types.Object,'b4d_om_closed'):return
    for o in s.collection.objects:
        c=o.get('b4d_nh_coll')
        if isinstance(c,bpy.types.Collection) and c.get(rig_tag) and not o.get('sd_folded_once') and not o.library:
            o.b4d_om_closed=True
            o['sd_folded_once']=True

def install():
    sky=sky_module()
    spec=sky.kinds.KINDS.get('sky') if sky else None
    if not spec: return 1.0
    if 'DETAILS' in spec['pages'] and spec['pages']['DETAILS']!=details: return 1.0
    if binding.get('spec') is not spec:
        if sky.apply!=apply:
            binding.update(sky=sky,original=sky.apply)
            sky.apply=apply
        binding['spec']=spec
        if ('DETAILS','Details') not in spec['tabs']: spec['tabs'].append(('DETAILS','Details'))
        spec['pages']['DETAILS']=details
        spec['titles']['DETAILS']='Sky Details'
        redraw()
    hook_menu()
    for s in bpy.data.scenes:
        if not s.library and rigs(s):fold_samples(s)
        if not s.library and (rigs(s) or 'sd_restore_light_tree' in s) and (not sky.find(s) or s.world!=s.b4d_sky_world or s.render.engine!='CYCLES') and not bpy.app.is_job_running('RENDER'):clear_rig(s)
        g=s.get('sd_occlusion_group')
        if g and g.get('sd_sky_only') and (not sky.find(s) or s.world!=s.b4d_sky_world or s.render.engine!='CYCLES') and not bpy.app.is_job_running('RENDER'):
            socket=g.nodes['Unblocked'].outputs[0]
            if socket.default_value:socket.default_value=0
        if s.library or not sky.find(s) or not s.b4d_sky_world or s.world!=s.b4d_sky_world: continue
        w=s.world
        if not w.node_tree: continue
        if not hasattr(w,'cycles') or w.library: continue
        if 'sd_old_cast' not in w and not w.cycles.use_shadows and 'cast' not in s.b4d_sd:
            s.b4d_sd['cast']=False
        if engines.get(s.as_pointer())!=s.render.engine and not bpy.app.is_job_running('RENDER'):
            engines[s.as_pointer()]=s.render.engine
            if len(s.b4d_sd.keys()) or w.node_tree.nodes.get(prefix+'Ray'): sky.apply(s)
    return 0.6

classes=(SD_Settings,SD_OT_reset,SD_OT_SkyOnly,SD_OT_Group,SD_OT_PassToggle)
def register():
    for cls in classes: bpy.utils.register_class(cls)
    bpy.types.Scene.b4d_sd=PointerProperty(type=SD_Settings)
    bpy.app.handlers.frame_change_post.append(sync_frame)
    bpy.app.timers.register(install,first_interval=.5,persistent=True)

def unregister():
    menu=binding.pop('menu',None)
    if menu and getattr(bpy.types,'BLENDA4D_MT_rs_multipass',None)==menu:menu.remove(group_menu)
    if bpy.app.timers.is_registered(install): bpy.app.timers.unregister(install)
    if sync_frame in bpy.app.handlers.frame_change_post: bpy.app.handlers.frame_change_post.remove(sync_frame)
    if binding:
        sky=binding['sky']
        if sky.apply==apply: sky.apply=binding['original']
        spec=binding['spec']
        if spec['pages'].get('DETAILS')==details:
            spec['tabs'][:]=[t for t in spec['tabs'] if t[0]!='DETAILS']
            spec['pages'].pop('DETAILS',None)
            spec['titles'].pop('DETAILS',None)
        for s in bpy.data.scenes:
            w=getattr(s,'b4d_sky_world',None)
            if not w or not w.node_tree: continue
            for n in list(w.node_tree.nodes):
                if n.name.startswith(prefix): w.node_tree.nodes.remove(n)
            cleanup(s)
            clear_rig(s)
            if 'sd_sampling' in w and hasattr(w,'cycles'):
                w.cycles.sampling_method=w['sd_sampling']
                del w['sd_sampling']
            if 'sd_old_cast' in w and hasattr(w,'cycles'):
                w.cycles.use_shadows=bool(w['sd_old_cast'])
                del w['sd_old_cast']
        binding.clear()
        engines.clear()
    del bpy.types.Scene.b4d_sd
    for cls in reversed(classes): bpy.utils.unregister_class(cls)


