# SPDX-License-Identifier: GPL-3.0-or-later
bl_info={"name":"Mesh Tools for Blenda 4D","author":"Local Tools","version":(1,0,0),"blender":(5,2,0),"category":"Object","location":"Blenda 4D > right Create column"}
import bpy,sys,os
from importlib import import_module
hooks=[]
buttons=(
 ("local_make_editable","Make Editable","blenda4d.make_editable","mesh_cube__shapes.png"),
 ("local_reset_transform","Reset Transform","object.b4d_reset_transform","empty_axis__null.png"),
 ("local_polygon_islands","Polygon Islands to Objects","object.b4d_polygon_islands","snap_face__model.png"))
class OBJECT_OT_b4d_reset_transform(bpy.types.Operator):
    bl_idname="object.b4d_reset_transform"
    bl_label="Reset Transform"
    bl_description="Reset unlocked local transforms to 0, 0 and unit scale, keeping delta transforms"
    bl_options={'UNDO'}
    def execute(self,c):
        if c.mode!='OBJECT' or not c.selected_editable_objects:
            self.report({'INFO'},'Select editable objects in Object Mode')
            return {'CANCELLED'}
        for op in (bpy.ops.object.location_clear,bpy.ops.object.rotation_clear,bpy.ops.object.scale_clear):
            op(clear_delta=False)
        return {'FINISHED'}

class OBJECT_OT_b4d_polygon_islands(bpy.types.Operator):
    bl_idname="object.b4d_polygon_islands"
    bl_label="Polygon Islands to Objects"
    bl_description="Separate disconnected parts of editable meshes in Object Mode"
    bl_options={'UNDO'}
    def execute(self,c):
        obs=list(c.selected_editable_objects)
        if c.mode!='OBJECT' or not obs or any(o.type!='MESH' for o in obs):
            self.report({'INFO'},'Select mesh objects in Object Mode')
            return {'CANCELLED'}
        if any(o.get('b4d_type') or o.data.users>1 or o.data.shape_keys or not o.data.is_editable for o in obs):
            self.report({'WARNING'},'Use Make Editable first. Mesh data must be single-user without shape keys.')
            return {'CANCELLED'}
        if not bpy.ops.mesh.separate.poll():
            self.report({'WARNING'},'Select an active editable mesh')
            return {'CANCELLED'}
        before=len(c.scene.objects)
        bpy.ops.mesh.separate(type='LOOSE')
        if len(c.scene.objects)==before:
            self.report({'INFO'},'No loose parts found')
        return {'FINISHED'}

classes=(OBJECT_OT_b4d_reset_transform,OBJECT_OT_b4d_polygon_islands)
def integrate():
    if hooks:return
    for name,strip in tuple(sys.modules.items()):
        if not name.endswith('.blenda4d.strip') or not hasattr(strip,'bars'): continue
        pal=import_module(name[:-5]+'palettes')
        old=pal.arrange
        entries=[]
        for key,label,op,num in buttons:
            members=[(label,'MESH_DATA',op,{})]
            strip.bars.GROUPS[key]=members
            entries.append(dict(group=key,label=label,op=op,members=members,path=os.path.join(os.path.dirname(strip.__file__),'icons',num)))
        def arrange(window,key,items,ident,*args,**kw):
            if key!='CREATE' or not hooks:return old(window,key,items,ident,*args,**kw)
            return old(window,key,list(items)+[None]+entries,ident,*args,**kw)
        hooks.append((strip,pal,old,arrange,entries))
        pal.arrange=arrange
        for w in bpy.context.window_manager.windows:
            for a in w.screen.areas:a.tag_redraw()
        return
    return 2.0
def register():
    for cls in classes:bpy.utils.register_class(cls)
    bpy.app.timers.register(integrate,first_interval=1.1,persistent=True)
def unregister():
    if bpy.app.timers.is_registered(integrate):bpy.app.timers.unregister(integrate)
    for strip,pal,old,arrange,entries in hooks:
        if pal.arrange is arrange:pal.arrange=old
        for entry in entries:
            if strip.bars.GROUPS.get(entry['group']) is entry['members']:strip.bars.GROUPS.pop(entry['group'])
    hooks.clear()
    for cls in reversed(classes):bpy.utils.unregister_class(cls)
