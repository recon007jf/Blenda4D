# SPDX-License-Identifier: GPL-3.0-or-later
bl_info = {"name":"Studio Ten for Blenda 4D","author":"Local","version":(1,3,0),"blender":(5,2,0),"category":"3D View"}
import bpy,sys,os
import bpy.utils.previews
from bpy.props import BoolProperty
from pathlib import Path
hooks=[]
icons=None

class STUDIO_OT_reset(bpy.types.Operator):
    bl_idname="studio10.reset_scale"
    bl_label="Reset Scale"
    bl_description="Reset scale using saved options. Gear opens settings"
    bl_options={'REGISTER','UNDO'}
    settings: BoolProperty(options={'SKIP_SAVE','HIDDEN'})
    compensate: BoolProperty(name="Compensate Points",description="Apply scale to editable geometry to preserve its size")
    children: BoolProperty(name="Reset Child Objects",default=True)
    def invoke(self,c,e):
        self.compensate=c.window_manager.studio_comp
        self.children=c.window_manager.studio_children
        if self.settings:return c.window_manager.invoke_props_dialog(self,width=255)
        return self.execute(c)
    def draw(self,c):
        self.layout.prop(self,"compensate")
        self.layout.prop(self,"children")
    def execute(self,c):
        if c.mode!='OBJECT':self.report({'WARNING'},'Use Object Mode');return {'CANCELLED'}
        c.view_layer.update()
        items=list(c.selected_objects)
        if self.children:
            items=list(dict.fromkeys(items+[ch for o in items for ch in o.children_recursive]))
        if any(not o.is_editable or o not in list(c.view_layer.objects) or any(o.lock_scale) for o in items):
            self.report({'WARNING'},'Scale locked or object unavailable. Nothing changed')
            return {'CANCELLED'}
        if self.compensate and any(o.type not in {'MESH','CURVE','SURFACE','FONT'} or o.get('b4d_type') or o.data.users!=1 or not o.data.is_editable or min(map(abs,o.scale))<1e-8 for o in items):
            self.report({'WARNING'},'Use editable, single-user geometry with nonzero scale')
            return {'CANCELLED'}
        if items and not self.compensate:
            for o in items:o.scale=(1,1,1)
        elif items:
            with c.temp_override(selected_objects=items,selected_editable_objects=items,active_object=items[0],object=items[0]):
                result=bpy.ops.object.transform_apply(location=False,rotation=False,scale=True)
                if 'FINISHED' not in result:return {'CANCELLED'}
        c.window_manager.studio_comp=self.compensate
        c.window_manager.studio_children=self.children
        return {'FINISHED'}

from bpy.props import EnumProperty,IntProperty,StringProperty,FloatProperty
import tempfile

class STUDIO_OT_preview(bpy.types.Operator):
    bl_idname="studio10.preview"
    bl_label="Make Preview"
    bl_description="Render the active 3D viewport to a new MP4 or PNG sequence"
    span: EnumProperty(name="Range",items=[('ALL','All Frames',''),('PREVIEW','Preview Range',''),('MANUAL','Manual',''),('STILL','Current Frame','')],options={'SKIP_SAVE'})
    fmt: EnumProperty(name="Output",items=[('MP4','MP4 / H.264',''),('PNG','PNG Sequence','')],options={'SKIP_SAVE'})
    start: IntProperty(name="From",min=0)
    end: IntProperty(name="To",min=0,default=250)
    width: IntProperty(name="Width",min=16,max=16384,default=1280)
    height: IntProperty(name="Height",min=16,max=16384,default=720)
    fps: FloatProperty(name="FPS",min=1,max=240,default=24,precision=3)
    folder: StringProperty(name="Folder",subtype='DIR_PATH',default=str(Path.home()/'Videos'/'Blenda Previews'))
    play: BoolProperty(name="Play when finished",default=True)
    clean: BoolProperty(name="Hide overlays",default=True)
    def frames(self,s):
        if self.span=='MANUAL':return self.start,self.end
        if self.span=='PREVIEW':return s.frame_preview_start,s.frame_preview_end
        if self.span=='STILL':return s.frame_current,s.frame_current
        return s.frame_start,s.frame_end
    def invoke(self,c,e):
        s=c.scene
        self.start,self.end=s.frame_start,s.frame_end
        r=s.render
        self.width=int(r.resolution_x*r.resolution_percentage/100)
        self.height=int(r.resolution_y*r.resolution_percentage/100)
        self.fps=r.fps/r.fps_base
        return c.window_manager.invoke_props_dialog(self,width=465,confirm_text="Render Preview")
    def draw(self,c):
        l=self.layout
        l.prop(self,'span',expand=True)
        if self.span=='MANUAL':
            row=l.row(align=True);row.prop(self,'start');row.prop(self,'end')
        lo,hi=self.frames(c.scene)
        l.label(text=f"Viewport  /  {lo} to {hi}  /  {max(0,hi-lo+1)} frames")
        if self.span!='STILL':l.prop(self,'fmt',expand=True)
        else:l.label(text="PNG image")
        row=l.row(align=True);row.prop(self,'width');row.prop(self,'height')
        if self.span!='STILL':l.prop(self,'fps')
        l.prop(self,'folder')
        l.label(text="Each preview uses a new subfolder")
        l.prop(self,'clean')
        if self.span!='STILL':l.prop(self,'play')
    def execute(self,c):
        a,r,sp=hooks[0][3].main_view(c)
        w=c.window;s=w.scene
        lo,hi=self.frames(s)
        movie=self.fmt=='MP4' and self.span!='STILL'
        if not a or not r or not self.folder.strip() or hi<lo or lo<0 or (movie and (self.width%2 or self.height%2)):
            self.report({'ERROR'},'Check viewport, folder, frame range and even MP4 dimensions')
            return {'CANCELLED'}
        if bpy.app.is_job_running('RENDER'):
            self.report({'WARNING'},'A render is already running')
            return {'CANCELLED'}
        old=sp.overlay.show_overlays
        tmp=None
        layer=w.view_layer.name
        try:
            root=Path(bpy.path.abspath(self.folder)).expanduser()
            root.mkdir(exist_ok=True,parents=True)
            dest=Path(tempfile.mkdtemp(prefix='Preview_',dir=root))
            tmp=s.copy()
            tmp.name='Viewport Preview'
            tmp.use_preview_range=False
            tmp.frame_start=lo;tmp.frame_end=hi;tmp.frame_step=1
            rd=tmp.render
            rd.resolution_percentage=100
            rd.resolution_x=self.width;rd.resolution_y=self.height
            rd.fps=round(self.fps);rd.fps_base=rd.fps/self.fps
            rd.use_border=False;rd.use_file_extension=True
            rd.filepath=str(dest/'Preview_')
            img=rd.image_settings
            if hasattr(img,'media_type'):img.media_type='VIDEO' if movie else 'IMAGE'
            img.file_format='FFMPEG' if movie else 'PNG'
            if movie:
                rd.ffmpeg.format='MPEG4';rd.ffmpeg.codec='H264'
                rd.ffmpeg.constant_rate_factor='HIGH'
                rd.ffmpeg.audio_codec='NONE'
            img.color_mode='RGB';img.color_depth='8'
            w.scene=tmp
            w.view_layer=tmp.view_layers[layer]
            if self.clean:sp.overlay.show_overlays=False
            with c.temp_override(window=w,area=a,region=r):
                result=bpy.ops.render.opengl('EXEC_DEFAULT',view_context=True,animation=True)
                files=list(dest.glob('*.mp4' if movie else '*.png'))
                if 'FINISHED' not in result or len(files)!=(1 if movie else hi-lo+1):
                    raise RuntimeError('Incomplete preview in '+str(dest))
                if self.play and self.span!='STILL':
                    try:bpy.ops.render.play_rendered_anim()
                    except Exception as ex:self.report({'WARNING'},'Saved but playback unavailable: '+str(ex))
            self.report({'INFO'},'Saved in '+str(dest))
            return {'FINISHED'}
        except Exception as ex:
            self.report({'ERROR'},str(ex))
            return {'CANCELLED'}
        finally:
            sp.overlay.show_overlays=old
            if tmp is not None:
                if w.scene==tmp:
                    w.scene=s
                    w.view_layer=s.view_layers[layer]
                bpy.data.scenes.remove(tmp)

class STUDIO_MT_queue(bpy.types.Menu):
    bl_idname="STUDIO_MT_queue"
    bl_label="Render Queue"
    def draw(self,c):
        self.layout.operator("blenda4d.add_to_render_queue",text="Add to Render Queue...",icon=icons[10])
        self.layout.operator("blenda4d.render_queue",text="Render Queue",icon=icons[11])

clock_patch=[]
def fix_clock(b):
    import time
    rq=sys.modules.get(b.__name__[:-4]+"render_queue")
    if not rq or os.name!="nt":return
    try:time.strftime("%-d %-I")
    except ValueError:
        class Clock:
            def __getattr__(self,key):return getattr(time,key)
            def strftime(self,fmt,*args):return time.strftime(fmt.replace("%-d","%d").replace("%-I","%I"),*args)
        clock_patch.append((rq,rq.time))
        rq.time=Clock()

commands=[
 ('preview','studio10.preview',{}),
 ('render_view','blenda4d.tb_render_view',{'how':'VIEW'}),
 ('render','blenda4d.render',{'animation':False}),
 ('render_settings','blenda4d.render_settings',{}),
 ('passes','wm.call_menu',{'name':'BLENDA4D_MT_rs_multipass'}),
 ('preset','wm.call_menu',{'name':'BLENDA4D_MT_mm_new'}),
 ('reset','studio10.reset_scale',{'settings':False}),
 ('options','studio10.reset_scale',{'settings':True}),
 ('join','object.join',{}),
 ('materials','blenda4d.toggle_column',{'name':'MATERIALS'})]
def integrate():
    if hooks or icons is None:return
    for name,b in list(sys.modules.items()):
        if not name.endswith('.blenda4d.bars') or not hasattr(b,'_command_groups'):continue
        tb=sys.modules.get(name[:-4]+'topbar')
        if not tb:continue
        fix_clock(b)
        old=b._command_groups
        def groups(c):
            gs=old(c)
            if not hooks:return gs
            gs=[[(w,d,k) for w,d,k in g if k not in {'render_view','render','render_settings','materials'}] for g in gs]
            gs=[g for g in gs if g]
            def make(i,key,op,args):
                def draw(row):
                    if key=="render":
                        row.operator_menu_hold(op,text="",icon=icons[i],menu="STUDIO_MT_queue").animation=False
                        return
                    down=(key=='materials' and b._column_on(c.screen,'MATERIALS')) or (key=='passes' and c.scene.b4d_render.multipass)
                    if key=='render_view':
                        sp=tb.main_view(c)[2]
                        down=bool(sp and sp.shading.type=='RENDERED')
                    b._palette_button(row,op,icon=icons[i],depress=down,**args)
                return (1,draw,key if key in {'render_view','render','render_settings','materials'} else 'studio10_'+key)
            gs.append([make(i,*cmd) for i,cmd in enumerate(commands)])
            return gs
        hooks.append((b,old,groups,tb))
        b._command_groups=groups
        for w in bpy.context.window_manager.windows:
            for a in w.screen.areas:a.tag_redraw()
        return
    return 1.0
def register():
    global icons
    icons=('PLAY', 'IMAGE_DATA', 'RENDER_STILL', 'PROPERTIES', 'RENDERLAYERS', 'MATERIAL', 'FILE_REFRESH', 'PREFERENCES', 'AUTOMERGE_ON', 'MATERIAL_DATA', 'ADD', 'PRESET')
    bpy.types.WindowManager.studio_comp=BoolProperty(default=False)
    bpy.types.WindowManager.studio_children=BoolProperty(default=True)
    for cls in (STUDIO_OT_reset,STUDIO_OT_preview,STUDIO_MT_queue):bpy.utils.register_class(cls)
    bpy.app.timers.register(integrate,first_interval=0.7,persistent=True)
def unregister():
    global icons
    if bpy.app.timers.is_registered(integrate):bpy.app.timers.unregister(integrate)
    for b,old,groups,tb in hooks:
        if b._command_groups is groups:b._command_groups=old
    hooks.clear()
    for rq,oldtime in clock_patch:rq.time=oldtime
    clock_patch.clear()
    for cls in (STUDIO_OT_preview,STUDIO_OT_reset):bpy.utils.unregister_class(cls)
    del bpy.types.WindowManager.studio_comp,bpy.types.WindowManager.studio_children
    icons=None

