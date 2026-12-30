# SPDX-License-Identifier: GPL-3.0-or-later
bl_info = {"name":"Lock Details Panel", "author":"Codex", "version":(1,0,0), "blender":(5,2,0),
           "location":"Blenda4D > Attributes", "category":"Interface",
           "description":"Keep the current element editable in one Attributes panel while selecting other elements"}
import bpy, sys, traceback
from types import SimpleNamespace
from bpy.app.handlers import persistent

_manager=None
_saved={}
_locks={}
_reported=set()

def submodule(name):
    return sys.modules.get(_manager.__package__+'.'+name) if _manager else None

"""Locked timeline and tool pages. No selection overrides or live timeline setters."""

def _lx_id(item):
    if item is None:
        return None
    return (item.as_pointer(), getattr(item, "session_uid", None))


def _lx_capture_curve(kind, c):
    pages = submodule('timeline_pages')
    fc = pages._curve(kind)
    if fc is None:
        return None
    owner = pages.A.owner_of(fc)
    name = submodule('timeline_edit').track_label(fc)
    state = dict(kind=kind, label=('Key' if kind == 'KEY' else 'Track') + ' [' + name + ']',
                 curve=fc.as_pointer(), action=_lx_id(fc.id_data), owner=_lx_id(owner),
                 path=fc.data_path, channel=fc.array_index)
    if owner is None:
        return None
    # Resolve the object carrying a data/material track once, not at each redraw.
    host = next((ob for ob in c.scene.objects if any(
        it.as_pointer() == state['curve'] and _lx_id(pages.A.owner_of(it)) == state['owner']
        for it in pages.A.all_of(ob))), None)
    if host is None:
        return None
    state.update(lx_host=_lx_id(host), lx_host_name=host.name)
    if kind == 'KEY':
        # The live manager falls back to a nearby key when one is removed.
        # A lock must never follow this fallback to another key.
        frame = pages._ref[kind][1]
        point = next((k for k in fc.keyframe_points if k.co.x == frame), None)
        if point is None:
            return None
        state.update(frame=frame, point=point.as_pointer())
    return state


def _lx_capture(c, subject, ob):
    subject = (subject or '').partition(':')[0]
    if c.mode == 'EDIT_MESH':
        phong = submodule('phong')
        if phong._active_tool(c) == phong.TOOL and hasattr(c.scene, 'blenda4d_phong_tool'):
            return dict(kind='PHONG_TOOL', label='Phong Break Selection')
        last = submodule('lastop')
        op = last._op(c)
        if op is not None:
            return dict(kind='LASTOP', label='Tool [' + last._name(op) + ']',
                        operator=op.as_pointer(), op_type=op.bl_idname)
    if subject in {'KEY', 'TRACK'}:
        return _lx_capture_curve(subject, c)
    if c.mode == 'SCULPT' and ob is not None and c.window_manager.b4d_sculpt_page != 'OBJECT':
        if subject in {'TAG', 'OTAG', 'MAT'}:
            return None
        tools = submodule('sculpttools')
        tool = submodule('bars').active_tool(c)
        brush = c.tool_settings.sculpt.brush
        is_brush = bool(brush and (tool == 'builtin.brush' or tool.startswith('builtin_brush')))
        name = (tools.brush_shown(c) or brush.name) if is_brush else tool.split('.')[-1].replace('_', ' ').title()
        return dict(kind='SCULPT', label=('Brush' if is_brush else 'Tool') + ' [' + tools.NAMES.get(name, name) + ']',
                    tool=tool, brush=_lx_id(brush) if is_brush else None)
    return None


def capture_extra(c, subject, ob):
    try:
        state = _lx_capture(c, subject, ob)
        if state:
            state.update(lx_scene=_lx_id(c.scene), lx_object=_lx_id(ob), lx_name=ob.name if ob else '')
        return state
    except (AttributeError, ReferenceError, RuntimeError, KeyError, IndexError, TypeError, ImportError):
        return None


def _lx_timeline(state, layout, c):
    # Re-resolve the current RNA instead of retaining any key or curve across draws.
    # Owner can be a material or a shape key unrelated to the active object.
    anim = submodule('timeline_pages').A
    host = c.scene.objects.get(state['lx_host_name'])
    if _lx_id(host) != state['lx_host']:
        host = next((o for o in c.scene.objects if _lx_id(o) == state['lx_host']), None)
    if host is None:
        return False
    fc = next((fc for fc in anim.all_of(host)
               if fc.as_pointer() == state['curve'] and _lx_id(fc.id_data) == state['action']
               and _lx_id(anim.owner_of(fc)) == state['owner']
               and fc.data_path == state['path'] and fc.array_index == state['channel']), None)
    if fc is None:
        return False
    point = None
    if state['kind'] == 'KEY':
        point = next((k for k in fc.keyframe_points if k.co.x == state['frame'] and
                      k.as_pointer() == state['point']), None)
        if point is None:
            return False
    # Skip the slider stand-ins whose data paths are indexed by key position.
    # Keep pin.Skip underneath so scrolling continues to work.
    raw = getattr(layout, '_l', layout)
    raw.label(text=state['label'], icon='KEYFRAME_HLT' if point else 'FCURVE')
    col = raw.column()
    col.use_property_split = True
    col.use_property_decorate = False
    col.enabled = bool(fc.id_data.is_editable)
    if point is None:
        col.prop(fc, 'mute', text='Mute')
        col.prop(fc, 'extrapolation', text='Extrapolation')
        cycle = next((m for m in fc.modifiers if m.type == 'CYCLES'), None)
        if cycle is not None:
            for side in ('before', 'after'):
                col.prop(cycle, 'mode_' + side, text=side.title())
                if getattr(cycle, 'mode_' + side) != 'NONE':
                    col.prop(cycle, 'cycles_' + side, text='Repetitions')
        col.prop(fc, 'color_mode', text='Color')
        if fc.color_mode == 'CUSTOM':
            col.prop(fc, 'color', text='')
    else:
        col.enabled = bool(fc.id_data.is_editable and not fc.lock)
        col.label(text='Frame ' + format(state['frame'], 'g'))
        col.prop(point, 'interpolation', text='Interpolation')
        col.prop(point, 'co_ui' if hasattr(point, 'co_ui') else 'co', index=1, text='Value (Blender units)')
        if point.interpolation == 'BEZIER':
            for side in ('left', 'right'):
                prop = 'handle_' + side
                col.prop(point, prop + '_type', text=side.title() + ' Handle')
                if getattr(point, prop + '_type') in {'FREE', 'ALIGNED'}:
                    col.prop(point, prop, index=0, text='Frame')
                    col.prop(point, prop, index=1, text='Value')
    return True


def draw_extra(state, layout, c):
    try:
        if _lx_id(c.scene) != state['lx_scene']:
            return False
        kind = state['kind']
        if kind in {'KEY', 'TRACK'}:
            return _lx_timeline(state, layout, c)
        ob = c.scene.objects.get(state['lx_name'])
        if _lx_id(ob) != state['lx_object']:
            ob = next((o for o in c.scene.objects if _lx_id(o) == state['lx_object']), None)
        if ob is None:
            return False
        same = c.view_layer.objects.active == ob
        if kind == 'PHONG_TOOL':
            t = c.scene.blenda4d_phong_tool
            layout.label(text=state['label'], icon='RESTRICT_SELECT_OFF')
            layout.prop(t, 'override')
            row = layout.row()
            row.active = t.override
            row.prop(t, 'angle')
            layout.prop(t, 'use_edges')
            if same and c.mode == 'EDIT_MESH':
                layout.operator('blenda4d.phong_select_all')
            return True
        if kind == 'LASTOP':
            last = submodule('lastop')
            op = last._op(c)
            if not same or op is None or op.as_pointer() != state['operator'] or op.bl_idname != state['op_type']:
                return False
            return bool(last.draw_page(layout, c))
        if kind == 'SCULPT':
            same_tool = same and c.mode == 'SCULPT' and submodule('bars').active_tool(c) == state['tool']
            if same_tool and (not state['brush'] or _lx_id(c.tool_settings.sculpt.brush) == state['brush']):
                if c.window_manager.b4d_sculpt_page != 'OBJECT':
                    return bool(submodule('sculpttools').draw_page(layout, c, ob))
            if not state['brush']:
                return False
            brush = next((b for b in bpy.data.brushes if _lx_id(b) == state['brush']), None)
            if brush is None:
                return False
            layout.label(text=state['label'], icon='BRUSH_DATA')
            for key in ('size', 'strength', 'spacing', 'use_smooth_stroke', 'smooth_stroke_radius', 'smooth_stroke_factor'):
                if hasattr(brush, key):
                    layout.prop(brush, key)
            return True
    except (AttributeError, ReferenceError, RuntimeError, KeyError, IndexError, TypeError, ImportError):
        return False
    return False

# Call at lock time, then before Blenda4D multiedit._on_update.
# Clear state['_locked_multi'] on unlock, undo, file changes, or re-lock.
import bpy

def sync_multi(state,ob,targets):
    m=submodule('multiedit')
    if not m or not all(hasattr(m,k) for k in ('_values','_kind','_set','_busy','_seen')) or m._busy[0]:
        return 0
    c=bpy.context
    if ob is None or not c.scene or not c.view_layer:
        state.pop('_locked_multi',None)
        return 0
    try:
        layer=c.view_layer
        if layer.objects.get(ob.name)!=ob or not ob.is_editable:
            state.pop('_locked_multi',None)
            return 0
        active=layer.objects.active
        key=(c.scene.as_pointer(),layer.as_pointer(),ob.as_pointer(),m._kind(ob))
        frame=(c.scene.frame_current,c.scene.frame_subframe)
        vals=m._values(ob)
    except (ReferenceError,AttributeError,RuntimeError):
        state.pop('_locked_multi',None)
        return 0
    if active==ob:
        # The native handler can otherwise send this edit to newly selected objects.
        m._seen.update(ob=ob.name,vals=vals.copy())
    paused=(c.mode!='OBJECT' or bpy.app.is_job_running('RENDER') or
            any(w.screen and w.screen.is_animation_playing for w in c.window_manager.windows))
    prev=state.get('_locked_multi')
    first=not prev or prev['key']!=key
    allowed=set() if first else prev['allowed']
    peers=[]
    for x in targets:
        try:
            if not x or x==ob or not x.is_editable or layer.objects.get(x.name)!=x or m._kind(x)!=key[-1]:continue
            ptr=x.as_pointer()
            if first:allowed.add(ptr)
            if ptr in allowed:peers.append(x)
        except (ReferenceError,AttributeError,RuntimeError):
            continue
    state['_locked_multi']=dict(key=key,frame=frame,vals=vals,allowed=allowed,paused=paused)
    if first or paused or prev['paused'] or frame!=prev['frame'] or not peers:
        return 0
    changed={k:v for k,v in vals.items() if k in prev['vals'] and prev['vals'][k]!=v
             and k not in {('prop','b4d_pos'),('prop','b4d_rot'),('prop','b4d_scale')}}
    if not changed:return 0
    def animated(o,k):
        ad=o.animation_data
        if not ad:return False
        # Avoid writing animated channels, including layered actions/NLA and GN sockets.
        if ad.action or ad.nla_tracks:return True
        return any(k[0]=='in' or fc.data_path.split('[',1)[0]==k[1] for fc in ad.drivers)
    changed={k:v for k,v in changed.items() if not animated(ob,k)}
    if not changed:return 0
    sent=0
    flag=getattr(_manager,'_enabling',None)
    previous=flag[0] if flag else None
    m._busy[0]=True
    if flag:flag[0]=True
    try:
        for x in peers:
            try:
                touched=[]
                for k,v in changed.items():
                    try:
                        if animated(x,k):continue
                        m._set(x,k,v)
                        touched.append(k)
                    except (TypeError,ValueError,AttributeError,RuntimeError,KeyError):
                        continue
                if touched:
                    sent+=1
                    if x==active and m._seen.get('ob')==x.name:
                        # Suppress only the copied fields. Other manual edits stay native.
                        current=m._values(x)
                        m._seen['vals'].update({k:current[k] for k in touched if k in current})
            except (ReferenceError,AttributeError,RuntimeError):
                continue
    finally:
        if flag:flag[0]=previous
        m._busy[0]=False
    return sent

# The Area Light Project handler, Layer Manager and generic hovered-field
# fallback have their own target resolution. Keep their order and context.
_ldp_handlers = {
    'tag_pages': 'drop', 'field_tags': 'drop', 'more_tags': 'drop',
    'moclone_fx_ui': 'drop', 'volumes': '_om_drop',
}

def _ldp_route(name, fn, c, objs, event):
    mod = submodule('link_drop')
    area = mod._over_attributes(c, event) if mod else None
    if area is None:
        return fn(c, objs, event)
    st = state_for(c, area)
    if not st:
        return fn(c, objs, event)
    tabs = submodule('tabs')
    if tabs and tabs.page(area) != 'ATTRIBUTES':
        return False
    kind = st['kind']
    if kind == 'OTAG':
        if name == 'volumes' or (name == 'moclone_fx_ui' and st['tag'] != 'RIGID'):
            return False
    elif kind != 'OBJECT' or name not in ('moclone_fx_ui', 'volumes'):
        return False
    owner = _live(st['element'])
    if not owner or not owner.is_editable:
        return False
    items = [o for o in objs if o and o != owner]
    if not items:
        return False
    # The native handlers read only these fields. Never touch live selection,
    # the WindowManager subject or other panels' tabs during a drop.
    subject = 'OTAG:' + owner.name + ':' + st['tag'] if kind == 'OTAG' else ''
    wm = SimpleNamespace(b4d_am_subject=subject, b4d_am_tab=st.get('tab', ''))
    layer = SimpleNamespace(objects=SimpleNamespace(active=owner), update=c.view_layer.update)
    proxy = SimpleNamespace(window=c.window, scene=c.scene, view_layer=layer, window_manager=wm)
    return fn(proxy, items, event)

def _ldp_wrap(name, fn):
    def routed(c, objs, event):
        return _ldp_route(name, fn, c, objs, event)
    routed._ldp_original = (name, fn)
    return routed

def install_drops(m):
    handlers = m.OM_DROP
    native = {n: getattr(submodule(n), attr, None) for n, attr in _ldp_handlers.items()}
    # A re-register may add a fresh callback while the old wrapper remains.
    added = {n for n, fn in native.items() if fn is not None and fn in handlers}
    for i in range(len(handlers) - 1, -1, -1):
        item = handlers[i]
        old = getattr(item, '_ldp_original', None)
        if old:
            name, fn = old
            if native.get(name) is not fn or name in added:
                del handlers[i]
            continue
        for name, fn in native.items():
            if item is fn and fn is not None:
                handlers[i] = _ldp_wrap(name, fn)
                break

def detach_drops(m):
    handlers = m.OM_DROP
    for i in range(len(handlers) - 1, -1, -1):
        old = getattr(handlers[i], '_ldp_original', None)
        if old:
            name, fn = old
            if fn in handlers or getattr(submodule(name), _ldp_handlers[name], None) is not fn:
                del handlers[i]
            else:
                handlers[i] = fn


# Local button routing. Never replace a Blenda4D operator or change real selection.
_action_classes=[]
_action_ids={}
_action_modules={
    'more_tags':'xtag_blur_on xtag_uv xtag_crease xtag_todo xtag_user_data xtag_mush_bind xtag_pose xtag_point_cache xtag_mg_cache',
    'custom_icons':'icon_new_tag icon_load icon_preset_apply icon_preset_load icon_preset_save',
    'lights':'light_ies_load light_ies_clear',
    'sculpttools':'sculpt_level',
}
_action_shade={'object.shade_smooth','object.shade_flat','object.shade_auto_smooth'}
_action_uv={'blenda4d.uv_do','blenda4d.uv_tiles','mesh.uv_texture_add','mesh.uv_texture_remove',
            'blenda4d.make_editable','blenda4d.set_mode','blenda4d.dynamic_detail'}

def _action_targets(c):
    st=state_for(c)
    if not st or st['kind'] not in {'OBJECT','OTAG'}:return None,[]
    obs=[]
    for token in [st['element'],*st.get('peers',())]:
        o=_live(token)
        if o and o.is_editable and c.view_layer.objects.get(o.name)==o:obs.append(o)
        elif token is st['element']:return None,[]
    return st,obs

class _ActionView:
    def __init__(self,base,**attrs):
        self.base=base
        self.__dict__.update(attrs)
    def __getattr__(self,key):return getattr(self.base,key)

def _action_context(c,obs):
    objects=_ActionView(c.view_layer.objects,active=obs[0],selected=obs)
    return _ActionView(c,object=obs[0],active_object=obs[0],selected_objects=obs,
                       selected_editable_objects=obs,view_layer=_ActionView(c.view_layer,objects=objects))

class LDP_MT_icon_presets(bpy.types.Menu):
    bl_label='Load Preset'
    def draw(self,c):
        orig=submodule('custom_icons').BLENDA4D_MT_icon_presets
        orig.draw(SimpleNamespace(layout=action_layout(self.layout)),c)

def _action_class(name,orig):
    # Copy deferred properties and use the installed code with a scoped context.
    fields={}
    if orig:
        for base in reversed(orig.__mro__[:orig.__mro__.index(bpy.types.Operator)]):
            fields.update(getattr(base,'__annotations__',{}))
    fields['ldp_stamp']=bpy.props.StringProperty(options={'HIDDEN','SKIP_SAVE'})
    @classmethod
    def poll(cls,c):
        st,obs=_action_targets(c)
        if not obs or c.mode!='OBJECT':return False
        if not orig:return obs[0].type in {'MESH','CURVE','SURFACE'}
        return 'poll' not in vars(orig) or orig.poll(_action_context(c,obs))
    def invoke(self,c,event):
        st,obs=_action_targets(c)
        if not obs:return {'CANCELLED'}
        self.ldp_stamp=f"{id(st)}-{obs[0].session_uid}"
        return orig.invoke(self,_action_context(c,obs),event)
    def execute(self,c):
        st,obs=_action_targets(c)
        if not obs or c.mode!='OBJECT' or self.ldp_stamp and self.ldp_stamp!=f"{id(st)}-{obs[0].session_uid}":
            return {'CANCELLED'}
        if name=='icon_preset_load':
            c.window_manager.b4d_icon_key=self.key
            return bpy.ops.wm.call_menu(name='LDP_MT_icon_presets')
        with c.temp_override(object=obs[0],active_object=obs[0],selected_objects=obs,selected_editable_objects=obs):
            if not orig:
                fn=getattr(bpy.ops.object,name)
                return fn() if fn.poll() else {'CANCELLED'}
            return orig.execute(self,_action_context(c,obs))
    attrs=dict(bl_idname='ldp.'+name,bl_label=orig.bl_label if orig else name.replace('_',' ').title(),
               bl_options={'UNDO','INTERNAL'},__annotations__=fields,poll=poll,execute=execute,
               __module__=__name__)
    if orig:
        for k in ('bl_description','description'):
            if k in vars(orig):attrs[k]=vars(orig)[k]
        if 'invoke' in vars(orig) or name=='light_ies_load':
            attrs['invoke']=invoke
        if name=='light_ies_load':attrs['_path_ok']=orig._path_ok
    return type('LDP_OT_'+name,(bpy.types.Operator,),attrs)

def install_actions():
    if _action_classes:return
    bpy.utils.register_class(LDP_MT_icon_presets)
    _action_classes.append(LDP_MT_icon_presets)
    ids={key:None for key in _action_shade}
    for mod,names in _action_modules.items():
        for name in names.split():
            source=getattr(submodule(mod),'BLENDA4D_OT_'+name,None)
            if source:ids['blenda4d.'+name]=source
    for key,source in ids.items():
        try:
            cls=_action_class(key.split('.')[1],source)
            bpy.utils.register_class(cls)
            _action_classes.append(cls)
            _action_ids[key]=cls.bl_idname
        except Exception:
            _error('register '+key)

def detach_actions():
    _action_ids.clear()
    while _action_classes:
        try:bpy.utils.unregister_class(_action_classes.pop())
        except RuntimeError:pass

class action_layout:
    __slots__=('_l',)
    def __init__(self,layout):object.__setattr__(self,'_l',layout)
    def __setattr__(self,k,v):setattr(self._l,k,v)
    def __getattr__(self,k):
        fn=getattr(self._l,k)
        if k in {'row','column','box','split','grid_flow','column_flow','panel','panel_prop','then'}:
            def wrapped(*args,**kw):
                out=fn(*args,**kw)
                if isinstance(out,tuple):return tuple(action_layout(x) if x is not None else None for x in out)
                return action_layout(out)
            return wrapped
        if k in {'operator','operator_menu_enum','operator_enum','operator_menu_hold'}:
            def routed(operator,*args,**kw):
                if operator in _action_ids:return fn(_action_ids[operator],*args,**kw)
                unsafe=operator in _action_shade or operator.startswith(('blenda4d.xtag_','blenda4d.icon_','blenda4d.light_ies_','blenda4d.sculpt_level'))
                if operator in _action_uv or operator.startswith('uv.'):
                    c=bpy.context
                    st,obs=_action_targets(c)
                    unsafe=not obs or c.view_layer.objects.active!=obs[0] or set(c.selected_objects)!=set(obs)
                if unsafe:
                    row=self._l.row(align=True)
                    row.enabled=False
                    return getattr(row,k)(operator,*args,**kw)
                return fn(operator,*args,**kw)
            return routed
        return fn


def _id(x):
    return (x.session_uid,x) if x is not None else None

def _live(token):
    if not token:return None
    try:
        item=token[1]
        return item if item.session_uid==token[0] else None
    except (ReferenceError,AttributeError,RuntimeError):
        return None

def _redraw():
    for w in bpy.context.window_manager.windows:
        for a in w.screen.areas:
            if a.type in {'PROPERTIES','VIEW_3D','OUTLINER','FILE_BROWSER','NODE_EDITOR','DOPESHEET_EDITOR'}:a.tag_redraw()
            elif _manager and _manager.roles.role(a)=='ATTRIBUTES':a.tag_redraw()

def _key_for(c,a=None):
    a=a or c.area
    return (c.window.as_pointer(),a.as_pointer()) if c.window and a else None

def _valid(state,scene):
    if _live(state.get('owner_scene'))!=scene or state.get('gone'):return False
    ob=_live(state.get('element'))
    if 'element' in state:
        if ob is None:return False
        if state['kind']!='MAT' and scene.objects.get(ob.name)!=ob:return False
    if state['kind']=='TAG':
        i=state['slot']
        if i>=len(ob.material_slots):return False
        mat=ob.material_slots[i].material
        if (mat.session_uid if mat else None)!=state['slot_mat']:return False
    if state['kind']=='OTAG':
        mod=submodule('om_menu')
        return bool(mod and state['tag'] in mod.TAGS and mod.has(ob,state['tag']))
    return True

def state_for(c,area=None):
    key=_key_for(c,area)
    st=_locks.get(key)
    if st and not _valid(st,c.scene):
        _locks.pop(key,None)
        return None
    return st

def details_lock_query(c,area=None):
    """Public, read-only integration. None means follow the live selection."""
    st=state_for(c,area)
    if not st:return None
    if st['kind']=='OBJECT':return (_live(st['element']),st['tab'])
    return (None,st['kind'])

def _tabs(ob):
    return [(x[0],x[1]) for x in _manager._page_tabs(ob)]

def _tab(ob,want):
    keys=[k for k,_ in _tabs(ob)]
    return want if want in keys else 'OBJECT' if 'OBJECT' in keys else keys[min(2,len(keys)-1)] if keys else ''

def capture(c):
    wm=c.window_manager
    ob=c.view_layer.objects.active
    subject=getattr(wm,'b4d_am_subject','')
    typ=subject.partition(':')[0]
    st=capture_extra(c,subject,ob)
    if st and st['kind'] in ('PHONG_TOOL','LASTOP'):return st
    if typ=='MAT':
        mat=submodule('matpage').shown(c)
        if mat:return dict(kind='MAT',element=_id(mat))
    if typ=='OTAG':
        pick=_manager._picked_object_tag(c)
        if pick and pick[0]==ob:return dict(kind='OTAG',element=_id(ob),tag=pick[1])
    if typ=='TAG':
        pick=submodule('material_tag').subject(c)
        if pick:
            obj,i=pick
            mat=obj.material_slots[i].material
            return dict(kind='TAG',element=_id(obj),slot=i,slot_mat=mat.session_uid if mat else None,tag_tab=wm.b4d_tag_tab)
    if st:return st
    if ob is None:return dict(kind='SCENE')
    tab=_tab(ob,wm.b4d_am_tab)
    peers=[_id(o) for o in c.view_layer.objects.selected if o and o!=ob] if ob.select_get(view_layer=c.view_layer) else []
    return dict(kind='OBJECT',element=_id(ob),peers=peers,tab=tab)

def _multi(state):
    if state['kind']!='OBJECT':return
    ob=_live(state['element'])
    if ob:sync_multi(state,ob,[p for t in state.get('peers',()) if (p:=_live(t))])

def toggle(c):
    key=_key_for(c)
    if not key or not _manager:return False
    if state_for(c):
        _locks.pop(key,None)
    else:
        st=capture(c)
        if not st:return False
        st['owner_scene']=_id(c.scene)
        _multi(st)
        _locks[key]=st
    _redraw()
    return True

def tip(c):
    if state_for(c):return "Unlock Details Panel\nFollow the current selection again"
    return "Lock Details Panel\nKeep this element editable here while selecting other elements"

class LDP_OT_toggle(bpy.types.Operator):
    bl_idname='ldp.toggle'
    bl_label='Lock Details Panel'
    bl_description='Keep the current element in this panel while selecting other elements'
    bl_options={'INTERNAL'}
    @classmethod
    def description(cls,context,properties):
        return tip(context) if context else cls.bl_label
    def execute(self,context):
        return {'FINISHED'} if toggle(context) else {'CANCELLED'}

class LDP_OT_tab(bpy.types.Operator):
    bl_idname='ldp.tab'
    bl_label='Details page'
    bl_options={'INTERNAL'}
    key:bpy.props.StringProperty(options={'SKIP_SAVE'})
    label:bpy.props.StringProperty(options={'SKIP_SAVE'})
    @classmethod
    def description(cls,c,p):return p.label or cls.bl_label
    def execute(self,c):
        st=state_for(c)
        if not st:return {'CANCELLED'}
        if st['kind']=='TAG' and self.key in submodule('material_tag').PAGES:
            st['tag_tab']=self.key
            c.area.tag_redraw()
            return {'FINISHED'}
        if st['kind']!='OBJECT':return {'CANCELLED'}
        ob=_live(st['element'])
        if self.key not in dict(_tabs(ob)):return {'CANCELLED'}
        st['tab']=self.key
        c.area.tag_redraw()
        return {'FINISHED'}

def _menu_bar(layout,classes,labels=None,avail=None):
    bar=_saved['menu']
    if classes is not _manager.AM_MENUS:return bar(layout,classes,labels,avail)
    c=bpy.context
    is_locked=bool(state_for(c))
    # A header spacer in a Properties panel can move the entire body offscreen.
    # Reserve the last 42 UI pixels before the name and page are even drawn.
    scale=c.preferences.system.ui_scale
    width=42*scale
    free=max(width+1.,avail if avail else c.region.width-42*scale)
    split=layout.split(factor=max(.05,1.-width/free),align=True)
    left=split.row(align=True)
    result=bar(left,classes,labels,max(1.,free-width-4*scale))
    cell=split.row(align=True)
    cell.alignment='RIGHT'
    cell.scale_y=1.25
    cell.scale_x=1.6
    cell.alert=is_locked
    cell.operator('ldp.toggle',text='',icon='LOCKED' if is_locked else 'UNLOCKED',depress=is_locked)
    return result

def _object_page(c,top,skip,st,ob):
    m=_manager
    kinds=submodule('kinds')
    own=kinds.kind_of(ob)
    spec=kinds.KINDS.get(own,{})
    primitive=m.prim_kind(ob)
    label=spec.get('label') or (submodule('primitives').PRIMS[primitive][1]+' Object' if primitive else m.TYPE_LABEL.get(ob.type,'Object'))
    head=top.row(align=True)
    head.label(text=label+' ['+m.om_name(ob)+']',**m.type_icon_kw(ob))
    opts=_tabs(ob)
    tab=_tab(ob,st['tab'])
    st['tab']=tab
    if not opts:return
    grid=top.grid_flow(row_major=True,columns=(3 if len(opts)==6 else 4 if len(opts)>5 else len(opts)),even_columns=True,align=True)
    for k,name in opts:
        op=grid.operator('ldp.tab',text=name,depress=k==tab)
        op.key=k;op.label=name
    page=spec.get('pages',{}).get(tab)
    if tab=='OCTANE' and m.OCTANE_PAGE:page=m.OCTANE_PAGE[0]
    if page is None and ob.type=='CAMERA':page=m.CAMERA_PAGES.get(tab)
    title=spec.get('titles',{}).get(tab) or (m.CAMERA_TITLES.get(tab) if ob.type=='CAMERA' else None)
    title=title or {'BASIC':'Basic Properties','COORD':'Coordinates','OBJECT':'Object Properties'}.get(tab,dict(opts).get(tab,tab))
    layout=submodule('sliders').wrap(skip)
    layout.separator(factor=.5)
    layout.label(text=title)
    col=top.column()
    col.use_property_split=True
    col.use_property_decorate=True
    fn=page or m.PAGES.get(tab)
    if fn:
        fn(action_layout(submodule('style').wrap(skip.then(col))),ob)

def _tag_page(c,layout,st,ob):
    if st['kind']=='OTAG':
        subject='OTAG:'+ob.name+':'+st['tag']
        ctx=SimpleNamespace(window_manager=SimpleNamespace(b4d_am_subject=subject))
        return submodule('tag_pages').draw_subject(action_layout(layout),ctx,ob)
    mod=submodule('material_tag')
    i=st['slot']
    mat=ob.material_slots[i].material
    layout.label(text='Material Tag ['+(mat.name if mat else 'Empty')+']',icon='MATERIAL')
    row=layout.row(align=True)
    tab=st['tag_tab']
    for key,label,*_ in mod.TABS:
        op=row.operator('ldp.tab',text=label,depress=key==tab)
        op.key=key;op.label=label
    layout.label(text=mod.TITLES[tab])
    if i>=len(ob.b4d_mat_tags):
        if not st.get('pending') and ob.is_editable:
            st['pending']=True
            def prepare():
                if any(s is st for s in _locks.values()) and _valid(st,bpy.context.scene):
                    mod.ensure(ob)
                    _redraw()
            bpy.app.timers.register(prepare,first_interval=.02)
        layout.label(text='Waiting for material tag data',icon='INFO')
        return True
    col=layout.column()
    col.use_property_split=True
    col.use_property_decorate=True
    if mat and (mat.library or (mat.node_tree and not mat.node_tree.is_editable)) and tab!='BASIC':
        col.label(text='Linked material',icon='LIBRARY_DATA_DIRECT')
    else:mod.PAGES[tab](col,ob,i,ob.b4d_mat_tags[i])
    return True

def _draw_locked(st,c,top,skip):
    kind=st['kind']
    ob=_live(st.get('element'))
    layout=submodule('sliders').wrap(skip)
    if kind in ('OBJECT','OTAG','TAG'):
        # Keep selected_objects live for Add Selected and drag-and-drop.
        for key in ('object','active_object'):
            top.context_pointer_set(key,ob)
        if ob.type=='LIGHT':top.context_pointer_set('light',ob.data)
        if ob.type=='CAMERA':top.context_pointer_set('camera',ob.data)
    if kind=='OBJECT':
        _object_page(c,top,skip,st,ob)
    elif kind=='MAT':
        top.context_pointer_set('material',ob)
        submodule('matpage').draw_material(layout,c,ob)
    elif kind in ('OTAG','TAG'):
        if not _tag_page(c,layout,st,ob):st['gone']=True
    elif kind=='SCENE':
        visible=submodule('particles').page_project(layout,c)
        if not submodule('dynamics').page_project(layout,c) and not visible:layout.label(text='Nothing selected')
    elif not draw_extra(st,layout,c):
        st['gone']=True
        layout.label(text='Element no longer available',icon='INFO')

def _error(where):
    msg=traceback.format_exc()
    if msg not in _reported:
        _reported.add(msg)
        print('Lock Details Panel',where,msg)

def _page(self,c,top,skip):
    st=state_for(c)
    if not st:return _saved['page'](self,c,top,skip)
    try:_draw_locked(st,c,top,skip)
    except Exception:
        _error(st['kind'])
        top.label(text='Cannot draw this page. Unlock to follow selection.',icon='ERROR')

def _guard_switch(ob):
    # Blenda 4D 1.0.11 tries to move its off modifier until it is literally
    # last. Blender keeps a pinned suffix there even after a successful move.
    m=_manager
    if m.switched_on(ob) or m._switch_kind(ob)!='geometry':
        return _saved['switch'](ob)
    stack=ob.modifiers
    if not any(getattr(mod,'use_pin_to_last',False) for mod in stack):
        return _saved['switch'](ob)
    off=stack.get(m.OFF_MOD)
    if off is None:
        try:off=stack.new(m.OFF_MOD,'NODES')
        except (RuntimeError,TypeError):return
        off.node_group=m._off_group()
        off.show_in_editmode=False
    if getattr(off,'use_pin_to_last',False):return
    stop=next((i for i,mod in enumerate(stack) if getattr(mod,'use_pin_to_last',False)),len(stack))
    pos=stack.find(off.name)
    if 0<=pos<stop-1:
        try:stack.move(pos,stop-1)
        except (RuntimeError,AttributeError):pass

def _detach():
    global _manager
    m=_manager
    if m:
        detach_actions()
        panel=_saved.get('panel')
        if panel and getattr(panel,'_page',None) is _page:panel._page=_saved['page']
        if m.menus.menu_bar is _menu_bar:m.menus.menu_bar=_saved['menu']
        if getattr(m,'apply_switch',None) is _guard_switch:m.apply_switch=_saved['switch']
        if getattr(m,'details_lock_query',None) is details_lock_query:del m.details_lock_query
        detach_drops(m)
    _manager=None
    _saved.clear()
    _locks.clear()

def install():
    global _manager
    m=next((v for k,v in tuple(sys.modules.items()) if k.endswith('.blenda4d.managers') and hasattr(v,'BLENDA4D_PT_attributes')),None)
    if m is None:
        if _manager:_detach()
        return False
    panel=m.BLENDA4D_PT_attributes
    if _manager is not m or _saved.get('panel') is not panel:
        _detach()
        if getattr(panel._page,'__name__','')=='light_page':return False
        _manager=m
        _saved.update(panel=panel,page=panel._page,menu=m.menus.menu_bar)
        panel._page=_page
        m.menus.menu_bar=_menu_bar
        m.details_lock_query=details_lock_query
        if all(hasattr(m,n) for n in ('apply_switch','switched_on','_switch_kind','_off_group','OFF_MOD')):
            _saved['switch']=m.apply_switch
            m.apply_switch=_guard_switch
    install_drops(m)
    if hasattr(bpy.types.WindowManager,'b4d_am_subject'):install_actions()
    return True

def tick_lock():
    try:
        if bpy.app.is_job_running('RENDER'):return .45
        if not install():return .6
        if _locks:
            valid={(w.as_pointer(),a.as_pointer()):w.scene for w in bpy.context.window_manager.windows if w.screen for a in w.screen.areas}
            for key,st in list(_locks.items()):
                if key not in valid or not _valid(st,valid[key]):
                    _locks.pop(key,None)
                    _redraw()
    except Exception:_error('refresh')
    return .35

@persistent
def _reset(*args):
    _locks.clear()

@persistent
def _invalidate_multi(*args):
    for st in _locks.values():st.pop('_locked_multi',None)

@persistent
def _update(scene,dg=None):
    if not _locks or not _manager or scene!=bpy.context.scene:return
    try:
        for st in tuple(_locks.values()):
            if st['kind']!='OBJECT' or not _valid(st,scene):continue
            ob=_live(st['element'])
            if dg and not any(getattr(up.id,'original',None)==ob for up in dg.updates):continue
            _multi(st)
    except Exception:_error('multi-edit')

_classes=(LDP_OT_toggle,LDP_OT_tab)

def register():
    for cls in _classes:bpy.utils.register_class(cls)
    bpy.app.handlers.load_pre.append(_reset)
    bpy.app.handlers.undo_pre.append(_invalidate_multi)
    bpy.app.handlers.redo_pre.append(_invalidate_multi)
    bpy.app.handlers.depsgraph_update_post.insert(0,_update)
    bpy.app.timers.register(tick_lock,first_interval=.05,persistent=True)
    install()
    _redraw()

def unregister():
    if bpy.app.timers.is_registered(tick_lock):bpy.app.timers.unregister(tick_lock)
    for hooks,cb in [(bpy.app.handlers.load_pre,_reset),(bpy.app.handlers.depsgraph_update_post,_update),
                     (bpy.app.handlers.undo_pre,_invalidate_multi),(bpy.app.handlers.redo_pre,_invalidate_multi)]:
        if cb in hooks:hooks.remove(cb)
    _detach()
    for cls in reversed(_classes):bpy.utils.unregister_class(cls)
    _redraw()

