# SPDX-License-Identifier: GPL-3.0-or-later
bl_info={"name":"Fit Circle | Blenda","author":"Studio","version":(1,0,0),"blender":(5,2,0),"category":"Mesh"}
import bpy,bmesh,sys,math,os,tempfile,struct,zlib
from mathutils import Vector
from math import sin,cos,tau
hooks=[]
def face(c):
    return c.mode=='EDIT_MESH'
def outlines(bm):
    todo={f for f in bm.faces if f.select and not f.hide}
    if not todo:raise ValueError("Select faces first")
    while todo:
        fs={todo.pop()}
        stack=list(fs)
        while stack:
            for edge in stack.pop().edges:
                for f in edge.link_faces:
                    if f in todo:
                        todo.remove(f);fs.add(f);stack.append(f)
        adj={}
        for f in fs:
            for e in f.edges:
                if sum(k in fs for k in e.link_faces)==1:
                    a,b=e.verts
                    adj.setdefault(a,[]).append(b);adj.setdefault(b,[]).append(a)
        if not adj or any(len(x)!=2 for x in adj.values()):raise ValueError("Select an open patch with one closed outline")
        ring=[next(iter(adj))]
        prev=None
        while True:
            v=ring[-1]
            nxt=next(k for k in adj[v] if k!=prev)
            if nxt==ring[0]:break
            ring.append(nxt);prev=v
        if len(ring)!=len(adj):raise ValueError("Holes are unsupported")
        yield ring

def loops(bm):
    mode=bpy.context.tool_settings.mesh_select_mode
    if mode[2] or any(f.select and not f.hide for f in bm.faces):
        yield from outlines(bm)
        return
    edges=[e for e in bm.edges if e.select and not e.hide]
    verts={v for v in bm.verts if v.select and not v.hide} if mode[0] else {v for e in edges for v in e.verts}
    if len(verts)<3:raise ValueError('Select at least three points or a closed edge loop')
    adj={v:[] for v in verts}
    for e in edges:
        a,b=e.verts
        if a in adj and b in adj:
            adj[a].append(b);adj[b].append(a)
    if not all(len(n)==2 for n in adj.values()):
        if not mode[0]:raise ValueError('Select a closed edge loop')
        import numpy as np
        vs=sorted(verts,key=lambda v:v.index)
        xyz=np.array([tuple(v.co) for v in vs])
        xyz-=xyz.mean(axis=0)
        _,sing,axes=np.linalg.svd(xyz,full_matrices=False)
        if sing[1]<1e-9:raise ValueError('Points are collinear')
        xy=xyz@axes[:2].T
        yield [vs[i] for i in np.argsort(np.arctan2(xy[:,1],xy[:,0]))]
        return
    while verts:
        start=verts.pop();ring=[start]
        while True:
            nxt=next((v for v in adj[ring[-1]] if v in verts),None)
            if nxt is None:break
            ring.append(nxt);verts.remove(nxt)
        yield ring

def islands(bm):
    for ring in loops(bm):
        p=[v.co.copy() for v in ring]
        center=sum(p,Vector())/len(p)
        d=[v-center for v in p]
        normal=sum((v.cross(d[(i+1)%len(d)]) for i,v in enumerate(d)),Vector()).normalized()
        if normal.length<.9:raise ValueError("No stable plane")
        u=max((v-normal*v.dot(normal) for v in d),key=lambda v:v.length).normalized()
        w=normal.cross(u)
        step=tau/len(ring)
        phase=sum(complex(v.dot(u),v.dot(w))*complex(cos(i*step),-sin(i*step)) for i,v in enumerate(d))
        angle=math.atan2(phase.imag,phase.real)
        radius=sum(math.hypot(v.dot(u),v.dot(w)) for v in d)/len(d)
        yield [v.index for v in ring],p,center,u,w,radius,angle,step

class FC_OT_drag(bpy.types.Operator):
    bl_idname='mesh.fc_blenda_drag'
    bl_label='Fit Circle'
    bl_options={'REGISTER','UNDO','BLOCKING'}
    scale:bpy.props.FloatProperty(name='Scale',default=1,min=.001,max=100)
    angle:bpy.props.FloatProperty(name='Angle',subtype='ANGLE')
    @classmethod
    def poll(cls,c):return face(c)
    def prepare(self,c):
        self.data=c.edit_object.data
        bm=bmesh.from_edit_mesh(self.data)
        bm.verts.index_update()
        self.count=len(bm.verts)
        self.parts=list(islands(bm))
        vs=[v for part in self.parts for v in part[0]]
        if len(set(vs))!=len(vs):raise ValueError("Patches must not share corners")
    def apply(self,restore=False):
        bm=bmesh.from_edit_mesh(self.data)
        if len(bm.verts)!=self.count:return
        bm.verts.ensure_lookup_table()
        for ring,p,o,u,w,r,a,s in self.parts:
            for i,v in enumerate(ring):
                t=a+s*i+self.angle
                bm.verts[v].co=p[i] if restore else o+(u*cos(t)+w*sin(t))*r*self.scale
        bm.normal_update()
        bmesh.update_edit_mesh(self.data,loop_triangles=True,destructive=False)
    def execute(self,c):
        try:self.prepare(c)
        except ValueError as e:self.report({'WARNING'},str(e));return {'CANCELLED'}
        self.apply();return {'FINISHED'}
    def invoke(self,c,e):
        try:self.prepare(c)
        except ValueError as err:self.report({'WARNING'},str(err));return {'CANCELLED'}
        self.scale=1;self.angle=0
        self.x=e.mouse_x;self.y=e.mouse_y;self.changed=False
        c.window_manager.modal_handler_add(self)
        return {'RUNNING_MODAL'}
    def cancel(self,c):
        if self.changed and self.data.is_editmode:self.apply(True)
        if c.area:c.area.header_text_set(None)
    def modal(self,c,e):
        if e.type in {'ESC','RIGHTMOUSE','WINDOW_DEACTIVATE'}:
            self.cancel(c);return {'CANCELLED'}
        if e.type=='LEFTMOUSE' and e.value=='RELEASE':
            c.area.header_text_set(None)
            return {'FINISHED'} if self.changed else {'CANCELLED'}
        if e.type=='MOUSEMOVE':
            dx=e.mouse_x-self.x
            if not self.changed and abs(dx)+abs(e.mouse_y-self.y)<3:return {'RUNNING_MODAL'}
            self.x=e.mouse_x;self.changed=True
            if e.shift:self.angle+=dx*.01
            else:self.scale*=math.exp(max(-5,min(5,dx*.004)))
            self.apply()
            c.area.header_text_set('Fit Circle    %.1f%%    %.1f deg    Shift: Rotate    Esc: Cancel'%(100*self.scale,math.degrees(self.angle)))
        return {'RUNNING_MODAL'}

class FC_tool(bpy.types.WorkSpaceTool):
    bl_space_type='VIEW_3D'
    bl_context_mode='EDIT_MESH'
    bl_idname='studio.fit_circle'
    bl_label='Fit Circle'
    bl_description='Drag to fit points, edge loops or face boundaries to a circle. Shift to rotate'
    bl_icon='ops.mesh.primitive_circle_add'
    bl_keymap=(('mesh.fc_blenda_drag',{'type':'LEFTMOUSE','value':'PRESS','any':True},None),)

def icon():
    def chunk(t,data):return struct.pack('>I',len(data))+t+data+struct.pack('>I',zlib.crc32(t+data))
    def pixel(x,y):
        x,y=abs(x-31.5),abs(y-31.5)
        return bytes((220,231,247,255 if math.hypot(x,y)<12 or (22<max(x,y)<28 and min(x,y)>9) else 0))
    raw=b''.join(b'\0'+b''.join(pixel(x,y) for x in range(64)) for y in range(64))
    with open(path,'wb') as f:f.write(b'\x89PNG\r\n\x1a\n'+chunk(b'IHDR',struct.pack('>IIBBBBB',64,64,8,6,0,0,0))+chunk(b'IDAT',zlib.compress(raw))+chunk(b'IEND',b''))
def attach():
    t=next((m for k,m in tuple(sys.modules.items()) if k.endswith('.blenda4d.toolcol')),None)
    if not t:return 2.
    oi,od=t._items,t._draw_icon
    def items(window=None):
        out=list(oi(window))
        if hooks and face(bpy.context):
            pos=next((i for i,it in enumerate(out) if it and it.get('label')=='Store Selection'),len(out))
            out.insert(pos,dict(label='Fit Circle',tool='studio.fit_circle',icon='fc_outline'))
        return out
    def draw(name,x,y,size,alpha=1):
        if name!='fc_outline' or not hooks:return od(name,x,y,size,alpha)
        t.strip._icon(path,round(x),round(y),max(8,round(size)),alpha)
    hooks.extend([(t,'_items',oi,items),(t,'_draw_icon',od,draw)])
    t._items,t._draw_icon=items,draw
    for w in bpy.context.window_manager.windows:t._redraw(w)
def register():
    global folder,path
    folder=tempfile.TemporaryDirectory()
    path=os.path.join(folder.name,'circle.png');icon()
    bpy.utils.register_class(FC_OT_drag)
    bpy.utils.register_tool(FC_tool,after={'builtin.to_sphere'})
    bpy.app.timers.register(attach,first_interval=2.,persistent=True)
def unregister():
    if bpy.app.timers.is_registered(attach):bpy.app.timers.unregister(attach)
    for o,k,old,new in hooks:
        if getattr(o,k)==new:setattr(o,k,old)
    hooks.clear()
    bpy.utils.unregister_tool(FC_tool)
    bpy.utils.unregister_class(FC_OT_drag)
    folder.cleanup()
