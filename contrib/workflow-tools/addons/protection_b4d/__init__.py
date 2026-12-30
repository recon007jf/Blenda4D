# SPDX-License-Identifier: GPL-3.0-or-later
bl_info={"name":"Protection Tag for Blenda 4D","author":"Local Tools","version":(1,1,0),"blender":(5,2,0),"category":"Object","location":"Create column below Geometry Axis"}
import bpy,sys,os
from bpy.props import EnumProperty
from importlib import import_module
KEY='local_protection_tag'
AXIS='local_geometry_axis_b4d'
hooks=[]
attrs=('lock_location','lock_rotation','lock_scale')
TAG="PROTECTION"
MARK="_local_protection_b4d"
pages=[]
def has(ob,key):
    return bool(ob.get(MARK)) or all(all(getattr(ob,k)) for k in attrs)
def add(c,ob,key):
    if not ob.is_editable:return False
    ob[MARK]=True
    for k in attrs:setattr(ob,k,(True,)*3)
    return True
def remove(c,ob,key):
    if not ob.is_editable:return False
    for k in attrs:setattr(ob,k,(False,)*3)
    if MARK in ob:del ob[MARK]
    return True
def page(col,ob):
    col.use_property_split=False
    col.use_property_decorate=False
    row=col.row(align=True)
    for action,title in [('LOCK','Lock All'),('FREE','Unlock All')]:
        op=row.operator('object.b4d_protection',text=title)
        op.mode=action
        op.target=ob.name
    col.label(text='Custom   /   Y up')
    for k,title in zip(attrs,('Position','Rotation','Scale')):
        row=col.row(align=True)
        row.label(text=title)
        for axis,index in zip('XYZ',(0,2,1)):
            op=row.operator('object.b4d_protection',text=axis,icon='LOCKED' if getattr(ob,k)[index] else 'UNLOCKED',depress=getattr(ob,k)[index])
            op.mode='AXIS'
            op.target=ob.name
            op.channel=attrs.index(k)
            op.index=index
    op=col.operator('object.b4d_protection',text='Remove Protection Tag',icon='X')
    op.mode='REMOVE'
    op.target=ob.name
class OBJECT_OT_b4d_protection(bpy.types.Operator):
    bl_idname='object.b4d_protection'
    bl_label='Protection Tag'
    bl_description='Apply protection or edit the tag in Attributes'
    bl_options={'UNDO'}
    mode:EnumProperty(items=[(x,x,'') for x in ('ADD','LOCK','FREE','AXIS','REMOVE')],default='ADD',options={'SKIP_SAVE'})
    target:bpy.props.StringProperty(options={'SKIP_SAVE'})
    channel:bpy.props.IntProperty(min=0,max=2,options={'SKIP_SAVE'})
    index:bpy.props.IntProperty(min=0,max=2,options={'SKIP_SAVE'})
    @classmethod
    def poll(cls,c):
        return c.mode=='OBJECT' and bool(c.selected_editable_objects)
    def execute(self,c):
        obs=list(c.selected_editable_objects)
        ob=c.active_object if c.active_object in obs else obs[0]
        if self.mode=='ADD':
            for item in obs:add(c,item,TAG)
        else:
            ob=c.view_layer.objects.get(self.target)
            if ob is None or not ob.is_editable or not has(ob,TAG):return {'CANCELLED'}
            if self.mode=='REMOVE':
                if pages:pages[0][0].remove(c,ob,TAG)
                else:remove(c,ob,TAG)
            else:
                ob[MARK]=True
                if self.mode=='AXIS':
                    v=getattr(ob,attrs[self.channel])
                    v[self.index]=not v[self.index]
                else:
                    for k in attrs:setattr(ob,k,(self.mode=='LOCK',)*3)
        if pages:
            om,tp,*_=pages[0]
            tp.managers.tags_changed()
            c.window_manager.b4d_am_subject=f'{tp.SUBJECT}:{ob.name}:{TAG}' if self.mode!='REMOVE' else ''
        for area in c.screen.areas if c.screen else ():area.tag_redraw()
        return {'FINISHED'}

def integrate():
    if hooks:return
    for name,strip in tuple(sys.modules.items()):
        if not name.endswith('.blenda4d.strip') or not hasattr(strip,'bars'):continue
        pal=import_module(name[:-5]+'palettes')
        om=import_module(name[:-5]+'om_menu')
        tp=import_module(name[:-5]+'tag_pages')
        pages.append((om,tp,om.HOOKS.get(TAG),tp.EXTRA_PAGES.get(TAG)))
        om.HOOKS[TAG]=(has,add,remove)
        tp.EXTRA_PAGES[TAG]=page
        old=pal.arrange
        members=[('Protection Tag','LOCKED','object.b4d_protection',{})]
        path=os.path.join(os.path.dirname(strip.__file__),'icons','lay_locked_on__layers.png')
        def arrange(window,key,items,ident,*args,**kw):
            if key!='CREATE' or not hooks:return old(window,key,items,ident,*args,**kw)
            button=dict(group=KEY,label='Protection Tag',path=path,members=members,
                        op='object.b4d_protection' if bpy.ops.object.b4d_protection.poll() else None)
            def after(seq):
                for target in (AXIS,'null'):
                    for i,it in enumerate(seq):
                        if it and it['group']==target:return i+1
                return 0
            seq=list(items)
            seq.insert(after(seq),button)
            out=old(window,key,seq,ident,*args,**kw)
            saved=pal.saved(window,key) if pal.modern() else None
            if saved and KEY not in saved['order'] and KEY not in (saved.get('known') or ()) and button in out:
                out.remove(button)
                out.insert(after(out),button)
            return out
        strip.bars.GROUPS[KEY]=members
        hooks.append((pal,old,arrange,strip,members))
        pal.arrange=arrange
        for w in bpy.context.window_manager.windows:
            for a in w.screen.areas:a.tag_redraw()
        return
    return 3.0
def register():
    bpy.utils.register_class(OBJECT_OT_b4d_protection)
    bpy.app.timers.register(integrate,first_interval=0.8,persistent=True)
def unregister():
    if bpy.app.timers.is_registered(integrate):bpy.app.timers.unregister(integrate)
    for pal,old,arrange,strip,members in hooks:
        if pal.arrange is arrange:pal.arrange=old
        if strip.bars.GROUPS.get(KEY) is members:strip.bars.GROUPS.pop(KEY)
    hooks.clear()
    for om,tp,prev,prevpage in pages:
        for table,old,ours in ((om.HOOKS,prev,(has,add,remove)),(tp.EXTRA_PAGES,prevpage,page)):
            if table.get(TAG)==ours:
                if old is None:table.pop(TAG)
                else:table[TAG]=old
    pages.clear()
    bpy.utils.unregister_class(OBJECT_OT_b4d_protection)
