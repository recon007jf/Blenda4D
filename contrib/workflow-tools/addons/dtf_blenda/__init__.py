# SPDX-License-Identifier: GPL-3.0-or-later
bl_info = {"name":"Drop to Floor for Blenda 4D","author":"Local Tools","version":(1,0,0),"blender":(5,2,0),"category":"Object","location":"Blenda 4D command bar or Object context menu"}
import bpy, sys, os
import bpy.utils.previews
from mathutils import Matrix, Vector
from bpy.props import BoolProperty, PointerProperty, FloatProperty
KEY = "dtf_blenda_floor"
preview = None
hooks = []

def bounds(root, dg):
    solids, lines = [], []
    for obj in [root, *root.children_recursive]:
        if not obj.visible_get() or obj.type not in {'MESH','FONT','CURVE','SURFACE','META','EMPTY'}:
            continue
        ev = obj.evaluated_get(dg)
        target = lines if obj.type == 'CURVE' and not ev.data.bevel_depth and not ev.data.extrude else solids
        if obj.type == 'EMPTY' and not obj.is_instancer:
            continue
        parts = [(ev, ev.matrix_world)] if obj.type != 'EMPTY' else []
        if ev.is_instancer:
            for inst in dg.object_instances:
                if inst.is_instance and inst.parent and inst.parent.original == obj and inst.object.type in {'MESH','FONT','CURVE','SURFACE'}:
                    parts.append((inst.object.original.evaluated_get(dg), inst.matrix_world.copy()))
        for item, mat in parts:
            try:
                mesh = item.to_mesh()
                if mesh and mesh.vertices:
                    row = mat[2].to_3d()
                    z = [row.dot(v.co) for v in mesh.vertices]
                    target.append((min(z)+mat[2][3],max(z)+mat[2][3]))
            finally:
                item.to_mesh_clear()
    values = solids or lines
    return (min(a for a,b in values), max(b for a,b in values)) if values else None

def roots(objects):
    chosen = set(objects)
    for ob in objects:
        parent = ob.parent
        while parent and parent not in chosen:
            parent = parent.parent
        if not parent:
            yield ob

def move(ob, dz, pivot):
    if not ob.is_editable or ob.constraints or ob.animation_data or any(ob.lock_location):
        return False
    before = ob.matrix_world.copy()
    after = Matrix.Translation((0,0,dz)) @ before
    if pivot:
        if ob.type not in {'MESH','EMPTY','CURVE'} or ob.is_instancer or ob.modifiers or abs(before.determinant()) < 1e-10:
            return False
        if any(not c.is_editable or c.parent_type != 'OBJECT' for c in ob.children):
            return False
        delta = after.inverted() @ before
        if ob.data:
            if ob.data.users > 1 or ob.data.library:
                ob.data = ob.data.copy()
            ob.data.transform(delta, shape_keys=True)
            ob.data.update_tag()
        for c in ob.children:
            c.matrix_parent_inverse = delta @ c.matrix_parent_inverse
    ob.matrix_world = after
    return True

class DTF_OT_drop(bpy.types.Operator):
    bl_idname = "object.dtf_blenda_drop"
    bl_label = "Drop to Floor"
    bl_description = "Drop each hierarchy to Z=0. Shift moves the origin only. Alt+Shift picks a floor or height"
    bl_options = {'REGISTER','UNDO'}
    pivot: BoolProperty(name="Origin only",default=False)
    offset: FloatProperty(name="Height offset",subtype='DISTANCE')
    custom: BoolProperty(options={'HIDDEN','SKIP_SAVE'})
    @classmethod
    def poll(cls,ctx):
        return ctx.mode == 'OBJECT' and bool(ctx.selected_objects)
    def invoke(self,ctx,event):
        self.custom = event.shift and event.alt
        self.pivot = event.shift and not event.alt
        self.offset = 0
        if self.custom:
            return ctx.window_manager.invoke_props_dialog(self)
        return self.execute(ctx)
    def draw(self,ctx):
        if self.custom:
            self.layout.prop(ctx.window_manager, "dtf_floor",text="Floor")
            self.layout.label(text="Top of floor bounds, or world Z=0")
        if not self.pivot:
            self.layout.prop(self,"offset")
    def execute(self,ctx):
        floor = ctx.window_manager.dtf_floor if self.custom else None
        dg = ctx.evaluated_depsgraph_get()
        level = self.offset
        if floor:
            span = bounds(floor,dg)
            if not span:
                self.report({'WARNING'},"Choose a visible floor with geometry")
                return {'CANCELLED'}
            level += span[1]
        todo = list(roots(ctx.selected_objects))
        jobs = []
        wm = ctx.window_manager
        wm.progress_begin(0,max(1,len(todo)))
        try:
            for i,obj in enumerate(todo):
                wm.progress_update(i)
                if floor and (floor == obj or floor in obj.children_recursive or obj in floor.children_recursive):
                    continue
                span = bounds(obj,dg)
                if span:
                    dz = span[0]-obj.matrix_world.translation.z if self.pivot else level-span[0]
                    jobs.append((obj,dz))
            n = sum(move(o,d,self.pivot) for o,d in jobs)
        finally:
            wm.progress_end()
        if n < len(todo):
            self.report({'WARNING'},f"Moved {n}. Skipped floor, unsupported, locked or animated selections")
        return {'FINISHED'} if n else {'CANCELLED'}

def button(row):
    row.operator(DTF_OT_drop.bl_idname,text="",icon='TRIA_DOWN')
def menu(self,ctx):
    self.layout.operator(DTF_OT_drop.bl_idname,icon='TRIA_DOWN')

def integrate():
    if preview is None:
        return
    for name,bars in list(sys.modules.items()):
        if not name.endswith(".blenda4d.bars") or not hasattr(bars,"_command_groups"):
            continue
        catalog = sys.modules.get(name[:-4]+"catalog")
        if not hasattr(catalog,"EXTRA_COMMANDS"):
            continue
        original = bars._command_groups
        if getattr(original,"dtf_button",False):
            return
        def groups(context):
            entries = original(context)
            entries.insert(3,[(1,button,KEY)])
            return entries
        groups.dtf_button = True
        catalog.EXTRA_COMMANDS[KEY] = ("Drop to Floor",None,"TRIA_DOWN",DTF_OT_drop.bl_idname,{})
        hooks.append((bars,original,groups,catalog))
        bars._command_groups = groups
        for w in bpy.context.window_manager.windows:
            for a in w.screen.areas:
                a.tag_redraw()
        return
    return 3.0

def register():
    global preview
    preview = bpy.utils.previews.new()

    bpy.utils.register_class(DTF_OT_drop)
    bpy.types.WindowManager.dtf_floor = PointerProperty(type=bpy.types.Object)
    bpy.types.VIEW3D_MT_object_context_menu.append(menu)
    bpy.types.VIEW3D_MT_object.append(menu)
    bpy.app.timers.register(integrate,first_interval=0.5,persistent=True)

def unregister():
    global preview
    if bpy.app.timers.is_registered(integrate):
        bpy.app.timers.unregister(integrate)
    for bars,original,groups,catalog in hooks:
        if bars._command_groups is groups:
            bars._command_groups = original
        catalog.EXTRA_COMMANDS.pop(KEY,None)
    hooks.clear()
    bpy.types.VIEW3D_MT_object.remove(menu)
    bpy.types.VIEW3D_MT_object_context_menu.remove(menu)
    del bpy.types.WindowManager.dtf_floor
    bpy.utils.unregister_class(DTF_OT_drop)
    bpy.utils.previews.remove(preview)
    preview = None


