bl_info={"name":"Symmetry and Solo for Blenda 4D","author":"Local","version":(1,2,1),"blender":(5,2,0),"category":"3D View"}
import bpy,sys,bpy.utils.previews
from bpy.props import BoolProperty,EnumProperty,FloatProperty
from pathlib import Path
icons=None
hooks=[]
def pic(i):return icons[i]
def solo():return hooks[0][3]
def watch():
    c=bpy.context
    if not hooks or not c.window or not c.scene:return .35
    s=c.scene
    if not s.get('_studio_auto') or not solo().is_on(s) or c.mode!='OBJECT':return .3
    if bpy.app.is_job_running('RENDER') or c.screen.is_animation_playing:return .3
    picked={o.name for o in solo()._picked(c)}
    if picked and picked!=set(s.get('b4d_solo_keep',())):
        solo().run(c,'HIERARCHY' if s.get('_studio_kind')=='HIERARCHY' else 'SINGLE')
        solo().redraw(c)
    return .2

class STSYM_OT_solo(bpy.types.Operator):
    bl_idname='stsym.solo'
    bl_label='Viewport Solo'
    bl_options={'UNDO'}
    mode:EnumProperty(items=[('SINGLE','Viewport Solo Single',''),('HIERARCHY','Viewport Solo Hierarchy',''),('AUTO','Viewport Solo Automatic','')],options={'SKIP_SAVE'})
    @classmethod
    def description(cls,c,p):
        return {'SINGLE':'Viewport Solo Single - isolate selection without children. Click again to restore','AUTO':'Viewport Solo Automatic - follow selection while Solo is active','HIERARCHY':'Viewport Solo Hierarchy - include children'}[p.mode]
    def execute(self,c):
        s=c.scene
        if self.mode=='AUTO':
            s['_studio_auto']=not s.get('_studio_auto',False)
        else:
            mode='OFF' if solo().is_on(s) and s.get('_studio_kind','SINGLE')==self.mode else self.mode
            if not solo().run(c,mode):
                self.report({'WARNING'},'Select an object first')
                return {'CANCELLED'}
            s['_studio_kind']=mode
        solo().redraw(c)
        return {'FINISHED'}

class STSYM_MT_modes(bpy.types.Menu):
    bl_idname='STSYM_MT_modes'
    bl_label='Viewport Solo'
    def draw(self,c):
        self.layout.operator('stsym.solo',text='Viewport Solo Hierarchy',icon=pic(6)).mode='HIERARCHY'
        self.layout.operator('stsym.solo',text='Viewport Solo Automatic',icon=pic(3)).mode='AUTO'

# SPDX-License-Identifier: GPL-3.0-or-later
# Partner lookup and overlay adapted from Blenda 4D symmetry_draw.py
import bmesh
from mathutils import Vector
from mathutils.kdtree import KDTree
centers={}
pairs={}
binding=[]
def clear_pair(c):
    ob=c.edit_object
    if not ob or ob.type!='MESH':return
    me=ob.data
    entry=pairs.pop(me.as_pointer(),None)
    if not entry:return
    mode,n,orig,extra=entry
    if tuple(c.tool_settings.mesh_select_mode)!=mode:return
    bm=bmesh.from_edit_mesh(me)
    seq=bm.faces if mode[2] else bm.edges if mode[1] else bm.verts
    if len(seq)!=n:return
    seq.index_update()
    if {e.index for e in seq if e.select}!=orig|extra:return
    for e in seq:
        if e.index in extra:e.select_set(False)
    for e in seq:
        if e.index in orig:e.select_set(True)
    bm.select_flush_mode()
    bmesh.update_edit_mesh(me,loop_triangles=False,destructive=False)
def refresh(w,c):
    if binding:binding[0]._state['sig']=None
def retest(w,c):
    clear_pair(c)
    refresh(w,c)
def flip(c):
    w=c.window_manager
    if w.b4d_sym_on:
        clear_pair(c)
        w.b4d_sym_on=False
    else:
        w.b4d_sym_on=True
        ob=c.edit_object
        if ob and binding:
            side=mirror_selection(ob,c.tool_settings.mesh_select_mode)
            if side:binding[0]._state['side'][ob.name]=side
    refresh(w,c)
def axisprop(a):
    def get(w):return getattr(w,'b4d_sym_'+a)
    def setaxis(w,value):
        c=bpy.context
        clear_pair(c)
        setattr(w,'b4d_sym_'+a,value)
        if c.active_object:
            c.active_object.data['_b4d_sym_axes']=''.join(x.upper() for x in 'xyz' if getattr(w,'b4d_sym_'+x)) or a.upper()
        refresh(w,c)
    return BoolProperty(name=a.upper(),get=get,set=setaxis)
class STSYM_PT_hub(bpy.types.Panel):
    bl_label='Symmetry Hub'
    bl_space_type='VIEW_3D'
    bl_region_type='HEADER'
    bl_ui_units_x=14
    def draw(self,c):
        w=c.window_manager
        l=self.layout
        l.enabled=bool(c.active_object and c.active_object.type=='MESH')
        l.operator('stsym.enable',text='Symmetry',depress=w.b4d_sym_on)
        l.prop(w,'b4d_sym_planes',text='Show Planes')
        l.label(text='Context     Auto / Mesh')
        l.prop(w,'b4d_sym_type',expand=True)
        r=l.row(align=True)
        for a in 'xyz':r.prop(w,'stsym_'+a,toggle=True)
        l.label(text='Space        Local / Object Center')
        l.prop(w,'stsym_limit')
        r=l.row()
        r.enabled=w.stsym_limit
        r.prop(w,'stsym_cm')
        if c.mode=='EDIT_MESH' and c.tool_settings.mesh_select_mode[2]:
            me=c.edit_object.data
            n=me.total_face_sel
            info=pairs.get(me.as_pointer())
            if info and info[0][2] and w.b4d_sym_on and len(info[2]|info[3])==n:
                l.label(text=f'Faces: {len(info[2])} picked + {len(info[3])} mirrored')
            else:
                l.label(text=f'Faces: {n} selected')

def mirror_selection(ob, select_mode):
    """Select the partner of every selected element. Returns the side (per axis, +1 or -1) the fresh picks are on."""
    me = ob.data
    axes = axes_on(me)
    bm = bmesh.from_edit_mesh(me)
    if not axes or len(bm.verts) > TOO_MANY:
        return None
    if not bm.verts:return None
    center=Vector([(min(v.co[i] for v in bm.verts)+max(v.co[i] for v in bm.verts))/2 for i in range(3)])
    centers[me.as_pointer()]=center
    bm.verts.index_update()
    bm.verts.ensure_lookup_table()
    kd = KDTree(len(bm.verts))
    for v in bm.verts:
        kd.insert(v.co, v.index)
    kd.balance()
    w=bpy.context.window_manager
    tol=max(1e-6,w.stsym_cm*.01/max(1e-9,bpy.context.scene.unit_settings.scale_length)) if w.stsym_limit else float('inf')

    def partner(v, s):
        co, i, d = kd.find((v.co-center) * s + center)
        return bm.verts[i] if i is not None and d <= tol else None

    def twin(e, s):
        if isinstance(e, bmesh.types.BMVert):
            return partner(e, s)
        ps = [partner(v, s) for v in e.verts]
        if None in ps or len(set(ps))!=len(ps):
            return None
        if isinstance(e, bmesh.types.BMEdge):
            return bm.edges.get(ps)
        common = set(ps[0].link_faces)
        for p in ps[1:]:
            common &= set(p.link_faces)
        return next((f for f in common if len(f.verts) == len(ps)), None)

    flips = _flips(axes)
    if select_mode[2]:
        picked = [f for f in bm.faces if f.select]
    elif select_mode[1]:
        picked = [e for e in bm.edges if e.select]
    else:
        picked = [v for v in bm.verts if v.select]
    fresh, add = [], []
    for e in picked:
        alone = False
        for s in flips:
            other = twin(e, s)
            if other is not None and other is not e and not other.select and not other.hide:
                alone = True
                add.append(other)
        if alone:
            fresh.append(e)
    for e in add:
        e.select_set(True)
    if add:
        bm.select_flush_mode()
        bmesh.update_edit_mesh(me, loop_triangles=False, destructive=False)
    if not picked:
        pairs.pop(me.as_pointer(),None)
    if add:
        seq=bm.faces if select_mode[2] else bm.edges if select_mode[1] else bm.verts
        seq.index_update()
        pairs[me.as_pointer()]=(tuple(select_mode),len(seq),{e.index for e in picked},{e.index for e in add})
    if not fresh:
        return None
    mid = sum((_centre(e) for e in fresh), Vector()) / len(fresh)
    hist = bm.select_history
    if not isinstance(hist.active, type(fresh[0])) or hist.active not in fresh:
        hist.add(min(fresh, key=lambda e: (_centre(e) - mid).length))   # the handles sit on the picked side
        bmesh.update_edit_mesh(me, loop_triangles=False, destructive=False)
    return tuple(1.0 if mid[i] >= center[i] else -1.0 for i in range(3))


def geometry(ob, select_mode, side=None):
    """(planes, twin) in world space. planes: [(colour, quad corners)]; twin: (triangles, lines, points) of the
    selected elements on the far side from where they were picked."""
    me = ob.data
    on = [(i, col) for attr, i, col in AXES if getattr(me, attr)]
    if not on:
        return [], ([], [], [])
    mw = ob.matrix_world
    box = [Vector(c) for c in ob.bound_box]
    lo = Vector([min(c[k] for c in box) for k in range(3)])
    hi = Vector([max(c[k] for c in box) for k in range(3)])
    center=centers.get(me.as_pointer(),(lo+hi)*.5)
    size = max(max(hi - lo), 1e-4)
    pad = size * 0.15
    planes = []
    for i, col in on:
        j, k = [a for a in range(3) if a != i]
        quad = []
        for a, b in ((lo[j] - pad, lo[k] - pad), (hi[j] + pad, lo[k] - pad), (hi[j] + pad, hi[k] + pad), (lo[j] - pad, hi[k] + pad)):
            v = Vector((0.0, 0.0, 0.0))
            v[i]=center[i]
            v[j], v[k] = a, b
            quad.append(mw @ v)
        planes.append((col, quad))

    tris, lines, points = [], [], []
    bm = bmesh.from_edit_mesh(me)
    if len(bm.verts) > TOO_MANY:
        return planes, (tris, lines, points)
    side = side or (1.0, 1.0, 1.0)
    eps = size * 1e-4
    far = lambda c: any((c[i]-center[i]) * side[i] < -eps for i, _ in on)
    lift = size * 0.002                                  # just off the surface, so the twin isn't lost in it
    if select_mode[2]:
        for f in bm.faces:
            if f.select and far(f.calc_center_median()):
                vs = [mw @ (Vector(v.co) + f.normal * lift) for v in f.verts]
                tris += [p for t in range(1, len(vs) - 1) for p in (vs[0], vs[t], vs[t + 1])]
                lines += [p for a, b in zip(vs, vs[1:] + vs[:1]) for p in (a, b)]
    elif select_mode[1]:
        for e in bm.edges:
            if e.select and far((e.verts[0].co + e.verts[1].co) / 2):
                lines += [mw @ Vector(v.co) for v in e.verts]
    else:
        for v in bm.verts:
            if v.select and far(v.co):
                points.append(mw @ Vector(v.co))
    return planes, (tris, lines, points)


class STSYM_OT_enable(bpy.types.Operator):
    bl_idname='stsym.enable'
    bl_label='Enable Symmetry'
    bl_description='Automatically select matching faces, edges and points on enabled axes (default X) and edit symmetrically'
    bl_options={'UNDO'}
    @classmethod
    def poll(cls,c):return c.active_object is not None and c.active_object.type=='MESH'
    def execute(self,c):
        w=c.window_manager
        flip(c)
        return {'FINISHED'}

class STSYM_OT_select(bpy.types.Operator):
    bl_idname='stsym.select'
    bl_label='Symmetrize Selection'
    bl_description='Mirror selected points, edges or faces in Edit Mode'
    bl_options={'UNDO'}
    @classmethod
    def poll(cls,c):return c.mode=='EDIT_MESH'
    def execute(self,c):
        w=c.window_manager
        axis=w.stsym_axis
        if axis=='AUTO':
            axes={a for a in 'XYZ' if getattr(c.active_object.data,'use_mirror_'+a.lower())} or {'X'}
        else:axes={axis}
        return bpy.ops.mesh.select_mirror(axis=axes,extend=w.stsym_add)

class STSYM_OT_make(bpy.types.Operator):
    bl_idname='stsym.make'
    bl_label='Symmetrize'
    bl_options={'UNDO'}
    bl_description='Replace one side of the WHOLE mesh. For automatic face selection use Enable Symmetry'
    @classmethod
    def poll(cls,c):
        o=c.active_object
        return bool(c.mode in {'OBJECT','EDIT_MESH'} and o and o.type=='MESH' and o.data.is_editable and not o.get('b4d_type') and not o.data.shape_keys and o.data.users==1)
    def invoke(self,c,e):
        return c.window_manager.invoke_props_dialog(self,width=365)
    def draw(self,c):
        self.layout.label(text="Replace one side of the active mesh",icon='INFO')
        self.layout.label(text="All faces are affected, regardless of selection.")
        self.layout.label(text="For paired selection use Enable Symmetry.")
        draw_options(self.layout,c)
    def execute(self,c):
        obj=c.mode=='OBJECT'
        if obj and (len(c.selected_objects)!=1 or not c.active_object.select_get()):
            self.report({'WARNING'},'Select one editable mesh')
            return {'CANCELLED'}
        w=c.window_manager
        if obj:bpy.ops.object.mode_set(mode='EDIT')
        try:
            import bmesh
            if len(c.objects_in_mode)!=1:
                self.report({'WARNING'},'Edit one mesh at a time')
                return {'CANCELLED'}
            bm=bmesh.from_edit_mesh(c.edit_object.data)
            if any(v.hide for v in bm.verts) or any(f.hide for f in bm.faces) or any(e.hide for e in bm.edges):
                self.report({'WARNING'},'Reveal hidden geometry first')
                return {'CANCELLED'}
            axis='XYZ'.index(w.stsym_dir[-1])
            sign=-1 if w.stsym_dir.startswith('NEGATIVE') else 1
            if not any(v.co[axis]*sign>w.stsym_tol for v in bm.verts):
                self.report({'WARNING'},'Source side empty. Check direction and merge distance')
                return {'CANCELLED'}
            bpy.ops.mesh.select_all(action='SELECT')
            return bpy.ops.mesh.symmetrize(direction=w.stsym_dir,threshold=w.stsym_tol)
        finally:
            if obj:bpy.ops.object.mode_set(mode='OBJECT')

def draw_options(l,c):
    l.prop(c.window_manager,'stsym_dir')
    l.prop(c.window_manager,'stsym_tol')

class STSYM_PT_selection(bpy.types.Panel):
    bl_label='Symmetrize Selection'
    bl_space_type='VIEW_3D'
    bl_region_type='HEADER'
    def draw(self,c):
        self.layout.prop(c.window_manager,'stsym_axis')
        self.layout.prop(c.window_manager,'stsym_add')
class STSYM_PT_mesh(bpy.types.Panel):
    bl_label='Symmetrize'
    bl_space_type='VIEW_3D'
    bl_region_type='HEADER'
    def draw(self,c):
        layout=self.layout
        layout.label(text='Symmetrize Geometry')
        draw_options(layout,c)
        layout.separator()
        layout.label(text='Symmetrize Selection')
        layout.prop(c.window_manager,'stsym_axis')
        layout.prop(c.window_manager,'stsym_add')

classes=(STSYM_PT_hub,STSYM_OT_solo,STSYM_MT_modes,STSYM_OT_enable,STSYM_OT_select,STSYM_OT_make,STSYM_PT_selection,STSYM_PT_mesh)
def integrate():
    if icons is None or hooks:return
    for name,b in list(sys.modules.items()):
        if not name.endswith('.blenda4d.bars'):continue
        so=sys.modules.get(name[:-4]+'solo')
        if not so:continue
        sd=sys.modules.get(name[:-4]+'symmetry_draw')
        if not sd:continue
        global AXES,TOO_MANY,axes_on,_centre,_flips
        AXES,TOO_MANY,axes_on,_centre,_flips=sd.AXES,sd.TOO_MANY,sd.axes_on,sd._centre,sd._flips
        binding.extend([sd,sd.mirror_selection,sd.geometry])
        sd.mirror_selection=mirror_selection
        sd.geometry=geometry
        sd._state['sig']=None
        old=b._command_groups
        def groups(c):
            gs=old(c)
            if not hooks:return gs
            idx=next((j for j,g in enumerate(gs) if any(v[2]=='symmetry' for v in g)),None)
            if idx is None:return gs
            s=c.scene
            on=so.is_on(s)
            def gear(panel):return lambda row:row.popover(panel=panel,text='',icon=pic(1))
            def automatic(row):
                row.operator_menu_hold('stsym.solo',text='',menu='STSYM_MT_modes',icon=pic(3),depress=bool(s.get('_studio_auto'))).mode='AUTO'
            tools=[
              (1,lambda r:r.operator('stsym.enable',text='',icon=pic(0),depress=c.window_manager.b4d_sym_on),'symmetry'),
              (1,gear('STSYM_PT_hub'),'studio_hub'),
              (1,lambda r:setattr(r.operator('stsym.solo',text='',icon=pic(2),depress=on),'mode','SINGLE'),'solo'),
              (1,automatic,'studio_auto'),
              (1,lambda r:r.operator('stsym.select',text='',icon=pic(4)),'studio_select'),

              (1,lambda r:r.operator('stsym.make',text='',icon=pic(5)),'studio_make'),
              (1,gear('STSYM_PT_mesh'),'studio_make_opts')]
            gs=[ [v for v in g if v[2] not in ('symmetry','solo')] for g in gs]
            gs[idx]=tools+gs[idx]
            return [g for g in gs if g]
        hooks.append((b,old,groups,so))
        b._command_groups=groups
        for w in bpy.context.window_manager.windows:
            for a in w.screen.areas:a.tag_redraw()
        return
    return 1.0
def register():
    global icons
    icons=('MOD_MIRROR', 'PREFERENCES', 'HIDE_OFF', 'FILE_REFRESH', 'RESTRICT_SELECT_OFF', 'MOD_MIRROR', 'OUTLINER')
    W=bpy.types.WindowManager
    for a in 'xyz':setattr(W,'stsym_'+a,axisprop(a))
    W.stsym_limit=BoolProperty(name='Restrict',default=True,update=retest)
    W.stsym_cm=FloatProperty(name='Tolerance (cm)',default=1,min=0,precision=3,update=retest)
    W.stsym_axis=EnumProperty(name='Axis',items=[('AUTO','Symmetry Hub',''),('X','X',''),('Z','Y',''),('Y','Z','')])
    W.stsym_add=BoolProperty(name='Keep original selection',default=True)
    W.stsym_dir=EnumProperty(name='Direction',items=[(d+'_'+a,sign+label+' to '+other+label,'') for a,label in zip('XZY','XYZ') for d,sign,other in [('NEGATIVE','-','+'),('POSITIVE','+','-')]])
    W.stsym_tol=FloatProperty(name='Merge Distance',default=.0001,min=0,precision=5)
    for cls in classes:bpy.utils.register_class(cls)
    bpy.app.timers.register(integrate,first_interval=1.3,persistent=True)
    bpy.app.timers.register(watch,first_interval=.3,persistent=True)
def unregister():
    global icons
    for fn in (integrate,watch):
        if bpy.app.timers.is_registered(fn):bpy.app.timers.unregister(fn)
    for b,old,groups,so in hooks:
        if b._command_groups is groups:b._command_groups=old
    if binding:
        sd,oldm,oldg=binding
        if sd.mirror_selection is mirror_selection:sd.mirror_selection=oldm
        if sd.geometry is geometry:sd.geometry=oldg
        binding.clear()
    hooks.clear()
    for cls in reversed(classes):bpy.utils.unregister_class(cls)
    for p in ('stsym_x','stsym_y','stsym_z','stsym_cm','stsym_limit','stsym_axis','stsym_add','stsym_dir','stsym_tol'):delattr(bpy.types.WindowManager,p)
    icons=None




