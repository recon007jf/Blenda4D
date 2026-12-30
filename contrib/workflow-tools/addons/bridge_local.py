# SPDX-License-Identifier: GPL-3.0-or-later
bl_info={"name":"Bridge | Blenda","version":(1,0,0),"blender":(5,2,0),"category":"Mesh","description":"Show Blenda's native Bridge command after Bevel in mesh editing modes"}
import bpy,sys
hooks=[]
def attach():
    pair=next(((v,sys.modules.get(k[:-7]+'modeltools')) for k,v in tuple(sys.modules.items()) if k.endswith('.blenda4d.toolcol')),None)
    if not pair or not pair[1]:return 1.0
    t,m=pair
    old=t._items
    def items(window=None):
        result=list(old(window))
        if not hooks or bpy.context.mode!='EDIT_MESH':return result
        if any(i and (i.get('entry') or ('',''))[1]==m.BRIDGE[1] for i in result):return result
        pos=next((j+1 for j,i in enumerate(result) if i and (i.get('tool')=='builtin.bevel' or i.get('label')=='Bevel')),len(result))
        result.insert(pos,m.item(bpy.context,m.BRIDGE,None))
        return result
    hooks.append((t,m,old,items))
    t._items=items
    for w in bpy.context.window_manager.windows:t._redraw(w)
def register():
    bpy.app.timers.register(attach,first_interval=2.5,persistent=True)
def unregister():
    if bpy.app.timers.is_registered(attach):bpy.app.timers.unregister(attach)
    for t,m,old,items in hooks:
        if t._items==items:t._items=old
    hooks.clear()
