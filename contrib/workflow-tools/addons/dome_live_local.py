bl_info={"name":"Live Render Viewer","author":"Local","version":(1,1,10),"blender":(5,2,0),"category":"3D View"}
import sys,bpy,math
from importlib import import_module
patch=[]
floating=None
source=None
follow=True
last=None
dirty=True
@bpy.app.handlers.persistent
def changed(*args):
    global dirty
    dirty=True
def fx_blocked(sc):
    if sc.get('as7_layers'):return True
    tree=getattr(sc,'compositing_node_group',None)
    if not tree:return False
    seen=set()
    def incompatible(tree):
        if tree.as_pointer() in seen:return False
        seen.add(tree.as_pointer())
        for n in tree.nodes:
            if n.mute:continue
            if n.type=='R_LAYERS' and (n.scene and n.scene!=sc or len(sc.view_layers)>1):
                return True
            if n.type=='GROUP' and n.node_tree and incompatible(n.node_tree):return True
        return False
    return incompatible(tree)
def fit_view(w,area):
    sp=area.spaces.active
    if sp.region_3d.view_perspective!='CAMERA':return
    reg=next((r for r in area.regions if r.type=='WINDOW'),None)
    if not reg or min(reg.width,reg.height)<4:return
    cam=sp.camera if sp.use_local_camera else w.scene.camera
    if not cam or cam.type!='CAMERA':return
    render=w.scene.render
    aspect=(render.resolution_x*render.pixel_aspect_x)/(render.resolution_y*render.pixel_aspect_y)
    width,height=reg.width,reg.height
    share=min(width,height*aspect)/max(width,height)
    if cam.data.sensor_fit=='VERTICAL':share=min(height,width/aspect)/height
    elif cam.data.sensor_fit=='HORIZONTAL':share=min(width,height*aspect)/width
    elif aspect<1:share/=aspect
    sp.region_3d.view_camera_offset=(0,0)
    sp.region_3d.view_camera_zoom=50*(2*math.sqrt(share*.985)-math.sqrt(2))
    area.tag_redraw()
def sync():
    global last,dirty,floating
    windows=bpy.context.window_manager.windows
    w=next((i for i in windows if i.as_pointer()==floating),None)
    if not w or len(w.screen.areas)!=1 or w.screen.areas[0].type!='VIEW_3D':
        clear_preview()
        _free_samplers()
        solo.clear();floating=None
        return None
    a=w.screen.areas[0]
    dst=a.spaces.active
    if solo and not dst.local_view:
        for k,v in solo['saved'].items():setattr(dst.shading,k,v)
        _free_samplers();solo.clear();clear_preview()
    if dst.shading.type!='RENDERED':
        _free_samplers()
        return .12
    if solo and dirty and not bpy.app.is_job_running('RENDER'):
        _sync_samplers(w.scene,w.view_layer,dst)
    sh=dst.shading
    if sh.use_compositor!='DISABLED' and (solo or fx_blocked(w.scene)):
        sh.use_compositor='DISABLED'
        dirty=True
    if solo and not w.view_layer.lightgroups.get(solo['name']):
        with bpy.context.temp_override(window=w,area=a,region=next(r for r in a.regions if r.type=='WINDOW')):
            isolate(bpy.context,'')
            clear_preview()
    main=next((i for i in windows if i.as_pointer()==source[0]),None)
    if main and main.scene==w.scene and follow:
        areas=[i for i in main.screen.areas if i.type=='VIEW_3D']
        area=next((i for i in areas if i.as_pointer()==source[1]),None) or max(areas,key=lambda i:i.width*i.height,default=None)
        if area:
            src=area.spaces.active
            r=src.region_3d
            sig=(tuple(r.view_location),tuple(r.view_rotation),r.view_distance,r.view_perspective,r.view_camera_zoom,tuple(r.view_camera_offset),src.lens,src.clip_start,src.clip_end,src.camera)
            if last!=sig:
                dst.use_local_camera=True
                for k in ('lens','clip_start','clip_end','camera'):setattr(dst,k,getattr(src,k))
                for k in ('view_location','view_rotation','view_distance','view_perspective','view_camera_zoom','view_camera_offset'):
                    setattr(dst.region_3d,k,getattr(r,k))
                if r.view_perspective=='CAMERA':fit_view(w,a)
                last=sig
                dirty=True
    if dirty:
        a.tag_redraw()
        dirty=False
    return .04
def module(name):
    return import_module(next(k for k in tuple(sys.modules) if k.endswith('.blenda4d.toolcol')).rsplit('.',1)[0]+'.'+name)
class DL_OT_sky(bpy.types.Operator):
    bl_idname='dlrv.sky'
    bl_label='Dome Light'
    bl_options={'UNDO'}
    def execute(self,context):
        sky=module('sky')
        sc=context.scene
        ob=sky.find(sc)
        if ob is None:
            if sc.world and sc.world!=sc.b4d_sky_world:
                sc.world.use_fake_user=True
            ob=sky.create_sky(context)
        if ob.name in context.view_layer.objects:
            for other in context.selected_objects:other.select_set(False)
            ob.select_set(True)
            context.view_layer.objects.active=ob
        return {'FINISHED'}
class DL_OT_view(bpy.types.Operator):
    bl_idname='dlrv.view'
    bl_label='Live Render Viewer'
    def execute(self,context):
        global floating,source,follow,last
        wm=context.window_manager
        old={w.as_pointer() for w in wm.windows}
        existing=next((w for w in wm.windows if w.as_pointer()==floating and len(w.screen.areas)==1 and w.screen.areas[0].type=='VIEW_3D'),None)
        src=context.space_data
        if src.type!='VIEW_3D':return {'CANCELLED'}
        origin_view=(context.window.as_pointer(),context.area.as_pointer())
        if existing:
            win=existing
        else:
            bpy.ops.screen.drivers_editor_show('INVOKE_DEFAULT')
            win=next((w for w in wm.windows if w.as_pointer() not in old),None)
            if not win:return {'CANCELLED'}
            floating=win.as_pointer()
        source=origin_view
        if solo:return {'FINISHED'}
        follow=True
        last=None
        if not bpy.app.timers.is_registered(sync):bpy.app.timers.register(sync,first_interval=.08)
        area=win.screen.areas[0]
        area.type='VIEW_3D'
        dst=area.spaces.active
        for k in ('lens','clip_start','clip_end','camera'):setattr(dst,k,getattr(src,k))
        for k in ('view_location','view_rotation','view_distance','view_perspective','view_camera_zoom','view_camera_offset'):
            setattr(dst.region_3d,k,getattr(src.region_3d,k))
        dst.overlay.show_overlays=False
        dst.show_gizmo=False
        dst.show_region_toolbar=False
        dst.show_region_ui=False
        dst.show_region_header=True
        dst.shading.use_compositor="DISABLED" if fx_blocked(context.scene) else "ALWAYS"
        dst.shading.use_scene_world_render=True
        dst.shading.use_scene_lights_render=True
        dst.shading.type='RENDERED'
        area.tag_redraw()
        return {'FINISHED'}
FX=('Bloom','Ghosts','Streaks')
def node(sc,key):
    tree=sc.compositing_node_group
    return next((n for n in tree.nodes if n.get("dlrv")==key),None) if tree else None
class DL_OT_fx(bpy.types.Operator):
    bl_idname='dlrv.effect'
    bl_label='Toggle effect for live and final render'
    bl_options={'UNDO'}
    key:bpy.props.StringProperty()
    def execute(self,context):
        sc=context.scene
        key=self.key
        if key not in FX:return {'CANCELLED'}
        n=node(sc,key)
        if n:
            n.mute=not n.mute
        else:
            old=sc.compositing_node_group
            if old:
                out=next((i for i in old.nodes if i.type=='GROUP_OUTPUT' and i.is_active_output),None)
                if not out or not out.inputs or out.inputs[0].type!='RGBA' or not out.inputs[0].is_linked:
                    self.report({'WARNING'},'Connect the compositor Image output first')
                    return {'CANCELLED'}
                tree=old.copy() if old.users>1 or old.library else old
                out=tree.nodes[out.name]
                src=out.inputs[0].links[0].from_socket
            else:
                tree=bpy.data.node_groups.new('Live Render FX','CompositorNodeTree')
                tree.interface.new_socket('Image',in_out='OUTPUT',socket_type='NodeSocketColor')
                rl=tree.nodes.new('CompositorNodeRLayers')
                rl.scene=sc
                src=rl.outputs['Image']
                out=tree.nodes.new('NodeGroupOutput')
                out.location.x=320
            n=tree.nodes.new('CompositorNodeGlare')
            try:
                n.inputs['Type'].default_value=key
                n.inputs['Quality'].default_value='High'
                n.inputs['Threshold'].default_value=.8
                n.inputs['Strength'].default_value=1
            except Exception as e:
                tree.nodes.remove(n)
                if tree!=old:bpy.data.node_groups.remove(tree)
                self.report({'ERROR'},str(e))
                return {'CANCELLED'}
            n['dlrv']=key
            n.label='Live Render | '+key
            n.location=out.location.copy()
            out.location.x+=300
            tree.links.new(src,n.inputs['Image'])
            tree.links.new(n.outputs['Image'],out.inputs[0])
            if tree!=old:sc.compositing_node_group=tree
        if not n.mute:
            if hasattr(sc.render,'use_compositing'):sc.render.use_compositing=True
            if not fx_blocked(sc) and not solo:context.space_data.shading.use_compositor='ALWAYS'
        return {'FINISHED'}
class DL_PT_display(bpy.types.Panel):
    bl_space_type='VIEW_3D'
    bl_region_type='HEADER'
    bl_label='Display and Final Render'
    bl_idname='DL_PT_display'
    bl_ui_units_x=17
    def draw(self,c):
        l=self.layout
        sc=c.scene
        l.label(text='Color Controls  /  Scene + Final',icon='COLOR')
        for k in ('view_transform','look','exposure','gamma'):l.prop(sc.view_settings,k)
        l.separator()
        row=l.row();row.enabled=not fx_blocked(sc) and not solo
        row.prop(c.space_data.shading,'use_compositor',text='Preview FX')
        if fx_blocked(sc):l.label(text='Multi-layer FX on F12 only',icon='INFO')
        if hasattr(sc.render,'use_compositing'):l.prop(sc.render,'use_compositing',text='Composite final render')
        for key in FX:
            n=node(sc,key)
            on=bool(n and not n.mute)
            b=l.box()
            b.operator('dlrv.effect',text='Flare (Ghosts)' if key=='Ghosts' else key,icon='CHECKBOX_HLT' if on else 'CHECKBOX_DEHLT',depress=on).key=key
            if on:
                for k in ('Strength','Threshold','Size','Streaks','Streaks Angle','Iterations','Color Modulation'):
                    inp=n.inputs.get(k)
                    if inp and inp.enabled and not inp.is_linked:b.prop(inp,'default_value',text=k)
class DL_OT_cmd(bpy.types.Operator):
    bl_idname='dlrv.cmd'
    bl_label='Render View'
    action:bpy.props.StringProperty()
    @classmethod
    def description(cls,context,properties):return properties.action
    def execute(self,context):
        global follow,last,dirty
        a=self.action
        if a=='Follow viewport':
            follow=not follow
            last=None
        if a=='Match main view':
            follow=True
            last=None
        if a in ('Fit Camera','Scene Camera') or a.startswith('Camera: '):follow=False
        if a in ('Start','Refresh'):last=None
        dirty=True
        sp=context.space_data
        r=next(i for i in context.area.regions if i.type=='WINDOW')
        with context.temp_override(region=r):
            if a=='Stop':sp.shading.type='SOLID'
            elif a=='Start':sp.shading.type='RENDERED'
            elif a=='Refresh':
                sp.shading.type='SOLID'
                sp.shading.type='RENDERED'
                context.scene.update_tag()
            elif a=='Match main view':
                for w in context.window_manager.windows:
                    if w==context.window:continue
                    src=next((i.spaces.active for i in w.screen.areas if i.type=='VIEW_3D'),None)
                    if src:
                        sp.lens=src.lens
                        sp.camera=src.camera
                        for k in ('view_location','view_rotation','view_distance','view_perspective','view_camera_zoom','view_camera_offset'):
                            setattr(sp.region_3d,k,getattr(src.region_3d,k))
                        break
            elif a=='Frame selected':bpy.ops.view3d.view_selected()
            elif a=='Fit':bpy.ops.view3d.view_all()
            elif a=='Clear region':bpy.ops.view3d.clear_render_border()
            elif a=='Region':bpy.ops.view3d.render_border('INVOKE_DEFAULT')
            elif a=='Save preview PNG':bpy.ops.screen.screenshot_area('INVOKE_DEFAULT')
            elif a in ('Scene Camera','Fit Camera'):
                if not context.scene.camera:
                    self.report({'WARNING'},'No active camera')
                    return {'CANCELLED'}
                sp.use_local_camera=True
                if a=='Scene Camera' or not sp.camera:sp.camera=context.scene.camera
                sp.region_3d.view_perspective='CAMERA'
            elif a.startswith('Camera: '):
                cam=context.scene.objects.get(a[8:])
                if cam:
                    sp.use_local_camera=True
                    sp.camera=cam
                    sp.region_3d.view_perspective='CAMERA'
            elif a=='Zoom in':bpy.ops.view3d.zoom(delta=1)
            elif a=='Zoom out':bpy.ops.view3d.zoom(delta=-1)
            if a in ('Scene Camera','Fit Camera','Match main view') or a.startswith('Camera: '):
                fit_view(context.window,context.area)
        context.area.tag_redraw()
        return {'FINISHED'}
def cmd(l,a,ico='NONE',txt=None):
    l.operator('dlrv.cmd',text=a if txt is None else txt,icon=ico).action=a
class DL_MT_camera(bpy.types.Menu):
    bl_label='Camera'
    def draw(self,c):
        cmd(self.layout,'Match main view')
        cmd(self.layout,'Scene Camera')
        cmd(self.layout,'Fit Camera')
        for ob in c.scene.objects:
            if ob.type=='CAMERA':cmd(self.layout,'Camera: '+ob.name,'CAMERA_DATA',ob.name)
class DL_MT_file(bpy.types.Menu):
    bl_label='File'
    def draw(self,c):
        l=self.layout
        l.operator_context='INVOKE_DEFAULT'
        l.operator('render.render',text='Render active scene camera',icon='RENDER_STILL')
        l.operator('dlrv.export_group',text='Save Light Group EXR...')
        cmd(l,'Save preview PNG','IMAGE_DATA')
        l.operator('blenda4d.render_viewer',text='Open Blenda Render Viewer')
class DL_MT_view(bpy.types.Menu):
    bl_label='View'
    def draw(self,c):
        l=self.layout
        cmd(l,'Follow viewport','CHECKBOX_HLT' if follow else 'CHECKBOX_DEHLT')
        for a in ('Start','Stop','Refresh','Match main view','Fit','Frame selected','Zoom in','Zoom out','Region','Clear region'):cmd(l,a)
        l.prop(c.space_data.overlay,'show_overlays')
        l.prop(c.space_data,'show_gizmo')
        l.prop(c.space_data.shading,'use_scene_lights_render')
        l.prop(c.space_data.shading,'use_scene_world_render')
def header(l,c):
    sp=c.space_data
    live=sp.shading.type=='RENDERED'
    l.menu('DL_MT_file')
    l.menu('DL_MT_view')
    l.popover(panel='DL_PT_display',text='Preferences')
    r=l.row(align=True)
    r.operator_context='INVOKE_DEFAULT'
    r.operator('render.render',text='',icon='RENDER_STILL')
    cmd(r,'Stop' if live else 'Start','PAUSE' if live else 'PLAY','Live' if live else 'Start')
    cmd(r,'Refresh','FILE_REFRESH','')
    cmd(r,'Follow viewport','LINKED' if follow else 'UNLINKED','')
    if live:
        sub=r.row(align=True);sub.ui_units_x=5
        if c.scene.render.engine=='CYCLES' and hasattr(sp.shading,'cycles'):
            cy=sp.shading.cycles
            item=cy.bl_rna.properties['render_pass'].enum_items.get(cy.render_pass)
            label=('Alpha' if c.scene.render.film_transparent else 'Alpha | Film opaque') if preview['alpha'] else ('Live / '+preview['group'] if preview['group'] else (item.name if item else cy.render_pass))
            sub.ui_units_x=9
            sub.menu('DL_MT_passes',text=label)
            r.operator('dlrv.pass_view',text='A',depress=preview['alpha']).kind='ALPHA'
        else:sub.prop(sp.shading,'render_pass',text='')
    cmd(r,'Region','SELECT_SET','')
    cmd(r,'Clear region','X','')
    r.menu('DL_MT_camera',icon='CAMERA_DATA')
    cmd(r,'Save preview PNG','IMAGE_DATA','')
    l.separator_spacer()
    r=l.row(align=True)
    cmd(r,'Zoom out','ZOOM_OUT','')
    cmd(r,'Zoom in','ZOOM_IN','')
    cmd(r,'Frame selected','ZOOM_SELECTED','Fit Selection')
    r.popover(panel='DL_PT_display',text='FX',icon='PREFERENCES')

import struct,os,tempfile
from pathlib import Path
import numpy as np
def extract(source,label):
    with open(source,'rb') as h:
        def word():
            v=bytearray()
            while True:
                b=h.read(1)
                if not b:raise EOFError
                if b==b'\0':return v.decode()
                v.extend(b)
        def integer():return struct.unpack('<i',h.read(4))[0]
        assert integer()==20000630
        multi=bool(integer()&4096)
        parts=[]
        while True:
            ch=[]
            while key:=word():
                typ=word();n=integer()
                if key=='channels':
                    while name:=word():
                        ch.append(name)
                        if integer()!=2:raise ValueError('Expected float32')
                        h.read(12)
                elif key=='dataWindow':
                    x,y,r,t=struct.unpack('<4i',h.read(n))
                    w,H=r-x+1,t-y+1
                elif key=='compression':
                    if h.read(n)!=b'\0':raise ValueError('Expected raw EXR')
                else:h.read(n)
            if not ch:break
            parts.append(ch)
            if not multi:break
        for p,ch in enumerate(parts):
            keys=[label+'.'+v if label else v for v in 'BGR']
            if not all(k in ch for k in keys):continue
            idx=[ch.index(k) for k in keys]
            h.seek(p*H*8,1)
            offsets=np.fromfile(h,dtype='<u8',count=H)
            a=np.empty((H,3,w),'<f4')
            seen=set()
            for off in offsets:
                h.seek(int(off))
                if multi and integer()!=p:raise ValueError('Bad part')
                j=integer()-y
                if not 0<=j<H or integer()!=4*w*len(ch):raise ValueError('Bad scanline')
                a[j]=np.fromfile(h,dtype='<f4',count=w*len(ch)).reshape(len(ch),w)[idx]
                seen.add(j)
            if len(seen)!=H or not np.isfinite(a).all():raise ValueError('Invalid pixels')
            return a
        raise ValueError('Pass missing. Render again with '+label)
def standalone(path,a):
    H,_,w=a.shape
    def attr(k,t,b):return k+b'\0'+t+b'\0'+struct.pack('<I',len(b))+b
    box=struct.pack('<4i',0,0,w-1,H-1)
    head=struct.pack('<II',20000630,2)+attr(b'channels',b'chlist',b''.join(bytes([c,0])+struct.pack('<4i',2,0,1,1) for c in b'BGR')+b'\0')
    head+=attr(b'compression',b'compression',b'\0')+attr(b'dataWindow',b'box2i',box)+attr(b'displayWindow',b'box2i',box)+attr(b'lineOrder',b'lineOrder',b'\0')
    head+=attr(b'pixelAspectRatio',b'float',struct.pack('<f',1))+attr(b'screenWindowCenter',b'v2f',bytes(8))+attr(b'screenWindowWidth',b'float',struct.pack('<f',1))+b'\0'
    path=Path(path)
    with tempfile.TemporaryDirectory(dir=path.parent) as td:
        f=Path(td)/'pass.exr'
        with f.open('wb') as h:
            h.write(head)
            (np.arange(H,dtype='<u8')*(8+w*12)+len(head)+8*H).tofile(h)
            for j,row in enumerate(a):
                h.write(struct.pack('<ii',j,w*12))
                h.write(row.tobytes())
        if not np.array_equal(extract(f,''),a):raise ValueError('EXR verification failed')
        os.replace(f,path)

def snapshot(scene,target):
    img=bpy.data.images.get('Render Result')
    if not img or bpy.app.is_job_running('RENDER'):raise ValueError('Finish a Cycles render first')
    i=scene.render.image_settings
    old={k:getattr(i,k) for k in ('media_type','file_format','color_mode','color_depth','exr_codec')}
    try:
        i.media_type='MULTI_LAYER_IMAGE';i.color_depth='32';i.exr_codec='NONE'
        img.save_render(str(target),scene=scene)
    finally:
        for k,v in old.items():
            if getattr(i,k)!=v:setattr(i,k,v)
def current_group(c):
    groups=c.view_layer.lightgroups
    for name in (c.scene.dl_pass_name,getattr(c.scene.world,'lightgroup','')):
        if name and groups.get(name):return name
    return groups[0].name if len(groups) else ''
def pass_data(c,name):
    with tempfile.TemporaryDirectory() as td:
        f=Path(td)/'result.exr'
        snapshot(c.scene,f)
        if c.scene.get('as7_layers'):
            base=extract(f,'AS Blocked.Combined_'+name)
            t=next((n.inputs[0].default_value for n in c.scene.compositing_node_group.nodes if n.type=='MIX' and n.label==name),0.)
            return base+(extract(f,'AS Clear.Combined_'+name)-base)*t
        return extract(f,c.view_layer.name+'.Combined_'+name)
class DL_OT_export_group(bpy.types.Operator):
    bl_idname='dlrv.export_group'
    bl_label='Save Light Group EXR'
    bl_description='Export the selected group from the last final render as a separate linear RGB float32 EXR'
    filepath:bpy.props.StringProperty(subtype='FILE_PATH')
    check_existing:bpy.props.BoolProperty(default=True,options={'HIDDEN'})
    filter_glob:bpy.props.StringProperty(default='*.exr',options={'HIDDEN'})
    group:bpy.props.StringProperty()
    def invoke(self,c,event):
        self.group=self.group or current_group(c)
        if not self.group:
            self.report({'ERROR'},'Add a Light Group to the View Layer first')
            return {'CANCELLED'}
        self.filepath=os.path.join(bpy.path.abspath(c.scene.dl_pass_dir or '//'),bpy.path.clean_name(self.group)+'.exr')
        c.window_manager.fileselect_add(self)
        return {'RUNNING_MODAL'}
    def check(self,c):
        path=bpy.path.ensure_ext(self.filepath,'.exr')
        if path!=self.filepath:self.filepath=path;return True
        return False
    def draw(self,c):self.layout.prop_search(self,'group',c.view_layer,'lightgroups',text='Pass')
    def execute(self,c):
        try:
            name=self.group or current_group(c)
            if not name or c.view_layer.lightgroups.get(name) is None:raise ValueError('No matching Light Group')
            if not self.filepath:raise ValueError('Select an EXR path')
            path=Path(bpy.path.abspath(bpy.path.ensure_ext(self.filepath,'.exr')))
            standalone(path,pass_data(c,name))
            c.scene.dl_pass_dir=str(path.parent)+os.sep
            c.scene.dl_pass_name=name
            self.report({'INFO'},'Saved '+str(path))
            return {'FINISHED'}
        except Exception as e:
            self.report({'ERROR'},str(e))
            return {'CANCELLED'}
def draw_groups(col,scene):
    rs=module('render_settings')
    if scene.render.engine!='CYCLES':return
    vl=bpy.context.view_layer
    rs._group(col,'Light Groups')
    active=scene.b4d_render.multipass
    name=getattr(scene.world,'lightgroup','')
    if name and not vl.lightgroups.get(name) and hasattr(bpy.types,'BLENDA4D_OT_sd_lightgroup'):
        rs._label_col(col,'Sky',active).operator('blenda4d.sd_lightgroup',text='Add '+name,icon='ADD')
    if not len(vl.lightgroups):
        rs._info(col,'View Layer','No light groups registered')
        return
    for g in vl.lightgroups:
        r=rs._label_col(col,'Light Group',active).row(align=True)
        r.operator_context='INVOKE_DEFAULT'
        r.label(text=g.name,icon='CHECKMARK')
        r.operator('dlrv.export_group',text='Save EXR',icon='FILE_TICK').group=g.name
    rs._label_col(col,'EXR Folder',active).prop(scene,'dl_pass_dir',text='')
    rs._info(col,'Source','Last final render  /  RGB 32-bit')
def install_page():
    rs=module('render_settings')
    old=rs.PAGE_DRAW['MULTIPASS']
    def page(col,scene):
        old(col,scene)
        draw_groups(col,scene)
    rs.PAGE_DRAW['MULTIPASS']=page
    return (rs,old,page)
def restore_page():
    if page_binding:
        rs,old,page=page_binding
        if rs.PAGE_DRAW.get('MULTIPASS') is page:rs.PAGE_DRAW['MULTIPASS']=old
page_binding=None
preview={'group':'','alpha':False,'rgb':None,'mask':None,'restore':None}
handle=None
def clear_preview():
    preview.update(group='',alpha=False,rgb=None,mask=None,restore=None)
def capture_alpha(orig):
    def draw(engine,dg,region,space,rv):
        orig(engine,dg,region,space,rv)
        if not preview['alpha'] or not bpy.context.window or bpy.context.window.as_pointer()!=floating:return
        import gpu
        fb=gpu.state.active_framebuffer_get()
        x,y,w,h=fb.viewport_get()
        if w<1 or h<1:return
        raw=fb.read_color(x,y,w,h,4,0,'FLOAT')
        a=np.frombuffer(raw,dtype=np.float32).reshape(h,w,4)[:,:,3]
        out=np.ones((h,w,4),np.float32)
        out[:,:,:3]=a[:,:,None]
        preview['mask']=out
    return draw
def display_overlay():
    c=bpy.context
    if not c.window or c.window.as_pointer()!=floating or c.space_data.shading.type!='RENDERED':return
    arr=preview['mask'] if preview['alpha'] else preview['rgb']
    if arr is None:return
    import gpu
    from gpu_extras.presets import draw_texture_2d
    w,h=c.region.width,c.region.height
    ih,iw=arr.shape[:2]
    data=gpu.types.Buffer('FLOAT',arr.size,arr.ravel())
    tex=gpu.types.GPUTexture((iw,ih),format='RGBA16F',data=data)
    if not preview['alpha']:
        scale=min(w/iw,h/ih)
        from gpu_extras.batch import batch_for_shader
        sh=gpu.shader.from_builtin('UNIFORM_COLOR')
        sh.bind();sh.uniform_float('color',(0.02,0.02,0.02,1))
        batch_for_shader(sh,'TRI_FAN',{'pos':[(0,0),(w,0),(w,h),(0,h)]}).draw(sh)
        draw_texture_2d(tex,((w-iw*scale)/2,(h-ih*scale)/2),iw*scale,ih*scale)
    else:draw_texture_2d(tex,(0,0),w,h)
def group_display(c,name):
    a=pass_data(c,name)
    h,_,w=a.shape
    pix=np.ones((h,w,4),np.float32)
    pix[:,:,:3]=a[::-1,::-1,:].transpose(0,2,1)
    im=bpy.data.images.new('Light Group Preview',width=w,height=h,alpha=True,float_buffer=True)
    try:
        im.pixels.foreach_set(pix.ravel())
        im.update()
        with tempfile.TemporaryDirectory() as td:
            f=Path(td)/'display.png'
            i=c.scene.render.image_settings
            old={k:getattr(i,k) for k in ('media_type','file_format','color_mode','color_depth')}
            try:
                i.media_type='IMAGE';i.file_format='PNG';i.color_mode='RGB';i.color_depth='16'
                im.save_render(str(f),scene=c.scene)
            finally:
                for k,v in old.items():
                    if getattr(i,k)!=v:setattr(i,k,v)
            display=bpy.data.images.load(str(f),check_existing=False)
            try:
                display.colorspace_settings.name='Non-Color'
                display.pixels.foreach_get(pix.ravel())
            finally:bpy.data.images.remove(display)
    finally:bpy.data.images.remove(im)
    return pix
solo={}
# Keep the other Area sources in the Cycles sampling distribution during local view.
# A negative ray length never occurs. Use a varying input so the sampler still
# includes the light. The proxies never participate in a final render.
_sampler_tag='_dlrv_view_sampler_1110'
_sampler_state=None
_sampler_objects=[]
_sampler_collection=None
def _free_samplers():
    global _sampler_state,_sampler_collection
    _sampler_state=None
    while _sampler_objects:
        ob=_sampler_objects.pop()
        try:
            if ob.get(_sampler_tag) and not ob.library:
                data=ob.data
                bpy.data.objects.remove(ob,do_unlink=True)
                if data and not data.users and not data.library:bpy.data.lights.remove(data)
        except ReferenceError:pass
    col=_sampler_collection
    _sampler_collection=None
    try:
        if col and col.get(_sampler_tag) and not col.objects and not col.children:bpy.data.collections.remove(col)
    except ReferenceError:pass

def _sync_samplers(sc,vl,sp):
    global _sampler_state,_sampler_collection
    if not solo or not sp.local_view:
        _free_samplers()
        return
    name=solo['name']
    others=[];signature=[name];needed=False
    vis=('visible_camera','visible_glossy','visible_diffuse','visible_volume_scatter','visible_transmission','visible_shadow')
    for ob in vl.objects:
        if ob.type!='LIGHT' or ob.get(_sampler_tag):continue
        target=ob.lightgroup==name
        if ob.local_view_get(sp)!=target:ob.local_view_set(sp,target)
        if ob.data.type!='AREA' or ob.hide_viewport or ob.hide_get(view_layer=vl):continue
        if ob.get('_as82_ray') or ob.get('as6_helper'):needed=True
        if target:continue
        d=ob.data
        if not d.energy:continue
        others.append(ob)
        signature.append((ob.as_pointer(),d.as_pointer(),tuple(map(tuple,ob.matrix_world)),d.energy,d.exposure,tuple(d.color),d.shape,d.size,d.size_y,d.spread,d.normalize,d.use_temperature,d.temperature,d.use_shadow,d.cycles.use_multiple_importance_sampling,tuple(getattr(ob,k) for k in vis)))
    if not needed or not others:
        _free_samplers()
        return
    if signature==_sampler_state and len(others)==len(_sampler_objects):return
    _free_samplers()
    try:
        col=_sampler_collection=bpy.data.collections.new('Live Viewer | Sampling')
        col[_sampler_tag]=True
        col.hide_render=True;col.hide_select=True
        sc.collection.children.link(col)
        for ob in others:
            d=ob.data.copy();d.animation_data_clear();d.use_fake_user=False
            obj=bpy.data.objects.new('Live sample | '+ob.name,d)
            obj[_sampler_tag]=True
            _sampler_objects.append(obj)
            obj.hide_render=True;obj.hide_select=True
            obj.matrix_world=ob.matrix_world
            for k in vis:setattr(obj,k,getattr(ob,k))
            for k in ('receiver_collection','blocker_collection'):
                setattr(obj.light_linking,k,getattr(ob.light_linking,k))
            if not d.node_tree:d.use_nodes=True
            tr=d.node_tree;tr.nodes.clear()
            lp=tr.nodes.new('ShaderNodeLightPath')
            m=tr.nodes.new('ShaderNodeMath');m.operation='LESS_THAN';m.inputs[1].default_value=-1.
            em=tr.nodes.new('ShaderNodeEmission')
            out=tr.nodes.new('ShaderNodeOutputLight')
            tr.links.new(lp.outputs['Ray Length'],m.inputs[0])
            tr.links.new(m.outputs[0],em.inputs['Strength'])
            tr.links.new(em.outputs[0],out.inputs[0])
            col.objects.link(obj);obj.local_view_set(sp,True)
        _sampler_state=signature
    except Exception:
        _free_samplers()
        raise

@bpy.app.handlers.persistent
def _end_view_sampling(*args):
    if solo:
        w=next((w for w in bpy.context.window_manager.windows if w.as_pointer()==floating),None)
        if w and len(w.screen.areas)==1 and w.screen.areas[0].type=='VIEW_3D':
            ar=w.screen.areas[0]
            with bpy.context.temp_override(window=w,area=ar,region=next(r for r in ar.regions if r.type=='WINDOW')):
                isolate(bpy.context,'')
                clear_preview()
    _free_samplers()
def isolate(c,name):
    global last
    sp=c.space_data; sh=sp.shading
    if not name and not solo:return
    if name and not c.view_layer.lightgroups.get(name):raise ValueError('Unknown Light Group')
    if name and c.mode!='OBJECT':raise ValueError('Use Object Mode for live isolation')
    if name and not solo and sp.local_view:raise ValueError('Exit Local View first')
    rv=sp.region_3d
    pose={k:getattr(rv,k) for k in ('view_distance','view_perspective','view_camera_zoom','view_camera_offset')}
    pose.update(view_location=rv.view_location.copy(),view_rotation=rv.view_rotation.copy())
    def toggle():
        reg=next(r for r in c.area.regions if r.type=='WINDOW')
        with c.temp_override(region=reg):
            if 'FINISHED' not in bpy.ops.view3d.localview(frame_selected=False):raise ValueError('Local view unavailable')
        for k,v in pose.items():setattr(rv,k,v)
    if not name:
        _free_samplers()
        if sp.local_view:toggle()
        for k,v in solo['saved'].items():setattr(sh,k,v)
        solo.clear()
    else:
        if not solo:
            seed=next((o for o in c.view_layer.objects if o.select_get()),None)
            if not seed:
                seed=next((o for o in c.view_layer.objects if o.visible_get() and not o.hide_select),None)
                if not seed:raise ValueError('Select a visible object first')
                seed.select_set(True)
                try:toggle()
                finally:seed.select_set(False)
            else:toggle()
            solo['saved']={k:getattr(sh,k) for k in ('use_scene_world_render','studiolight_intensity','use_compositor')}
        _free_samplers()
        solo['name']=name
        for ob in c.view_layer.objects:
            on=ob.lightgroup==name if ob.type=='LIGHT' or ob.get('_dlrv_plate') else True
            ob.local_view_set(sp,on)
            if ob.type=='LIGHT':ob.update_tag()
        sh.use_compositor='DISABLED'
        sh.use_scene_world_render=bool(c.scene.world and c.scene.world.lightgroup==name)
        sh.studiolight_intensity=0.
        sh.cycles.render_pass='COMBINED'
    if name:_sync_samplers(c.scene,c.view_layer,sp)
    c.scene.update_tag();c.area.tag_redraw();last=None

class DL_OT_pass(bpy.types.Operator):
    bl_idname='dlrv.pass_view'
    bl_label='View Pass'
    kind:bpy.props.StringProperty()
    key:bpy.props.StringProperty()
    @classmethod
    def description(cls,c,p):
        return {'ALPHA':'Toggle live Combined alpha. White is opaque, black is transparent','GROUP':'Isolate lights in this viewport only. Emissive meshes can still contribute','LIVE':'Return to live Cycles passes'}.get(p.kind,'View pass')
    def execute(self,c):
        cy=c.space_data.shading.cycles
        if self.kind=='ALPHA':
            if preview['alpha']:
                cy.render_pass=preview['restore'] or 'COMBINED'
                preview.update(alpha=False,mask=None,restore=None)
            else:
                if not c.scene.render.film_transparent:self.report({'WARNING'},'Opaque background. For a transparent background enable Cycles > Film > Transparent')
                preview.update(alpha=True,mask=None,restore=cy.render_pass)
                cy.render_pass='COMBINED'
        elif self.kind=='GROUP':
            try:isolate(c,self.key)
            except Exception as e:
                self.report({'ERROR'},str(e))
                return {'CANCELLED'}
            cy.render_pass='COMBINED'
            clear_preview()
            preview.update(group=self.key,rgb=None)
            c.scene.dl_pass_name=self.key
        else:
            clear_preview()
            isolate(c,'')
            cy.render_pass=self.key
        if self.kind=='LIVE' or self.kind=='ALPHA':
            c.scene.update_tag()
            if c.scene.world: c.scene.world.update_tag()
        c.area.tag_redraw()
        return {'FINISHED'}
class DL_MT_passes(bpy.types.Menu):
    bl_label='Combined'
    def draw(self,c):
        l=self.layout
        cy=c.space_data.shading.cycles
        l.operator_context='EXEC_DEFAULT'
        l.label(text='Light Groups / Live isolation')
        for g in c.view_layer.lightgroups:
            op=l.operator('dlrv.pass_view',text=g.name,icon='RENDERLAYERS')
            op.kind='GROUP';op.key=g.name
        if not len(c.view_layer.lightgroups):l.label(text='No registered groups')
        l.separator()
        if c.view_layer.use_pass_z:l.label(text='Depth (Z) / Final only',icon='INFO')
        l.label(text='Live Cycles')
        for it in cy.bl_rna.properties['render_pass'].enum_items:
            if it.identifier:
                op=l.operator('dlrv.pass_view',text=it.name)
                op.kind='LIVE';op.key=it.identifier
def start_passes():
    global handle,page_binding
    import cycles.engine as ce
    page_binding=install_page()
    patch.append((ce,'view_draw',ce.view_draw,capture_alpha(ce.view_draw)))
    handle=bpy.types.SpaceView3D.draw_handler_add(display_overlay,(),'WINDOW','POST_PIXEL')
def stop_passes():
    global handle
    clear_preview()
    if handle:bpy.types.SpaceView3D.draw_handler_remove(handle,'WINDOW')
    handle=None
    restore_page()

def integrate():
    try:t=module('toolcol')
    except StopIteration:return 1.0
    start_passes()
    m=module('modeltools')
    oi,od,ou=t._items,t._draw_icon,m.use
    def items(window=None):
        out=[i for i in oi(window) if not (i and i.get('icon') in ('dl_sky','dl_view'))]
        if bpy.context.mode=='OBJECT' and any(i and i.get('tool')=='builtin.cursor' for i in out):
            for key,label in [('dl_sky','Dome Light'),('dl_view','Live Render Viewer')]:
                e=('dlrv',key,'',label)
                out.append(dict(tool=None,entry=e,members=[e],label=label,icon=key))
        return out
    def icon(name,x,y,size,alpha=1):
        if name not in ('dl_sky','dl_view'):return od(name,x,y,size,alpha)
        import gpu
        from gpu_extras.batch import batch_for_shader
        sh=gpu.shader.from_builtin('UNIFORM_COLOR')
        def draw(pts,color):
            sh.bind()
            sh.uniform_float('color',(*color,alpha))
            batch_for_shader(sh,'TRIS',{'pos':[(x+a*size/24,y+b*size/24) for a,b in pts]}).draw(sh)
        pts=[]
        def line(a,b,c,d,w):
            l=math.hypot(c-a,d-b)
            if l<1e-8:return
            u,v=(b-d)*w/l,(c-a)*w/l
            p,q,r,s=(a+u,b+v),(a-u,b-v),(c-u,d-v),(c+u,d+v)
            pts.extend((p,q,r,p,r,s))
        if name=='dl_sky':
            for radius,w in [(10.8,.84),(5.1,.52)]:
                for j in range(48):
                    a=j*math.pi/24;b=a+math.pi/24
                    line(12+radius*math.cos(a),12+10.8*math.sin(a),12+radius*math.cos(b),12+10.8*math.sin(b),w)
            for h in (8,16):line(2,h,22,h,.54)
            draw(pts,(.77,.82,.98))
        else:
            for j in range(4):
                for k in range(6):
                    def pt(i):
                        a=(j+i/6)*math.pi/2
                        return (12+(8 if j in (0,3) else -8)+3*math.cos(a),12+(8 if j<2 else -8)+3*math.sin(a))
                    pts.extend([(12,12),pt(k),pt(k+1)])
                pts.extend([(12,12),pt(6),[(4,23),(1,4),(20,1),(23,20)][j]])
            draw(pts,(.71,.71,.71))
            draw([(10,6.8),(10,17.2),(18,12)],(.105,.105,.105))
    def use(context,entry):
        if entry[0]!='dlrv':return ou(context,entry)
        if context.mode!='OBJECT':return False
        if entry[1]=='dl_sky':
            bpy.ops.dlrv.sky('EXEC_DEFAULT',True)
            return True
        bpy.ops.dlrv.view('EXEC_DEFAULT')
        return False
    bars=module('bars')
    orig=bars.view_header
    def draw(self,context):
        if context.window.as_pointer()==floating:
            return header(self.layout,context)
        return orig(self,context)
    patch.append((bars,'view_header',orig,draw))
    original_columns=t.columns
    def columns(window):
        if window and window.as_pointer()==floating and len(window.screen.areas)==1:return []
        return original_columns(window)
    patch.extend([(t,'columns',original_columns,columns),(t,'_items',oi,items),(t,'_draw_icon',od,icon),(m,'use',ou,use)])
    for obj,key,old,new in patch:setattr(obj,key,new)
    for w in bpy.context.window_manager.windows:t._redraw(w)
extra=(DL_OT_export_group,DL_OT_pass,DL_MT_passes,DL_OT_fx,DL_OT_cmd,DL_PT_display,DL_MT_file,DL_MT_view,DL_MT_camera)
def resume_blenda():
    # Opening a blend file at process launch clears the host's one-shot startup timer.
    if bpy.app.background: return
    host=sys.modules.get('bl_ext.blenda4d_com.blenda4d')
    if not host or not getattr(host,'__addon_enabled__',False): return
    if not bpy.context.window_manager.windows: return 0.5
    if host.settings.get().mode and not host.switch.is_on():
        host.switch.set_mode(True)

def _plate(scene):
    return next((o for o in scene.objects if o.get('_dlrv_plate') and o.type=='MESH'),None)

def _build_plate(scene):
    import itertools
    verts=list(itertools.product((-1.,1.),repeat=3))
    faces=[(0,1,3,2),(4,6,7,5),(0,4,5,1),(2,3,7,6),(0,2,6,4),(1,5,7,3)]
    mesh=bpy.data.meshes.new('Dome camera background')
    mesh.from_pydata(verts,[],faces)
    mesh.update()
    obj=bpy.data.objects.new('Dome camera background',mesh)
    obj['_dlrv_plate']=True
    obj.hide_select=True
    obj.display_type='WIRE'
    for key in ('diffuse','glossy','transmission','volume_scatter','shadow'):
        setattr(obj,'visible_'+key,False)
    mat=bpy.data.materials.new('Dome camera opacity')
    mat.use_nodes=True
    mat.cycles.emission_sampling='NONE'
    mesh.materials.append(mat)
    t=mat.node_tree
    t.nodes.clear()
    def new(k,kind,x,y):
        n=t.nodes.new('ShaderNode'+kind)
        n.name=k
        n.location=(x,y)
        return n
    L=t.links.new
    geom=new('Ray','NewGeometry',-1400,0)
    inv=new('Direction','VectorMath',-1200,0)
    inv.operation='SCALE'
    inv.inputs['Scale'].default_value=-1
    L(geom.outputs['Incoming'],inv.inputs[0])
    mp=new('Turn','Mapping',-1000,0)
    L(inv.outputs[0],mp.inputs[0])
    env=new('Map','TexEnvironment',-800,0)
    L(mp.outputs[0],env.inputs[0])
    sat=new('Sat','HueSaturation',-600,0)
    L(env.outputs[0],sat.inputs['Color'])
    dn=new('Down','VectorMath',-400,0)
    dn.operation='SCALE'
    L(sat.outputs[0],dn.inputs[0])
    gamma=new('Grade','Gamma',-200,0)
    L(dn.outputs[0],gamma.inputs[0])
    up=new('Up','VectorMath',0,0)
    up.operation='SCALE'
    L(gamma.outputs[0],up.inputs[0])
    emission=new('Color','Emission',200,0)
    L(up.outputs[0],emission.inputs[0])
    tr=new('Clear','BsdfTransparent',200,-200)
    add=new('Combine','AddShader',420,0)
    L(tr.outputs[0],add.inputs[0])
    L(emission.outputs[0],add.inputs[1])
    path=new('Path','LightPath',-600,-500)
    depth=new('Through','Math',-400,-500)
    depth.operation='GREATER_THAN'
    depth.inputs[1].default_value=.5
    L(path.outputs['Transparent Depth'],depth.inputs[0])
    gain=new('Opacity','Math',-200,-500)
    gain.operation='MULTIPLY_ADD'
    L(depth.outputs[0],gain.inputs[0])
    inverse=new('Transmit','Math',0,-500)
    inverse.operation='SUBTRACT'
    inverse.inputs[0].default_value=1.
    L(gain.outputs[0],inverse.inputs[1])
    L(inverse.outputs[0],tr.inputs[0])
    bright=new('Intensity','Math',0,-700)
    bright.operation='MULTIPLY'
    L(gain.outputs[0],bright.inputs[0])
    L(bright.outputs[0],emission.inputs[1])
    L(add.outputs[0],new('Out','OutputMaterial',640,0).inputs[0])
    scene.collection.objects.link(obj)
    return obj

def _sync_plate(scene,world,cfg,enabled):
    obj=_plate(scene)
    if not enabled:
        if obj:
            if obj.lightgroup:obj.lightgroup=''
            if obj.visible_camera:obj.visible_camera=False
            if not obj.hide_render:obj.hide_render=True
            if not obj.hide_viewport:obj.hide_viewport=True
        return
    if not obj:obj=_build_plate(scene)
    cam=scene.camera
    size=max(20.,cam.data.clip_end*.48 if cam else 400.)
    pos=tuple(cam.matrix_world.translation) if cam else (0.,0.,0.)
    if tuple(obj.location)!=pos:obj.location=pos
    if abs(obj.scale.x-size)>.001:obj.scale=(size,)*3
    if obj.lightgroup!=world.lightgroup:obj.lightgroup=world.lightgroup
    n=obj.active_material.node_tree.nodes
    if n['Map'].image!=scene.b4d_sky_image:n['Map'].image=scene.b4d_sky_image
    z=scene.b4d_sky_rotation
    if n['Turn'].inputs['Rotation'].default_value[2]!=z:n['Turn'].inputs['Rotation'].default_value[2]=z
    grey=module('sky').MID_GREY
    a=cfg.camera
    for key,sock,value in [('Sat','Saturation',scene.b4d_sky_saturation/100),('Down','Scale',1/grey),('Up','Scale',grey),('Grade','Gamma',2**(scene.b4d_sky_contrast/100)),('Intensity',1,scene.b4d_sky_intensity),('Opacity',1,a*(cfg.transparent-1)),('Opacity',2,a)]:
        i=n[key].inputs[sock]
        if abs(i.default_value-value)>1e-6:i.default_value=value
    if obj.hide_render:obj.hide_render=False
    if obj.hide_viewport:obj.hide_viewport=False
    if not obj.visible_camera:obj.visible_camera=True

def sync_film(scene):
    if not scene or scene.library or bpy.app.is_job_running('RENDER'):return
    key='_dl_camera_film'
    world=getattr(scene,'b4d_sky_world',None)
    cfg=getattr(scene,'b4d_sd',None)
    valid=bool(cfg and world and scene.world==world and scene.render.engine=='CYCLES' and hasattr(scene,'b4d_sky_hide_camera') and module('sky').find(scene))
    mid=bool(valid and cfg.camera>0 and (cfg.camera<1 or cfg.transparent<1) and scene.b4d_sky_image and not (scene[key][0] if key in scene else scene.b4d_sky_hide_camera))
    if mid:
        sky=module('sky')
        mid=all(sky.shown(sky.find(scene)))
    _sync_plate(scene,world,cfg,mid)
    if valid and (cfg.camera<=0 or mid):
        if key not in scene:
            scene[key]=[int(scene.b4d_sky_hide_camera),int(scene.render.film_transparent)]
        if not scene.b4d_sky_hide_camera:scene.b4d_sky_hide_camera=True
        if not scene.render.film_transparent:scene.render.film_transparent=True
    elif key in scene and hasattr(scene,'b4d_sky_hide_camera'):
        hide,film=scene[key]
        del scene[key]
        scene.render.film_transparent=bool(film)
        scene.b4d_sky_hide_camera=bool(hide)
def film_tick():
    if getattr(bpy.context,'scene',None) and hasattr(bpy.types.Scene,'b4d_sky_world') and bpy.context.mode=='OBJECT':
        sync_film(bpy.context.scene)
    return .12
def register():
    bpy.app.handlers.save_pre.append(_end_view_sampling)
    bpy.app.timers.register(film_tick,first_interval=1.5,persistent=True)
    bpy.types.Scene.dl_pass_name=bpy.props.StringProperty()
    bpy.types.Scene.dl_pass_dir=bpy.props.StringProperty(subtype='DIR_PATH',default='//')
    bpy.app.timers.register(resume_blenda,first_interval=.8,persistent=True)
    for cls in extra:bpy.utils.register_class(cls)
    for cl in (DL_OT_sky,DL_OT_view):bpy.utils.register_class(cl)
    bpy.app.handlers.depsgraph_update_post.append(changed)
    bpy.app.timers.register(integrate,first_interval=1.1,persistent=True)
def unregister():
    _end_view_sampling()
    if _end_view_sampling in bpy.app.handlers.save_pre:bpy.app.handlers.save_pre.remove(_end_view_sampling)
    if bpy.app.timers.is_registered(film_tick):bpy.app.timers.unregister(film_tick)
    stop_passes()
    del bpy.types.Scene.dl_pass_name,bpy.types.Scene.dl_pass_dir
    if bpy.app.timers.is_registered(resume_blenda):bpy.app.timers.unregister(resume_blenda)
    if changed in bpy.app.handlers.depsgraph_update_post:bpy.app.handlers.depsgraph_update_post.remove(changed)
    if bpy.app.timers.is_registered(sync):bpy.app.timers.unregister(sync)
    if bpy.app.timers.is_registered(integrate):bpy.app.timers.unregister(integrate)
    for obj,key,old,new in patch:
        if getattr(obj,key)==new:setattr(obj,key,old)
    patch.clear()
    for cls in reversed(extra):bpy.utils.unregister_class(cls)
    for cl in (DL_OT_view,DL_OT_sky):bpy.utils.unregister_class(cl)


