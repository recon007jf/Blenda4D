# SPDX-License-Identifier: GPL-3.0-or-later
bl_info = {"name":"Geometry Axis for Blenda 4D","author":"Local Tools","version":(1,0,5),"blender":(5,2,0),"category":"Object","location":"Blenda 4D right Create column and Object menu"}
import bpy,sys,os
import bpy.utils.previews
from bpy.props import EnumProperty,FloatProperty
from mathutils import Vector,Matrix
KEY="local_geometry_axis_b4d"
preview=None
hooks=[]

def graph(live):
    kind="live" if live else "offset"
    for tree in bpy.data.node_groups:
        if tree.get(KEY)==kind and tree.bl_idname=='GeometryNodeTree' and not tree.library:
            return tree
    tree=bpy.data.node_groups.new("Geometry Axis" if live else "Axis Compensation","GeometryNodeTree")
    tree[KEY]=kind
    tree.is_modifier=True
    def socket(name,typ,direction='INPUT'):
        return tree.interface.new_socket(name=name,in_out=direction,socket_type='NodeSocket'+typ)
    socket("Geometry","Geometry")
    socket("Geometry","Geometry","OUTPUT")
    def node(typ,x,y):
        n=tree.nodes.new(typ)
        n.location=x,y
        return n
    src=node("NodeGroupInput",-780,200)
    dest=node("NodeGroupOutput",620,200)
    transform=node("GeometryNodeTransform",380,200)
    link=tree.links.new
    link(src.outputs[0],transform.inputs['Geometry'])
    link(transform.outputs[0],dest.inputs[0])
    if live:
        for axis in "XYZ":
            s=socket("Axis "+axis,"Float")
            s.min_value=-100
            s.max_value=100
            s.default_value=0
        bounds=node("GeometryNodeBoundBox",-560,20)
        link(src.outputs[0],bounds.inputs[0])
        if bounds.inputs.get('Use Radius') is not None:
            bounds.inputs['Use Radius'].default_value=False
        xyz=node("ShaderNodeCombineXYZ",-560,-200)
        for i,j in enumerate((1,3,2)):
            link(src.outputs[j],xyz.inputs[i])
        def math(op,x,y,a,b=None,scale=None):
            n=node("ShaderNodeVectorMath",x,y)
            n.operation=op
            link(a,n.inputs[0])
            if b is not None: link(b,n.inputs[1])
            if scale is not None: n.inputs['Scale'].default_value=scale
            return n.outputs[0]
        mid=math("ADD",-340,20,bounds.outputs['Max'],bounds.outputs['Min'])
        size=math("SUBTRACT",-340,-160,bounds.outputs['Max'],bounds.outputs['Min'])
        pos=math("SCALE",-340,-350,xyz.outputs[0],scale=.01)
        disp=math("MULTIPLY",-120,-180,size,pos)
        twice=math("ADD",40,20,mid,disp)
        shift=math("SCALE",210,0,twice,scale=-.5)
    else:
        socket("Offset","Vector")
        shift=src.outputs[1]
    link(shift,transform.inputs['Translation'])
    return tree

def modifier(o,kind):
    return next((m for m in o.modifiers if m.type=='NODES' and m.node_group and m.node_group.get(KEY)==kind),None)

def axis_slots(m):
    ids={s.name:s.identifier for s in m.node_group.interface.items_tree
         if s.item_type=="SOCKET" and s.in_out=="INPUT" and s.socket_type.startswith("NodeSocketFloat")}
    return [getattr(m.properties.inputs,ids["Axis "+a]) for a in "XYZ"]

def write_axes(o,m,values):
    changed=False
    for slot,v in zip(axis_slots(m),values):
        if abs(slot.value-v)>0.00001:
            slot.value=float(v)
            changed=True
    if changed:
        o.update_tag(refresh={'DATA'})
    return changed

def refresh_views(c):
    if c.screen:
        for a in c.screen.areas:
            if a.type=='VIEW_3D':
                a.tag_redraw()

def quick_axis():
    return EnumProperty(name="Axis position",default='VALUE',options={'SKIP_SAVE'},
        items=[('MIN','-100%','Minimum'),('MID','0%','Center'),('MAX','+100%','Maximum'),('VALUE','Custom','Use the numeric slider')])

def chosen_axes(op):
    result=[]
    for key in 'xyz':
        choice=getattr(op,'quick_'+key,'VALUE')
        result.append({'MIN':-100.0,'MID':0.0,'MAX':100.0,'VALUE':getattr(op,key)}[choice])
    return tuple(result)

def position(op):
    return {'CENTER':(0,0,0),'TOP':(0,100,0),'BOTTOM':(0,-100,0),'CUSTOM':chosen_axes(op)}[op.preset]

def set_nodes(o,live,values):
    m=modifier(o,"live" if live else "offset")
    if not m:
        tree=graph(live)
        m=o.modifiers.new("Geometry Axis" if live else "Axis Compensation",'NODES')
        m.node_group=tree
    if live:
        write_axes(o,m,values)
        return
    else:
        sockets=[s for s in m.node_group.interface.items_tree if s.item_type=='SOCKET' and s.in_out=='INPUT'][1:]
        k=sockets[0].identifier
        slot=getattr(m.properties.inputs,k)
        slot.value=Vector(slot.value)+values
    o.update_tag()

def apply_axis(o,dg,values,live):
    if o.type not in {'MESH','CURVE'} or not o.is_editable or o.is_instancer:
        return False
    if live:
        set_nodes(o,True,values)
        return True
    if (modifier(o,"live") or o.constraints or o.animation_data or any(o.lock_location)
        or any(not c.is_editable or c.parent_type!='OBJECT' for c in o.children)):
        return False
    ev=o.evaluated_get(dg)
    box=ev.bound_box
    if all(tuple(v)==(-1,-1,-1) for v in box):
        return False
    low=Vector(tuple(min(v[i] for v in box) for i in range(3)))
    high=Vector(tuple(max(v[i] for v in box) for i in range(3)))
    if o.type=="CURVE":
        try:
            mesh=ev.to_mesh()
            if mesh and mesh.vertices:
                low=Vector(tuple(min(v.co[i] for v in mesh.vertices) for i in range(3)))
                high=Vector(tuple(max(v.co[i] for v in mesh.vertices) for i in range(3)))
        finally:
            ev.to_mesh_clear()
    x,y,z=values
    delta=(low+high+(high-low)*Vector((x,z,y))*.01)*.5
    if delta.length<1e-8:
        return True
    old=o.matrix_world.copy()
    shift=Matrix.Translation(-delta)
    if o.modifiers:
        if modifier(o,"offset") and o.modifiers[-1]!=modifier(o,"offset"):
            return False
        set_nodes(o,False,-delta)
    else:
        if o.data.users>1 or o.data.library:
            o.data=o.data.copy()
        o.data.transform(shift,shape_keys=True)
        o.data.update_tag()
    for c in o.children:
        c.matrix_parent_inverse=shift @ c.matrix_parent_inverse
    o.matrix_world=old @ Matrix.Translation(delta)
    return True

def axis(label):
    return FloatProperty(name=label,min=-100,max=100,default=0,precision=1,subtype='PERCENTAGE')
class GA_OT_axis(bpy.types.Operator):
    bl_idname="object.local_geometry_axis"
    bl_label="Geometry Axis"
    bl_description="Position the origin or move geometry around a fixed origin. Local Blenda axes, Y up"
    bl_options={'REGISTER','UNDO'}
    mode: EnumProperty(name="Mode",items=[('PIVOT','Move Axis','Keep geometry in place'),('LIVE','Move Geometry','Keep the axis fixed with live Geometry Nodes')])
    preset: EnumProperty(name="Position",items=[('CENTER','Center',''),('BOTTOM','Bottom',''),('TOP','Top',''),('CUSTOM','Custom','')])
    quick_x: quick_axis()
    quick_y: quick_axis()
    quick_z: quick_axis()
    x: axis("Axis X")
    y: axis("Axis Y")
    z: axis("Axis Z")
    @classmethod
    def poll(cls,c):
        return c.mode=='OBJECT' and bool(c.selected_objects)
    def invoke(self,c,event):
        self.mode='PIVOT'
        self.preset='CENTER'
        self.x=self.y=self.z=0
        ob=c.active_object
        m=modifier(ob,'live') if ob else None
        if m:
            self.mode='LIVE'
            self.preset='CUSTOM'
            try:
                self.x,self.y,self.z=[slot.value for slot in axis_slots(m)]
            except (KeyError,AttributeError,TypeError):
                self.report({'WARNING'},"Geometry Axis inputs changed. Check the Axis X, Y and Z sockets")
                return {'CANCELLED'}
        for key in 'xyz':
            val=getattr(self,key)
            setattr(self,'quick_'+key,{-100.0:'MIN',0.0:'MID',100.0:'MAX'}.get(val,'VALUE'))
        return c.window_manager.invoke_props_dialog(self,width=420)
    def draw(self,c):
        l=self.layout
        l.row().prop(self,'mode',expand=True)
        if self.mode=='PIVOT' and any(modifier(o,'live') for o in c.selected_objects):
            l.label(text='Remove live Geometry Axis before moving origin',icon='ERROR')
        l.row().prop(self,'preset',expand=True)
        if self.preset=='CUSTOM':
            for key in 'xyz':
                row=l.row(align=True)
                row.label(text="Axis "+key.upper())
                row.prop(self,'quick_'+key,expand=True)
                if getattr(self,'quick_'+key)=='VALUE':
                    l.prop(self,key,slider=True)
            l.label(text="Local axes     -100%  /  Center  /  +100%     Y up")
        l.label(text="Keep the shape in place" if self.mode=='PIVOT' else "Fixed origin  |  Apply changes on OK",icon='INFO')
    def execute(self,c):
        v=position(self)
        dg=None if self.mode=='LIVE' else c.evaluated_depsgraph_get()
        objects=list(c.selected_objects)
        done=0
        for ob in objects:
            try:
                if apply_axis(ob,dg,v,self.mode=='LIVE'):
                    done+=1
            except (KeyError,AttributeError,TypeError,RuntimeError) as exc:
                self.report({'WARNING'},f"{ob.name}: {exc}")
        refresh_views(c)
        if done<len(objects):
            self.report({'WARNING'},f"Updated {done} of {len(objects)}. Check object type, locks, animation or live axis modifier")
        return {'FINISHED'} if done else {'CANCELLED'}
def menu(self,ctx):
    self.layout.operator(GA_OT_axis.bl_idname,icon='EMPTY_AXIS')

def integrate():
    if preview is None:
        return
    for name,strip in list(sys.modules.items()):
        if not name.endswith(".blenda4d.strip") or not hasattr(strip,"_default_items"):
            continue
        bars=strip.bars
        if hooks:
            return
        from importlib import import_module
        palettes=import_module(name[:-5]+"palettes")
        members=[("Geometry Axis","ORIENTATION_LOCAL",GA_OT_axis.bl_idname,{})]
        icon=os.path.join(os.path.dirname(strip.__file__),"icons","empty_axis__effectors.png")
        original=strip._default_items
        arrange=strip._items
        def defaults():
            items=original()
            if preview is not None:
                i=next((n+1 for n,it in enumerate(items) if it and it["group"]=="null"),1)
                items.insert(i,dict(group=KEY,label="Geometry Axis",members=members,path=icon,
                    op=GA_OT_axis.bl_idname if bpy.ops.object.local_geometry_axis.poll() else None))
            return items
        def arranged():
            items=arrange()
            entry=palettes.saved(bpy.context.window,"CREATE") if palettes.modern() else None
            if entry and KEY not in (entry.get("known") or ()) and KEY not in entry["order"]:
                axis=next((it for it in items if it and it["group"]==KEY),None)
                if axis:
                    items.remove(axis)
                    items.insert(next((n+1 for n,it in enumerate(items) if it and it["group"]=="null"),1),axis)
            return items
        bars.GROUPS[KEY]=members
        hooks.append((strip,original,defaults,arrange,arranged,members))
        strip._default_items=defaults
        strip._items=arranged
        for w in bpy.context.window_manager.windows:
            for a in w.screen.areas:
                a.tag_redraw()
        return
    return 3.0

def register():
    global preview
    preview = bpy.utils.previews.new()

    bpy.utils.register_class(GA_OT_axis)

    bpy.types.VIEW3D_MT_object_context_menu.append(menu)
    bpy.types.VIEW3D_MT_object.append(menu)
    bpy.app.timers.register(integrate,first_interval=0.5,persistent=True)

def unregister():
    global preview
    if bpy.app.timers.is_registered(integrate):
        bpy.app.timers.unregister(integrate)
    for strip,original,defaults,arrange,arranged,members in hooks:
        if strip._items is arranged:
            strip._items=arrange
        if strip._default_items is defaults:
            strip._default_items=original
        if strip.bars.GROUPS.get(KEY) is members:
            strip.bars.GROUPS.pop(KEY)
    hooks.clear()
    bpy.types.VIEW3D_MT_object.remove(menu)
    bpy.types.VIEW3D_MT_object_context_menu.remove(menu)

    bpy.utils.unregister_class(GA_OT_axis)
    bpy.utils.previews.remove(preview)
    preview = None







