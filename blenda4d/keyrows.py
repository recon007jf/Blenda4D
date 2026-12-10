# SPDX-License-Identifier: GPL-3.0-or-later
"""Every keyable value Blenda draws is a row of three parts, the way Joseph's reference app works (Dec 9 recordings):

  [key diamond] [name] [value]

The NAME selects. A click picks that row alone, Shift picks every row from the last one picked to this one (in the
order Tab goes), Cmd or Ctrl adds or takes away one row. A picked row's name is orange; in "P . X" only the X is.

The DIAMOND keys, apart from picking. Hollow grey: no animation. Hollow red: animated, no key on this frame. Filled
red: a key on this frame. Yellow: changed since, not keyed yet.
  click             on a row that is not picked: its key on or off, and it becomes the pick.
                    on a picked row: every picked row; keys on all when the clicked one has none here, off when it has.
  Cmd/Ctrl-click    add a key            Shift-click    delete the key here
  Cmd/Ctrl-Shift    delete the whole track

The right-click menu on a name or diamond has an Animation list that acts on the picked rows.

Keys always go onto the real setting. The Coordinates page shows its own Y-up copies (coords.py); a key on one of
those lands on Blender's own Location, Rotation or Scale with Y and Z swapped (timeline_keys.SHOWN / SWAP)."""
import os

import bpy

from . import anim as A
from . import style
from . import timeline_keys as T

DIR = os.path.join(os.path.dirname(__file__), "keyicons")
AXES = "XYZW"
_pcoll = [None]
_picked = []                 # the picked rows' keys, in the order they were picked
_anchor = [None]             # where a Shift range starts
_order = [[], []]            # the rows in Tab order: [this drawing's, the last whole drawing's]
_where = {}                  # row key -> (data-block, path, index) of the real setting
_test_mods = [None]          # tests: (shift, ctrl) to use instead of the keyboard


# --- the pictures -------------------------------------------------------------------------------------------------------
def _icon(name):
    if _pcoll[0] is None:
        import bpy.utils.previews as previews
        pc = previews.new()
        for f in ("none", "track", "key", "track_moved", "key_moved"):
            try:
                p = pc.load(f, os.path.join(DIR, f + ".png"), "IMAGE")
                p.icon_size[:]
                p.image_size[:]
            except Exception:
                pass
        _pcoll[0] = pc
    p = _pcoll[0].get(name)
    return p.icon_id if p is not None else 0


# --- which setting --------------------------------------------------------------------------------------------------------
_COLL = {"OBJECT": "objects", "MATERIAL": "materials", "MESH": "meshes", "CURVE": "curves", "LIGHT": "lights",
         "CAMERA": "cameras", "WORLD": "worlds", "NODETREE": "node_groups", "KEY": "shape_keys", "TEXTURE": "textures",
         "SCENE": "scenes", "LATTICE": "lattices", "META": "metaballs", "SPEAKER": "speakers", "VOLUME": "volumes",
         "POINTCLOUD": "pointclouds", "CURVES": "hair_curves"}


def _ref(block):
    coll = _COLL.get(getattr(block, "id_type", ""))
    if coll and not getattr(block, "is_embedded_data", False):
        return f"{coll}|{block.name}||{T._lib(block)}"
    return T.ref(block)


def real(data, prop, index):
    """(data-block, data path, index) of the setting a row shows; the Coordinates copies give Blender's own."""
    if prop in T.SHOWN and isinstance(data, bpy.types.Object):
        return data, T.SHOWN[prop], (T.SWAP[index] if 0 <= index < 3 else -1)
    block = getattr(data, "id_data", None)
    if block is None:
        return None
    try:
        path = data.path_from_id(prop) if data != block else prop
    except (ValueError, TypeError, AttributeError):
        return None
    return block, path, index


def key_of(found):
    block, path, index = found
    r = _ref(block)
    return f"{r}#{path}#{index}" if r else ""


def _found(key):
    if key in _where:
        return _where[key]
    r, _h, rest = key.partition("#")
    path, _h, index = rest.rpartition("#")
    block = T.resolve(r)
    return (block, path, int(index)) if block is not None else None


def animatable(data, prop):
    """A number, an on/off or a choice that can carry keys."""
    if not isinstance(prop, str) or getattr(data, "id_data", None) is None:
        return False
    if prop.startswith('["'):
        try:
            return isinstance(data[prop[2:-2]], (int, float))
        except (KeyError, TypeError):
            return False
    try:
        p = data.bl_rna.properties.get(prop)
    except (AttributeError, ReferenceError):
        return False
    return (p is not None and p.is_animatable and not p.is_readonly and p.type in {"INT", "FLOAT", "BOOLEAN", "ENUM"}
            and not getattr(p, "is_enum_flag", False))


def _curves(found):
    block, path, index = found
    return T.curves_for(block, path, index)


def _value(block, path, index):
    try:
        v = block.path_resolve(path)
        return v[index] if index >= 0 else v
    except (ValueError, TypeError, IndexError, AttributeError):
        return None


def state(found, frame):
    """"none", "track", "key", "track_moved" or "key_moved" for the setting at this frame."""
    curves = _curves(found)
    if not curves:
        return "none"
    here = any(abs(kp.co.x - frame) < 0.5 for fc in curves for kp in fc.keyframe_points)
    moved = False
    block = found[0]
    for fc in curves:
        v = _value(block, fc.data_path, fc.array_index if fc.array_index >= 0 else -1)
        if v is None or not isinstance(v, (int, float, bool)):
            try:
                v = block.path_resolve(fc.data_path)[fc.array_index]
            except (ValueError, TypeError, IndexError, AttributeError):
                continue
        try:
            if abs(float(v) - fc.evaluate(frame)) > 1e-4 * max(1.0, abs(float(v))):
                moved = True
                break
        except (TypeError, ValueError):
            pass
    return ("key" if here else "track") + ("_moved" if moved else "")


# --- drawing --------------------------------------------------------------------------------------------------------------
def begin():
    """A page starts drawing: the Tab order is collected again (kept from the last whole drawing for Shift ranges)."""
    if _order[0]:
        _order[1] = _order[0]
    _order[0] = []


def _note(key, found):
    _where[key] = found
    if key not in _order[0]:
        _order[0].append(key)


def diamond(layout, data, prop, index=-1, context=None):
    """Draw only the diamond of a setting. Returns its key, or "" when the setting cannot carry keys."""
    found = real(data, prop, index)
    if found is None:
        return ""
    key = key_of(found)
    if not key:
        return ""
    _note(key, found)
    scene = (context or bpy.context).scene
    st = state(found, scene.frame_current)
    layout.prop(scene, f"b4d_kr_{_slot(key)}", text="", icon_value=_icon(st), emboss=False)
    return key


def cell(layout, data, prop, index=-1, name="", letter="", context=None, name_layout=None):
    """Draw the diamond and the name of one row into `layout` (the name into `name_layout` when given; the value is
    the caller's). False when the setting cannot carry keys or cannot be found."""
    key = diamond(layout, data, prop, index, context)
    if not key:
        return False
    picked = key in _picked
    layout = name_layout or layout
    if letter:
        layout.label(text=f"{name} .")
        op = layout.operator("blenda4d.kr_pick", text=letter, emboss=False, depress=picked)
    else:
        op = layout.operator("blenda4d.kr_pick", text=style.fit(name) if style.is_modern() else name, emboss=False,
                             depress=picked)
    op.key = key
    return True


# --- the diamond is an on/off stand-in (on: a key on this frame), so a drag down the diamonds keys, or unkeys, every
# one it passes, as Blender drags across any row of switches. The first one of a press acts on every picked row.
SLOTS = 512
_slot_key = [""] * SLOTS     # stand-in number -> the row's key
_slot_of = {}
_next = [0]
_press = [None, "ADD", 0.0]  # mouse presses counted at the last change, what this press does, when
_test_press = [None]         # tests: the press count to use


def _slot(key):
    i = _slot_of.get(key)
    if i is None:
        i = _next[0]
        _next[0] = (i + 1) % SLOTS
        if _slot_key[i]:
            _slot_of.pop(_slot_key[i], None)
        _slot_key[i], _slot_of[key] = key, i
    return i


def _presses():
    """How many times the left mouse button has gone down (macOS), so a new press is told from a drag going on."""
    if _test_press[0] is not None:
        return _test_press[0]
    try:
        cg = _coregraphics()
        return int(cg.CGEventSourceCounterForEventType(0, 1)) if cg is not None else None
    except (OSError, AttributeError):
        return None


def _key_get(i):
    def get(self):
        f = _found(_slot_key[i]) if _slot_key[i] else None
        if f is None:
            return False
        try:
            return state(f, bpy.context.scene.frame_current).startswith("key")
        except (AttributeError, ReferenceError):
            return False
    return get


def _key_set(i):
    def set_(self, value):
        import time
        key = _slot_key[i]
        if not key or _found(key) is None:
            return
        context = bpy.context
        n, now = _presses(), time.monotonic()
        new = n != _press[0] if n is not None else now - _press[2] > 0.4
        _press[0], _press[2] = n, now
        if new:                                        # the press itself: its row, or every picked row
            shift, ctrl = _mods(None)
            if key not in _picked:
                pick(key)
            keys = targets(key)
            _press[1] = "ALL" if ctrl and shift else "FRAME" if shift else "ADD" if ctrl or value else "FRAME"
        else:                                          # the drag: each row it passes, the same way
            keys = [key]
        if _press[1] == "ADD":
            add_keys(context, keys)
        else:
            delete_keys(context, keys, _press[1])
        _redraw(context)
    return set_


def wants(layout, data, prop, kw):
    """True when `layout.prop(data, prop, **kw)` on a page should be drawn as a key row."""
    from .sliders import _PASS
    try:
        split = layout.use_property_split and layout.use_property_decorate
    except AttributeError:
        return False
    return bool(split) and not (_PASS & kw.keys()) and kw.get("text") != "" and animatable(data, prop)


def _name(data, prop, kw):
    if kw.get("text"):
        return kw["text"]
    if prop.startswith('["'):
        return prop[2:-2]
    return data.bl_rna.properties[prop].name


def row(layout, data, prop, kw, field=None, split=0.4):
    """A page's row for a keyable setting: [diamond] [name] then the value in the value column, the same 40 / 60 split
    the other rows use. `field(layout, index)` draws the value (default: sliders.prop). A vector (Size, a colour is
    one) comes out as a row per part, "Size . X". Returns False when nothing was drawn."""
    from . import sliders
    kw = dict(kw)
    name = _name(data, prop, kw)
    kw.pop("text", None)
    index = kw.pop("index", -1)
    p = None if prop.startswith('["') else data.bl_rna.properties.get(prop)
    parts = [index]
    if p is not None and index < 0 and getattr(p, "is_array", False) and not p.subtype.startswith("COLOR") \
            and p.type in {"INT", "FLOAT"} and 1 < p.array_length <= 4:
        parts = list(range(p.array_length))
    col = layout.column(align=True) if len(parts) > 1 else layout
    for i in parts:
        r = col.row(align=True)
        r.use_property_split = False
        r.use_property_decorate = False
        split = style.name_split(split)                 # Modern: the wider name column
        sp = r.split(factor=split, align=True)
        left = sp.row(align=True)
        if style.is_modern():                           # Modern: a one-unit diamond slot, then the name, so every name
            dia, names = style.name_cell(left)          # starts at the same place
        else:                                           # Classic: the diamond, and the name against the value
            dia = left.row(align=True)
            dia.alignment = "LEFT"
            names = left.row(align=True)
            names.alignment = "RIGHT"
        if not cell(dia, data, prop, i, name, AXES[i] if len(parts) > 1 else "", name_layout=names) and i == parts[0]:
            return False
        right = sliders.wrap(sp.row(align=True))
        if field is not None:
            sliders.COLS[0] = 1.0 - split                  # the value column's share, for a slider the field draws
            try:
                field(right, i)
            finally:
                sliders.COLS[0] = 0.6
        elif i >= 0:
            right.prop(data, prop, index=i, text="", b4d_label=name, b4d_cols=1.0 - split, **kw)
        else:
            right.prop(data, prop, text="", b4d_label=name, b4d_cols=1.0 - split, **kw)
    return True


# --- picking and keying ---------------------------------------------------------------------------------------------------
def _mods(event):
    """(shift, ctrl) of the click. Cmd counts as Ctrl. The keyboard is read from macOS as well, since a click on a
    button may arrive without them."""
    if _test_mods[0] is not None:
        return _test_mods[0]
    shift, ctrl = bool(event and event.shift), bool(event and (event.ctrl or event.oskey))
    try:
        import sys
        if sys.platform == "darwin":
            cg = _coregraphics()
            f = cg.CGEventSourceFlagsState(0)
            shift = shift or bool(f & 0x20000)
            ctrl = ctrl or bool(f & 0x40000) or bool(f & 0x100000)
    except (OSError, AttributeError):
        pass
    return shift, ctrl


_cg = [None]


def _coregraphics():
    """macOS's CoreGraphics, to read the keyboard and the mouse button; None elsewhere."""
    import sys
    if sys.platform != "darwin":
        return None
    if _cg[0] is None:
        import ctypes
        cg = ctypes.cdll.LoadLibrary("/System/Library/Frameworks/CoreGraphics.framework/CoreGraphics")
        cg.CGEventSourceFlagsState.restype = ctypes.c_uint64
        cg.CGEventSourceFlagsState.argtypes = [ctypes.c_int32]
        cg.CGEventSourceCounterForEventType.restype = ctypes.c_uint32
        cg.CGEventSourceCounterForEventType.argtypes = [ctypes.c_int32, ctypes.c_uint32]
        _cg[0] = cg
    return _cg[0]


def pick(key, shift=False, ctrl=False):
    """Change the picked rows the way a click on a name does."""
    if shift and _anchor[0]:
        order = _order[1] if _anchor[0] in _order[1] and key in _order[1] else _order[0]
        if _anchor[0] in order and key in order:
            a, b = sorted((order.index(_anchor[0]), order.index(key)))
            _picked[:] = order[a:b + 1]
            return
    if ctrl:
        if key in _picked:
            _picked.remove(key)
        else:
            _picked.append(key)
        _anchor[0] = key
        return
    _picked[:] = [key]
    _anchor[0] = key


def targets(key):
    """The rows a command on `key` acts on: every picked row when it is one of them, else it alone."""
    if key in _picked:
        return [k for k in _picked if _found(k) is not None]
    return [key]


def add_keys(context, keys):
    frame = context.scene.frame_current
    n = 0
    for k in keys:
        f = _found(k)
        if f is None:
            continue
        block, path, index = f
        try:
            block.keyframe_insert(path, index=index, frame=frame)
            n += 1
        except (TypeError, RuntimeError, ValueError):
            pass
    return n


def delete_keys(context, keys, span):
    curves = [fc for k in keys if _found(k) is not None for fc in _curves(_found(k))]
    n = T.delete(context.scene, curves, span) if curves else 0
    try:
        A.update(context, [fc for fc in curves if fc.id_data is not None and len(fc.keyframe_points)])
    except (AttributeError, ReferenceError, TypeError):
        pass
    return n


def add_tracks(keys):
    n = 0
    for k in keys:
        f = _found(k)
        if f is None:
            continue
        block, path, index = f
        try:
            ad = block.animation_data or block.animation_data_create()
            if ad.action is None:
                ad.action = bpy.data.actions.new(f"{block.name}Action")
            for i in ([index] if index >= 0 else range(len(block.path_resolve(path)))):
                ad.action.fcurve_ensure_for_datablock(block, path, index=i)
                n += 1
        except (TypeError, RuntimeError, ValueError, AttributeError):
            pass
    return n


def _redraw(context):
    A.redraw()
    for w in context.window_manager.windows:
        for a in w.screen.areas:
            if a.type == "PROPERTIES":
                a.tag_redraw()


class _OnRow:
    key: bpy.props.StringProperty(name="Row", options={"SKIP_SAVE", "HIDDEN"})


class BLENDA4D_OT_kr_pick(_OnRow, bpy.types.Operator):
    bl_idname = "blenda4d.kr_pick"
    bl_label = "Pick"
    bl_description = "Pick this setting. Shift: every setting from the last one picked. Cmd: add or take away this one"
    bl_options = {"INTERNAL"}

    def invoke(self, context, event):
        pick(self.key, *_mods(event))
        _redraw(context)
        return {"FINISHED"}

    def execute(self, context):
        pick(self.key)
        _redraw(context)
        return {"FINISHED"}


class BLENDA4D_OT_kr_key(_OnRow, bpy.types.Operator):
    bl_idname = "blenda4d.kr_key"
    bl_label = "Key"
    bl_description = ("Key on or off on this frame (on every picked setting when this one is picked). "
                      "Cmd: add a key. Shift: delete the key. Cmd+Shift: delete the track")
    bl_options = {"REGISTER", "UNDO", "INTERNAL"}

    def invoke(self, context, event):
        return self.run(context, *_mods(event))

    def execute(self, context):
        return self.run(context, False, False)

    def run(self, context, shift, ctrl):
        if self.key not in _picked:
            pick(self.key)
        keys = targets(self.key)
        found = _found(self.key)
        if found is None:
            return {"CANCELLED"}
        if ctrl and shift:
            delete_keys(context, keys, "ALL")
        elif shift:
            delete_keys(context, keys, "FRAME")
        elif ctrl:
            add_keys(context, keys)
        elif state(found, context.scene.frame_current).startswith("key"):
            delete_keys(context, keys, "FRAME")
        else:
            add_keys(context, keys)
        _redraw(context)
        return {"FINISHED"}


ACTIONS = (("ADD_KEY", "Add Keyframe", "Key the picked settings on this frame"),
           ("DEL_KEY", "Delete Keyframe", "Delete the picked settings' keys on this frame"),
           ("NEXT", "Next Keyframe", "Go to the next key of the picked settings"),
           ("PREV", "Previous Keyframe", "Go to the previous key of the picked settings"),
           ("ADD_TRACK", "Add Track", "Give the picked settings a track, with no key yet"),
           ("DEL_TRACK", "Delete Track", "Delete the picked settings' tracks, every key on them"),
           ("COPY_TRACK", "Copy Track", "Remember the picked settings' tracks, every key, to paste onto others"),
           ("PASTE_TRACK", "Paste Track", "Put the copied tracks onto the picked settings, in place of their own keys. "
                                          "Values carry over as they are shown (200 cm onto a rotation is 200 degrees)"),
           ("SHOW_TRACK", "Show Track", "Open the Timeline's Dope Sheet on the picked settings' tracks, their keys "
                                        "selected (Dope Sheet in Blender)"),
           ("SHOW_FCURVE", "Show F-Curve", "Open the Timeline on its curves (F-Curves) with the picked settings' "
                                           "tracks picked (Graph Editor in Blender)"))


class BLENDA4D_OT_kr_anim(_OnRow, bpy.types.Operator):
    bl_idname = "blenda4d.kr_anim"
    bl_label = "Animation"
    bl_options = {"REGISTER", "UNDO", "INTERNAL"}
    action: bpy.props.EnumProperty(items=ACTIONS, options={"SKIP_SAVE"})

    @classmethod
    def description(cls, context, props):
        return {a[0]: a[2] for a in ACTIONS}.get(props.action, "")

    def execute(self, context):
        keys = targets(self.key)
        a = self.action
        if a == "ADD_KEY":
            add_keys(context, keys)
        elif a == "DEL_KEY":
            delete_keys(context, keys, "FRAME")
        elif a == "DEL_TRACK":
            delete_keys(context, keys, "ALL")
        elif a == "ADD_TRACK":
            add_tracks(keys)
        elif a in {"NEXT", "PREV"}:
            curves = [fc for k in keys if _found(k) for fc in _curves(_found(k))]
            f = T.next_frame(curves, context.scene.frame_current, a == "NEXT")
            if f is None:
                self.report({"INFO"}, "No key " + ("after" if a == "NEXT" else "before") + " this frame")
                return {"CANCELLED"}
            context.scene.frame_set(round(f))
        elif a == "COPY_TRACK":
            n = copy_tracks(keys)
            if not n:
                self.report({"INFO"}, "No track to copy")
                return {"CANCELLED"}
            self.report({"INFO"}, f"Copied {n} track" + ("s" if n > 1 else ""))
            return {"FINISHED"}
        elif a == "PASTE_TRACK":
            if not _clip:
                self.report({"INFO"}, "Copy a track first")
                return {"CANCELLED"}
            paste_tracks(context, keys)
        elif a in {"SHOW_TRACK", "SHOW_FCURVE"}:
            if not show_in_timeline(context, keys, "KEYS" if a == "SHOW_TRACK" else "CURVES"):
                self.report({"INFO"}, "No track to show")
                return {"CANCELLED"}
        _redraw(context)
        return {"FINISHED"}


class BLENDA4D_MT_kr_anim(bpy.types.Menu):
    bl_idname = "BLENDA4D_MT_kr_anim"
    bl_label = "Animation"

    def draw(self, context):
        key = getattr(context, "b4d_kr_key", None) or _menu_key[0]
        lay = self.layout
        for i, (ident, label, _tip) in enumerate(ACTIONS):
            if i in (2, 4, 6, 8):
                lay.separator()
            op = lay.operator("blenda4d.kr_anim", text=label)
            op.action = ident
            op.key = key


_menu_key = [""]


def on_row(context):
    """The right-click is on a key row's own name or diamond (not on a value)."""
    bp = getattr(context, "button_prop", None)
    return bool(_hovered_key(context)) and (getattr(context, "button_operator", None) is not None
                                             or (bp is not None and bp.identifier.startswith("b4d_kr_")))


def _hovered_key(context):
    """The row under the mouse when a button menu opens: one of our names or diamonds, or a value field."""
    bo = getattr(context, "button_operator", None)
    k = getattr(bo, "key", None) if bo is not None else None
    if k and type(bo).__name__ in {"BLENDA4D_OT_kr_pick", "BLENDA4D_OT_kr_key"}:
        return k
    bp = getattr(context, "button_prop", None)
    if bp is not None and bp.identifier.startswith("b4d_kr_"):
        return _slot_key[int(bp.identifier[7:])]
    found = T.target(context)
    if found is not None and found[1]:
        try:
            return key_of(found)
        except (AttributeError, ReferenceError):
            return ""
    return ""


def _section(menu, context):
    from . import switch as sw
    if not sw.is_on():
        return
    key = _hovered_key(context)
    if not key or _found(key) is None:
        return
    _menu_key[0] = key
    lay = menu.layout
    lay.separator()
    if hasattr(lay, "context_string_set"):
        lay.context_string_set("b4d_kr_key", key)
    lay.menu("BLENDA4D_MT_kr_anim", icon="KEYFRAME")


# --- copying tracks, showing curves --------------------------------------------------------------------------------------
_clip = []                   # copied tracks, one per picked row: [(factor, [(part, [key, ...]), ...])]


def _factor(path):
    """Blender's value times this is the number a row shows: metres to centimetres, radians to degrees."""
    import math
    tail = path.rsplit(".", 1)[-1]
    if tail in {"location", "delta_location"}:
        return 100.0
    if tail in {"rotation_euler", "delta_rotation_euler"}:
        return 180.0 / math.pi
    return 1.0


def _keys_of(fc):
    return [(tuple(k.co), tuple(k.handle_left), tuple(k.handle_right), k.interpolation, k.easing,
             k.handle_left_type, k.handle_right_type) for k in fc.keyframe_points]


def copy_tracks(keys):
    """Remember the rows' tracks; how many tracks."""
    _clip.clear()
    n = 0
    for k in keys:
        f = _found(k)
        curves = _curves(f) if f else []
        if curves:
            _clip.append((_factor(f[1]), [(fc.array_index, _keys_of(fc)) for fc in curves]))
            n += len(curves)
    return n


def paste_tracks(context, keys):
    """The copied tracks onto the rows, in order (one copied track goes onto every row), each in place of the row's
    own keys. How many tracks were written."""
    n = 0
    for j, k in enumerate(keys):
        f = _found(k)
        if f is None:
            continue
        block, path, index = f
        factor, parts = _clip[j if j < len(_clip) else -1] if len(_clip) > 1 else _clip[0]
        scale = _factor(path)
        scale = factor / scale if scale else 1.0
        try:
            ad = block.animation_data or block.animation_data_create()
            if ad.action is None:
                ad.action = bpy.data.actions.new(f"{block.name}Action")
        except (AttributeError, RuntimeError):
            continue
        if index >= 0:
            pairs = [(index, parts[0][1])]
        else:
            pairs = list(parts)
        for part, kps in pairs:
            try:
                fc = ad.action.fcurve_ensure_for_datablock(block, path, index=part)
            except (TypeError, RuntimeError, ValueError):
                continue
            fc.keyframe_points.clear()
            for co, hl, hr, interp, ease, tl, tr in kps:
                kp = fc.keyframe_points.insert(co[0], co[1] * scale, options={"FAST"})
                kp.interpolation, kp.easing = interp, ease
                kp.handle_left_type, kp.handle_right_type = tl, tr
                kp.handle_left = (hl[0], hl[1] * scale)
                kp.handle_right = (hr[0], hr[1] * scale)
            fc.update()
            n += 1
    try:
        context.view_layer.update()
    except AttributeError:
        pass
    return n


def _open_timeline(context, mode_):
    from . import roles, timeline_edit as E
    if roles.areas(context.screen, "TL_EDIT"):
        E.set_mode(context.workspace, mode_)
        return
    try:
        bpy.ops.blenda4d.tl_dock(mode=mode_)
    except RuntimeError:
        E.set_mode(context.workspace, mode_)


def show_in_timeline(context, keys, mode_):
    """The Timeline open (Dope Sheet for Show Track, F-Curves for Show F-Curve) with these rows' tracks picked and the
    view fitted to their keys. Show Track also selects every key on them; Show F-Curve lists only them."""
    from . import timeline_edit as E
    curves = [fc for k in keys if _found(k) for fc in _curves(_found(k))]
    if not curves:
        return False
    rows = set()
    for ob in E.shown_objects(context):
        mine = {c.as_pointer() for c in A.all_of(ob)}
        for c in curves:
            if c.as_pointer() in mine:
                E._folded.discard(f"o:{ob.name}")
                rows.add(f"t:{ob.name}:{E.track_key(c)}")
    if mode_ == "KEYS":
        mine = {c.as_pointer() for c in curves}
        for fc in E.all_curves(context):
            on = fc.as_pointer() in mine
            for kp in fc.keyframe_points:
                kp.select_control_point = kp.select_left_handle = kp.select_right_handle = on
    _open_timeline(context, mode_)
    E._picked.clear()
    E._picked.update(rows)
    E.focus(mode_, rows, only=mode_ == "CURVES")
    return True


# --- keys made on the Coordinates copies before Dec 9 -------------------------------------------------------------------
def _shown_to_real(prop, v):
    import math
    if prop == "b4d_pos":
        return v * 0.01                                  # centimetres to metres (coords.SCALE)
    if prop == "b4d_rot":
        return math.radians(v)
    return v


def move_old_keys():
    """Keys that the old key dots put on the Coordinates copies (b4d_pos, b4d_rot, b4d_scale) animate nothing. They are
    moved onto Blender's own Location, Rotation and Scale, Y and Z swapped and in Blender's units. How many moved."""
    n = 0
    for ob in bpy.data.objects:
        old = [fc for fc in A.curves_of(ob) if fc.data_path in {"b4d_pos", "b4d_rot", "b4d_scale"}]
        if not old or ob.library is not None:
            continue
        act = ob.animation_data.action
        for fc in old:
            path, index = T.SHOWN[fc.data_path], T.SWAP[fc.array_index] if fc.array_index < 3 else fc.array_index
            try:
                new = act.fcurve_ensure_for_datablock(ob, path, index=index)
            except (TypeError, RuntimeError, AttributeError):
                continue
            for kp in fc.keyframe_points:
                k = new.keyframe_points.insert(kp.co.x, _shown_to_real(fc.data_path, kp.co.y), options={"FAST"})
                k.interpolation = kp.interpolation
                n += 1
            new.update()
            T._drop(fc)
    return n


@bpy.app.handlers.persistent
def _on_load(_dummy=None):
    try:
        move_old_keys()
    except (AttributeError, ReferenceError, RuntimeError):
        pass


class BLENDA4D_OT_kr_name(bpy.types.Operator):
    """A setting's name in a row with no diamond (Modern): drawn as the keyable rows' names are, so they line up"""
    bl_idname = "blenda4d.kr_name"
    bl_label = ""
    bl_options = {"INTERNAL"}

    @classmethod
    def description(cls, context, properties):
        return ""

    def execute(self, context):
        return {"CANCELLED"}


classes = (BLENDA4D_OT_kr_pick, BLENDA4D_OT_kr_name, BLENDA4D_OT_kr_key, BLENDA4D_OT_kr_anim, BLENDA4D_MT_kr_anim)


def register():
    for c in classes:
        bpy.utils.register_class(c)
    for i in range(SLOTS):
        setattr(bpy.types.Scene, f"b4d_kr_{i}", bpy.props.BoolProperty(
            name="Key", options=set(), get=_key_get(i), set=_key_set(i),
            description="Key on or off on this frame (every picked setting when this one is picked); drag down "
                        "the diamonds to do the same to each. Cmd: add. Shift: delete. Cmd+Shift: delete the track"))
    bpy.types.UI_MT_button_context_menu.append(_section)
    bpy.app.handlers.load_post.append(_on_load)
    bpy.app.timers.register(lambda: _on_load() and None, first_interval=1.0)   # the file already open


def unregister():
    for i in range(SLOTS):
        try:
            delattr(bpy.types.Scene, f"b4d_kr_{i}")
        except AttributeError:
            pass
    if _on_load in bpy.app.handlers.load_post:
        bpy.app.handlers.load_post.remove(_on_load)
    bpy.types.UI_MT_button_context_menu.remove(_section)
    for c in reversed(classes):
        bpy.utils.unregister_class(c)
    if _pcoll[0] is not None:
        import bpy.utils.previews as previews
        previews.remove(_pcoll[0])
        _pcoll[0] = None
