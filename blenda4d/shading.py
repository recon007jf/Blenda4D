# SPDX-License-Identifier: GPL-3.0-or-later
"""A light's linking lists: every light gets two independent lists — the objects this light's direct illumination
reaches, and the objects it casts a shadow from. An object can be lit but shadowless, or shadowed but not lit;
indirect (bounced) light is never touched. The Light Linking list shows on the light's own tab, one row per object; a Shadow Linking
button on each row toggles that object in the light's shadow list, which is what Object.light_linking.blocker_collection is for. Every change is written to Blender's own light-linking collections
(Object.light_linking.receiver_collection and .blocker_collection), so EEVEE and Cycles honour the lists in the
viewport and in the final render alike.

The lists live on the light (ob.b4d_shading, one channel per section); the collections are reconciled from them
whenever the page is drawn or a control changes. Reconcile only writes what differs, so a light keeps whatever
linking it already had until the tab is used, and undo and hand edits stay consistent. An empty Light Linking
list in Include mode switches the channel off by linking the light to its own receiver collection — a receiver
no other object shares, so it lights nothing. The Shadow Linking list has no self-link: an empty one simply
leaves shadow linking off."""
import bpy

# (channel key, section label, the light_linking attribute it reconciles into)
CHANNELS = (("LIGHT", "Light Linking", "receiver_collection"),
            ("SHADOW", "Shadow Linking", "blocker_collection"))

_SELECTED = {}        # light name -> (channel key, row index): the row Alt+R acts on
_AM_LIGHT = [None]    # the light whose Linking page was drawn last: Alt+R acts on its selected row
_LINK_TABS = ("LIGHT_LINKING",)   # the tabs whose list a drag fills; the shadow list is managed per row


# --- the data on a light ------------------------------------------------------------------------------------------
class B4DShadingEntry(bpy.types.PropertyGroup):
    """One row of a linking list: an object, its switch, and whether its hierarchy follows."""

    ob: bpy.props.PointerProperty(type=bpy.types.Object)
    on: bpy.props.BoolProperty(
        name="On", default=True,
        description="Include mode: checked = the light affects this object. "
                    "Exclude mode: checked = the light does not affect it.")
    children: bpy.props.BoolProperty(name="Children", default=False,
                                     description="Apply to children in hierarchy.")


class B4DShadingChannel(bpy.types.PropertyGroup):
    """One linking section: its mode and its rows."""

    key: bpy.props.StringProperty()          # "LIGHT" or "SHADOW"
    mode: bpy.props.EnumProperty(items=(("EXCLUDE", "Exclude", ""), ("INCLUDE", "Include", "")),
                                 default="EXCLUDE")
    entries: bpy.props.CollectionProperty(type=B4DShadingEntry)


_CREATE_MODE = {"LIGHT": "EXCLUDE", "SHADOW": "INCLUDE"}
# The mode a new channel starts in. The Light Linking list excludes by default;
# the Shadow Linking list includes, so that adding an object with the Shadow button means it casts a shadow,
# which is what the button's tooltip says. A channel made before this mapping keeps the mode it was saved with.


def _channel(light_ob, key, create=False):
    """A light's channel by key, created on request."""
    for ch in light_ob.b4d_shading:
        if ch.key == key:
            return ch
    if not create:
        return None
    ch = light_ob.b4d_shading.add()
    ch.key = key
    ch.mode = _CREATE_MODE.get(key, "EXCLUDE")
    return ch


# --- deferred writes: a draw callback may read IDs but never write them, so everything that mutates runs from a
# timer the moment after the frame instead ---------------------------------------------------------------------------
_PENDING = {}
_TIMER = [False]


def _schedule(light_ob, action="reconcile"):
    """Queue an adopt or reconcile for the next moment (keyed by light name; the last action wins)."""
    if light_ob is None:
        return
    _PENDING[light_ob.name] = action
    if not _TIMER[0]:
        _TIMER[0] = True
        bpy.app.timers.register(_run_pending, first_interval=0.05)


def _run_pending():
    """The queued adopts and reconciles — outside any draw callback, where writing IDs is allowed."""
    _TIMER[0] = False
    for name, action in list(_PENDING.items()):
        del _PENDING[name]
        ob = bpy.data.objects.get(name)
        if ob is None or ob.type != "LIGHT":
            continue
        if action == "adopt":
            _adopt(ob)
        _reconcile(ob)
    win = bpy.context.window
    if win is not None:
        for area in win.screen.areas:
            if area.type == "PROPERTIES":
                area.tag_redraw()                      # the page shows the settled state
    return None


# --- keeping the native collections in line with the tab -------------------------------------------------------------
def _want(light_ob, ch):
    """The (object, INCLUDE/EXCLUDE) pairs this channel should hold — the entries, their children, and the
    self-link that switches an empty Light Linking list off. The Shadow Linking list has no self-link, so an
    empty one wants no collection at all."""
    if ch is None:
        return []
    inc, exc, seen = [], [], set()
    for e in ch.entries:
        ob = e.ob
        if ob is None or ob == light_ob:
            continue
        seen.add(ob.name)
        if not e.on:
            continue                                   # affected: no link for it or its children
        (inc if ch.mode == "INCLUDE" else exc).append(ob)
        if e.children:
            for child in ob.children_recursive:
                if child.name not in seen and child != light_ob:
                    seen.add(child.name)
                    (inc if ch.mode == "INCLUDE" else exc).append(child)
    if ch.mode == "INCLUDE" and not inc and ch.key == "LIGHT":
        inc = [light_ob]                               # the light links itself: it reaches nothing (the shadow
                                                       # list has no such self-link: empty means no restriction)
    return [(ob, "INCLUDE") for ob in inc] + [(ob, "EXCLUDE") for ob in exc]


def _shared(coll, light_ob, attr):
    """Whether another light points at this same collection. A duplicated light does — Blender copies the
    pointer, not the collection — and one write would then change both lights' lists."""
    for ob in bpy.data.objects:
        if ob is light_ob or ob.type != "LIGHT":
            continue
        if getattr(ob.light_linking, attr, None) is coll:
            return True
    return False


def _reconcile_channel(light_ob, ch, coll, attr):
    """Make one collection hold exactly the wanted links — unlinking, linking and restating only what differs."""
    want = _want(light_ob, ch)
    want_map = {}
    for ob, state in want:
        want_map[ob.name] = state
    if attr == "blocker_collection" and not want_map:
        if coll is not None:
            setattr(light_ob.light_linking, attr, None)   # an empty Shadow list leaves shadow linking off
        return
    if coll is not None and _shared(coll, light_ob, attr):
        coll = coll.copy()                             # a duplicate shares the original's collection: take our own
        coll.name = ("Light Linking for " if attr == "receiver_collection"
                     else "Shadow Linking for ") + light_ob.name
        setattr(light_ob.light_linking, attr, coll)
    if coll is None:
        if not want_map:
            return                                     # nothing wanted and nothing there: the channel stays off
        coll = bpy.data.collections.new(("Light Linking for " if attr == "receiver_collection"
                                         else "Shadow Linking for ") + light_ob.name)
        setattr(light_ob.light_linking, attr, coll)
    for ob in list(coll.objects):
        if ob.name not in want_map:
            coll.objects.unlink(ob)
    have = {o.name for o in coll.objects}
    for ob, _state in want:
        if ob.name not in have:
            coll.objects.link(ob)
    for co, ob in zip(coll.collection_objects, coll.objects):   # both lists walk the same links, in the same order
        state = want_map.get(ob.name)
        if state and co.light_linking.link_state != state:
            co.light_linking.link_state = state


def _reconcile(light_ob):
    """Bring both of a light's linking collections in line with its linking lists."""
    for _key, _label, attr in CHANNELS:
        _reconcile_channel(light_ob, _channel(light_ob, _key),
                           getattr(light_ob.light_linking, attr), attr)


def _needs_reconcile(light_ob):
    """Whether any channel's links differ from what the light's collections hold — a read-only check, so a
    draw callback may run it."""
    for _key, _label, attr in CHANNELS:
        ch = _channel(light_ob, _key)
        want = {}
        for ob, state in _want(light_ob, ch):
            want[ob.name] = state
        coll = getattr(light_ob.light_linking, attr)
        if coll is None:
            if want:
                return True
            continue
        have = {o.name: co.light_linking.link_state
                for o, co in zip(coll.objects, coll.collection_objects)}
        if have != want:
            return True
    return False


def _adopt(light_ob):
    """Bring linking collections made with Blender's own UI into the tab, once, before the first change makes
    channels of its own — the collections the light already had are its state until then. Every light gets
    both channels, so the page always has something to draw from."""
    if len(light_ob.b4d_shading):
        return
    for key, _label, attr in CHANNELS:
        ch = _channel(light_ob, key, create=True)
        coll = getattr(light_ob.light_linking, attr)
        if coll is None:
            continue
        states = [co.light_linking.link_state for co in coll.collection_objects]
        ch.mode = "INCLUDE" if "INCLUDE" in states else "EXCLUDE"
        for co, ob in zip(coll.collection_objects, coll.objects):
            e = ch.entries.add()
            e.ob = ob
            e.on = co.light_linking.link_state == ch.mode


# --- the page ----------------------------------------------------------------------------------------------------------
def _page_body(col, ob, key, label, empty_hint="Drag objects here to add."):
    """One linking section (drawn by the Attribute Manager for a light object). A draw callback may read IDs
    but never write them, so adopting the light's state and any fix-up the collections need are queued for a
    timer the moment after the frame."""
    if ob.type != "LIGHT":
        col.label(text="This object is not a light")
        return
    if not len(ob.b4d_shading):
        _schedule(ob, "adopt")                         # first draw: bring the light's linking state into the tab
    _section(col, ob, _channel(ob, key), key, label, empty_hint)
    if ob.name not in _PENDING and _needs_reconcile(ob):
        _schedule(ob)                                  # lists and collections disagree: bring them in line


def _in_channel(light_ob, key, ob):
    """Whether an object sits in one of a light's linking lists. A read, so a draw callback may ask."""
    ch = _channel(light_ob, key)
    return ch is not None and any(e.ob == ob for e in ch.entries)


def page(col, ob):
    """The Light Linking tab: the Light Linking list. The Shadow list has no section of its own — each row's
    Shadow button adds or removes that object from it."""
    _AM_LIGHT[0] = ob.name if ob is not None else None   # Alt+R acts on the light whose page was drawn last:
                                                         # a row click makes the listed object active, not the light
    _page_body(col, ob, "LIGHT", "Light Linking")


def _section(col, ob, ch, key, label, empty_hint="Drag objects here to add."):
    """One section: its header, the mode row, and the list."""
    from . import style
    box = col.box()
    box.label(text=label)
    row = box.row(align=True)
    if ch is None:                                     # the frame before adoption: the defaults, read-only
        row.label(text="Mode")
        row.label(text="Include" if _CREATE_MODE.get(key) == "INCLUDE" else "Exclude")
    else:
        row.use_property_decorate = False             # no keyframe diamond beside Mode: linking is not keyed here
        row.prop(ch, "mode", text="Mode")
    items = box.box()                                 # the drop area: a line above and below frames it as a list
    items.separator()
    if ch is None or not len(ch.entries):
        items.label(text=empty_hint, icon="INFO")
        items.label(text="")                          # a list of at least three rows, even when empty
        items.label(text="")
    else:
        for j, e in enumerate(ch.entries):
            line = items.row(align=True)
            line.use_property_decorate = False     # a list row carries no animate-property button
            sp = line.split(factor=0.6, align=True)    # a name column and a control column, like the page rows
            nam = sp.row(align=True)
            nam.alignment = "LEFT"                 # the object names start at the left edge, in both styles
            if e.ob is None:
                nam.label(text="(gone)", icon="ERROR")
            else:
                from . import managers
                op = nam.operator("blenda4d.shading_row", text=e.ob.name, emboss=False,
                                  **managers.type_icon_kw(e.ob))
                op.light, op.channel, op.index = ob.name, ch.key, j
            ctl = sp.row(align=True)               # the controls sit at the row's right edge, clear of the name
            ctl.alignment = "RIGHT"
            ctl.prop(e, "on", text="")
            # Classic widens this first gap so on/off clears Shadow as far as Shadow clears Children; Modern keeps its own spacing
            ctl.label(text="   " if not style.is_modern() else "  ")
            emb = style.is_modern()                # Classic: the two icon buttons carry no frame, like the X
            sh_on = _in_channel(ob, "SHADOW", e.ob)
            sh = ctl.operator("blenda4d.shading_shadow", text="", emboss=emb or sh_on,
                              depress=sh_on,
                              **style.pic_any_kw("shadow_link", icon="LIGHT"))
            sh.light, sh.channel, sh.index = ob.name, ch.key, j
            ctl.label(text="  ")
            ctl.prop(e, "children", text="", toggle=True, emboss=emb or e.children, **style.pic_any_kw("hierarchy", icon="GROUP"))
            ctl.label(text="  ")
            r = ctl.operator("blenda4d.shading_remove", text="", icon="X", emboss=False)
            r.light, r.channel, r.index = ob.name, ch.key, j
    items.separator()


# --- adding objects ---------------------------------------------------------------------------------------------------
def _add(light_ob, key, obj):
    """Append one object to a channel's list; returns None when added, else the reason it was refused."""
    if obj is None:
        return "No object"
    if obj == light_ob:
        return "A light cannot list itself"
    if obj.type == "VOLUME" or obj.get("b4d_type") == "volume":
        return "Volume objects are not compatible with light linking"
    ch = _channel(light_ob, key, create=True)
    if any(e.ob == obj for e in ch.entries):
        return f"{obj.name} is already in the list"
    e = ch.entries.add()
    e.ob = obj
    e.on = True
    e.children = False
    _reconcile(light_ob)
    return None


def _over_properties(context, event):
    """The pointer is over the Property Editor, where the Attribute Manager lives."""
    for area in context.window.screen.areas:
        if (area.type == "PROPERTIES" and area.x <= event.mouse_x < area.x + area.width
                and area.y <= event.mouse_y < area.y + area.height):
            return True
    return False


def _light_under(context):
    """The active light while a linking tab shows its list, if any."""
    ob = context.view_layer.objects.active
    if ob is None or ob.type != "LIGHT":
        return None
    if getattr(context.window_manager, "b4d_am_tab", "") not in _LINK_TABS:
        return None
    return ob


def over(context, event):
    """A drag out of the Object Manager is over the Property Editor showing a light's linking tab: the list
    takes the drop."""
    return _light_under(context) is not None and _over_properties(context, event)


def drop(context, objects, event):
    """A drag out of the Object Manager let go over a light's Linking tab: append the objects to its list."""
    if not _over_properties(context, event):
        return False
    ob = _light_under(context)
    if ob is None:
        return False
    key = "LIGHT"                                      # the drag fills the Light Linking list; the Shadow list
                                                      # is managed per row with its Shadow button
    added, volumes = 0, []
    for o in objects:
        why = _add(ob, key, o)
        if why is None:
            added += 1
        elif o.type == "VOLUME" or o.get("b4d_type") == "volume":
            volumes.append(o.name)
    if volumes:
        _flash(context, "Volume objects are not compatible with light linking: " + ", ".join(volumes))
    return added > 0 or bool(volumes)


def _flash(context, text):
    """A short banner over the Property Editor — a refused drop has nowhere else to speak."""
    for area in context.window.screen.areas:
        if area.type == "PROPERTIES":
            area.header_text_set(text)

    def clear():
        win = bpy.context.window
        if win:
            for area in win.screen.areas:
                if area.type == "PROPERTIES":
                    area.header_text_set(None)
        return None

    bpy.app.timers.register(clear, first_interval=2.5)


# --- the controls ----------------------------------------------------------------------------------------------------
class B4D_OT_shading_row(bpy.types.Operator):
    """Select a row of a linking list, and the object it names, in the viewport and the Object Manager."""

    bl_idname = "blenda4d.shading_row"
    bl_label = "Linking Row"
    bl_options = {"REGISTER"}

    light: bpy.props.StringProperty()
    channel: bpy.props.StringProperty()
    index: bpy.props.IntProperty()

    def execute(self, context):
        ob = bpy.data.objects.get(self.light)
        ch = _channel(ob, self.channel) if ob is not None else None
        if ch is None or not 0 <= self.index < len(ch.entries):
            return {"CANCELLED"}
        _SELECTED[ob.name] = (self.channel, self.index)
        target = ch.entries[self.index].ob
        if target is not None:
            vl = context.view_layer
            try:
                target.select_set(True)
                vl.objects.active = target
            except (RuntimeError, ReferenceError):     # not in this view layer
                pass
        return {"FINISHED"}


class B4D_OT_shading_remove(bpy.types.Operator):
    """Remove one object from a linking list."""

    bl_idname = "blenda4d.shading_remove"
    bl_label = "Remove from List"
    bl_options = {"REGISTER", "UNDO"}

    light: bpy.props.StringProperty()
    channel: bpy.props.StringProperty()
    index: bpy.props.IntProperty()

    def execute(self, context):
        ob = bpy.data.objects.get(self.light)
        ch = _channel(ob, self.channel) if ob is not None else None
        if ch is None or not 0 <= self.index < len(ch.entries):
            return {"CANCELLED"}
        ch.entries.remove(self.index)
        _reconcile(ob)
        return {"FINISHED"}


class B4D_OT_shading_toggle_row(bpy.types.Operator):
    """Alt+R: toggle the switch and the children toggle of the selected row together."""

    bl_idname = "blenda4d.shading_toggle_row"
    bl_label = "Toggle Linking Row"
    bl_description = "Toggle the switch and the children toggle of the selected linking row together"
    bl_options = {"REGISTER", "UNDO"}

    def execute(self, context):
        # a row click makes the listed object the active one, so the light is the one whose page was drawn
        # last; the active object is only the fallback for a light that was never drawn
        ob = bpy.data.objects.get(_AM_LIGHT[0]) if _AM_LIGHT[0] else None
        if ob is None:
            ob = context.view_layer.objects.active
        sel = _SELECTED.get(ob.name) if ob is not None else None
        if sel is None:
            return {"CANCELLED"}
        ch = _channel(ob, sel[0])
        if ch is None or not 0 <= sel[1] < len(ch.entries):
            return {"CANCELLED"}
        e = ch.entries[sel[1]]
        e.on = not e.on
        e.children = not e.children
        _reconcile(ob)
        return {"FINISHED"}


class B4D_OT_shading_shadow(bpy.types.Operator):
    """Toggle one object in the light's Shadow Linking list: the objects it casts a shadow from."""

    bl_idname = "blenda4d.shading_shadow"
    bl_label = "Shadow Linking"
    bl_description = "Add or remove this object from the light's Shadow Linking list — the objects it casts a shadow from"
    bl_options = {"REGISTER", "UNDO"}

    light: bpy.props.StringProperty()
    channel: bpy.props.StringProperty()
    index: bpy.props.IntProperty()

    def execute(self, context):
        ob = bpy.data.objects.get(self.light)
        src = _channel(ob, self.channel) if ob is not None else None
        if src is None or not 0 <= self.index < len(src.entries):
            return {"CANCELLED"}
        target = src.entries[self.index].ob
        if target is None:
            return {"CANCELLED"}
        ch = _channel(ob, "SHADOW", create=True)
        for i, e in enumerate(ch.entries):
            if e.ob == target:
                ch.entries.remove(i)
                break
        else:
            e = ch.entries.add()
            e.ob = target
            e.on = True
            e.children = False
        _reconcile(ob)
        return {"FINISHED"}


# --- registration ----------------------------------------------------------------------------------------------------
_CLASSES = (B4DShadingEntry, B4DShadingChannel, B4D_OT_shading_row, B4D_OT_shading_remove,
            B4D_OT_shading_toggle_row, B4D_OT_shading_shadow)


def _register_data():
    for cls in _CLASSES:
        bpy.utils.register_class(cls)
    bpy.types.Object.b4d_shading = bpy.props.CollectionProperty(type=B4DShadingChannel)


def _unregister_data():
    if hasattr(bpy.types.Object, "b4d_shading"):
        del bpy.types.Object.b4d_shading
    for cls in reversed(_CLASSES):
        bpy.utils.unregister_class(cls)


def register():
    _register_data()
    from . import managers
    if drop not in managers.OM_DROP:
        managers.OM_DROP.append(drop)                  # after the pages that take a whole drop
    if over not in managers.OM_OVER:
        managers.OM_OVER.append(over)


def unregister():
    from . import managers
    if drop in managers.OM_DROP:
        managers.OM_DROP.remove(drop)
    if over in managers.OM_OVER:
        managers.OM_OVER.remove(over)
    _unregister_data()