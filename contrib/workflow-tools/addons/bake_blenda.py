# SPDX-License-Identifier: GPL-3.0-or-later
bl_info = {"name":"Bake as Alembic for Blenda 4D","version":(1,0,0),"blender":(5,2,0),"category":"Object"}
import bpy,os,sys
from bpy.props import BoolProperty as B, IntProperty as I, StringProperty as S, FloatProperty as F
from bpy_extras.io_utils import ExportHelper

def props():
    return dict(scale=F(name="Scale",default=1,min=.0001,max=1000),
        selected=B(name="Selection Only",default=True),flatten=B(name="Global Coordinates (Flatten)"),
        cameras=B(name="Cameras",default=True),instances=B(name="Use Instancing",default=True),
        subdiv=B(name="Subdivision Surface"),apply=B(name="Apply Subdivision"),
        curves=B(name="Splines as Curves",default=True),hair=B(name="Hair (Curves)",default=True),
        particles=B(name="Particles",default=True),timeline=B(name="Use Scene Range",default=True),
        start=I(name="Start Frame",default=1),end=I(name="End Frame",default=90),
        samples=I(name="Subframes",min=1,max=128,default=1),normals=B(name="Normals",default=True),
        uvs=B(name="UVs",default=True),colors=B(name="Vertex Colors",default=True),
        sets=B(name="Face Sets (Materials)",default=True),custom=B(name="Custom Properties",default=True),
        tags=B(name="Polygon Selection Tags (local copy)",default=True,description="Copy stored polygon tags onto the returned mesh if face order matches. Not embedded in the ABC file"))

class ABCB_Settings(bpy.types.PropertyGroup):
    __annotations__=props()

class ABCB_OT_settings(bpy.types.Operator):
    bl_idname="abcb.settings"
    bl_label="Alembic Export Settings"
    bl_options={'UNDO'}
    __annotations__=props()
    def invoke(self,c,event):
        cfg=c.scene.abcb_options
        for k in props():setattr(self,k,getattr(cfg,k))
        if self.timeline:self.start,self.end=c.scene.frame_start,c.scene.frame_end
        return c.window_manager.invoke_props_dialog(self,width=460)
    def draw(self,c):
        l=self.layout
        l.label(text='Settings')
        l.prop(self,'scale')
        def pair(a,b):
            row=l.row()
            row.prop(self,a)
            row.prop(self,b)
        pair('selected','flatten')
        pair('cameras','instances')
        pair('subdiv','apply')
        pair('curves','hair')
        l.prop(self,'particles')
        l.separator()
        l.label(text='Animation')
        l.prop(self,'timeline')
        row=l.row()
        row.enabled=not self.timeline
        row.prop(self,'start')
        row.prop(self,'end')
        l.prop(self,'samples')
        l.label(text='Frame Step: 1')
        l.separator()
        l.label(text='Optional Data')
        pair('normals','uvs')
        pair('colors','sets')
        l.prop(self,'custom')
        l.prop(self,'tags')
    def execute(self,c):
        if not self.timeline and self.start>self.end:
            self.report({'ERROR'},'Start must not exceed End')
            return {'CANCELLED'}
        for k in props():setattr(c.scene.abcb_options,k,getattr(self,k))
        return {'FINISHED'}

def copy_tags(src,dst):
    f=next((v for k,v in tuple(sys.modules.items()) if k.endswith('.blenda4d.field_tags')),None)
    if not f:return 0
    tags=[t for t in src.b4d_ftags if t.kind=='POLY_SEL' and not f.using(t)]
    if not tags:return 0
    p,q=src.data.polygons,dst.data.polygons
    if len(p)!=len(q) or any(sorted(a.vertices)!=sorted(b.vertices) for a,b in zip(p,q)):return len(tags)
    skipped=0
    for t in tags:
        attr=src.data.attributes.get(t.name)
        if not attr or attr.domain!='FACE' or attr.data_type!='BOOLEAN':
            skipped+=1
            continue
        vals=[False]*len(p)
        attr.data.foreach_get('value',vals)
        tag,key=f.new_selection(dst,'POLY_SEL',t.name)
        dst.data.attributes.new(tag.name,'BOOLEAN','FACE').data.foreach_set('value',vals)
    dst.data.update()
    return skipped

class ABCB_OT_bake(bpy.types.Operator,ExportHelper):
    bl_idname='abcb.bake'
    bl_label='Bake as Alembic'
    bl_description='Save Alembic and add the cache to this scene, keeping the original'
    bl_options={'UNDO'}
    filename_ext='.abc'
    filter_glob:S(default='*.abc',options={'HIDDEN'})
    @classmethod
    def poll(cls,c):return c.mode=='OBJECT' and c.active_object is not None
    def invoke(self,c,event):
        name=bpy.path.clean_name(c.active_object.name)
        directory=os.path.dirname(bpy.data.filepath) if bpy.data.filepath else os.path.expanduser('~')
        self.filepath=os.path.join(directory,name+'.abc')
        n=1
        while os.path.exists(self.filepath):
            self.filepath=os.path.join(directory,name+('_%03d.abc'%n))
            n+=1
        return ExportHelper.invoke(self,c,event)
    def draw(self,c):
        o=c.scene.abcb_options
        self.layout.label(text='Selection Only' if o.selected else 'Scene')
        self.layout.label(text='Keep original + import cache')
    def execute(self,c):
        sc=c.scene
        o=sc.abcb_options
        start,end=(sc.frame_start,sc.frame_end) if o.timeline else (o.start,o.end)
        path=bpy.path.ensure_ext(bpy.path.abspath(self.filepath),'.abc')
        old=list(c.selected_objects)
        active=c.active_object
        items=[x for x in (old if o.selected else c.view_layer.objects) if x.visible_get() and (o.cameras or x.type!='CAMERA')]
        if not items or start>end or os.path.exists(path):
            self.report({'ERROR'},'Check frame range and visible objects. Choose a new file name.')
            return {'CANCELLED'}
        frame,sub=sc.frame_current,sc.frame_subframe
        before=set(bpy.data.objects)
        ok=False
        try:
            if not o.cameras:
                for x in old:x.select_set(False)
                for x in items:x.select_set(True)
            c.view_layer.update()
            result=bpy.ops.wm.alembic_export('EXEC_DEFAULT',filepath=path,check_existing=False,
                selected=o.selected or not o.cameras,global_scale=o.scale,flatten=o.flatten,
                start=start,end=end,init_scene_frame_range=False,xsamples=o.samples,gsamples=o.samples,
                uvs=o.uvs,normals=o.normals,vcolors=o.colors,face_sets=o.sets,subdiv_schema=o.subdiv,
                apply_subdiv=o.apply,curves_as_mesh=not o.curves,use_instancing=o.instances,
                export_hair=o.hair,export_particles=o.particles,export_custom_properties=o.custom,as_background_job=False)
            if 'FINISHED' not in result or not os.path.getsize(path):raise RuntimeError('Export failed')
            result=bpy.ops.wm.alembic_import('EXEC_DEFAULT',filepath=path,set_frame_range=False,scale=1/o.scale,
                always_add_cache_reader=True,relative_path=False,as_background_job=False)
            added=[x for x in sc.objects if x not in before]
            if 'FINISHED' not in result or not added:raise RuntimeError('No cache imported')
            ok=True
            for x in list(c.selected_objects):x.select_set(False)
            for x in added:x.select_set(True)
            c.view_layer.objects.active=next((x for x in added if x.type=='MESH'),added[0])
            if o.tags:
                for src in items:
                    if src.type!='MESH' or not any(t.kind=='POLY_SEL' for t in getattr(src,'b4d_ftags',())):continue
                    candidates=[x for x in added if x.type=='MESH' and any(m.type=='MESH_SEQUENCE_CACHE' and m.object_path.split('/')[-2:-1]==[src.name] for m in x.modifiers)]
                    try:
                        if len(candidates)!=1 or copy_tags(src,candidates[0]):self.report({'WARNING'},'Some polygon tags skipped on '+src.name)
                    except Exception as e:self.report({'WARNING'},'Tag copy skipped: '+str(e))
            self.report({'INFO'},'Added Alembic cache: '+path)
            return {'FINISHED'}
        except Exception as e:
            self.report({'ERROR'},str(e))
            return {'CANCELLED'}
        finally:
            sc.frame_set(frame,subframe=sub)
            if not ok:
                for x in list(c.selected_objects):x.select_set(False)
                for x in old:x.select_set(True)
                c.view_layer.objects.active=active

def draw(self,c):
    if c.mode!='OBJECT':return
    self.layout.separator()
    r=self.layout.row(align=True)
    r.operator_context='INVOKE_DEFAULT'
    r.operator('abcb.bake',icon='FILE_3D')
    r.operator('abcb.settings',text='',icon='PREFERENCES')
menus=[]
def attach():
    menu=getattr(bpy.types,'BLENDA4D_MT_om_context',None)
    if not menu:
        menu=next((getattr(v,'BLENDA4D_MT_om_context',None) for k,v in tuple(sys.modules.items()) if k.endswith('.blenda4d.om_menu')),None)
    if not menu or not getattr(menu,'is_registered',False):return 2.
    if menu not in menus:
        menu.append(draw)
        menus.append(menu)
classes=(ABCB_Settings,ABCB_OT_settings,ABCB_OT_bake)
def register():
    for cls in classes:bpy.utils.register_class(cls)
    bpy.types.Scene.abcb_options=bpy.props.PointerProperty(type=ABCB_Settings)
    bpy.types.VIEW3D_MT_object_context_menu.append(draw)
    menus.append(bpy.types.VIEW3D_MT_object_context_menu)
    if attach():bpy.app.timers.register(attach,first_interval=2.,persistent=True)
def unregister():
    if bpy.app.timers.is_registered(attach):bpy.app.timers.unregister(attach)
    for menu in menus:menu.remove(draw)
    menus.clear()
    del bpy.types.Scene.abcb_options
    for cls in reversed(classes):bpy.utils.unregister_class(cls)

