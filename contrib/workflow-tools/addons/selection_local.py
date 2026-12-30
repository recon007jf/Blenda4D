# SPDX-License-Identifier: GPL-3.0-or-later
bl_info={'name':'Store Selection for Blenda 4D','version':(1,0,0),'blender':(5,2,0),'category':'Mesh'}
import time
import bpy,bmesh,sys,importlib
import os,tempfile,struct,zlib,bpy.utils.previews
pics=None
def picture(kind):
    def pixel(x,y):
        if kind=='POINT_SEL':return any((x-a)**2+(y-b)**2<.15**2 for a,b in ((.5,.24),(.25,.69),(.75,.69)))
        if kind=='store':
            if .86<y<.93 and .1<x<.9:return 2
            return ((.1<x<.9 and (.08<y<.15 or .73<y<.8) and x%.2<.11) or ((.08<x<.15 or .85<x<.92) and y<.8 and y%.2<.11) or (.46<x<.54 and .22<y<.62) or (.45<y<.68 and abs(x-.5)<.68-y and abs(x-.5)>.56-y))
        d=.53*(y-.075)-abs(x-.5)
        return d>=0 and y<.85 and (kind=='POLY_SEL' or d<.085 or y>.777)
    def chunk(t,data):
        return struct.pack('>I',len(data))+t+data+struct.pack('>I',zlib.crc32(t+data))
    data=bytearray()
    for y in range(64):
        data.append(0)
        for x in range(64):
            v=pixel((x+.5)/64,(y+.5)/64)
            data.extend((244,163,64,255) if v==2 else (211,214,220,255 if v else 0))
    return b'\x89PNG\r\n\x1a\n'+chunk(b'IHDR',struct.pack('>IIBBBBB',64,64,8,6,0,0,0))+chunk(b'IDAT',zlib.compress(data))+chunk(b'IEND',b'')
def load_icons():
    global pics,folder
    folder=tempfile.TemporaryDirectory(prefix='selection_icons_')
    pics=bpy.utils.previews.new()
    for k in ('POINT_SEL','EDGE_SEL','POLY_SEL','store'):
        path=os.path.join(folder.name,k+'.png')
        with open(path,'wb') as stream:stream.write(picture(k))
        if k!='store':pics.load(k,path,'IMAGE',force_reload=True)
hooks=[]
def mod(k):
    base=next(s.rsplit('.',1)[0] for s in tuple(sys.modules) if s.endswith('.blenda4d.toolcol'))
    return importlib.import_module(base+'.'+k)
def kind(c):
    return next(k for k,i in mod('field_tags').SEL_OF_MODE if c.tool_settings.mesh_select_mode[i])
def refresh(c):
    mod('managers').tags_changed()
    for a in c.screen.areas:a.tag_redraw()
class SS_OT_action(bpy.types.Operator):
    bl_idname='ssel.action'
    bl_label='Store Selection'
    bl_options={'UNDO'}
    action:bpy.props.StringProperty(default='New')
    key:bpy.props.StringProperty()
    obj:bpy.props.StringProperty()
    @classmethod
    def poll(cls,c):return c.mode=='EDIT_MESH'
    def invoke(self,c,event):
        if event.shift and self.action=='New':self.action='Update'
        return self.execute(c)
    def execute(self,c):
        f=mod('field_tags')
        wm=c.window_manager
        if self.action=='New':
            prev=wm.b4d_am_subject
            wm.b4d_am_subject=''
            result=bpy.ops.blenda4d.store_selection('EXEC_DEFAULT',False)
            if 'FINISHED' not in result:wm.b4d_am_subject=prev
            return result
        name,key=self.obj,self.key
        if not key:
            subject=wm.b4d_am_subject
            if subject.startswith('OTAG:'):name,_,key=subject[5:].rpartition(':')
        ob=bpy.data.objects.get(name)
        t=f.entry(ob,key)[1] if ob and ob.mode=='EDIT' and ob.type=='MESH' else None
        if not t or t.kind not in f.DOMAIN or f.using(t) or t.kind!=kind(c):
            self.report({'WARNING'},'Select a stored tag matching the active component mode')
            return {'CANCELLED'}
        if self.action=='Update':
            attr=ob.data.attributes.get(t.name)
            if attr and (attr.domain!=f.DOMAIN[t.kind] or attr.data_type!='BOOLEAN'):
                self.report({'WARNING'},'Attribute name already used')
                return {'CANCELLED'}
            f.store(ob,t)
            f._touch(ob)
        else:
            bm=bmesh.from_edit_mesh(ob.data)
            seq=f._bm_seq(bm,f.DOMAIN[t.kind])
            layer=seq.layers.bool.get(t.name)
            if layer is None:return {'CANCELLED'}
            for e in seq:
                if self.action=='Show All':e.hide_set(False)
                elif self.action=='Solo':e.hide_set(not e[layer])
                elif e[layer]:e.hide_set(self.action=='Hide')
            bm.select_flush_mode()
            bmesh.update_edit_mesh(ob.data,loop_triangles=False,destructive=False)
        refresh(c)
        return {'FINISHED'}
def integrate():
    try:t,m,f=map(mod,('toolcol','modeltools','field_tags'))
    except StopIteration:return 1.
    om=mod('om_menu')
    managers=mod('managers')
    pick=mod('tag_pages').BLENDA4D_OT_om_tag_pick
    sel=f.BLENDA4D_OT_ftag_select
    rename=managers.BLENDA4D_OT_om_rename
    oldpick,oldsel,oldrename=pick.execute,sel.execute,rename.invoke
    last=[None,0.]
    def saved(ob,key):
        if not ob or ob.type!='MESH' or key.partition('|')[0] not in f.DOMAIN:return None
        tag=f.entry(ob,key)[1]
        return tag if tag and not f.using(tag) else None
    def recall(c,ob,tag):
        if c.active_object!=ob or ob.mode not in {'OBJECT','EDIT'}:return {'CANCELLED'}
        domain=f.DOMAIN[tag.kind]
        if ob.mode=='OBJECT':
            attr=ob.data.attributes.get(tag.name)
            if not attr or attr.domain!=domain or attr.data_type!='BOOLEAN':return {'CANCELLED'}
            if 'FINISHED' not in bpy.ops.object.mode_set(mode='EDIT'):return {'CANCELLED'}
        bm=bmesh.from_edit_mesh(ob.data)
        seq=f._bm_seq(bm,domain)
        layer=seq.layers.bool.get(tag.name)
        if layer is None:return {'CANCELLED'}
        mode={'POINT':'VERT','EDGE':'EDGE','FACE':'FACE'}[domain]
        c.tool_settings.mesh_select_mode=tuple(i==mode for i in ('VERT','EDGE','FACE'))
        bm=bmesh.from_edit_mesh(ob.data)
        bm.select_mode={mode}
        seq=f._bm_seq(bm,domain)
        layer=seq.layers.bool[tag.name]
        bm.select_history.clear()
        for group in (bm.faces,bm.edges,bm.verts):
            for e in group:e.select=False
        for e in seq:
            if e[layer] and not e.hide:e.select_set(True)
        bm.select_flush_mode()
        bmesh.update_edit_mesh(ob.data,loop_triangles=False,destructive=False)
        refresh(c)
        return {'FINISHED'}
    def select(self,c):
        ob=bpy.data.objects.get(self.name)
        tag=saved(ob,self.key) if self.on else None
        if tag and ob==c.active_object:return recall(c,ob,tag)
        return oldsel(self,c)
    def picked(self,c):
        now=time.monotonic()
        ident=(c.window.as_pointer(),self.name,self.key)
        same=last[0]==ident and now-last[1]<=c.preferences.inputs.mouse_double_click_time/1000
        result=oldpick(self,c)
        ob=bpy.data.objects.get(self.name)
        tag=saved(ob,self.key)
        last[:]=[ident if tag else None,now]
        if tag and same and 'FINISHED' in result:
            last[0]=None
            return recall(c,ob,tag)
        return result
    def renamed(self,c,event):
        if event.type=='LEFTMOUSE' and event.value=='DOUBLE_CLICK' and c.region:
            rows=managers.visible_rows(c)
            i=managers.row_at(c,c.region,event.mouse_y)
            if 0<=i<len(rows):
                key=managers.other_tag_at(c,c.region,rows,i,event.mouse_x-c.region.x)
                ob=rows[i][0]
                if key and saved(ob,key):
                    last[:]=[(c.window.as_pointer(),ob.name,key),time.monotonic()]
                    return bpy.ops.blenda4d.om_tag_pick(name=ob.name,key=key)
        return oldrename(self,c,event)
    hooks.extend([(pick,'execute',oldpick,picked),(sel,'execute',oldsel,select),(rename,'invoke',oldrename,renamed)])
    ot,od=om.tag_icon,t._draw_icon
    def icon(key):
        k=key.partition('|')[0]
        return pics[k].icon_id if hooks and k in f.DOMAIN else ot(key)
    def draw(name,x,y,size,alpha=1):
        if name!='ssel_store' or not hooks:return od(name,x,y,size,alpha)
        t.strip._icon(os.path.join(folder.name,'store.png'),round(x),round(y),max(8,round(size)),alpha)
    oi,ou,op=t._items,m.use,f.page
    def items(window=None):
        out=list(oi(window))
        if hooks and bpy.context.mode=='EDIT_MESH' and not any(i and i.get('label')=='Store Selection' for i in out):
            e=('ssel','store','','Store Selection')
            out.extend([None,dict(entry=e,members=[e],label=e[3],tool=None,icon='ssel_store')])
        return out
    ctl=t.BLENDA4D_OT_toolcol
    oh=ctl._hover
    def hover(self,event):
        col,box=oh(self,event)
        if hooks and event.type=='LEFTMOUSE' and event.value=='PRESS' and box and box[4].get('icon')=='ssel_store':
            item=box[4]
            item['entry']=('ssel','Update' if event.shift else 'New','','Store Selection')
        return col,box
    def use(c,e):
        if e[0]!='ssel':return ou(c,e)
        if hooks and c.mode=='EDIT_MESH':bpy.ops.ssel.action('EXEC_DEFAULT',True,action=e[1])
        return True
    def page(col,ob,key):
        op(col,ob,key)
        if not hooks or ob.mode!='EDIT' or ob.type!='MESH':return
        tag=f.entry(ob,key)[1]
        if not tag or tag.kind not in f.DOMAIN or f.using(tag):return
        box=col.box()
        box.enabled=tag.kind==kind(bpy.context)
        for group in [('Update',),('Hide','Show'),('Solo','Show All')]:
            r=box.row(align=True)
            for name in group:
                p=r.operator('ssel.action',text=name)
                p.obj,p.key,p.action=ob.name,key,name
    hooks.extend([(ctl,"_hover",oh,hover),(om,'tag_icon',ot,icon),(t,'_draw_icon',od,draw),(t,'_items',oi,items),(m,'use',ou,use),(f,'page',op,page)])
    for obj,k,old,new in hooks:setattr(obj,k,new)
    for w in bpy.context.window_manager.windows:t._redraw(w)
def register():
    load_icons()
    bpy.utils.register_class(SS_OT_action)
    bpy.app.timers.register(integrate,first_interval=1.5,persistent=True)
def unregister():
    if bpy.app.timers.is_registered(integrate):bpy.app.timers.unregister(integrate)
    for obj,k,old,new in hooks:
        if getattr(obj,k)==new:setattr(obj,k,old)
    hooks.clear()
    bpy.utils.previews.remove(pics)
    folder.cleanup()
    bpy.utils.unregister_class(SS_OT_action)
