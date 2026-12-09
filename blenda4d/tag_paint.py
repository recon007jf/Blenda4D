# SPDX-License-Identifier: GPL-3.0-or-later
"""Paint a Vertex Map or Vertex Color tag on its object.

Pick the tag in the Object Manager and click Paint on its page (or choose Tools > Paint): the object goes into painting
and the tag's page shows the Paint tool's settings: Mode (Absolute paints the Strength value, Add and Subtract change
what is there, Ctrl turns one into the other, Smooth evens out hard edges), Strength, Radius in screen pixels and, for a
Vertex Color tag, the Color. Apply All does the same to every point at once. An object with no such tag gets one when
painting starts.

Underneath it is Blender's Weight Paint (a Vertex Map is a vertex group) and Vertex Paint (a Vertex Color is a colour
attribute), with brushes of Blenda's own (".Blenda Paint ..." in the file), so Blender's own brushes are left as they
were. Blender's brush shelf stays hidden."""
import bpy

from . import field_tags as ft

KEYS = ("VERTEX_MAP", "VERTEX_COLOR")
BLENDER_MODE = {"VERTEX_MAP": "WEIGHT_PAINT", "VERTEX_COLOR": "VERTEX_PAINT"}
CONTEXT_MODE = {"PAINT_WEIGHT": "VERTEX_MAP", "PAINT_VERTEX": "VERTEX_COLOR"}
MODES = [("ABSOLUTE", "Absolute", "Paint the Strength value itself, whatever was there"),
         ("ADD", "Add", "Add to what is there (hold Ctrl to subtract)"),
         ("SUBTRACT", "Subtract", "Take away from what is there (hold Ctrl to add)"),
         ("SMOOTH", "Smooth", "Even out hard edges between values")]
BRUSHES = {("VERTEX_MAP", False): ".Blenda Paint Weight", ("VERTEX_MAP", True): ".Blenda Smooth Weight",
           ("VERTEX_COLOR", False): ".Blenda Paint Color", ("VERTEX_COLOR", True): ".Blenda Smooth Color"}
BLEND = {"ABSOLUTE": "MIX", "ADD": "ADD", "SUBTRACT": "SUB"}


# --- which tag is being painted ----------------------------------------------------------------------------------------
def painting(context):
    """(object, key) while one of these tags is being painted, else (None, None)."""
    key = CONTEXT_MODE.get(context.mode)
    ob = context.view_layer.objects.active if context.view_layer else None
    if key is None or ob is None or not ft.has(ob, key):
        return None, None
    return ob, key


def _tag(context, ob, key):
    """The tag to paint: the one whose page is open, else the object's first of that kind."""
    return ft.entry(ob, key)[1]


def target(ob, key, t):
    """The vertex group or colour attribute the tag paints into, made when missing."""
    if key == "VERTEX_MAP":
        vg = ob.vertex_groups.get(t.name) or ob.vertex_groups.new(name=t.name)
        ob.vertex_groups.active_index = vg.index
        return vg
    me = ob.data
    at = me.color_attributes.get(t.name)
    if at is None:
        at = me.color_attributes.new(t.name, "FLOAT_COLOR", "POINT")
        at.data.foreach_set("color", [1.0] * (4 * len(at.data)))          # a new Vertex Color tag is white
    me.color_attributes.active_color = at
    try:
        me.attributes.active_color = at
    except (AttributeError, TypeError):
        pass
    return at


# --- the brush -------------------------------------------------------------------------------------------------------
def _paint_settings(context, key):
    ts = context.tool_settings
    return ts.weight_paint if key == "VERTEX_MAP" else ts.vertex_paint


def _brush(key, smooth):
    name = BRUSHES[(key, smooth)]
    b = bpy.data.brushes.get(name)
    if b is None:
        b = bpy.data.brushes.new(name, mode=BLENDER_MODE[key])
        if key == "VERTEX_MAP":
            b.weight_brush_type = "BLUR" if smooth else "DRAW"
        else:
            b.vertex_brush_type = "BLUR" if smooth else "DRAW"
    return b


def _activate(context, key, b):
    ps = _paint_settings(context, key)
    if ps.brush == b:
        return True
    b.asset_mark()                                     # Blender picks a brush only as an asset; it stops being one after
    try:
        bpy.ops.brush.asset_activate(asset_library_type="LOCAL", asset_library_identifier="", relative_asset_identifier=f"Brush/{b.name}")
    except RuntimeError as ex:
        print("Blenda 4D: paint brush", ex)
    finally:
        b.asset_clear()
    return ps.brush == b


def _put(owner, brush, attr, flag, value):
    """Set on the brush, and on Blender's shared settings when those are what the brush uses."""
    setattr(brush, attr, value)
    if owner is not None and getattr(owner, flag, False):
        setattr(owner, attr, value)


def apply(context):
    """Bring the brush in line with the Paint tool's settings. True when painting."""
    ob, key = painting(context)
    if ob is None:
        return False
    wm = context.window_manager
    smooth = wm.b4d_paint_mode == "SMOOTH"
    b = _brush(key, smooth)
    _activate(context, key, b)
    u = getattr(_paint_settings(context, key), "unified_paint_settings", None)
    s = wm.b4d_paint_strength / 100.0
    _put(u, b, "size", "use_unified_size", max(1, int(round(wm.b4d_paint_radius * 2))))
    if not smooth:
        b.blend = BLEND[wm.b4d_paint_mode]
    if key == "VERTEX_MAP":
        absolute = wm.b4d_paint_mode == "ABSOLUTE"      # Absolute: the value painted is Strength itself, laid on fully
        _put(u, b, "strength", "use_unified_strength", 1.0 if absolute else s)
        if not smooth:
            _put(u, b, "weight", "use_unified_weight", s if absolute else 1.0)
    else:
        _put(u, b, "strength", "use_unified_strength", s)
        if not smooth:
            _put(u, b, "color", "use_unified_color", tuple(wm.b4d_paint_color))
    target(ob, key, _tag(context, ob, key))
    return True


def _settings_changed(self, context):
    apply(context)


# --- start and stop --------------------------------------------------------------------------------------------------
def _view(context):
    win = context.window
    return max((a for a in win.screen.areas if a.type == "VIEW_3D"), key=lambda a: a.width * a.height, default=None) if win else None


def _mode_set(context, mode):
    view = _view(context)
    if view is not None:
        with context.temp_override(window=context.window, area=view, region=next(r for r in view.regions if r.type == "WINDOW")):
            bpy.ops.object.mode_set(mode=mode)
    else:
        bpy.ops.object.mode_set(mode=mode)


def why_not(ob):
    if ob is None or ob.type != "MESH":
        return "Select a polygon object first"
    if ob.get("b4d_type") is not None:
        return "Make the object editable first (C)"
    return ""


class _Paint:
    bl_label = "Paint"
    bl_options = {"REGISTER", "UNDO"}

    @classmethod
    def description(cls, context, props):
        if props.key == "VERTEX_COLOR":
            return "Paint this Vertex Color tag's colours on the object (Vertex Paint in Blender)"
        return ("Paint a Vertex Map's weights on the selected object; an object without one gets one "
                "(Weight Paint in Blender)")

    def execute(self, context):
        ob = context.view_layer.objects.active
        why = why_not(ob)
        if why:
            self.report({"INFO"}, why)
            return {"CANCELLED"}
        key = self.key
        if key not in KEYS:                              # Tools > Paint: the tag whose page is open, else a Vertex Map
            s = context.window_manager.b4d_am_subject
            key = next((k for k in KEYS if s == f"OTAG:{ob.name}:{k}"), "VERTEX_MAP")
        now_ob, now_key = painting(context)
        if now_ob == ob and now_key == key:              # painting it already: the button stops
            _mode_set(context, "OBJECT")
            _redraw(context)
            return {"FINISHED"}
        if context.mode != "OBJECT":
            _mode_set(context, "OBJECT")
        if not ft.has(ob, key):
            ft.add(context, ob, key)
        t = _tag(context, ob, key)
        if t.transfer == "FIELDS":                       # fields would paint over the strokes
            t.transfer = "OFF"
            self.report({"INFO"}, "Transfer is Off now, so what you paint stays")
        target(ob, key, t)
        _mode_set(context, BLENDER_MODE[key])
        if bpy.context.mode not in CONTEXT_MODE:
            return {"CANCELLED"}
        context.window_manager.b4d_am_subject = f"OTAG:{ob.name}:{key}"
        apply(bpy.context)
        from . import sculpttools
        sculpttools._shelf(bpy.context)                  # Blender's brush shelf would show along the viewport's foot
        _redraw(context)
        return {"FINISHED"}


class BLENDA4D_OT_tag_paint(_Paint, bpy.types.Operator):
    bl_idname = "blenda4d.tag_paint"
    key: bpy.props.StringProperty(options={"SKIP_SAVE"})


class BLENDA4D_OT_tag_paint_color(_Paint, bpy.types.Operator):
    """Its own button for Vertex Color: Blender keeps a hovered button's settings when the page under the pointer
    changes, so one shared Paint button could paint the other kind of tag."""
    bl_idname = "blenda4d.tag_paint_color"
    key: bpy.props.StringProperty(default="VERTEX_COLOR", options={"SKIP_SAVE", "HIDDEN"})


class BLENDA4D_OT_tag_paint_all(bpy.types.Operator):
    bl_idname = "blenda4d.tag_paint_all"
    bl_label = "Apply All"
    bl_description = "Do what the brush does to every point of the object at once"
    bl_options = {"REGISTER", "UNDO"}

    @classmethod
    def poll(cls, context):
        return painting(context)[0] is not None

    def execute(self, context):
        ob, key = painting(context)
        t = _tag(context, ob, key)
        wm = context.window_manager
        _mode_set(context, "OBJECT")                     # out of painting and back: Undo takes back this alone,
        bpy.ops.ed.undo_push(message="Paint")            # the strokes before it kept
        fill(ob, key, t, wm.b4d_paint_mode, wm.b4d_paint_strength / 100.0, tuple(wm.b4d_paint_color))
        _mode_set(context, BLENDER_MODE[key])
        apply(bpy.context)
        _redraw(context)
        return {"FINISHED"}


def _neighbour_mean(me, vals):
    """Each point's value averaged with its neighbours' (one pass)."""
    import numpy as np
    n = len(me.vertices)
    e = np.empty(2 * len(me.edges), dtype=np.int64)
    me.edges.foreach_get("vertices", e)
    e = e.reshape(-1, 2)
    width = vals.shape[1]
    tot = vals.copy()
    cnt = np.ones(n)
    for a, b in ((0, 1), (1, 0)):
        for k in range(width):
            np.add.at(tot[:, k], e[:, a], vals[e[:, b], k])
        np.add.at(cnt, e[:, a], 1.0)
    return tot / cnt[:, None]


def fill(ob, key, t, mode, s, color):
    """Apply All: the brush's effect at full reach on every point."""
    import numpy as np
    me = ob.data
    n = len(me.vertices)
    if key == "VERTEX_MAP":
        vg = target(ob, key, t)
        gi = vg.index
        vals = np.zeros((n, 1))
        for v in me.vertices:
            for g in v.groups:
                if g.group == gi:
                    vals[v.index, 0] = g.weight
        if mode == "ABSOLUTE":
            vals[:] = s
        elif mode == "ADD":
            vals += s
        elif mode == "SUBTRACT":
            vals -= s
        else:
            vals = vals + (_neighbour_mean(me, vals) - vals) * s
        vals = np.clip(vals, 0.0, 1.0)
        for i in range(n):
            vg.add([i], float(vals[i, 0]), "REPLACE")
    else:
        at = target(ob, key, t)
        if at.domain != "POINT":                          # a corner attribute made elsewhere: left as it is
            return
        raw = np.empty(4 * n, dtype=np.float32)
        at.data.foreach_get("color", raw)
        vals = raw.reshape(n, 4).astype(np.float64)
        c = np.array([*color, 1.0])
        if mode == "ABSOLUTE":
            vals = vals + (c - vals) * s
        elif mode == "ADD":
            vals[:, :3] += c[:3] * s
        elif mode == "SUBTRACT":
            vals[:, :3] -= c[:3] * s
        else:
            vals = vals + (_neighbour_mean(me, vals) - vals) * s
        at.data.foreach_set("color", np.clip(vals, 0.0, 1.0).astype(np.float32).ravel())
    me.update()


# --- the page --------------------------------------------------------------------------------------------------------
def draw(col, ob, key):
    """The Paint button on a Vertex Map / Vertex Color page, and the Paint tool's settings while painting."""
    ctx = bpy.context
    on = painting(ctx) == (ob, key)
    row = col.row()
    row.scale_y = 1.3
    op = "blenda4d.tag_paint_color" if key == "VERTEX_COLOR" else "blenda4d.tag_paint"
    row.operator(op, text="Stop Painting" if on else "Paint", icon="BRUSH_DATA", depress=on).key = key
    if not on:
        return
    from . import sculpttools
    sculpttools._shelf(ctx)                              # Blender's brush shelf: kept hidden while painting
    wm = ctx.window_manager
    col.separator()
    col.label(text="Paint Tool")
    col.prop(wm, "b4d_paint_mode", text="Mode")
    col.prop(wm, "b4d_paint_strength", text="Strength", slider=True)
    col.prop(wm, "b4d_paint_radius", text="Radius")
    if key == "VERTEX_COLOR" and wm.b4d_paint_mode != "SMOOTH":
        col.prop(wm, "b4d_paint_color", text="Color")
    col.operator("blenda4d.tag_paint_all", text="Apply All")


def _redraw(context):
    for a in context.screen.areas if context.screen else ():
        a.tag_redraw()


classes = (BLENDA4D_OT_tag_paint, BLENDA4D_OT_tag_paint_color, BLENDA4D_OT_tag_paint_all)


def register():
    for c in classes:
        bpy.utils.register_class(c)
    WM = bpy.types.WindowManager
    WM.b4d_paint_mode = bpy.props.EnumProperty(name="Mode", items=MODES, default="ABSOLUTE", update=_settings_changed)
    WM.b4d_paint_strength = bpy.props.FloatProperty(
        name="Strength", default=100.0, min=0.0, max=100.0, subtype="PERCENTAGE", update=_settings_changed,
        description="Absolute: the value painted. Add, Subtract and Smooth: how much each stroke changes")
    WM.b4d_paint_radius = bpy.props.IntProperty(
        name="Radius", default=50, min=1, soft_max=500, max=5000, subtype="PIXEL", update=_settings_changed,
        description="The brush's radius on screen (the brush size in Blender)")
    WM.b4d_paint_color = bpy.props.FloatVectorProperty(
        name="Color", size=3, subtype="COLOR", min=0.0, max=1.0, default=(1.0, 1.0, 1.0), update=_settings_changed,
        description="The colour a Vertex Color tag is painted with")


def unregister():
    for p in ("b4d_paint_mode", "b4d_paint_strength", "b4d_paint_radius", "b4d_paint_color"):
        if hasattr(bpy.types.WindowManager, p):
            delattr(bpy.types.WindowManager, p)
    for c in reversed(classes):
        bpy.utils.unregister_class(c)