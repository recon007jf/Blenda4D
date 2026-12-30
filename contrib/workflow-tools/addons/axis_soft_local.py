# SPDX-License-Identifier: GPL-3.0-or-later
bl_info={"name":"Axis and Soft Selection | Blenda","version":(1,0,0),"blender":(5,2,0),"category":"Mesh"}
import bpy,bmesh,sys,math,tempfile,os,zlib,struct
from mathutils import Vector
from bpy.props import BoolProperty,FloatProperty,EnumProperty,PointerProperty
from bpy.app.handlers import persistent
hooks=[]
state={}
guard=False
label='Axis and Soft Selection'
def editing(c):return c.mode=='EDIT_MESH' and c.edit_object is not None
def redraw(c):
    if c.screen:
        for a in c.screen.areas:
            if a.type=='VIEW_3D':a.tag_redraw()
def release():
    d=state.copy();state.clear()
    if not d:return
    try:
        s=d['scene'];ts=s.tool_settings
        if ts.transform_pivot_point==d['set']:ts.transform_pivot_point=d['pivot']
        if 'target' in d and (s.cursor.location-d['target']).length<1e-5:s.cursor.location=d['cursor']
    except (KeyError,ReferenceError):pass
def selected(c):
    o=c.edit_object
    bm=bmesh.from_edit_mesh(o.data)
    return bm,[v for v in bm.verts if v.select and not v.hide]
def info(c,bm,vs):
    return (tuple(c.tool_settings.mesh_select_mode),len(bm.verts),tuple(v.index for v in vs))
def apply(p,c):
    if not editing(c):return
    o=c.edit_object;s=c.scene;ts=s.tool_settings
    bm,vs=selected(c)
    mode=p.position
    if not vs:release();return
    other=sys.modules.get('enable_axis_local')
    if other and getattr(other,'state',{}):
        if other.state.get('on'):return
        other.restore()
    if state and (state['object']!=o or state['scene']!=s):release()
    if not state:state.update(object=o,scene=s,pivot=ts.transform_pivot_point,cursor=s.cursor.location.copy())
    kind='CURSOR'
    if mode in {'MEDIAN_POINT','ACTIVE_ELEMENT','INDIVIDUAL_ORIGINS'}:kind=mode
    mat=o.matrix_world
    if mode in {'SELECTED','BOUNDS'}:
        coords=[v.co for v in (vs if mode=='SELECTED' else bm.verts)]
        point=Vector()
        for i,k in enumerate((p.x,p.z,p.y)):
            lo=min(v[i] for v in coords);hi=max(v[i] for v in coords)
            point[i]=(lo+hi)*.5+(hi-lo)*k*.005
        target=mat@point
    elif mode=='WORLD':target=Vector()
    elif mode=='POINTS':target=mat@(sum((v.co for v in bm.verts),Vector())/len(bm.verts))
    elif mode=='FREE':target=state['cursor'].copy()
    elif mode in {'OBJECT','ROOT','PARENT'}:
        ref=(p.reference or o) if mode=='OBJECT' else o
        if mode=='PARENT':ref=o.parent or o
        if mode=='ROOT':
            while ref.parent:ref=ref.parent
        target=ref.matrix_world.translation.copy()
    if kind=='CURSOR':
        s.cursor.location=target;state['target']=target.copy()
    elif 'target' in state:
        if (s.cursor.location-state.pop('target')).length<1e-5:s.cursor.location=state['cursor']
    ts.transform_pivot_point=kind
    state.update(set=kind,sig=info(c,bm,vs),center=mat@(sum((v.co for v in vs),Vector())/len(vs)))
    redraw(c)
def update(p,c):
    if not guard:apply(p,c)
def slider(k):
    return FloatProperty(name=k,subtype='PERCENTAGE',min=-100,max=100,precision=1,update=update)
class AXSO_PG(bpy.types.PropertyGroup):
    page:EnumProperty(items=[('AXIS','Axis',''),('SOFT','Soft Selection','')])
    position:EnumProperty(name="Position",items=[(k,v,'') for k,v in [('SELECTED','Selected'),('BOUNDS','Bounds'),('MEDIAN_POINT','Selected Points'),('POINTS','Points'),('OBJECT','Object'),('WORLD','World'),('ROOT','Root'),('PARENT','Parent'),('FREE','3D Cursor'),('ACTIVE_ELEMENT','Active Element'),('INDIVIDUAL_ORIGINS','Individual Origins')]],update=update)
    reference:PointerProperty(type=bpy.types.Object,name='Object',update=update)
    x:slider('X')
    y:slider('Y')
    z:slider('Z')
    retain:BoolProperty(name='Retain Changes',description='Follow translation of the same selection until selection changes')
class AXSO_OT_apply(bpy.types.Operator):
    bl_idname='axso.place'
    bl_label='Set Modeling Axis'
    reset:BoolProperty()
    def execute(self,c):
        global guard
        p=c.window_manager.axso
        if self.reset:
            release();guard=True
            try:p.position='SELECTED';p.x=p.y=p.z=0;p.reference=None;p.retain=False
            finally:guard=False
            redraw(c)
        elif editing(c) and selected(c)[1]:apply(p,c)
        else:self.report({'WARNING'},'Select mesh components first');return {'CANCELLED'}
        return {'FINISHED'}
def monitor():
    if state:
        try:
            c=bpy.context;s=c.scene
            if not editing(c) or s!=state['scene'] or c.edit_object!=state['object']:release()
            elif s.tool_settings.transform_pivot_point!=state['set'] or ('target' in state and (s.cursor.location-state['target']).length>1e-5):release()
            elif getattr(sys.modules.get('enable_axis_local'),'state',{}):release()
            elif not any(op.bl_idname.startswith('TRANSFORM_OT') for op in getattr(c.window,'modal_operators',[])):
                bm,vs=selected(c)
                if not vs or info(c,bm,vs)!=state['sig']:release()
                elif 'target' in state:
                    center=c.edit_object.matrix_world@(sum((v.co for v in vs),Vector())/len(vs))
                    if (center-state['center']).length>1e-6:
                        if c.window_manager.axso.retain:
                            state['target']+=center-state['center'];s.cursor.location=state['target'];state['center']=center
                        else:apply(c.window_manager.axso,c)
        except (ReferenceError,RuntimeError,AttributeError):release()
    return .22
last_draw=None
class AXSO_PT_panel(bpy.types.Panel):
    bl_idname='AXSO_PT_panel'
    bl_label=label
    bl_space_type='VIEW_3D'
    bl_region_type='WINDOW'
    @classmethod
    def poll(cls,c):return editing(c)
    def draw(self,c):
        global last_draw
        l=self.layout;l.ui_units_x=16
        p=c.window_manager.axso;ts=c.tool_settings
        l.label(text=label,icon='PREFERENCES')
        l.row(align=True).prop(p,'page',expand=True)
        if p.page=='AXIS':
            b=l.box();b.label(text='MODELING AXIS')
            b.prop(p,'position')
            b.prop(c.scene.transform_orientation_slots[0],'type',text='Orientation')
            b.prop(p,'retain')
            if p.position=='OBJECT':b.prop(p,'reference')
            if p.position in {'SELECTED','BOUNDS'}:
                col=b.column(align=True)
                for key in 'xyz':col.prop(p,key,slider=True)
            if getattr(sys.modules.get('enable_axis_local'),'state',{}).get('on'):b.label(text='Finish Enable Axis first',icon='INFO')
            row=b.row(align=True);row.operator('axso.place',text='Use Position');row.operator('axso.place',text='Restore Pivot').reset=True
            l.label(text='Temporary pivot active' if state else 'Pivot: '+ts.transform_pivot_point.replace('_',' ').title())
        else:
            b=l.box();b.label(text='SOFT SELECTION')
            b.prop(ts,'use_proportional_edit',text='Enable')
            b.prop(ts,'proportional_edit_falloff',text='Falloff')
            b.prop(ts,'proportional_size',text='Radius')
            b.prop(ts,'use_proportional_connected',text='Connected Only')
            row=b.row();row.enabled=not ts.use_proportional_connected
            row.prop(ts,'use_proportional_projected',text='Projected from View')
            b.label(text='Mouse wheel adjusts radius')
        last_draw=p.page
def art():
    def block(k,d):return struct.pack('>I',len(d))+k+d+struct.pack('>I',zlib.crc32(k+d))
    def px(x,y):
        r=math.hypot(x,y);a=math.atan2(y,x)
        on=25<=r<=30 or 6<=r<=(16 if math.cos(8*a)>.05 else 12)
        return bytes((202,205,209,255 if on else 0))
    raw=b''.join(b'\0'+b''.join(px(i-31.5,j-31.5) for i in range(64)) for j in range(64))
    with open(path,'wb') as f:f.write(b'\x89PNG\r\n\x1a\n'+block(b'IHDR',struct.pack('>IIBBBBB',64,64,8,6,0,0,0))+block(b'IDAT',zlib.compress(raw))+block(b'IEND',b''))
def attach():
    t=next((v for k,v in tuple(sys.modules.items()) if k.endswith('.blenda4d.toolcol')),None)
    if not t:return 2.
    m=sys.modules[t.__name__[:-7]+'modeltools']
    oi,od,ou=t._items,t._draw_icon,m.use
    def items(window=None):
        out=list(oi(window))
        if hooks and editing(bpy.context):
            entry=('axso','axso.panel','preferences',label)
            out.append(dict(entry=entry,tool=None,members=[entry],icon='axso_gear',label=label))
        return out
    def draw(name,x,y,size,alpha=1):
        if not hooks or name!='axso_gear':return od(name,x,y,size,alpha)
        t.strip._icon(path,round(x),round(y),max(8,round(size)),alpha)
    def use(c,e):
        if e[0]!='axso':return ou(c,e)
        if hooks and editing(c):bpy.ops.wm.call_panel(name='AXSO_PT_panel',keep_open=True)
        return False
    hooks.extend([(t,'_items',oi,items),(t,'_draw_icon',od,draw),(m,'use',ou,use)])
    for obj,k,old,new in hooks:setattr(obj,k,new)
    for w in bpy.context.window_manager.windows:t._redraw(w)
@persistent
def reset_state(_):release()
classes=(AXSO_PG,AXSO_OT_apply,AXSO_PT_panel)
def register():
    global folder,path
    folder=tempfile.TemporaryDirectory();path=os.path.join(folder.name,'gear.png');art()
    for cls in classes:bpy.utils.register_class(cls)
    bpy.types.WindowManager.axso=PointerProperty(type=AXSO_PG)
    bpy.app.handlers.load_pre.append(reset_state)
    bpy.app.timers.register(attach,first_interval=3.,persistent=True)
    bpy.app.timers.register(monitor,first_interval=.5,persistent=True)
def unregister():
    release()
    if reset_state in bpy.app.handlers.load_pre:bpy.app.handlers.load_pre.remove(reset_state)
    for fn in (monitor,attach):
        if bpy.app.timers.is_registered(fn):bpy.app.timers.unregister(fn)
    for obj,k,old,new in hooks:
        if getattr(obj,k)==new:setattr(obj,k,old)
    hooks.clear();folder.cleanup()
    del bpy.types.WindowManager.axso
    for cls in reversed(classes):bpy.utils.unregister_class(cls)
