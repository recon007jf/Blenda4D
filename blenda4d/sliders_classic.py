# SPDX-License-Identifier: GPL-3.0-or-later
"""Classic style: every number a person drags in the Attribute Manager is a slider, a coloured fill shows where its
value sits. (Modern draws a number field and a slider with a dot instead: sliders.py, which hands Classic's numbers here.)

A setting with a usable range (its soft minimum and maximum, as Blender gives them) is drawn with Blender's own
slider. A count or size with no usable range (Copies on a Cloner, a node group input with no limits, an Array's 1 to
1000) is drawn through a stand-in setting on the same data-block whose range is the next round number above the value:
the fill moves as it is dragged, and typing past the range still works. The stand-in reads and writes the real setting,
so nothing is stored but the real value and Undo keeps working."""
import time

import bpy

INT_STEPS = (10, 25, 50, 100, 250, 500, 1000, 2500, 5000, 10000, 100000, 1000000, 10000000)
FLOAT_STEPS = (1.0, 2.5, 5.0, 10.0, 25.0, 50.0, 100.0, 250.0, 500.0, 1000.0, 10000.0, 100000.0, 1000000.0)
SLOTS = 8                    # stand-ins of one range on one data-block in one drawing of a page
SMALL = 100.0                # a range this wide or less: Blender's own slider, whatever the value
SEEN = 0.2                   # wider ranges: Blender's own slider only while the fill is at least this much of it
_PASS = {"emboss", "icon_only", "expand", "slider", "toggle", "invert_checkbox"}
_FLOAT_KINDS = {"NONE", "FACTOR", "PERCENTAGE", "UNSIGNED", "PIXEL"}
_targets = {}                # (data-block pointer, stand-in name) -> (data-block session id, path to owner, attribute, index)
_count = {}                  # (data-block pointer, family) -> stand-ins handed out in this drawing
_names = []
_range = {}                  # (data-block, owner, attribute, index) -> [how it was drawn, its value, when it changed]
_last_set = [0.0]            # when a number last changed: a drag may be going on, so how it is drawn must hold
HOLD = 1.5


def begin():
    """A panel starts drawing: stand-ins are handed out again in the same order, so a drag keeps its stand-in."""
    _count.clear()


def _real(owner, attr, index):
    v = getattr(owner, attr)
    return v[index] if index >= 0 else v


def _owner(self, t):
    """The setting's owner, looked up again from the data-block: a pointer kept from an earlier drawing can be freed
    (the owner removed, or the data-block deleted and a new one made at the same address), and reading it crashed."""
    uid, path, attr, index = t
    if self.session_uid != uid:                      # another data-block at a freed one's address
        raise ReferenceError(attr)
    return (self.path_resolve(path) if path else self), attr, index


def _getter(name, kind):
    def get(self):
        t = _targets.get((self.as_pointer(), name))
        if t is not None:
            try:
                return kind(_real(*_owner(self, t)))
            except (AttributeError, ReferenceError, TypeError, IndexError, ValueError):
                pass
        return kind(0)
    return get


def _setter(name):
    def set_(self, value):
        t = _targets.get((self.as_pointer(), name))
        if t is None:
            return
        try:
            owner, attr, index = _owner(self, t)
            p = owner.bl_rna.properties[attr]
            value = min(max(value, p.hard_min), p.hard_max)
            if index >= 0:
                arr = list(getattr(owner, attr))
                arr[index] = value
                setattr(owner, attr, arr)
            else:
                setattr(owner, attr, value)
        except (AttributeError, ReferenceError, TypeError, ValueError, KeyError, IndexError):
            pass
        _last_set[0] = time.monotonic()
        if not bpy.app.timers.is_registered(_settle):
            bpy.app.timers.register(_settle, first_interval=HOLD + 0.1)
    return set_


def _settle():
    """After a drag: draw again, so the range fits the new value."""
    if time.monotonic() - _last_set[0] < HOLD:
        return HOLD
    try:
        for window in bpy.context.window_manager.windows:
            for area in window.screen.areas:
                area.tag_redraw()
    except (AttributeError, ReferenceError):
        pass
    return None


def _families():
    for i, top in enumerate(INT_STEPS):
        yield f"i{i}", int, top, 0
    for i, top in enumerate(FLOAT_STEPS):
        yield f"f{i}", float, top, 0.0
        yield f"s{i}", float, top, -top             # a value that may go below zero: the fill starts at -top


STAND_IN = ("b4d_fill_", "b4d_num_")


def real_of(block, ident):
    """(owner, attribute, index) of the real setting a slider stand-in or twin on this data-block reads and writes
    (here or in sliders.py), or None: keys, Variations and the right-click menu act on that one, not the stand-in."""
    if block is None or not isinstance(ident, str) or not ident.startswith(STAND_IN):
        return None
    from . import sliders
    for mod in (__import__(__name__, fromlist=["_targets"]), sliders):
        t = mod._targets.get((block.as_pointer(), ident))
        if t is not None:
            try:
                return mod._owner(block, t)
            except (AttributeError, ReferenceError, TypeError, ValueError, KeyError):
                return None
    return None


class BLENDA4D_OT_key_stand_in(bpy.types.Operator):
    """I (Alt+I) over a number drawn with a slider: the key goes on (comes off) the real setting it shows"""
    bl_idname = "blenda4d.key_stand_in"
    bl_label = "Key the Setting"
    bl_options = {"INTERNAL", "UNDO"}
    delete: bpy.props.BoolProperty(options={"SKIP_SAVE"})

    def invoke(self, context, event):
        found = getattr(context, "property", None)
        if not found or len(found) != 3:
            return {"PASS_THROUGH"}
        owner, ident, _index = found
        real = real_of(getattr(owner, "id_data", None), ident)
        if real is None:
            return {"PASS_THROUGH"}
        owner, attr, index = real
        try:
            if self.delete:
                owner.keyframe_delete(attr, index=index)
            else:
                owner.keyframe_insert(attr, index=index)
        except (RuntimeError, TypeError):
            return {"CANCELLED"}
        for a in context.screen.areas:
            a.tag_redraw()
        return {"FINISHED"}


_keymaps = []


def register():
    bpy.utils.register_class(BLENDA4D_OT_key_stand_in)
    kc = bpy.context.window_manager.keyconfigs.addon
    if kc:
        km = kc.keymaps.new(name="User Interface", space_type="EMPTY")     # over any button, before Blender's own
        _keymaps.append((km, km.keymap_items.new(BLENDA4D_OT_key_stand_in.bl_idname, "I", "PRESS", head=True)))
        kmi = km.keymap_items.new(BLENDA4D_OT_key_stand_in.bl_idname, "I", "PRESS", alt=True, head=True)
        kmi.properties.delete = True
        _keymaps.append((km, kmi))
    for fam, kind, top, low in _families():
        for n in range(SLOTS):
            name = f"b4d_fill_{fam}_{n}"
            if kind is int:
                prop = bpy.props.IntProperty(soft_min=low, soft_max=top, options=set(),
                                             get=_getter(name, int), set=_setter(name))
            else:
                prop = bpy.props.FloatProperty(soft_min=low, soft_max=top, precision=3, options=set(),
                                               get=_getter(name, float), set=_setter(name))
            setattr(bpy.types.ID, name, prop)
            _names.append(name)


def unregister():
    for km, kmi in _keymaps:
        try:
            km.keymap_items.remove(kmi)
        except (ReferenceError, RuntimeError):
            pass
    _keymaps.clear()
    try:
        bpy.utils.unregister_class(BLENDA4D_OT_key_stand_in)
    except RuntimeError:
        pass
    for name in _names:
        try:
            delattr(bpy.types.ID, name)
        except (AttributeError, RuntimeError):
            pass
    _names.clear()
    _targets.clear()
    _range.clear()


def _info(data, prop, index):
    """(type, value, soft min, soft max, unitless) of a single number setting, or None."""
    if not isinstance(prop, str) or prop.startswith('["'):
        return None
    try:
        p = data.bl_rna.properties.get(prop)
    except (AttributeError, ReferenceError):
        return None
    if p is None or p.type not in {"INT", "FLOAT"} or p.is_readonly:
        return None
    if p.subtype.startswith("COLOR") or (p.array_length and index < 0):
        return None
    try:
        v = _real(data, prop, index)
    except (AttributeError, TypeError, IndexError):
        return None
    return p.type, v, p.soft_min, p.soft_max, p.type == "INT" or (p.unit == "NONE" and p.subtype in _FLOAT_KINDS)


def _range_of(typ, v, smin):
    """(family, step) of the stand-in range that fits v, or None (no fill for it)."""
    if typ == "INT":
        if v < 0:
            return None
        steps, fam, need = INT_STEPS, "i", max(1.25 * v, 1)
    else:
        neg = smin < 0
        if v < 0 and not neg:
            return None
        steps, fam, need = FLOAT_STEPS, ("s" if neg else "f"), max(1.25 * abs(v), 0.5)
    i = next((i for i, top in enumerate(steps) if top >= need), None)
    return None if i is None else (fam, i)


def _choose(typ, v, smin, smax, unitless):
    """"OWN" (Blender's slider over the setting's own range), "PLAIN" (a field, no fill) or a stand-in's range."""
    span = smax - smin
    if span <= SMALL or (span <= 1e6 and (v - smin) / span >= SEEN):
        return "OWN"
    return (_range_of(typ, v, smin) if unitless else None) or "PLAIN"


def _held(here, v, fresh):
    """The way a setting was drawn last time while its value is still changing (a drag): changing it mid-drag would
    take the button from under the mouse. Otherwise `fresh()`."""
    now = time.monotonic()
    mem = _range.get(here)
    if mem is not None and mem[1] != v:
        mem[1], mem[2] = v, now
        _last_set[0] = now
        if not bpy.app.timers.is_registered(_settle):
            bpy.app.timers.register(_settle, first_interval=HOLD + 0.1)
    if mem is not None and now - mem[2] < HOLD:
        return mem[0]
    choice = fresh()
    _range[here] = [choice, v, mem[2] if mem is not None else 0.0]
    return choice


def _stand_in(data, prop, index, ident, fam, i):
    """The stand-in's name for this drawing, or None (all taken)."""
    ptr = ident.as_pointer()
    key = (ptr, f"{fam}{i}")
    n = _count.get(key, 0)
    if n >= SLOTS:
        return None
    _count[key] = n + 1
    try:
        path = "" if data == ident else data.path_from_id()
    except (AttributeError, ReferenceError, ValueError):
        return None                                   # no path from the data-block: a plain field instead
    name = f"b4d_fill_{fam}{i}_{n}"
    _targets[(ptr, name)] = (ident.session_uid, path, prop, index)
    return name


def prop(layout, data, prop, **kw):
    """layout.prop, a slider whenever the setting is a number someone drags."""
    if _PASS & kw.keys() or not _names:
        return layout.prop(data, prop, **kw)
    index = kw.get("index", -1)
    info = _info(data, prop, index)
    try:
        ident = data.id_data
        here = (ident.as_pointer(), data.as_pointer(), prop, index)
    except (AttributeError, ReferenceError):
        info = None
    if info is None or ident is None:
        return layout.prop(data, prop, **kw)
    typ, v, smin, smax, unitless = info
    choice = _held(here, v, lambda: _choose(typ, v, smin, smax, unitless))
    if choice == "OWN":
        return layout.prop(data, prop, slider=True, **kw)            # Blender's own slider over its own range
    name = _stand_in(data, prop, index, ident, *choice) if choice != "PLAIN" else None
    if name is None:
        return layout.prop(data, prop, **kw)
    kw.pop("index", None)
    if "text" not in kw:
        kw["text"] = data.bl_rna.properties[prop].name
    return layout.prop(ident, name, slider=True, **kw)
