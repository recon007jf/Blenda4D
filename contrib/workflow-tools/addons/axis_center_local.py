# SPDX-License-Identifier: GPL-3.0-or-later
bl_info={"name":"Axis Center for Blenda 4D","author":"Local","version":(1,0,0),"blender":(5,2,0),"category":"3D View"}
import bpy,sys
from mathutils import Vector
from bpy.props import FloatProperty
def place(c,o,point):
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

class ACSettings(bpy.types.PropertyGroup):
    x:FloatProperty(name='X',min=-100,max=100,precision=1,subtype='PERCENTAGE')
    y:FloatProperty(name='Y',min=-100,max=100,precision=1,subtype='PERCENTAGE',default=100)
    z:FloatProperty(name='Z',min=-100,max=100,precision=1,subtype='PERCENTAGE')
class AC_OT_reset(bpy.types.Operator):
    bl_idname='aclocal.reset'
    bl_label='Reset'
    def execute(self,c):
        p=c.window_manager.aclocal
        p.x=p.y=p.z=0
        return {'FINISHED'}
def apply_center(self,c):
    p=c.window_manager.aclocal
    targets=list(c.selected_objects)
    if c.mode!='OBJECT' or not targets or c.tool_settings.use_transform_data_origin:
        self.report({'WARNING'},'Select a mesh in Object Mode and turn off Axis')
        return {'CANCELLED'}
    jobs=[]
    for o in targets:
        if o.type!='MESH' or o.data.users>1 or not o.data.is_editable or not o.is_editable or o.constraints or abs(o.matrix_world.determinant())<1e-12:
            self.report({'WARNING'},'Choose editable, single-user meshes without constraints')
            return {'CANCELLED'}
        vs=o.data.vertices
        if not len(vs):
            if not (o.get('b4d_type') and o.modifiers and o.modifiers[0].type=='NODES' and o.modifiers[0].node_group):
                return {'CANCELLED'}
            vs=o.evaluated_get(c.evaluated_depsgraph_get()).data.vertices
        if not len(vs):return {'CANCELLED'}
        pos=Vector()
        for i,t in enumerate((p.x,p.z,p.y)):
            lo=min(v.co[i] for v in vs)
            hi=max(v.co[i] for v in vs)
            pos[i]=(lo+hi)*.5+(hi-lo)*t*.005
        jobs.append((o,o.matrix_world@pos))
    for o,pt in jobs:place(c,o,pt)
    return {'FINISHED'}
class AC_OT_apply(bpy.types.Operator):
    bl_idname='aclocal.apply'
    bl_label='Center Axis to'
    bl_options={'UNDO'}
    @classmethod
    def poll(cls,context):return context.mode=='OBJECT'
    def execute(self,context):return apply_center(self,context)
class AC_OT_settings(bpy.types.Operator):
    bl_idname='aclocal.settings'
    bl_label='Axis Center'
    bl_options={'UNDO'}
    @classmethod
    def poll(cls,context):return context.mode=='OBJECT'
    def invoke(self,c,e):
        return c.window_manager.invoke_props_dialog(self,width=320,confirm_text='Execute')
    def draw(self,c):
        col=self.layout.column(align=True)
        for k in 'xyz':col.prop(c.window_manager.aclocal,k,slider=True)
        col.separator()
        col.operator('aclocal.reset',text='Reset',icon='LOOP_BACK')
    def execute(self,context):return apply_center(self,context)
patch=[]
paths={}
def integrate():
    t=next((v for k,v in list(sys.modules.items()) if k.endswith('.blenda4d.toolcol')),None)
    if not t:return 1
    from importlib import import_module
    m=import_module(t.__package__+'.modeltools')
    olditems,oldicon,olduse=t._items,t._draw_icon,m.use
    def items(window=None):
        out=list(olditems(window))
        if bpy.context.mode!='OBJECT':return out
        if not any(i and i.get('tool')=='builtin.cursor' for i in out):return out
        out.append(None)
        for k,label in [('ac_run','Center Axis to'),('ac_panel','Axis Center')]:
            e=('aclocal',k,'',label)
            out.append(dict(tool=None,entry=e,members=[e],label=label,icon=k))
        return out
    def icon(name,x,y,size,alpha=1):
        if name not in ('ac_run','ac_panel'):return oldicon(name,x,y,size,alpha)
        t.strip._icon(paths[name],round(x),round(y),max(8,round(size)),alpha)
    def use(context,entry):
        if entry[0]!='aclocal':return olduse(context,entry)
        if context.mode!='OBJECT':return False
        if entry[1]=='ac_panel':
            bpy.ops.aclocal.settings('INVOKE_DEFAULT')
            return False
        bpy.ops.aclocal.apply('EXEC_DEFAULT',True)
        return True
    patch.extend([(t,'_items',olditems,items),(t,'_draw_icon',oldicon,icon),(m,'use',olduse,use)])
    for obj,k,old,new in patch:setattr(obj,k,new)
    for w in bpy.context.window_manager.windows:t._redraw(w)
classes=(ACSettings,AC_OT_reset,AC_OT_apply,AC_OT_settings)
def register():
    import base64,tempfile,os
    root=tempfile.mkdtemp(prefix='blenda_axis_')
    for key,img in zip(('ac_run','ac_panel'),["iVBORw0KGgoAAAANSUhEUgAAAEAAAABACAYAAACqaXHeAAAAAXNSR0IArs4c6QAAAARnQU1BAACxjwv8YQUAAAAJcEhZcwAALiIAAC4iAari3ZIAAAKnSURBVHhe7dnLjhJBFAbgWWmMPokaLzuXLCDAU3DfzMN4N/EZgAYCS30EeAtdwQMoCGPOohL8/xwrRZ/qRA+VfHHyV5051TXS3ZO5qdVqN55R4A0F3lDgDQXeUOANBd5Q4A0F3lDgDQWpVqvV3Tmct2bdj4JU1huKse5HQSrrDcVY96MglfWGYqz7UZDKekMx1v0oSGW9oRjrfhRosLEG66xhPw3WaSjQYAMN1lnDfhqs01CgwQYarLOG/TRYp6FAgw00WGcN+2mwTkNBVe5g4HxVKKjK9QCuB+D0ADqdzuPxePwaD0AymcP1uVGQS71evzefzz+eTqcjXnwYMrdcLj83m80HWJ8LBTnIxa/X6y9ykYfD4WdRFO9ub29ftdvtR0K+ns1mH2RO1mw2m69Sg98nBwpyWCwWn+TCdrvd99Fo9BLng+Fw+ELWyFr534LzOVBgrdvtPjkej7/2+/0PuUCcR4PB4LmslRqpxXlrFFibTCZv5Ccq/+Kc5pKaS1FQ1h93tbMhn3Ncq5G1WB8Gri2LgrJww2Gk3NQajcZ9rA8D15ZFQVm44TBSDkCeDFgfBq4ti4KycMNhuPkIoHBDK4riPc5p5J1AaqbT6Vucs0aBtV6v9zQ8BuURh/Oo3+8/C49BqcV5axTkEF6Ettvtt7+9C8icrJG1UoPzOVCQg/Yq3Gq1Hor//lVYuP5l6Jy83srNDS9esio+84iCquAB4HxVKKjK9QCuB/CPHQD+4UGDddawnwbrNBRosIEG66xhPw3WaSjQYAMN1lnDfhqs01CgwQYarLOG/TRYp6Eg1aWNL2Xdj4JU1huKse5HQSrrDcVY96MglfWGYqz7UZDKekMx1v0oSGW9oRjrfhR4Q4E3FHhDgTcUeEOBNxR4Q4E3FHhDgTe/Ac6ISCgHN+EYAAAAAElFTkSuQmCC","iVBORw0KGgoAAAANSUhEUgAAAEAAAABACAYAAACqaXHeAAAAAXNSR0IArs4c6QAAAARnQU1BAACxjwv8YQUAAAAJcEhZcwAALiIAAC4iAari3ZIAAAI+SURBVHhe7dgxjsMwDATAPC3fSpq7P+WBOWxhQNgVTYmizgLkYpqlbIqsnDyez+djZxLsRoLdSLAbCXYjwW4k2I0Eu5FgNxLsRoIWr9frBziP+Hw+3xm4j0UCDwY/mmQsgS+ehftYJDhTDn8YXQK/Lwv3sUhgqQ1/GFkCvysL97FIUHM2/GFkCRHenfi8RQLmNSr91xJa7sTPWCQotTRis5fQeid+ziJBb6OaWUuw7vR+v38542ctEvQ2qmWQvYSzO6HOOT9vkQBqQ501OjufwRseuMbvsEhwKIdqaWSdH9UyPHCd32ORoIQmPY1q50e0Dg98husWCTzRRr16hgc+x3WLBJ5oox69wwOf5bpFAk+0UavI8MDnuW6RwBNt1CI6PPAzXLdI4Ik28owMD/wc1y0SeKKNzowOD/ws1y0SeKKNLBnDAz/PdYsEnmijmqzhgd/BdYsEnmgjljk88Hu4bpHAE21Uyh4e+F1ct0jgiTYqYVB+z8jwIyTw8MW53qpcwlXDgwSerAUABr9yeJDAk7mAFUjguRdwL+BewL2AqxaAD6jsf5sl8Fy1gPLrMXMJEniuWEDt0zlrCRJ4+CJcn6H26Zy1BAk8fAmuzzJrCRJ4+AJcn2nGEiTwcHOuz5a9BAk83HglkSVI4OGmq+ldggQebria3p/XEni44Up6hwcJVlf7KIoODxKsLHt4kGBVM4YHCVY0a3iQYEW1j5+M4UGCVc36G12Clc34G12C3UiwGwl2I8FuJNiNBLv5A5LPfZmQKhy8AAAAAElFTkSuQmCC"]):
        paths[key]=os.path.join(root,key+'.png')
        with open(paths[key],'wb') as f:f.write(base64.b64decode(img))
    for cl in classes:bpy.utils.register_class(cl)
    bpy.types.WindowManager.aclocal=bpy.props.PointerProperty(type=ACSettings)
    bpy.app.timers.register(integrate,first_interval=.5,persistent=True)
def unregister():
    if bpy.app.timers.is_registered(integrate):bpy.app.timers.unregister(integrate)
    for obj,k,old,new in patch:
        if getattr(obj,k)==new:setattr(obj,k,old)
    patch.clear()
    del bpy.types.WindowManager.aclocal
    for cl in reversed(classes):bpy.utils.unregister_class(cl)

