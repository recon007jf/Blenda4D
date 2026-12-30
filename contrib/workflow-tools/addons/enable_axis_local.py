# SPDX-License-Identifier: GPL-3.0-or-later
bl_info={"name":"Enable Axis for Blenda 4D","author":"Local","version":(1,0,0),"blender":(5,2,0),"category":"3D View"}
import bpy,bmesh,sys
from mathutils import Vector
from mathutils.bvhtree import BVHTree
from bpy_extras.view3d_utils import region_2d_to_origin_3d as origin, region_2d_to_vector_3d as direction, location_3d_to_region_2d as project
import bpy.utils.previews
art=None
def axis_art():
    from math import hypot
    # Three projected arrows on a 20-unit toolbar grid
    arms=((0,8.9),(-7.9,-6.5),(7.9,-6.5))
    def inside(x,y):
        if x*x+y*y<=1.18**2:return True
        for dx,dy in arms:
            length=hypot(dx,dy)
            t=(x*dx+y*dy)/length
            h=abs(x*dy-y*dx)/length
            if 0<=t<=length-3.3 and h<=.88:return True
            if length-4.1<=t<=length and h<=.59*(length-t):return True
        return False
    out=[]
    for j in range(64):
        for i in range(64):
            a=sum(inside((i+u)*20/64-10,(j+v)*20/64-11) for u in (.25,.75) for v in (.25,.75))*.25
            out.extend((.53*a,.53*a,.53*a,a))
    return out
hook=[]
state={}
def signature(c):
    o=c.edit_object
    if not o or o.type!='MESH':return None
    bm=bmesh.from_edit_mesh(o.data)
    mode=tuple(c.tool_settings.mesh_select_mode)
    seq=bm.faces if mode[2] else bm.edges if mode[1] else bm.verts
    return (o.as_pointer(),mode,len(seq),tuple(i for i,v in enumerate(seq) if v.select))
def restore():
    if not state:return
    d=state.copy()
    state.clear()
    try:
        s=d['scene']
        if d['edit']:
            if s.tool_settings.transform_pivot_point=='CURSOR':s.tool_settings.transform_pivot_point=d['pivot']
            if 'placed' in d and (s.cursor.location-d['placed']).length<1e-5:s.cursor.location=d['cursor']
        else:pass
    except ReferenceError:pass
def monitor():
    if state:
        try:
            c=bpy.context
            if c.scene!=state['scene'] or c.active_object!=state['ob'] or c.mode!=state['mode']:restore()
            elif not state['on'] and state['edit'] and signature(c)!=state['signature']:restore()
        except (ReferenceError,RuntimeError):restore()
    return .18
def locate(o,reg,rv,p):
    mat=o.matrix_world.copy()
    inv=mat.inverted_safe()
    ray=inv.to_3x3()@direction(reg,rv,p)
    start=inv@origin(reg,rv,p)
    edit=o.mode=='EDIT'
    bm=bmesh.from_edit_mesh(o.data) if edit else bmesh.new()
    try:
        if not edit:bm.from_mesh(o.data if len(o.data.vertices) else o.evaluated_get(bpy.context.evaluated_depsgraph_get()).data)
        bm.faces.ensure_lookup_table()
        bm.faces.index_update()
        loc,n,i,d=BVHTree.FromBMesh(bm).ray_cast(start,ray.normalized())
        if i is None or bm.faces[i].hide:return None
        f=bm.faces[i]
        def pix(v):return project(reg,rv,mat@v.co)
        for v in f.verts:
            q=pix(v)
            if q is not None and (q-p).length<=13:return mat@v.co
        for e in f.edges:
            a,b=map(pix,e.verts)
            if a is None or b is None:continue
            t=max(0,min(1,(p-a).dot(b-a)/max(1e-8,(b-a).length_squared)))
            if (a+(b-a)*t-p).length<=10:return mat@((e.verts[0].co+e.verts[1].co)*.5)
        return mat@f.calc_center_median()
    finally:
        if not edit:bm.free()
def place(c,o,point):
    s=c.scene
    if c.mode=='EDIT_MESH':
        s.cursor.location=point
        state['placed']=point.copy()
        s.tool_settings.transform_pivot_point='CURSOR'
        return
    from mathutils import Matrix
    mat=o.matrix_world.copy()
    shift=mat.inverted()@point
    if shift.length<1e-7:return
    kids=[(ch,ch.matrix_world.copy()) for ch in o.children]
    if len(o.data.vertices):
        o.data.transform(Matrix.Translation(-shift),shape_keys=True)
        o.data.update()
    else:
        mod=o.modifiers[0]
        tree=mod.node_group
        if not tree.get('axis_local_copy') or tree.users>1:
            tree=tree.copy()
            tree['axis_local_copy']=True
            mod.node_group=tree
        node=tree.nodes.get('AXLocalOffset')
        if node is None:
            out=next(n for n in tree.nodes if n.type=='GROUP_OUTPUT' and n.is_active_output)
            socket=next(k for k in out.inputs if k.type=='GEOMETRY' and k.is_linked)
            src=socket.links[0].from_socket
            node=tree.nodes.new('GeometryNodeTransform')
            node.name='AXLocalOffset'
            node.location=out.location.copy()
            out.location.x+=240
            tree.links.new(src,node.inputs[0])
            tree.links.new(node.outputs[0],socket)
        v=node.inputs['Translation']
        v.default_value=Vector(v.default_value)-shift
        o.update_tag()
    mat.translation=point
    o.matrix_world=mat
    c.view_layer.update()
    for ch,m in kids:ch.matrix_world=m
def anchor(c,o):
    if o.mode=='OBJECT':return o.matrix_world.translation.copy()
    if 'placed' in state:return c.scene.cursor.location.copy()
    vs=[v.co for v in bmesh.from_edit_mesh(o.data).verts if v.select]
    return o.matrix_world@(sum(vs,Vector())/max(1,len(vs)))
def handle(c,o,reg,rv,p,base):
    q=project(reg,rv,base)
    if q is None:return None
    axes=o.matrix_world.to_3x3().normalized() if c.scene.transform_orientation_slots[0].type=='LOCAL' else None
    best=12
    result=None
    for vec in (Vector((1,0,0)),Vector((0,1,0)),Vector((0,0,1))):
        if axes:vec=axes@vec
        b=project(reg,rv,base+vec*.01)
        if b is None or (b-q).length<.00001:continue
        unit=(b-q).normalized()
        dist=(p-q).dot(unit)
        err=(p-q-unit*dist).length
        if 14<dist<112*c.preferences.system.ui_scale and err<best:
            best=err
            result=vec
    return result
class AXLOCAL_OT_enable(bpy.types.Operator):
    bl_idname='axlocal.enable'
    bl_label='Enable Axis'
    bl_description='Drag an arrow to move only the pivot. Click a corner, edge or face to place the axis. Object origin is permanent. Edit pivot lasts until selection changes. Click again to finish'
    @classmethod
    def poll(cls,c):return bool(c.active_object and c.active_object.type=='MESH' and c.mode in {'OBJECT','EDIT_MESH'})
    def invoke(self,c,event):
        if state.get('on'):
            if 'placed' in state:state['placed']=c.scene.cursor.location.copy()
            state['on']=False
            if not state['edit'] or 'placed' not in state:restore()
            return {'FINISHED'}
        if state:restore()
        o=c.active_object
        edit=c.mode=='EDIT_MESH'
        if not edit and (len(c.selected_objects)!=1 or not o.select_get() or o.data.users>1 or not o.data.is_editable):
            self.report({'WARNING'},'Select one editable, single-user mesh')
            return {'CANCELLED'}
        if not edit and (o.constraints or o.matrix_world.to_3x3().determinant()==0 or (not len(o.data.vertices) and not (o.get('b4d_type') and o.modifiers and o.modifiers[0].type=='NODES' and o.modifiers[0].node_group))):
            self.report({'WARNING'},'Use a regular mesh or a Blenda primitive')
            return {'CANCELLED'}
        s=c.scene
        ts=c.tool_settings
        self.token=object()
        state.update(on=True,ob=o,scene=s,mode=c.mode,edit=edit,signature=signature(c),cursor=s.cursor.location.copy(),pivot=ts.transform_pivot_point,orig=ts.use_transform_data_origin,owner=self.token)
        if not edit and ts.use_transform_data_origin:
            state.clear()
            self.report({'WARNING'},'Turn off the original Axis button first')
            return {'CANCELLED'}
        self.drag=None
        c.window_manager.modal_handler_add(self)
        return {'RUNNING_MODAL'}
    def modal(self,c,e):
        if state.get('owner')!=self.token or not state.get('on'):return {'FINISHED'}
        if e.type=='ESC' or c.mode!=state['mode'] or c.active_object!=state['ob']:
            restore()
            return {'FINISHED'}
        if self.drag:
            a,r,p,base,axis=self.drag
            if e.type in {'MOUSEMOVE','LEFTMOUSE'}:
                from bpy_extras.view3d_utils import region_2d_to_location_3d as at
                rv=a.spaces.active.region_3d
                now=Vector((e.mouse_x-r.x,e.mouse_y-r.y))
                o=state['ob']
                with c.temp_override(area=a,region=r):
                    if (now-p).length>=3 or self.moved:
                        self.moved=True
                        delta=at(r,rv,now,base)-at(r,rv,p,base)
                        if axis is not None:
                            n=rv.view_rotation@Vector((0,0,1))
                            flat=axis-n*axis.dot(n)
                            delta=axis*(delta.dot(flat)/max(.005,flat.length_squared))
                        place(c,o,base+delta)
                    if e.type=='LEFTMOUSE' and e.value=='RELEASE':
                        self.drag=None
                        if not self.moved:
                            point=locate(o,r,rv,p)
                            if point is not None:
                                place(c,o,point)
                                self.moved=True
                        if self.moved and not state['edit']:bpy.ops.ed.undo_push(message='Move Object Axis')
                a.tag_redraw()
            return {'RUNNING_MODAL'}
        if e.type in {'G','R','S'} and not (e.ctrl or e.alt or e.shift):return {'RUNNING_MODAL'}
        if e.type!='LEFTMOUSE' or e.value!='PRESS' or e.alt:return {'PASS_THROUGH'}
        for a in c.window.screen.areas:
            if a.type!='VIEW_3D':continue
            for r in a.regions:
                if r.type!='WINDOW':continue
                x,y=e.mouse_x-r.x,e.mouse_y-r.y
                if not (0<=x<r.width and 0<=y<r.height):continue
                o=state['ob']
                base=anchor(c,o)
                p=Vector((x,y))
                self.drag=(a,r,p,base,handle(c,o,r,a.spaces.active.region_3d,p,base))
                self.moved=False
                return {'RUNNING_MODAL'}
        return {'PASS_THROUGH'}
    def cancel(self,c):
        if state.get('owner')==self.token:restore()
def integrate():
    for name,b in list(sys.modules.items()):
        if not name.endswith('.blenda4d.bars'):continue
        top=sys.modules.get(name[:-4]+'topbar')
        if not top:continue
        old=top.groups
        def groups(c):
            gs=old(c)
            if hook and c.active_object and c.active_object.type=='MESH' and c.mode in {'OBJECT','EDIT_MESH'}:
                gs[0]=gs[0]+[(1,lambda row:row.operator('axlocal.enable',text='',depress=bool(state.get('on')),icon_value=art['axis'].icon_id))]
            return gs
        ids=b.TOPBAR_IDS
        b.TOPBAR_IDS=(ids[0]+('axlocal_enable',),)+ids[1:]
        hook.extend([top,old,groups,b,ids])
        top.groups=groups
        for w in bpy.context.window_manager.windows:
            for a in w.screen.areas:a.tag_redraw()
        return
    return 1
def register():
    global art
    art=bpy.utils.previews.new()
    icon=art.new("axis")
    icon.image_size=(64,64)
    icon.image_pixels_float=axis_art()
    bpy.utils.register_class(AXLOCAL_OT_enable)
    bpy.app.timers.register(integrate,first_interval=.6,persistent=True)
    bpy.app.timers.register(monitor,first_interval=.4,persistent=True)
def unregister():
    restore()
    for f in (monitor,integrate):
        if bpy.app.timers.is_registered(f):bpy.app.timers.unregister(f)
    if hook:
        top,old,groups,b,ids=hook
        b.TOPBAR_IDS=ids
        if top.groups is groups:top.groups=old
        hook.clear()
    bpy.utils.unregister_class(AXLOCAL_OT_enable)
    bpy.utils.previews.remove(art)

