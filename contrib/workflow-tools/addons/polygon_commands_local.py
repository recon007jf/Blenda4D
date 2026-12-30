# SPDX-License-Identifier: GPL-3.0-or-later
bl_info={'name':'Polygon Commands | Blenda','version':(1,4,1),'blender':(5,2,0),'category':'Mesh'}
import bpy,bmesh,math
from mathutils import Vector
from mathutils.bvhtree import BVHTree
from bpy_extras import view3d_utils as view
from bpy.props import StringProperty,BoolProperty,FloatProperty,IntProperty
M=bpy.ops.mesh
def mesh(c):return bmesh.from_edit_mesh(c.edit_object.data)
def finish(c,b):
    b.normal_update()
    b.select_flush_mode()
    bmesh.update_edit_mesh(c.edit_object.data,loop_triangles=True,destructive=True)
    return {'FINISHED'}
def check(ok,msg):
    if not ok:raise ValueError(msg)
def rim(e):
    edges={e};stack=[e]
    while stack:
        for v in stack.pop().verts:
            near=[x for x in v.link_edges if x.is_boundary and not x.hide]
            check(len(near)==2,'Choose a simple closed boundary')
            for x in near:
                if x not in edges:edges.add(x);stack.append(x)
    return list(edges)
def cap(b,e):
    edges=rim(e)
    check(bmesh.ops.holes_fill(b,edges=edges,sides=0)['faces'],'No hole filled')
def point(b,f,pos):
    check(all((v.co-pos).length>1e-7 for v in f.verts),'Existing point')
    # Keep the new triangle fan inside the source face.
    check(all((l.link_loop_next.vert.co-l.vert.co).cross(pos-l.vert.co).dot(f.normal)>0 for l in f.loops),'Choose a point inside a convex face')
    selected=f.select
    v=bmesh.ops.poke(b,faces=[f])['verts'][0]
    v.co=pos
    if selected:
        for tri in v.link_faces:tri.select_set(True)
        b.faces.active=v.link_faces[0]
def pick(c,b,xy,hole,ctrl=False):
    r=c.region;rv=c.region_data;mat=c.edit_object.matrix_world;inv=mat.inverted()
    o=inv@view.region_2d_to_origin_3d(r,rv,xy)
    d=(inv.to_3x3()@view.region_2d_to_vector_3d(r,rv,xy)).normalized()
    b.faces.ensure_lookup_table();b.faces.index_update()
    hit,_,idx,_=BVHTree.FromBMesh(b).ray_cast(o,d)
    if hole:
        best=19;chosen=None
        for e in b.edges:
            if e.hide or not e.is_boundary:continue
            a,z=[view.location_3d_to_region_2d(r,rv,mat@v.co) for v in e.verts]
            if a is None or z is None:continue
            delta=z-a
            dist=(a+delta*max(0,min(1,(xy-a).dot(delta)/max(1e-12,delta.length_squared)))-xy).length
            if dist<best:best=dist;chosen=e
        check(chosen is not None,'Click directly on the open rim')
        cap(b,chosen)
    else:
        check(idx is not None and not b.faces[idx].hide,'Click a visible polygon')
        if ctrl:b.verts.new(hit)
        else:point(b,b.faces[idx],hit)
class PC_OT_pen(bpy.types.Operator):
    bl_idname='pc.polygon_pen'
    bl_label='Polygon Pen'
    bl_description='Click corners, then click the first corner or press Enter to make a face'
    bl_options={'UNDO','BLOCKING'}

    @classmethod
    def poll(cls,c):return c.mode=='EDIT_MESH' and c.area and c.area.type=='VIEW_3D' and c.region_data is not None

    def draw_preview(self):
        c=bpy.context
        if c.area!=self.area or c.region!=self.region or not self.path:return
        import gpu
        from gpu_extras.batch import batch_for_shader
        sh=gpu.shader.from_builtin('UNIFORM_COLOR')
        def draw(kind,pts,col):
            batch=batch_for_shader(sh,kind,{'pos':pts})
            sh.bind()
            sh.uniform_float('color',col)
            batch.draw(sh)
        line=self.path+[self.mouse]
        if len(self.path)>1:line.append(self.path[0])
        draw('LINE_STRIP',line,(1,.55,.035,1))
        for n,(x,y) in enumerate(self.path):
            s=5 if not n else 3
            a,b,d,e=(x-s,y-s),(x+s,y-s),(x+s,y+s),(x-s,y+s)
            draw('TRIS',[a,b,d,a,d,e],(.15,1,.5,1) if not n else (1,.65,.08,1))

    def invoke(self,c,e):
        self.ob=c.edit_object
        self.area=c.area
        self.region=c.region
        self.path=[]
        self.mouse=(e.mouse_region_x,e.mouse_region_y)
        self.handle=bpy.types.SpaceView3D.draw_handler_add(self.draw_preview,(),'WINDOW','POST_PIXEL')
        c.workspace.status_text_set('Polygon Pen  |  Click corners  |  Click start or Enter to close  |  Backspace: undo corner  |  Esc: cancel')
        c.window.cursor_modal_set('CROSSHAIR')
        c.window_manager.modal_handler_add(self)
        return {'RUNNING_MODAL'}

    def cancel(self,c):
        if self.handle:
            bpy.types.SpaceView3D.draw_handler_remove(self.handle,'WINDOW')
            self.handle=None
        c.window.cursor_modal_restore()
        c.workspace.status_text_set(None)
        if c.area:c.area.tag_redraw()

    def build(self,c):
        from mathutils.geometry import intersect_line_line_2d
        pts=[Vector(p) for p in self.path]
        n=len(pts)
        check(n>=3,'Choose at least three corners')
        for i in range(n):
            for j in range(i+1,n):
                check((pts[i]-pts[j]).length>2,'Duplicate corner')
                if j==i+1 or (not i and j==n-1):continue
                check(intersect_line_line_2d(pts[i],pts[(i+1)%n],pts[j],pts[(j+1)%n]) is None,'Crossed outline')
        signed=sum(p.x*q.y-p.y*q.x for p,q in zip(pts,pts[1:]+pts[:1]))
        check(abs(signed)>4,'Outline has no area')
        if signed<0:pts.reverse()
        b=mesh(c)
        world=self.ob.matrix_world
        inv=world.inverted()
        anchor=world@(b.faces.active.calc_center_median() if b.faces.active else Vector())
        coords=[inv@view.region_2d_to_location_3d(c.region,c.region_data,p,anchor) for p in pts]
        vs=[]
        try:
            for pos in coords:vs.append(b.verts.new(pos))
            face=b.faces.new(vs)
        except Exception:
            for v in vs:
                if v.is_valid:b.verts.remove(v)
            raise
        if not any(g.select for g in b.faces):
            face.select_set(True)
            b.faces.active=face
        return finish(c,b)

    def modal(self,c,e):
        if e.type in {'ESC','RIGHTMOUSE'} or c.edit_object!=self.ob or c.area!=self.area or c.mode!='EDIT_MESH':
            self.cancel(c)
            return {'CANCELLED'}
        self.mouse=(e.mouse_region_x,e.mouse_region_y)
        c.area.tag_redraw()
        if e.value!='PRESS':return {'RUNNING_MODAL'}
        if e.type=='BACK_SPACE':
            if self.path:self.path.pop()
            return {'RUNNING_MODAL'}
        if e.type=='LEFTMOUSE':
            if not (0<=self.mouse[0]<c.region.width and 0<=self.mouse[1]<c.region.height):return {'RUNNING_MODAL'}
            if not self.path or math.dist(self.path[0],self.mouse)>10:
                self.path.append(self.mouse)
                return {'RUNNING_MODAL'}
        elif e.type not in {'RET','NUMPAD_ENTER'}:return {'RUNNING_MODAL'}
        if len(self.path)<3:return {'RUNNING_MODAL'}
        try:
            return self.build(c)
        except Exception as ex:
            self.report({'WARNING'},str(ex))
            return {'CANCELLED'}
        finally:self.cancel(c)

class PC_OT_pick(bpy.types.Operator):
    bl_idname='pc.pick'
    bl_label='Pick mesh element'
    bl_options={'UNDO','BLOCKING'}
    hole:BoolProperty(default=False)
    def invoke(self,c,e):
        self.ob=c.edit_object;self.down=False
        c.workspace.status_text_set(('Click a boundary edge to fill one hole' if self.hole else 'Click or drag on a face to insert a point  |  Ctrl: loose point')+'  |  Esc: cancel')
        c.window.cursor_modal_set('CROSSHAIR');c.window_manager.modal_handler_add(self)
        return {'RUNNING_MODAL'}
    def cancel(self,c):
        c.workspace.status_text_set(None);c.window.cursor_modal_restore()
    def modal(self,c,e):
        if e.type in {'ESC','RIGHTMOUSE'} or c.edit_object!=self.ob:
            self.cancel(c);return {'CANCELLED'}
        if e.type in {'MIDDLEMOUSE','WHEELUPMOUSE','WHEELDOWNMOUSE'}:return {'PASS_THROUGH'}
        if e.type=='LEFTMOUSE' and e.value=='PRESS':self.down=True
        if e.type!='LEFTMOUSE' or e.value!='RELEASE' or not self.down:return {'RUNNING_MODAL'}
        self.cancel(c)
        try:
            b=mesh(c);pick(c,b,Vector((e.mouse_region_x,e.mouse_region_y)),self.hole,e.ctrl)
            return finish(c,b)
        except (ValueError,RuntimeError) as ex:self.report({'WARNING'},str(ex));return {'CANCELLED'}
def order(b,f):
    loops=list(f.loops);verts=[l.vert for l in loops]
    saved=f.copy(verts=True,edges=True)
    old=list(saved.verts)
    b.faces.remove(f)
    g=b.faces.new(verts[1:]+verts[:1],saved)
    for l,src in zip(g.loops,list(saved.loops)[1:]+list(saved.loops)[:1]):l.copy_from(src)
    g.select_set(True)
    bmesh.ops.delete(b,geom=old,context='VERTS')
def boundary(fs):
    return list({e for f in fs for e in f.edges if sum(g in fs for g in e.link_faces)==1})
def stitch_drag(c,start,end,mid,bridge):
    b=mesh(c)
    fs={f for f in b.faces if f.select and not f.hide}
    es=boundary(fs)
    mat=c.edit_object.matrix_world
    def nearest(pt):
        best=24;hit=None
        for e in es:
            a,z=[view.location_3d_to_region_2d(c.region,c.region_data,mat@v.co) for v in e.verts]
            if a is None or z is None:continue
            d=z-a
            t=max(0,min(1,(pt-a).dot(d)/max(d.length_squared,1e-9)))
            dist=(a+t*d-pt).length+abs(t-.5)*2
            if dist<best:best=dist;hit=e
        check(hit is not None,'Drag between selected boundary edges')
        return hit
    src,dst=nearest(Vector(start)),nearest(Vector(end))
    check(src!=dst,'Choose two distinct edges')
    if bridge:
        check(src.is_boundary and dst.is_boundary and dst not in rim(src),'Choose two separate open borders')
        loop=src.link_loops[0]
        u,v=loop.vert,loop.link_loop_next.vert
        x,y=dst.verts
        project=lambda w:view.location_3d_to_region_2d(c.region,c.region_data,mat@w.co)
        a,d,h,k=map(project,(u,v,x,y))
        if (a-h).length+(d-k).length>(a-k).length+(d-h).length:
            x,y=y,x
            h,k=k,h
        from mathutils.geometry import intersect_line_line_2d
        check(intersect_line_line_2d(a,h,d,k) is None and intersect_line_line_2d(a,d,h,k) is None,'Choose facing edges')
        check((u.co-v.co).cross(x.co-v.co).length_squared>1e-20 and (x.co-y.co).cross(v.co-y.co).length_squared>1e-20,'Degenerate bridge')
        face=b.faces.new((v,u,x,y))
        for f in fs:f.select_set(False)
        face.select_set(True)
        b.faces.active=face
        return finish(c,b)
    pairs={}
    if all(e.is_boundary for e in es) and dst not in rim(src):
        def ordered(e):
            edges=set(rim(e))
            vs=list(e.verts)
            edges.remove(e)
            while len(edges)>1:
                edge=next(x for x in vs[-1].link_edges if x in edges)
                edges.remove(edge)
                vs.append(edge.other_vert(vs[-1]))
            return vs
        a,z=ordered(src),ordered(dst)
        check(len(a)==len(z) and len(es)==2*len(a),'Select two equal free rims')

        if (a[0].co-z[0].co).length+(a[1].co-z[1].co).length>(a[0].co-z[1].co).length+(a[1].co-z[0].co).length:
            z=z[1::-1]+z[:1:-1]
        pairs=dict(zip(a,z))
    else:

        check(all(len(f.verts)==4 for f in fs),'Select a single strip of quads')
        first=next(f for f in src.link_faces if f in fs)
        pending=[(first,set(src.verts))]
        visited=set()
        while pending:
            f,row=pending.pop()
            if f in visited:continue
            visited.add(f)
            for e in f.edges:
                u,v=e.verts
                if (u in row)==(v in row):continue
                if v in row:u,v=v,u
                check(pairs.setdefault(u,v)==v,'Inconsistent strip')
                for g in e.link_faces:
                    if g in fs and g not in visited:
                        w=next(x.other_vert(u) for x in g.edges if x!=e and u in x.verts[:])
                        pending.append((g,{u,w}))
        check(visited==fs and set(dst.verts)<=set(pairs.values()),'Drag across opposite sides of a one-quad-wide strip')
    check(len(set(pairs.values()))==len(pairs) and not set(pairs).intersection(pairs.values()),'Ambiguous seam')
    check(all(not any(f.hide for f in v.link_faces) for v in pairs),'Reveal hidden faces first')
    before=len(b.verts)
    if mid:
        for u,v in pairs.items():v.co=(u.co+v.co)*.5
    bmesh.ops.weld_verts(b,targetmap=pairs)
    result=finish(c,b)
    return result,before,len(b.verts)

class PC_OT_stitch(bpy.types.Operator):
    bl_idname='pc.stitch'
    bl_label='Stitch and Sew'
    bl_description='Drag across a quad strip to weld to the destination. Ctrl: midpoint. Shift: bridge two edges'
    bl_options={'UNDO','BLOCKING'}
    def preview(self):
        PC_OT_pen.draw_preview(self)
    def invoke(self,c,e):
        if c.mode!='EDIT_MESH' or not c.region_data:return {'CANCELLED'}
        self.ob=c.edit_object
        self.area=c.area
        self.region=c.region
        self.path=[]
        self.handle=bpy.types.SpaceView3D.draw_handler_add(self.preview,(),'WINDOW','POST_PIXEL')
        c.workspace.status_text_set('Stitch and Sew | Drag source edge to target | Ctrl: midpoint | Shift: bridge two edges | Esc: cancel')
        c.window.cursor_modal_set('CROSSHAIR')
        c.window_manager.modal_handler_add(self)
        return {'RUNNING_MODAL'}
    def cancel(self,c):
        PC_OT_pen.cancel(self,c)
    def modal(self,c,e):
        if e.type in {'ESC','RIGHTMOUSE','WINDOW_DEACTIVATE'} or c.edit_object!=self.ob or c.area!=self.area or c.mode!='EDIT_MESH':
            self.cancel(c)
            return {'CANCELLED'}
        self.mouse=(e.mouse_region_x,e.mouse_region_y)
        if e.type=='LEFTMOUSE':
            if e.value=='PRESS':self.path=[self.mouse]
            elif e.value=='RELEASE' and self.path:
                self.cancel(c)
                try:
                    outcome=stitch_drag(c,self.path[0],self.mouse,e.ctrl,e.shift)
                    if isinstance(outcome,tuple):
                        result,n,m=outcome
                        self.report({'INFO'},f'Stitch and Sew: {n} to {m} vertices')
                        return result
                    return outcome
                except ValueError as err:
                    self.report({'WARNING'},str(err))
                    return {'CANCELLED'}
        c.area.tag_redraw()
        return {'RUNNING_MODAL'}

def sew(b,fs):
    es=boundary(fs)
    check(es and all(e.is_boundary for e in es),'Select two open faces or patches with free rims')
    a=rim(es[0]);other=set(es)-set(a)
    check(other and len(a)==len(other) and set(rim(next(iter(other))))==other,'Choose two equal boundary loops')
    bmesh.ops.bridge_loops(b,edges=es,use_merge=True,merge_factor=.5)
def align_selection(b,fs):
    # Adjacent faces must traverse their common edge in opposite directions.
    left=set(fs)
    reverse=[]
    while left:
        seed=left.pop()
        todo=[seed]
        flags={seed:False}
        while todo:
            f=todo.pop()
            for loop in f.loops:
                if not loop.edge.is_manifold:continue
                other=loop.link_loop_radial_next
                g=other.face
                if g not in fs:continue
                flag=flags[f] ^ (other.vert==loop.vert)
                if g in flags:
                    check(flags[g]==flag,'Cannot consistently orient this selection')
                else:
                    flags[g]=flag
                    left.remove(g)
                    todo.append(g)
        count=sum(flags.values())
        invert=count*2>len(flags)
        if count*2==len(flags):
            ref=b.faces.active if b.faces.active in flags else min(flags,key=lambda f:f.index)
            invert=flags[ref]
        reverse.extend(f for f in flags if flags[f]!=invert)
    if reverse:bmesh.ops.reverse_faces(b,faces=reverse)

def run(c,k,o):
    b=mesh(c);fs={f for f in b.faces if f.select and not f.hide}
    check(fs,'Select polygons first')
    if k=='Split':
        check(len(c.objects_in_mode)==1,'Edit one mesh at a time')
        if o.copy_faces:M.duplicate()
        return M.separate(type='SELECTED')
    if k=='Disconnect':
        if o.groups:return M.split()
        bmesh.ops.split_edges(b,edges=list({e for f in fs for e in f.edges}))
    elif k=='Subdivide':return M.subdivide(number_cuts=(2**o.levels)-1,smoothness=o.smooth)
    elif k=='Poke Polygons':return M.poke(offset=o.offset,use_relative_offset=o.relative_offset)
    elif k=='Optimize':return M.remove_doubles(threshold=o.distance)
    elif k=='Align Normals':
        if o.recalculate:return M.normals_make_consistent(inside=o.inside)
        align_selection(b,fs)
    elif k=='Reverse Normals':return M.flip_normals(only_clnors=o.custom_only)
    elif k=='Thicken':
        check(abs(o.depth)>1e-8,'Choose a nonzero thickness')
        return M.solidify(thickness=-o.depth)
    elif k=='Stitch and Sew':sew(b,fs)
    elif k=='Smooth Edges':
        edges=boundary(fs);vs={v for e in edges for v in e.verts}
        check(vs,'Select an open polygon region')
        for _ in range(o.iterations):
            coords={}
            for v in vs:
                adj=[e.other_vert(v).co for e in v.link_edges if e in edges]
                if len(adj)==2:coords[v]=v.co.lerp((adj[0]+adj[1])*.5,o.amount)
            for v,co in coords.items():v.co=co
    elif k=='Flatten':
        vs=list({v for f in fs for v in f.verts})
        center=sum((v.co for v in vs),Vector())/len(vs)
        n=sum((f.normal*f.calc_area() for f in fs),Vector()).normalized()
        check(n.length>.5,'Select faces with a shared direction')
        for v in vs:v.co-=n*(v.co-center).dot(n)
    elif k=='Change Point Order':
        for f in fs:order(b,f)
    elif k in {'Untriangulate','Untriangulate to N-gons'}:
        tris=[f for f in fs if len(f.verts)==3]
        check(tris,'Select adjacent triangles first')
        before=len(b.faces)
        untouched=set(b.faces)-fs
        if k=='Untriangulate' and not o.create_ngon:
            bmesh.ops.join_triangles(b,faces=tris,angle_face_threshold=o.flat_angle,
                angle_shape_threshold=math.pi,cmp_uvs=o.keep_uv,cmp_seam=o.keep_uv,
                cmp_sharp=o.keep_sharp,cmp_materials=o.keep_material)
        else:
            faces=set(tris)
            uv=b.loops.layers.uv.active if o.keep_uv else None
            edges=[]
            for e in {edge for f in tris for edge in f.edges}:
                if not e.is_manifold or not e.is_contiguous or e.hide:continue
                a,d=e.link_faces
                if a not in faces or d not in faces:continue
                if o.keep_material and a.material_index!=d.material_index:continue
                if o.keep_sharp and not e.smooth:continue
                if o.keep_uv and e.seam:continue
                if uv:
                    x,y=e.link_loops
                    if (x[uv].uv-y.link_loop_next[uv].uv).length>1e-6 or (y[uv].uv-x.link_loop_next[uv].uv).length>1e-6:continue
                if e.calc_face_angle(math.pi)<=o.flat_angle+1e-7:edges.append(e)
            check(edges,'No eligible shared edges. Check angle and boundaries')
            bmesh.ops.dissolve_edges(b,edges=edges,use_verts=False,use_face_split=False)
        check(len(b.faces)<before,'No triangles joined. Check angle and boundaries')
        result=[face for face in b.faces if face not in untouched and not face.hide]
        for face in result:face.select_set(True)
        if result:b.faces.active=result[0]
        o.report({'INFO'},f'Untriangulate: {before-len(b.faces)} fewer faces')
    elif k in {'Remove N-gons','Retriangulate N-gons'}:
        ng=[f for f in fs if len(f.verts)>4]
        check(ng,'Select at least one N-gon')
        if k=='Remove N-gons':
            unaffected=set(b.faces)-set(ng)
            for f in ng:
                ret=bmesh.ops.triangulate(b,faces=[f],ngon_method='BEAUTY')
                tris=set(ret['faces'])
                if f.is_valid:tris.add(f)
                if len(tris)>1:bmesh.ops.join_triangles(b,faces=list(tris),angle_face_threshold=math.pi,angle_shape_threshold=math.pi)
            for g in b.faces:
                if g not in unaffected:g.select_set(True)
        else:
            b.normal_update()
            bmesh.update_edit_mesh(c.edit_object.data,loop_triangles=True,destructive=False)
            target=set(ng)
            actual=sum(1 for tri in b.calc_loop_triangles() if tri[0].face in target)
            check(actual==sum(len(f.verts)-2 for f in ng),'Unexpected internal triangle count')
            o.report({'INFO'},f'{len(ng)} N-gons, {actual} internal triangles')
            return {'FINISHED'}
    else:raise ValueError(k)
    return finish(c,b)

opts={'Split':['copy_faces'],'Disconnect':['groups'],'Subdivide':['levels','smooth'],'Poke Polygons':['offset','relative_offset'],'Optimize':['distance'],'Align Normals':['inside'],'Reverse Normals':['custom_only'],'Smooth Edges':['iterations','amount'],'Thicken':['depth']}
opts['Untriangulate']=['create_ngon','flat_angle','keep_uv','keep_sharp','keep_material']
opts['Align Normals']=['recalculate','inside']
cache={}
class PC_OT_run(bpy.types.Operator):
    bl_idname='pc.action'
    bl_label='Polygon Commands'
    bl_options={'REGISTER','UNDO'}
    command:StringProperty(options={'SKIP_SAVE'})
    gear:BoolProperty(default=False,options={'SKIP_SAVE'})
    create_ngon:BoolProperty(name='Create N-gon',default=False)
    flat_angle:FloatProperty(name='Flatness Angle',subtype='ANGLE',default=math.radians(.1),min=0,max=math.pi)
    keep_uv:BoolProperty(name='Keep UV Boundary',default=True)
    keep_sharp:BoolProperty(name='Keep Sharp Edges',default=True)
    keep_material:BoolProperty(name='Keep Material Boundaries',default=True)
    copy_faces:BoolProperty(name='Keep original faces',default=True)
    groups:BoolProperty(name='Preserve Groups',default=True)
    levels:IntProperty(name='Subdivisions',min=1,max=5,default=1)
    smooth:FloatProperty(name='Smoothness',min=0,max=1)
    offset:FloatProperty(name='Offset',subtype='DISTANCE')
    relative_offset:BoolProperty(name='Relative Offset')
    distance:FloatProperty(name='Merge Distance',subtype='DISTANCE',min=0,default=.0001,precision=5)
    recalculate:BoolProperty(name='Recalculate instead of majority',default=False)
    inside:BoolProperty(name='Inside')
    custom_only:BoolProperty(name='Custom Normals Only')
    depth:FloatProperty(name='Thickness',default=.1,subtype='DISTANCE')
    iterations:IntProperty(name='Iterations',default=20,min=1,max=100)
    amount:FloatProperty(name='Strength',min=0,max=.99,default=.1)
    @classmethod
    def description(cls,c,p):
        return ('Settings: ' if p.gear else '')+{'Split':'Copy faces into a new object (default)','Disconnect':'Detach faces inside this mesh','Stitch and Sew':'Merge two equal free rims at their midpoint','Retriangulate N-gons':'Refresh Blender internal loop triangles without inserting edges','Optimize':'Merge selected vertices by distance'}.get(p.command,p.command)
    def draw(self,c):
        for key in opts.get(self.command,[]):
            if key!='inside' or self.recalculate:self.layout.prop(self,key)
    def invoke(self,c,e):
        for k,v in cache.get(self.command,{}).items():setattr(self,k,v)
        if self.gear or e.shift or self.command in {'Smooth Edges','Thicken'}:return c.window_manager.invoke_props_dialog(self,width=300,title=self.command)
        return self.execute(c)
    def execute(self,c):
        try:
            result=run(c,self.command,self)
            if 'FINISHED' in result:cache[self.command]={k:getattr(self,k) for k in opts.get(self.command,[])}
            return result
        except (ValueError,RuntimeError) as ex:self.report({'WARNING'},str(ex));return {'CANCELLED'}
def op(l,name,icon='NONE',gear=False):
    a=l.operator('pc.action',text=name,icon=icon);a.command=name;a.gear=False
class PC_MT_options(bpy.types.Menu):
    bl_label='Command Settings'
    def draw(self,c):
        self.layout.operator_context='INVOKE_REGION_WIN'
        self.layout.operator('pc.action',text='Stitch Equal Rims at Midpoint',icon='LINKED').command='Stitch and Sew'
        for k in opts:
            a=self.layout.operator('pc.action',text=k+'...',icon='PREFERENCES')
            a.command=k;a.gear=True
class PC_MT_more(bpy.types.Menu):
    bl_label='Selection and Display'
    def draw(self,c):
        self.layout.operator_context='INVOKE_REGION_WIN'
        self.layout.operator('wm.tool_set_by_id',text='Poly Build',icon='GREASEPENCIL').name='builtin.poly_build'
        vm._draw(self.layout,[i for i in vm.POLYGONS if i and i[0] in {'Matrix Extrude','Smooth Shift','Shade Smooth','Shade Flat'}]+[vm.C('Split Edges','mesh.edge_split','MOD_EDGESPLIT',type='EDGE')]+vm.MESH_TAIL)
class PC_MT_ng(bpy.types.Menu):
    bl_label='N-gons'
    def draw(self,c):
        op(self.layout,'Remove N-gons','MOD_TRIANGULATE')
        op(self.layout,'Retriangulate N-gons','FILE_REFRESH')
        self.layout.operator('pc.action',text='Untriangulate to N-gons',icon='MESH_GRID').command='Untriangulate to N-gons'
def draw(l):
    global drawn
    drawn=False
    l.operator_context='INVOKE_REGION_WIN'
    def section(n):
        l.separator();l.label(text=n)
    def tool(n,i,ic):l.operator('wm.tool_set_by_id',text=n,icon=ic).name='builtin.'+i
    section('ADD')
    l.operator('pc.polygon_pen',text='Polygon Pen',icon='GREASEPENCIL')
    l.operator('pc.pick',text='Create Point',icon='ADD').hole=False
    l.operator('pc.pick',text='Close Polygon Hole',icon='SNAP_FACE').hole=True
    l.operator('mesh.bevel',text='Bevel',icon='MOD_BEVEL').affect='EDGES'
    l.operator('view3d.edit_mesh_extrude_move_normal',text='Extrude',icon='MOD_SOLIDIFY')
    op(l,'Thicken','MOD_SOLIDIFY');l.operator('mesh.inset',text='Inset',icon='FULLSCREEN_ENTER')
    l.operator('mesh.bridge_edge_loops',text='Bridge',icon='LINKED')
    op(l,'Subdivide','MOD_SUBSURF',True);op(l,'Poke Polygons','MESH_ICOSPHERE',True)
    section('REMOVE')
    l.operator('mesh.merge',text='Weld',icon='AUTOMERGE_ON').type='CENTER'
    l.operator('pc.stitch',text='Stitch and Sew',icon='LINKED')
    l.operator('mesh.dissolve_faces',text='Melt',icon='MESH_PLANE').use_verts=False
    l.operator('mesh.dissolve_mode',text='Dissolve',icon='X')
    op(l,'Optimize','AUTOMERGE_OFF',True)
    section('CLONE')
    op(l,'Split','DUPLICATE',True);op(l,'Disconnect','UNLINKED',True)
    section('CUT')
    tool('Knife','knife','MOD_EDGESPLIT');tool('Loop Cut','loop_cut','MOD_MULTIRES')
    l.operator('mesh.quads_convert_to_tris',text='Triangulate',icon='MOD_TRIANGULATE')
    op(l,'Untriangulate','MESH_GRID')
    section('MOVE')
    op(l,'Smooth Edges','MOD_SMOOTH');op(l,'Flatten','MESH_PLANE');op(l,'Change Point Order','FILE_REFRESH')
    l.menu('PC_MT_ng')
    l.separator()
    op(l,'Align Normals','NORMALS_FACE',True);op(l,'Reverse Normals','NORMALS_FACE',True)
    l.menu('PC_MT_options',icon='PREFERENCES')
    drawn=True
drawn=False
class PC_MT_faces(bpy.types.Menu):
    bl_label='Polygon Commands'
    def draw(self,c):draw(self.layout)
def active(c):return c.mode=='EDIT_MESH' and c.tool_settings.mesh_select_mode[2]
def top(self,c):
    if active(c) and sum(c.tool_settings.mesh_select_mode)==1 and c.edit_object.data.total_face_sel:self.layout.menu('PC_MT_faces',icon='FACESEL');self.layout.separator()
def controls(s):
    return s.bezier_points if s.type=='BEZIER' else s.points

class PC_OT_spline_weld(bpy.types.Operator):
    bl_idname='pc.spline_weld'
    bl_label='Weld'
    bl_description='Merge two neighboring spline points at their midpoint, or weld open ends'
    bl_options={'REGISTER','UNDO'}
    @classmethod
    def poll(cls,c):
        return c.mode=='EDIT_CURVE'
    def execute(self,c):
        def cancel(msg):
            self.report({'WARNING'},msg)
            return {'CANCELLED'}
        if len(c.objects_in_mode_unique_data)!=1:
            return cancel('Edit one curve object at a time')
        curve=c.edit_object.data
        ss=curve.splines
        def selected():
            return [(k,i) for k,s in enumerate(ss) for i,p in enumerate(controls(s))
                    if not p.hide and (p.select_control_point if s.type=='BEZIER' else p.select)]
        def count():
            return sum(len(controls(s)) for s in ss)
        before=count()
        pair=selected()
        if len(pair)!=2:
            return cancel('Select exactly two control points')
        (k,i),(l,j)=pair
        if curve.shape_keys:
            return cancel('Welding curves with shape keys is not supported')
        if k!=l:
            if ss[k].type!=ss[l].type or any(ss[a].use_cyclic_u or b not in (0,len(controls(ss[a]))-1) for a,b in pair):
                return cancel('Select two open ends of the same spline type')
            if any(p.hide or ((p.select_left_handle or p.select_right_handle) and not p.select_control_point)
                   for s in ss for p in controls(s) if s.type=='BEZIER'):
                return cancel('Reveal points and deselect isolated handles before joining')
            if 'FINISHED' not in bpy.ops.curve.make_segment():
                return cancel('Cannot join these ends')
            pair=selected()
            if len(pair)!=2 or pair[0][0]!=pair[1][0] or pair[1][1]!=pair[0][1]+1:
                self.report({'WARNING'},'Ends joined only. Undo to restore the two splines')
                return {'FINISHED'}
            (k,i),(l,j)=pair
        s=ss[k]
        pts=controls(s)
        n=len(pts)
        seam=i==0 and j==n-1 and n>2
        if j!=i+1 and not seam:
            return cancel('Select neighboring points or both ends of an open spline')
        bez=s.type=='BEZIER'
        a,b=pts[i],pts[j]
        center=(a.co.copy()+b.co.copy())*.5
        radius=(a.radius+b.radius)*.5
        tilt=(a.tilt+b.tilt)*.5
        if bez:
            left,right=(b,a) if seam else (a,b)
            hl=left.handle_left-left.co
            hr=right.handle_right-right.co
            lt,rt=left.handle_left_type,right.handle_right_type
        bpy.ops.curve.select_all(action='DESELECT')
        b=controls(ss[k])[j]
        if bez:b.select_control_point=b.select_left_handle=b.select_right_handle=True
        else:b.select=True
        if 'FINISHED' not in bpy.ops.curve.delete(type='VERT'):
            return cancel('Could not remove the redundant point')
        if count()!=before-1 or k>=len(ss) or len(controls(ss[k]))!=n-1:
            self.report({'WARNING'},'Unexpected curve topology. Undo to restore')
            return {'FINISHED'}
        s=ss[k]
        if seam:s.use_cyclic_u=True
        if n==2:s.use_cyclic_u=False
        p=controls(s)[i]
        p.co=center
        p.radius=radius
        p.tilt=tilt
        if bez:
            p.handle_left_type=p.handle_right_type='FREE'
            p.handle_left=center+hl
            p.handle_right=center+hr
            p.handle_left_type=lt
            p.handle_right_type=rt
            p.select_control_point=p.select_left_handle=p.select_right_handle=True
        else:p.select=True
        curve.update_tag()
        self.report({'INFO'},f'Weld: {before} -> {count()} control points')
        return {'FINISHED'}

def context(self,c):
    if c.mode=='EDIT_CURVE':
        self.layout.operator('pc.spline_weld',text='Weld',icon='AUTOMERGE_ON')
        self.layout.separator()
        return original(self,c)
    if not active(c) or sum(c.tool_settings.mesh_select_mode)!=1:return original(self,c)
    if not c.edit_object.data.total_face_sel:
        self.layout.operator_context='INVOKE_REGION_WIN'
        self.layout.operator('pc.pick',text='Close Polygon Hole',icon='SNAP_FACE').hole=True
        self.layout.operator('pc.pick',text='Create Point',icon='ADD').hole=False
        return original(self,c)
    draw(self.layout)
    self.layout.separator()
    self.layout.menu('PC_MT_more',icon='RESTRICT_SELECT_OFF')
    self.layout.operator('mesh.delete',text='Delete',icon='TRASH').type='FACE'
classes=[PC_OT_stitch,PC_OT_spline_weld,PC_OT_pen,PC_OT_pick,PC_OT_run,PC_MT_ng,PC_MT_options,PC_MT_more,PC_MT_faces]
vm=None
def attach():
    global vm,original,bar
    bar=getattr(bpy.types,'BLENDA4D_MT_main_mesh',None)
    m=next((v for k,v in tuple(__import__('sys').modules.items()) if k.endswith('.blenda4d.view_menu')),None)
    if not bar or not m:return 1.
    vm=m;original=m.BLENDA4D_MT_view_context.draw
    m.BLENDA4D_MT_view_context.draw=context
    bar.prepend(top)
def register():
    for cls in classes:bpy.utils.register_class(cls)
    bpy.app.timers.register(attach,first_interval=1.,persistent=True)
def unregister():
    global vm
    if bpy.app.timers.is_registered(attach):bpy.app.timers.unregister(attach)
    if vm:
        bar.remove(top)
        if vm.BLENDA4D_MT_view_context.draw==context:vm.BLENDA4D_MT_view_context.draw=original
        vm=None
    for cls in reversed(classes):bpy.utils.unregister_class(cls)









