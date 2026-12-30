# SPDX-License-Identifier: GPL-3.0-or-later
"""The Fields list as a layer stack: an effector's, a field tag's (field_tags.py) and a Multi Shader's
(moclone_multishader.py).

The list is read from the bottom up: the value starts at none (or at full strength when the list has no field object)
and each entry, from the lowest to the top, changes it. Every entry has a Blend mode and its Opacity:
  Max       the stronger of the two (the default for fields: lists from before the stack read the same)
  Add       the entry's value is added        Subtract  taken away
  Multiply  the two multiplied                 Min       the weaker of the two
  Over      the entry's value replaces what is below (the default for layers)
Besides field objects the stack takes layers, which change the value below them:
  Remap  a range of the value (Start to End) stretched to none..full, optionally turned around (Invert)
  Curve  the value through a curve drawn with Blender's curve widget
  Step   the value in a number of equal steps
  Time   what is below fades in from a start frame to an end frame (Loop: again and again)
Layer settings are drawn under the list for the layer clicked. Values reach the clones live (drivers); adding,
removing or moving entries rebuilds the Cloner's nodes, as for fields. value_at() is the same stack worked out in Python
for one point (the Field Driver tag)."""
import math

import bpy

from . import gen_caps as gc, moclone_fx as fx, moclone_fx_ui as ui
from .primitives import _math

BLENDS = [("MAX", "Max", "The stronger of this and what is below", "TRIA_UP", 0),
          ("ADD", "Add", "This is added to what is below", "ADD", 1),
          ("SUBTRACT", "Subtract", "This is taken away from what is below", "REMOVE", 2),
          ("MULTIPLY", "Multiply", "This and what is below, multiplied", "SELECT_INTERSECT", 3),
          ("MIN", "Min", "The weaker of this and what is below", "TRIA_DOWN", 4),
          ("OVER", "Over", "This replaces what is below", "SELECT_SET", 5)]
LAYERS = {"REMAP": ("Remap", "NORMALIZE_FCURVES", "Stretch a range of the value below to none..full"),
          "CURVE": ("Curve", "FCURVE", "Reshape the value below through a curve"),
          "STEP": ("Step", "IPO_CONSTANT", "Cut the value below into equal steps"),
          "TIME": ("Time", "TIME", "Fade what is below in between two frames")}
KINDS = [("FIELD", "Field", "A field object", 0)] + [(k, v[0], v[2], i + 1) for i, (k, v) in enumerate(LAYERS.items())]
CURVE_NODE = "Curve"
_added = []


def is_layer(it):
    return getattr(it, "b4d_kind", "FIELD") in LAYERS


# --- nodes ------------------------------------------------------------------------------------------------------------------
def _blend(nodes, links, v, x, a, mode):
    """v (below) blended with x (this entry) by mode, as strongly as a (on x opacity)."""
    def mix(to):
        return fx._mix(nodes, links, "FLOAT", fx._clamp(nodes, links, a), v, to)
    xa = _math(nodes, "MULTIPLY", x, a, links)
    return gc.index_switch(nodes, links, "FLOAT", mode, [
        _math(nodes, "MAXIMUM", v, xa, links), _math(nodes, "ADD", v, xa, links), _math(nodes, "SUBTRACT", v, xa, links),
        mix(_math(nodes, "MULTIPLY", v, x, links)), mix(_math(nodes, "MINIMUM", v, x, links)), mix(x)])


def _layer(nodes, links, owner, path, it, v):
    def d(prop, expr="var"):
        return fx._driven(nodes, owner, f"{path}.{prop}", expr)
    k = it.b4d_kind
    if k == "REMAP":
        lo, hi = d("b4d_lo", "var*0.01"), d("b4d_hi", "var*0.01")
        span = _math(nodes, "SUBTRACT", hi, lo, links)
        span = gc.switch(nodes, links, "FLOAT", _math(nodes, "LESS_THAN", _math(nodes, "ABSOLUTE", span, None, links), 1e-4, links), span, 1e-4)
        out = fx._clamp(nodes, links, _math(nodes, "DIVIDE", _math(nodes, "SUBTRACT", v, lo, links), span, links))
        return fx._mix(nodes, links, "FLOAT", d("b4d_invert"), out, _math(nodes, "SUBTRACT", 1.0, out, links))
    if k == "STEP":
        n = _math(nodes, "MAXIMUM", d("b4d_steps"), 1.0, links)
        return _math(nodes, "DIVIDE", _math(nodes, "FLOOR", _math(nodes, "MULTIPLY", fx._clamp(nodes, links, v), n, links), None, links), n, links)
    if k == "TIME":
        frame = nodes.new("GeometryNodeInputSceneTime").outputs["Frame"]
        start = d("b4d_start")
        length = _math(nodes, "MAXIMUM", _math(nodes, "SUBTRACT", d("b4d_end"), start, links), 1.0, links)
        gone = _math(nodes, "SUBTRACT", frame, start, links)
        once = fx._clamp(nodes, links, _math(nodes, "DIVIDE", gone, length, links))
        again = _math(nodes, "DIVIDE", _math(nodes, "FLOORED_MODULO", gone, length, links), length, links)
        ramp = gc.switch(nodes, links, "FLOAT", d("b4d_loop"), once, again)
        return _math(nodes, "MULTIPLY", v, ramp, links)
    if k == "CURVE":
        tree = it.b4d_curve
        if tree is None:
            return v
        g = nodes.new("GeometryNodeGroup")
        g.node_tree = tree
        links.new(v, g.inputs[0])
        return g.outputs[0]
    return v


def _used(entries):
    return [(j, it) for j, it in enumerate(entries) if is_layer(it) or fx.is_field(it.obj)]


def _start(used):
    """What the bottom of the list begins with: none, or full strength when there are only layers."""
    return 0.0 if any(not is_layer(it) for _j, it in used) else 1.0


def stack_of(nodes, links, owner, path, entries):
    """The list at owner.path from the bottom up. None when it is empty."""
    used = _used(entries)
    if not used:
        return None
    start = nodes.new("ShaderNodeValue")                      # a socket: the blends mix two sockets
    start.outputs[0].default_value = _start(used)
    v = start.outputs[0]
    for j, it in reversed(used):
        at = f"{path}[{j}]"
        a = _math(nodes, "MULTIPLY", fx._driven(nodes, owner, at + ".on"),
                  fx._driven(nodes, owner, at + ".opacity", "var*0.01"), links)
        mode = fx._driven(nodes, owner, at + ".b4d_blend")
        x = _layer(nodes, links, owner, at, it, v) if is_layer(it) else fx.field_value(nodes, links, it.obj)
        v = _blend(nodes, links, v, x, a, mode)
    return v


def stack(nodes, links, eff):
    """The effector's list. None when it is empty: the effector works at full strength, as before."""
    return stack_of(nodes, links, eff, "b4d_field_list", getattr(eff, "b4d_field_list", []))


def sig_of(j, it):
    return f"L{j}:{it.b4d_kind}:{it.b4d_curve.name if it.b4d_curve else ''}"


def signature(eff, pad):
    return [f"{pad}  {sig_of(j, it)}" for j, it in enumerate(getattr(eff, "b4d_field_list", [])) if is_layer(it)]


# --- the same in Python -------------------------------------------------------------------------------------------------------
def _clamp01(v):
    return min(max(v, 0.0), 1.0)


def _layer_at(it, v, frame):
    k = it.b4d_kind
    if k == "REMAP":
        lo, span = it.b4d_lo * 0.01, (it.b4d_hi - it.b4d_lo) * 0.01
        out = _clamp01((v - lo) / (span if abs(span) >= 1e-4 else 1e-4))      # Start at End: a hard step, as in the nodes
        return 1.0 - out if it.b4d_invert else out
    if k == "STEP":
        n = max(it.b4d_steps, 1)
        return math.floor(_clamp01(v) * n) / n
    if k == "TIME":
        length = max(it.b4d_end - it.b4d_start, 1)
        gone = frame - it.b4d_start
        return v * ((gone % length) / length if it.b4d_loop else _clamp01(gone / length))
    if k == "CURVE" and it.b4d_curve is not None and CURVE_NODE in it.b4d_curve.nodes:
        m = it.b4d_curve.nodes[CURVE_NODE].mapping
        m.initialize()
        return m.evaluate(m.curves[0], v)
    return v


def value_at(entries, field, frame):
    """The list worked out for one point: field(object) gives a field's strength there. 0 when it is empty."""
    used = _used(entries)
    if not used:
        return 0.0
    v = _start(used)
    for _j, it in reversed(used):
        a = it.opacity * 0.01 if it.on else 0.0
        x = _layer_at(it, v, frame) if is_layer(it) else field(it.obj)
        mode = it.b4d_blend
        if mode == "MAX":
            v = max(v, x * a)
        elif mode == "ADD":
            v += x * a
        elif mode == "SUBTRACT":
            v -= x * a
        else:
            to = v * x if mode == "MULTIPLY" else min(v, x) if mode == "MIN" else x
            v += (to - v) * a
    return v


def curve_tree():
    """A small node group of its own for a Curve layer: one value in, through a curve, out."""
    t = bpy.data.node_groups.new("Blenda Field Curve", "GeometryNodeTree")
    t.interface.new_socket("Value", in_out="INPUT", socket_type="NodeSocketFloat")
    t.interface.new_socket("Value", in_out="OUTPUT", socket_type="NodeSocketFloat")
    gi, go = t.nodes.new("NodeGroupInput"), t.nodes.new("NodeGroupOutput")
    c = t.nodes.new("ShaderNodeFloatCurve")
    c.name = c.label = CURVE_NODE
    gi.location, c.location, go.location = (-300, 0), (0, 0), (300, 0)
    t.links.new(gi.outputs[0], c.inputs["Value"])
    t.links.new(c.outputs[0], go.inputs[0])
    return t


def own_curves(*_args):
    """A duplicated effector or tagged object (or a copied entry) points at the same curve: give every Curve layer after the first a
    copy of its own, so editing one curve leaves the other alone. Not while a render runs: no new data then."""
    if bpy.app.is_job_running("RENDER"):
        return
    seen = set()
    for ob in sorted(bpy.data.objects, key=lambda o: (o.library is not None, o.name)):
        if ob.library is not None:
            continue
        for it in [*getattr(ob, "b4d_field_list", ()), *(f for tag in getattr(ob, "b4d_ftags", ()) for f in tag.fields),
                   *getattr(getattr(ob, "b4d_ms_stack", None), "fields", ())]:
            t = it.b4d_curve if getattr(it, "b4d_kind", "") == "CURVE" else None
            if t is None:
                continue
            if t.name in seen:
                it.b4d_curve = t.copy()
                ob.update_tag()
            seen.add(it.b4d_curve.name)


# --- the list ---------------------------------------------------------------------------------------------------------------
def row(left, right, eff, i, it):
    """Blend at the front of every row (the name side has the room); a layer's name (a click shows its settings)."""
    left.prop(it, "b4d_blend", text="", icon_only=True)
    if not is_layer(it):
        return False
    label, icon, _tip = LAYERS[it.b4d_kind]
    left.prop(it, "on", text="")
    op = left.operator(BLENDA4D_OT_layer_show.bl_idname, text=label, icon=icon, emboss=False,
                       depress=eff.b4d_field_index == i)
    op.owner, op.index = eff.name, i
    right.prop(it, "opacity", text="")
    return True


def extras(col, eff):
    col.menu(BLENDA4D_MT_layer_add.bl_idname, icon="ADD")
    i = eff.b4d_field_index
    if not 0 <= i < len(eff.b4d_field_list) or not is_layer(eff.b4d_field_list[i]):
        return
    settings(col, eff.b4d_field_list[i])


def settings(col, it):
    """The settings of one layer."""
    label, icon, _tip = LAYERS[it.b4d_kind]
    col.separator()
    col.label(text=f"{label} Layer", icon=icon)
    c = col.column()
    c.prop(it, "b4d_blend", text="Blend")
    c.prop(it, "opacity", text="Opacity")
    if it.b4d_kind == "REMAP":
        sub = c.column(align=True)
        sub.prop(it, "b4d_lo")
        sub.prop(it, "b4d_hi")
        c.prop(it, "b4d_invert")
    elif it.b4d_kind == "STEP":
        c.prop(it, "b4d_steps")
    elif it.b4d_kind == "TIME":
        sub = c.column(align=True)
        sub.prop(it, "b4d_start")
        sub.prop(it, "b4d_end")
        c.prop(it, "b4d_loop")
    elif it.b4d_kind == "CURVE" and it.b4d_curve is not None and CURVE_NODE in it.b4d_curve.nodes:
        c.template_curve_mapping(it.b4d_curve.nodes[CURVE_NODE], "mapping")


def new_layer(entries, kind):
    """A layer on top of the list: it works on everything below."""
    it = entries.add()
    it.b4d_kind = kind
    it.b4d_blend = "OVER"
    if kind == "CURVE":
        it.b4d_curve = curve_tree()
    entries.move(len(entries) - 1, 0)


class BLENDA4D_OT_layer_add(bpy.types.Operator):
    bl_idname = "blenda4d.field_layer_add"
    bl_label = "Add Layer"
    bl_options = {"REGISTER", "UNDO"}
    owner: bpy.props.StringProperty(options={"SKIP_SAVE"})
    kind: bpy.props.EnumProperty(items=[k[:3] for k in KINDS[1:]], options={"SKIP_SAVE"})

    @classmethod
    def description(cls, context, props):
        return LAYERS[props.kind][2] + " (a layer at the top of the Fields list)" if props.kind in LAYERS else ""

    def execute(self, context):
        eff = bpy.data.objects.get(self.owner) or context.active_object
        if eff is None or not fx.is_effector(eff):
            return {"CANCELLED"}
        new_layer(eff.b4d_field_list, self.kind)
        eff.b4d_field_index = 0
        ui._restructure(None, context)
        return {"FINISHED"}


class BLENDA4D_OT_layer_show(bpy.types.Operator):
    bl_idname = "blenda4d.field_layer_show"
    bl_label = "Show Layer"
    bl_description = "Show this layer's settings under the list"
    bl_options = {"INTERNAL"}
    owner: bpy.props.StringProperty(options={"SKIP_SAVE"})
    index: bpy.props.IntProperty(options={"SKIP_SAVE"})

    def execute(self, context):
        eff = bpy.data.objects.get(self.owner)
        if eff is None:
            return {"CANCELLED"}
        eff.b4d_field_index = self.index
        return {"FINISHED"}


class BLENDA4D_MT_layer_add(bpy.types.Menu):
    bl_idname = "BLENDA4D_MT_field_layer_add"
    bl_label = "Add Layer"

    def draw(self, context):
        eff = context.active_object
        for k, (label, icon, _tip) in LAYERS.items():
            op = self.layout.operator(BLENDA4D_OT_layer_add.bl_idname, text=label, icon=icon)
            op.kind, op.owner = k, eff.name if eff else ""


# --- registration -----------------------------------------------------------------------------------------------------------
def _props(live=ui._live):
    """What an entry of a Fields list needs to be in a stack; live: what runs when a value changes."""
    P = bpy.props
    return {
        "b4d_kind": P.EnumProperty(name="Kind", items=KINDS, default="FIELD", description="A field object, or a layer"),
        "b4d_blend": P.EnumProperty(name="Blend", items=BLENDS, default="MAX", update=live,
                                    description="How this entry joins what is below it in the list"),
        "b4d_lo": P.FloatProperty(name="Start", default=0.0, soft_min=0.0, soft_max=100.0, subtype="PERCENTAGE", update=live,
                                  description="The value below that becomes none"),
        "b4d_hi": P.FloatProperty(name="End", default=100.0, soft_min=0.0, soft_max=100.0, subtype="PERCENTAGE", update=live,
                                  description="The value below that becomes full"),
        "b4d_invert": P.BoolProperty(name="Invert", default=False, update=live, description="Full becomes none and none full"),
        "b4d_steps": P.IntProperty(name="Steps", default=4, min=1, max=1000, update=live, description="How many steps"),
        "b4d_start": P.IntProperty(name="Start Frame", default=1, update=live, description="Where the fade begins"),
        "b4d_end": P.IntProperty(name="End Frame", default=50, update=live, description="Where the fade reaches full"),
        "b4d_loop": P.BoolProperty(name="Loop", default=False, update=live, description="Fade in again after each end frame"),
        "b4d_curve": P.PointerProperty(name="Curve", type=bpy.types.NodeTree, description="The curve's own small node group"),
    }


classes = (BLENDA4D_OT_layer_add, BLENDA4D_OT_layer_show, BLENDA4D_MT_layer_add)
HOOKS = ((fx.STACK, stack), (fx.FIELD_SIG, signature), (ui.FIELD_ROWS, row), (ui.FIELD_EXTRAS, extras))


def register():
    for name, prop in _props().items():
        setattr(ui.B4DFieldEntry, name, prop)
        _added.append(name)
    for c in classes:
        bpy.utils.register_class(c)
    for lst, fn in HOOKS:
        if fn not in lst:
            lst.append(fn)
    if own_curves not in bpy.app.handlers.depsgraph_update_post:
        bpy.app.handlers.depsgraph_update_post.append(own_curves)


def unregister():
    if own_curves in bpy.app.handlers.depsgraph_update_post:
        bpy.app.handlers.depsgraph_update_post.remove(own_curves)
    for lst, fn in HOOKS:
        if fn in lst:
            lst.remove(fn)
    for c in reversed(classes):
        bpy.utils.unregister_class(c)
    for name in _added:
        if hasattr(ui.B4DFieldEntry, name):
            delattr(ui.B4DFieldEntry, name)
    _added.clear()
