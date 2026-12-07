# SPDX-License-Identifier: GPL-3.0-or-later
"""Modify Clone, and the Cloner's Blend and Sort clone modes that read it.

Every clone carries a value from 0 to 1 (point attribute b4d_mc), 0 before any effector. An effector with Modify Clone
on moves it by its own strength (fields and all) times its Modify Clone amount. The Cloner's Clones setting then:
  Sort   picks a child by the value: 0 the first child (Object Manager order), 1 the last, in equal steps.
  Blend  goes from child to child smoothly: between two children the clone shrinks away as the first and grows back
         as the next, so a value sweeping through the clones makes them change shape one after another.
Iterate and Random do not read the value. The settings are effector properties and Cloner node inputs, so files keep
their clones with the add-on switched off."""
import bpy

from . import moclone_fx as fx, moclone_fx_ui as ui, moclone_nodes as mn
from .primitives import _math

ATTR = "b4d_mc"
MODES = [("Blend", 2), ("Sort", 3)]
PICKS = ["b4d_mc_blend", "b4d_mc_sort"]       # the child per clone, for Blend and Sort


# --- nodes ------------------------------------------------------------------------------------------------------------------
def after_effector(nodes, links, geo, e, w):
    """The effector moves each clone's value by w x Modify Clone (on), kept between 0 and 1."""
    amount = _math(nodes, "MULTIPLY", fx._driven(nodes, e, "b4d_fx_modclone_on"),
                   fx._driven(nodes, e, "b4d_fx_modclone", "var*0.01"), links)
    moved = _math(nodes, "ADD", fx._attr(nodes, ATTR, "FLOAT"), _math(nodes, "MULTIPLY", w, amount, links), links)
    return fx._store(nodes, links, geo, ATTR, "FLOAT", fx._clamp(nodes, links, moved))


def before_clones(nodes, links, o, n, geo):
    """Store the Blend and Sort children; in Blend, the clone's size through the change from one child to the next."""
    last = max(n - 1, 0)
    v = fx._clamp(nodes, links, fx._attr(nodes, ATTR, "FLOAT"))
    # Sort: n equal steps over 0..1, the last child from the last step to 1
    sort = _math(nodes, "MINIMUM", _math(nodes, "FLOOR", _math(nodes, "MULTIPLY", v, n, links), None, links), last, links)
    geo = fx._store(nodes, links, geo, PICKS[1], "INT", sort)
    # Blend: the value runs from the first child to the last; at each in-between point the clone is gone
    p = _math(nodes, "MULTIPLY", v, last, links)
    a = _math(nodes, "FLOOR", p, None, links)
    frac = _math(nodes, "SUBTRACT", p, a, links)
    nxt = _math(nodes, "GREATER_THAN", frac, 0.5, links)
    geo = fx._store(nodes, links, geo, PICKS[0], "INT", _math(nodes, "MINIMUM", _math(nodes, "ADD", a, nxt, links), last, links))
    size = _math(nodes, "ABSOLUTE", _math(nodes, "SUBTRACT", 1.0, _math(nodes, "MULTIPLY", frac, 2.0, links), links), None, links)
    blending = _math(nodes, "LESS_THAN", _math(nodes, "ABSOLUTE", _math(nodes, "SUBTRACT", o["Clones"], 2, links), None, links), 0.5, links)
    grow = _math(nodes, "ADD", _math(nodes, "SUBTRACT", 1.0, blending, links), _math(nodes, "MULTIPLY", blending, size, links), links)
    scale = mn.gc.vmath(nodes, links, "SCALE", fx._attr(nodes, "b4d_scale", "FLOAT_VECTOR"), scale=grow)
    return fx._store(nodes, links, geo, "b4d_scale", "FLOAT_VECTOR", scale)


# --- the Parameter page -------------------------------------------------------------------------------------------------------
def rows(c, ob):
    c.separator()
    c.prop(ob, "b4d_fx_modclone_on")
    sub = c.column(align=True)
    sub.active = ob.b4d_fx_modclone_on
    sub.prop(ob, "b4d_fx_modclone", text="Modify Clone %")


def register():
    O, P = bpy.types.Object, bpy.props
    O.b4d_fx_modclone_on = P.BoolProperty(
        name="Modify Clone", default=False, update=ui._live,
        description="Change which child each clone shows, for a Cloner whose Clones setting is Blend or Sort")
    O.b4d_fx_modclone = P.FloatProperty(
        name="Modify Clone", default=100.0, soft_min=-100.0, soft_max=100.0, min=-1000.0, max=1000.0, subtype="PERCENTAGE",
        update=ui._live, description="How far the effector moves the clones from the first child toward the last, at full "
                                     "strength (100: all the way; below 0: back toward the first)")
    for name, value in MODES:
        if (name, value) not in mn.CLONES:
            mn.CLONES.append((name, value))
    for lst, item in ((mn.PICK_ATTRS, None), (mn.CLONE_STEPS, before_clones), (fx.AFTER, after_effector), (ui.PARAM_ROWS, rows)):
        if lst is mn.PICK_ATTRS:
            lst[:] = [a for a in lst if a not in PICKS] + PICKS
        elif item not in lst:
            lst.append(item)


def unregister():
    for name, value in MODES:
        if (name, value) in mn.CLONES:
            mn.CLONES.remove((name, value))
    mn.PICK_ATTRS[:] = [a for a in mn.PICK_ATTRS if a not in PICKS]
    for lst, item in ((mn.CLONE_STEPS, before_clones), (fx.AFTER, after_effector), (ui.PARAM_ROWS, rows)):
        if item in lst:
            lst.remove(item)
    for name in ("b4d_fx_modclone_on", "b4d_fx_modclone"):
        if hasattr(bpy.types.Object, name):
            delattr(bpy.types.Object, name)
