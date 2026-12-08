# SPDX-License-Identifier: GPL-3.0-or-later
"""Jet Engine: a military afterburning turbofan with a rigged thrust-vectoring nozzle and a Jet Fire in it, from the
Asset Browser's Presets tab (Presets > Jet Fire > Jet Engine).

All of it is plain Blender data, so the file plays the same with no add-on:
  rig.py    the armature. One circle behind the nozzle is the controller: move it sideways and the nozzle aims at it
            (pitch and yaw, every flap, seal, outer flap and actuator following on bone constraints); scale it and the
            nozzle opens or closes, its flaps staying straight
  parts.py  the nozzle's parts, each a mesh parented to its bone
  body.py   the engine ahead of it: casings, intake, guide vanes, the fan (spins with Throttle), pipes, harness, boxes
  flame.py  an Afterburner hung on the nozzle's aim bone, so the flame vectors with the nozzle; its width follows the
            nozzle's opening and its Throttle the engine's
The rig object carries the engine's Throttle (0 off, 1 full afterburner; keyframe it). Every driver is a plain
expression that needs no Python."""
import math

import bpy

from . import rig as _rig, parts as _parts, body as _body, flame as _flame

KIND = "jet_engine"
LABEL = "Jet Engine"
ICON = "FORCE_WIND"
LIFT = 1.1                     # the engine's axis above the drop point, so it sits on the floor


def _layer(lc, coll):
    if lc.collection == coll:
        return lc
    for c in lc.children:
        f = _layer(c, coll)
        if f is not None:
            return f
    return None


def _controller_shape(coll):
    """A circle with a small cross, round the engine axis (the controller bone's X-Z plane, in bone lengths)."""
    me = bpy.data.meshes.new("Nozzle Controller Shape")
    r, n = 1.5, 48
    vs = [(r * math.cos(math.tau * k / n), 0.0, r * math.sin(math.tau * k / n)) for k in range(n)]
    es = [(k, (k + 1) % n) for k in range(n)]
    c = 0.25
    vs += [(-c, 0, 0), (c, 0, 0), (0, 0, -c), (0, 0, c)]
    es += [(n, n + 1), (n + 2, n + 3)]
    me.from_pydata(vs, es, [])
    ob = bpy.data.objects.new("Nozzle Controller Shape", me)
    coll.objects.link(ob)
    ob.hide_viewport = ob.hide_render = True
    return ob


def _dress(rig, coll):
    """Bone collections: the controller shown, the mechanism hidden; the controller drawn as a circle."""
    arm = rig.data
    show = arm.collections.new("Nozzle Controller")
    hide = arm.collections.new("Mechanism")
    for b in arm.bones:
        (show if b.name == "Controller" else hide).assign(b)
    hide.is_visible = False
    pb = rig.pose.bones["Controller"]
    pb.custom_shape = _controller_shape(coll)
    arm.display_type = "OCTAHEDRAL"
    rig.show_in_front = True


def _view3d(context):
    """A 3D Viewport to build in (the rig's bones are made in Edit Mode, which needs one; a drop runs in the Asset
    Browser's area)."""
    win = context.window
    for a in (win.screen.areas if win is not None else ()):
        if a.type == "VIEW_3D":
            r = next((r for r in a.regions if r.type == "WINDOW"), None)
            if r is not None:
                return {"window": win, "area": a, "region": r}
    return {}


def make(context, location=None):
    """A jet engine with its Afterburner at location (else the 3D cursor), its axis along X; returns the rig."""
    if context.area is not None and context.area.type != "VIEW_3D":
        over = _view3d(context)
        if over:
            with context.temp_override(**over):
                return make(bpy.context, location)
    if context.object is not None and context.object.mode != "OBJECT":
        bpy.ops.object.mode_set(mode="OBJECT")
    vl = context.view_layer
    host = vl.active_layer_collection.collection
    coll = bpy.data.collections.new(LABEL)
    host.children.link(coll)
    keep = vl.active_layer_collection
    vl.active_layer_collection = _layer(vl.layer_collection, coll)
    try:
        rig = _rig.build(context, LABEL)
        rig["b4d_type"] = KIND
        _parts.parts(context, rig)
        _body.build(context, rig)
        _flame.hook(context, rig)
        _dress(rig, coll)
    except Exception:
        import traceback
        traceback.print_exc()
        if bpy.context.object is not None and bpy.context.object.mode != "OBJECT":
            bpy.ops.object.mode_set(mode="OBJECT")
        for ob in list(coll.all_objects):             # leave nothing half built
            bpy.data.objects.remove(ob)
        for c in list(coll.children_recursive):
            bpy.data.collections.remove(c)
        bpy.data.collections.remove(coll)
        raise
    finally:
        if coll.name in bpy.data.collections:
            vl.active_layer_collection = keep
    where = location if location is not None else context.scene.cursor.location
    rig.location = (where[0], where[1], where[2] + LIFT)
    cy = getattr(context.scene, "cycles", None)
    if cy is not None and cy.transparent_max_bounces < 32:
        cy.transparent_max_bounces = 32
    vl.update()
    return rig


def flame_of(rig):
    from .. import jet_fire_presets as jf
    return next((o for o in rig.children if o.get("b4d_type") == jf.KIND), None)


def page(col, ob):
    c = col.column()
    if "Throttle" in ob.keys():
        c.prop(ob, '["Throttle"]', text="Throttle")
    pb = ob.pose.bones.get("Controller") if ob.pose else None
    if pb is None:
        c.label(text="This engine's nozzle controller was taken off", icon="ERROR")
        return
    c.separator()
    c.prop(pb, "location", index=0, text="Aim Sideways")
    c.prop(pb, "location", index=2, text="Aim Up")
    c.prop(pb, "scale", index=0, text="Nozzle Opening")
    c.separator()
    fl = flame_of(ob)
    r = c.row()
    r.enabled = False
    r.label(text=f"Flame: {fl.name} (select it for its page)" if fl else "Flame: it was deleted",
            icon="INFO" if fl else "ERROR")
    r = c.row()
    r.enabled = False
    r.label(text="Move the circle behind the nozzle to aim it, scale it to open or close", icon="INFO")


def register():
    from .. import kinds
    kinds.add(KIND, LABEL, ICON, tabs=[("ENGINE", LABEL)], pages={"ENGINE": page}, titles={"ENGINE": LABEL},
              describe="A jet engine with a thrust-vectoring nozzle: aim and open it with the circle behind it")


def unregister():
    from .. import kinds
    kinds.KINDS.pop(KIND, None)
